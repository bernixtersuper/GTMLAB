"""Jury Q&A: agent ⇄ read-only tools over one team's logged data (FR-14; design §5.3).

The team_id comes from the URL and lives in the runtime context, never in model-visible state, so
every tool reads only that team. Thread: `jury:<juror_id>:<team_id>`.

Spec 003 tools (FR-03, T-24) add a `cite` key to every row they return, so the model cites what it
was given: `d:` decision, `c:` submission, `l:` launch, `s:` encuesta (001 design §5.2), plus `r:`
case resolution, `m:` cash entry, `f:` form version and `p:` post for rubric evidence and posts.
None of them scores: the jury decides (ADR-0004, BR-03).
"""

import json
import operator
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer

from gtmlab_agent import achievements as ach
from gtmlab_agent import company, evidence, prompts, social
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.engine import poll
from gtmlab_agent.llm.gateway import AI_PAUSED_NOTE, AgentDisabled, Gateway, LLMRole
from gtmlab_agent.llm.types import Message
from gtmlab_agent.rubric import Rubric
from gtmlab_agent.timeline import team_timeline

MAX_STEPS = 16
NOT_FOUND = "No hay registro de eso para este equipo."
NO_LAUNCHES = "Sin lanzamientos registrados para este equipo todavía."
COLOUR_NOTE = "Color, no puntaje: muestran cómo comunica el equipo, no cuentan para la rúbrica."
PITCH_ONLY = "Sin evidencia en la plataforma: este criterio se juzga en el pitch y las preguntas."

# evidence item type -> citation prefix (see the module docstring)
CITE_PREFIX = {
    "decision": "d",
    "submission": "c",
    "launch": "l",
    "survey": "s",
    "case_resolution": "r",
    "cash": "m",
    "form": "f",
    "post": "p",
}
# Engine bookkeeping a juror never needs (it only identifies the inputs).
TRACTION_HIDDEN = ("inputs_hash", "engine_version")


@dataclass(frozen=True)
class QADeps:
    ctx: Ctx  # the juror or organizer asking
    team_id: str  # the one team every tool is scoped to
    pool: Pool
    gateway: Gateway
    achievements: ach.AchievementConfig | None = None  # spec 004: get_achievements
    log_as: LLMRole | None = None  # 'eval' when an eval drives the graph
    rubric: Rubric | None = None  # spec 003 FR-03: get_rubric_evidence criteria
    social_cfg: social.SocialConfig | None = None  # spec 003 FR-09: sticker ids for get_posts


class QAState(TypedDict, total=False):
    messages: Annotated[list[Message], operator.add]


def thread_id(ctx: Ctx, team_id: str) -> str:
    return f"jury:{ctx.actor_id}:{team_id}"


async def _get_timeline(deps: QADeps, args: dict[str, Any]) -> Any:
    rows = await team_timeline(deps.pool, deps.ctx, deps.team_id)
    return rows or NOT_FOUND


async def _get_decision(deps: QADeps, args: dict[str, Any]) -> Any:
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        row = await (
            await conn.execute(
                "select id::text, created_at, kind, summary, alternatives, rationale, evidence,"
                " author, source, supersedes::text from decision"
                " where id::text = %s and team_id = %s",
                (str(args.get("id", "")), deps.team_id),
            )
        ).fetchone()
    return row or NOT_FOUND


async def _get_submission(deps: QADeps, args: dict[str, Any]) -> Any:
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        row = await (
            await conn.execute(
                """
                select s.id::text, s.checkpoint_id, s.submitted_at, s.late, s.deliverables,
                       s.evidence, s.source,
                       coalesce((select jsonb_agg(jsonb_build_object('verdict', r.verdict,
                                  'comment', r.comment, 'at', r.created_at)
                                  order by r.created_at)
                                 from ruling r where r.submission_id = s.id), '[]') as rulings
                from submission s where s.id::text = %s and s.team_id = %s
                """,
                (str(args.get("id", "")), deps.team_id),
            )
        ).fetchone()
    return row or NOT_FOUND


async def _get_traction(deps: QADeps, args: dict[str, Any]) -> Any:
    """The engine's traction sheet per launch (spec 003 FR-17), with the budget that bought it."""
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        rows = await company.launches(conn, deps.team_id)
    if not rows:
        return NO_LAUNCHES
    wanted = args.get("launch_no")
    if wanted is not None:
        rows = [r for r in rows if str(r["launch_no"]) == str(wanted)]
        if not rows:
            return NOT_FOUND
    out = []
    for r in rows:
        sheet = {k: v for k, v in (r["traction"] or {}).items() if k not in TRACTION_HIDDEN}
        out.append(
            {
                "cite": f"l:{r['launch_no']}",
                "launch_no": r["launch_no"],
                "ran_at": r["ran_at"],
                "form_version": r["form_version"],
                "budget_usd": r["budget_usd"],
                "budget": r["budget"],
                **sheet,
            }
        )
    return out


async def team_surveys(conn: evidence.Conn, team_id: str) -> list[dict[str, Any]]:
    """A team's encuestas with their results, oldest first (spec 003 FR-13). Also the brief's."""
    rows = await (
        await conn.execute(
            "select id, created_at, launch_window, question_kind, target, wording, result, gap"
            " from survey where team_id = %s order by created_at, id",
            (team_id,),
        )
    ).fetchall()
    return [
        {
            "cite": f"s:{r['id']}",
            "id": r["id"],
            "created_at": r["created_at"].isoformat(),
            "launch_window": r["launch_window"],
            "question_kind": r["question_kind"],
            "target": r["target"],
            "wording": r["wording"],
            # a poll's full breakdowns are too long for a prompt: options, shares and the
            # archetype that answered each best
            **(poll.digest(r["result"]) if r["question_kind"] == "poll" else r["result"] or {}),
            "gap": r["gap"],
        }
        for r in rows
    ]


async def _get_surveys(deps: QADeps, args: dict[str, Any]) -> Any:
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        rows = await team_surveys(conn, deps.team_id)
    return rows or NOT_FOUND


def _cited(item: dict[str, Any]) -> dict[str, Any]:
    prefix = CITE_PREFIX.get(item["type"])
    return {"cite": f"{prefix}:{item['id']}" if prefix else None, **item}


async def _get_rubric_evidence(deps: QADeps, args: dict[str, Any]) -> Any:
    """Platform data a rubric criterion is judged from (FR-03, BR-04): evidence, never a score."""
    rubric = deps.rubric or Rubric()
    crit = next((c for c in rubric.criteria if c.id == args.get("criterion")), None)
    if crit is None:
        return "Ese criterio no está en la rúbrica."
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        items = await evidence.for_criterion(conn, deps.team_id, crit.evidence)
    out: dict[str, Any] = {
        "criterion": crit.id,
        "title_es": crit.title_es,
        "question_es": crit.question_es,
        "items": [{**_cited(dict(i)), "refs": [_cited(dict(r)) for r in i["refs"]]} for i in items],
    }
    if not crit.evidence:
        out["nota"] = PITCH_ONLY
    elif not items:
        out["nota"] = NOT_FOUND
    return out


async def _get_posts(deps: QADeps, args: dict[str, Any]) -> Any:
    """The team's live posts and sticker counts (FR-08, FR-09). Colour for the jury, not score."""
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        posts = await social.feed(
            conn, deps.social_cfg or social.DEFAULT, viewer_team=None, team_id=deps.team_id
        )
    if not posts:
        return NOT_FOUND
    return {
        "nota": COLOUR_NOTE,
        "posts": [
            {
                "cite": f"p:{p['id']}",
                "id": p["id"],
                "kind": p["kind"],
                "url": p["url"],
                "caption": p["caption"],
                "created_at": p["created_at"],
                "reactions": p["reactions"],
            }
            for p in posts
        ],
    }


async def _get_achievements(deps: QADeps, args: dict[str, Any]) -> Any:
    """Recognition only (spec 004 BR-03): never a score."""
    cfg = deps.achievements
    if cfg is None or not cfg.achievements:
        return "No hay árbol de logros configurado."
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        snap = await ach.fetch_snapshot(conn, deps.team_id)
    tree = ach.evaluate(cfg, snap)
    return {
        "nota": "Reconocimiento, no puntaje.",
        "specialization": tree["specialization"],
        "unlocked_count": tree["unlocked_count"],
        "branches": {b["id"]: b["title_es"] for b in tree["branches"]},
        "nodes": [
            {k: n[k] for k in ("id", "branch", "title_es", "kind", "state", "progress")}
            for n in tree["nodes"]
        ],
    }


ToolFn = Callable[[QADeps, dict[str, Any]], Awaitable[Any]]

_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_NONE: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}

# Fixed order: the tool list is part of the cached prefix (design §7).
TOOLS: dict[str, tuple[dict[str, Any], ToolFn]] = {
    "get_timeline": (
        {
            "name": "get_timeline",
            "description": "Línea de tiempo del equipo: decisiones, entregas y fallos, en orden.",
            "input_schema": _NONE,
        },
        _get_timeline,
    ),
    "get_decision": (
        {
            "name": "get_decision",
            "description": "Una decisión del equipo por id, con alternativas, motivo y evidencia.",
            "input_schema": _ID,
        },
        _get_decision,
    ),
    "get_submission": (
        {
            "name": "get_submission",
            "description": "Una entrega de checkpoint por id, con entregables y fallos del jurado.",
            "input_schema": _ID,
        },
        _get_submission,
    ),
    "get_traction": (
        {
            "name": "get_traction",
            "description": (
                "Hoja de tracción de los lanzamientos del equipo, del motor de mercado: alcance,"
                " compradores, conversión, CAC, LTV/CAC, PMF, ingresos, resultados por canal y"
                " por zona, motivos de no compra, y el presupuesto de cada lanzamiento. Sin"
                " launch_no devuelve todos."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"launch_no": {"type": "integer"}},
            },
        },
        _get_traction,
    ),
    # Appended last so the earlier tools keep their place in the cached prefix (design §7).
    "get_achievements": (
        {
            "name": "get_achievements",
            "description": (
                "Logros del equipo por rama (marketing, pitch y ventas, números, research), "
                "su especialización y el progreso. Son reconocimiento, no puntaje."
            ),
            "input_schema": _NONE,
        },
        _get_achievements,
    ),
    # Spec 003 (T-24), appended after get_achievements for the same reason.
    "get_rubric_evidence": (
        {
            "name": "get_rubric_evidence",
            "description": (
                "Los registros de la plataforma con los que el jurado juzga un criterio de la"
                " rúbrica (decisiones, casos, lanzamientos, caja, formulario, entregas,"
                " encuestas), en orden, cada uno con lo que cita. Es evidencia, no puntaje."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"criterion": {"type": "string"}},  # enum: tool_schemas()
                "required": ["criterion"],
                "additionalProperties": False,
            },
        },
        _get_rubric_evidence,
    ),
    "get_surveys": (
        {
            "name": "get_surveys",
            "description": (
                "Encuestas al mercado del equipo: pregunta y, para las de opciones, cada opción con"
                " su porcentaje y el arquetipo que más la eligió; para las anteriores, tipo,"
                " cuántos dijeron que sí sobre la muestra y cortes por zona, edad y NSE, o si el"
                " mercado no tenía el dato."
            ),
            "input_schema": _NONE,
        },
        _get_surveys,
    ),
    "get_posts": (
        {
            "name": "get_posts",
            "description": (
                "Posts del equipo en la pestaña social, con sus stickers. Son color para el"
                " jurado, no puntaje."
            ),
            "input_schema": _NONE,
        },
        _get_posts,
    ),
}


def tool_schemas(rubric: Rubric | None) -> list[dict[str, Any]]:
    """The tool list sent to the model. `get_rubric_evidence` takes one of the rubric's criterion
    ids; the rubric is loaded once at boot, so the list stays fixed for the cached prefix."""
    ids = [c.id for c in rubric.criteria] if rubric else []
    out = []
    for name, (schema, _) in TOOLS.items():
        if name == "get_rubric_evidence" and ids:
            props = {"criterion": {"type": "string", "enum": ids}}
            schema = {**schema, "input_schema": {**schema["input_schema"], "properties": props}}
        out.append(schema)
    return out


async def agent(state: QAState, runtime: Runtime[QADeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    _, system = prompts.load("jury_qa")
    result = await deps.gateway.complete(
        role="jury_qa",
        ctx=Ctx(role=deps.ctx.role, team_id=deps.team_id, actor_id=deps.ctx.actor_id),
        system=system,
        messages=state["messages"],
        tools=tool_schemas(deps.rubric),
        on_delta=lambda t: writer({"type": "token", "text": t}),
        log_as=deps.log_as,
    )
    content = [b for b in result.content if not (b.get("type") == "text" and not b.get("text"))]
    return {"messages": [{"role": "assistant", "content": content}]}


async def tools(state: QAState, runtime: Runtime[QADeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    results = []
    for use in _tool_uses(state["messages"][-1]):
        name = use["name"]
        writer({"type": "tool_start", "name": name})
        entry = TOOLS.get(name)
        ok = entry is not None
        try:
            output = (
                await entry[1](deps, use.get("input") or {}) if entry else "Herramienta desconocida"
            )
        except Exception as e:  # tool errors go back to the model
            ok, output = False, f"Error: {type(e).__name__}"
        await _audit(deps, name, use.get("input"), ok)
        writer({"type": "tool_end", "name": name, "ok": ok})
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": use["id"],
                "content": json.dumps(output, ensure_ascii=False, default=str),
                **({} if ok else {"is_error": True}),
            }
        )
    return {"messages": [{"role": "user", "content": results}]}


def route_after_agent(state: QAState) -> Literal["tools", "__end__"]:
    return "tools" if _tool_uses(state["messages"][-1]) else "__end__"


def build_jury_qa_graph(checkpointer: Checkpointer) -> Any:
    g = StateGraph(QAState, context_schema=QADeps)
    g.add_node("agent", agent)
    g.add_node("tools", tools)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route_after_agent)
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


async def run_question(graph: Any, deps: QADeps, question: str) -> AsyncIterator[dict[str, Any]]:
    """One question → UI events: token, tool_start, tool_end, error, done."""
    inp = {"messages": [{"role": "user", "content": [{"type": "text", "text": question}]}]}
    cfg = {
        "configurable": {"thread_id": thread_id(deps.ctx, deps.team_id)},
        "recursion_limit": MAX_STEPS,
    }
    try:
        async for chunk in graph.astream(
            inp, cfg, context=deps, stream_mode=["custom"], version="v2"
        ):
            d = chunk["data"]
            if d["type"] == "token":
                yield {"event": "token", "data": d["text"]}
            else:
                yield {"event": d["type"], "data": {k: v for k, v in d.items() if k != "type"}}
    except AgentDisabled:
        yield {
            "event": "error",
            "data": {"code": "agent_disabled", "message": AI_PAUSED_NOTE},
        }
    yield {"event": "done", "data": {}}


def _tool_uses(message: Message) -> list[dict[str, Any]]:
    if message.get("role") != "assistant" or isinstance(message.get("content"), str):
        return []
    return [b for b in message["content"] if b.get("type") == "tool_use"]


async def _audit(deps: QADeps, tool: str, args: Any, ok: bool) -> None:
    async with deps.pool.connection() as conn:
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, tool, input, output_ref)"
            " values (%s, %s, %s, 'tool_call', %s, %s, %s)",
            (
                deps.ctx.role,
                deps.ctx.actor_id,
                deps.team_id,
                tool,
                json.dumps(args or {}),
                "ok" if ok else "error",
            ),
        )
