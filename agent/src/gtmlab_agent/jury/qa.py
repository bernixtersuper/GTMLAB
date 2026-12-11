"""Jury Q&A: agent ⇄ read-only tools over one team's logged data (FR-14; design §5.3).

The team_id comes from the URL and lives in the runtime context, never in model-visible state, so
every tool reads only that team. Thread: `jury:<juror_id>:<team_id>`.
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
from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.llm.gateway import AgentDisabled, Gateway, LLMRole
from gtmlab_agent.llm.types import Message
from gtmlab_agent.timeline import team_timeline

MAX_STEPS = 16
NOT_FOUND = "No hay registro de eso para este equipo."


@dataclass(frozen=True)
class QADeps:
    ctx: Ctx  # the juror or organizer asking
    team_id: str  # the one team every tool is scoped to
    pool: Pool
    gateway: Gateway
    achievements: ach.AchievementConfig | None = None  # spec 004: get_achievements
    log_as: LLMRole | None = None  # 'eval' when an eval drives the graph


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
    # The engine tables (roadmap A2/C4) don't exist yet.
    return "Sin datos del motor todavía: no hay lanzamientos ni hoja de tracción registrados."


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
            "description": "Hoja de tracción de los lanzamientos del equipo.",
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
}
TOOL_SCHEMAS = [schema for schema, _ in TOOLS.values()]


async def agent(state: QAState, runtime: Runtime[QADeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    _, system = prompts.load("jury_qa")
    result = await deps.gateway.complete(
        role="jury_qa",
        ctx=Ctx(role=deps.ctx.role, team_id=deps.team_id, actor_id=deps.ctx.actor_id),
        system=system,
        messages=state["messages"],
        tools=TOOL_SCHEMAS,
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
            "data": {"code": "agent_disabled", "message": "El agente está pausado."},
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
