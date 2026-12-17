"""Staff market chat: natural-language questions answered by the consultor's market query
(spec 003 FR-11, BR-09, design §4 `/organizer/market/chat`). Same graph shape as the jury Q&A
(jury/qa.py): agent ⇄ one read-only tool, `query_market`, over the cached personas.

The numbers always come from engine/query.run_query; the model only picks filters and words the
answer. Thread: `market:<staff_id>`.
"""

import asyncio
import json
import operator
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer
from pydantic import ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool
from gtmlab_agent.engine.attributes import Attribute
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona
from gtmlab_agent.engine.query import QueryError, run_query, validate_query
from gtmlab_agent.engine_store import load_attributes
from gtmlab_agent.llm.gateway import AI_PAUSED_NOTE, AgentDisabled, Gateway
from gtmlab_agent.llm.types import Message
from gtmlab_agent.routers.market import NO_MARKET_ES, QueryIn

MAX_STEPS = 16
TOOL = "query_market"
GAP_HINT_ES = (
    " El mercado no tiene ese dato todavía: un organizador puede agregarlo como atributo nuevo"
    " (con prevalencia y fuente) y después se puede consultar."
)


@dataclass(frozen=True)
class ChatDeps:
    ctx: Ctx  # the organizer or mentor asking
    pool: Pool
    gateway: Gateway
    cfg: MarketConfig
    personas: Sequence[Persona]  # empty when the market isn't loaded yet


class ChatState(TypedDict, total=False):
    messages: Annotated[list[Message], operator.add]


def thread_id(ctx: Ctx) -> str:
    return f"market:{ctx.actor_id}"


def query_market_schema(cfg: MarketConfig, attrs: Sequence[Attribute]) -> dict[str, Any]:
    """Enums come from config/market.yaml and the attributes appended so far, so the model can
    only name ids the query knows. Attributes change mid-event, so this is built per call."""
    attr_items: dict[str, Any] = {"type": "string"}
    if attrs:
        attr_items["enum"] = [a.key for a in attrs]
        available = "; ".join(f"{a.key} ({a.label_es})" for a in attrs)
    else:
        available = "todavía no hay ninguno"
    return {
        "name": TOOL,
        "description": (
            "Cuenta las personas del mercado simulado que cumplen todos los filtros, con su"
            " reparto por zona, franja de edad y NSE. Sin filtros cuenta a todo el mercado."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "zone": {"type": "string", "enum": [z.id for z in cfg.zones]},
                "age_min": {"type": "integer", "minimum": 0, "maximum": 120},
                "age_max": {"type": "integer", "minimum": 0, "maximum": 120},
                "nse": {
                    "type": "array",
                    "items": {"type": "string", "enum": [n.id for n in cfg.nse]},
                    "description": "Nivel socioeconómico: cualquiera de los listados.",
                },
                "interests": {
                    "type": "array",
                    "items": {"type": "string", "enum": [i.id for i in cfg.interests]},
                    "description": "Intereses: alcanza con tener uno de los listados.",
                },
                "attributes": {
                    "type": "array",
                    "items": attr_items,
                    "description": (
                        "Atributos agregados por los organizadores; la persona tiene que tener"
                        f" todos. Disponibles: {available}."
                    ),
                },
            },
            "additionalProperties": False,
        },
    }


async def query_market(deps: ChatDeps, args: dict[str, Any]) -> tuple[bool, Any]:
    """(ok, output). Bad input comes back as a message for the model to relay, never a crash."""
    try:
        body = QueryIn.model_validate(args)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()
        )
        return False, f"Filtros inválidos ({problems})."
    q = body.to_query()
    attrs = await load_attributes(deps.pool, deps.ctx)
    known = {a.key for a in attrs}
    if missing := [k for k in q.attributes if k not in known]:
        return False, f"No conocemos el atributo: {', '.join(missing)}." + GAP_HINT_ES
    try:
        validate_query(q, deps.cfg, attrs)
    except QueryError as e:
        return False, str(e)
    if not deps.personas:
        return False, NO_MARKET_ES
    result = await asyncio.to_thread(run_query, deps.personas, q, attrs, deps.cfg)
    labels = {a.key: a.label_es for a in attrs if a.key in q.attributes}
    return True, {"query": body.model_dump(), "attribute_labels": labels, **result}


async def agent(state: ChatState, runtime: Runtime[ChatDeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    _, system = prompts.load("market_chat")
    attrs = await load_attributes(deps.pool, deps.ctx)
    result = await deps.gateway.complete(
        role="market_chat",
        ctx=deps.ctx,
        system=system,
        messages=state["messages"],
        tools=[query_market_schema(deps.cfg, attrs)],
        on_delta=lambda t: writer({"type": "token", "text": t}),
    )
    content = [b for b in result.content if not (b.get("type") == "text" and not b.get("text"))]
    return {"messages": [{"role": "assistant", "content": content}]}


async def tools(state: ChatState, runtime: Runtime[ChatDeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    results = []
    for use in _tool_uses(state["messages"][-1]):
        name = use["name"]
        writer({"type": "tool_start", "name": name})
        try:
            if name == TOOL:
                ok, output = await query_market(deps, use.get("input") or {})
            else:
                ok, output = False, "Herramienta desconocida"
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


def route_after_agent(state: ChatState) -> Literal["tools", "__end__"]:
    return "tools" if _tool_uses(state["messages"][-1]) else "__end__"


def build_market_chat_graph(checkpointer: Checkpointer) -> Any:
    g = StateGraph(ChatState, context_schema=ChatDeps)
    g.add_node("agent", agent)
    g.add_node("tools", tools)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route_after_agent)
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


async def run_question(graph: Any, deps: ChatDeps, question: str) -> AsyncIterator[dict[str, Any]]:
    """One question → UI events: token, tool_start, tool_end, error, done."""
    inp = {"messages": [{"role": "user", "content": [{"type": "text", "text": question}]}]}
    cfg = {"configurable": {"thread_id": thread_id(deps.ctx)}, "recursion_limit": MAX_STEPS}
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


async def _audit(deps: ChatDeps, tool: str, args: Any, ok: bool) -> None:
    async with deps.pool.connection() as conn:
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, tool, input, output_ref)"
            " values (%s, %s, null, 'tool_call', %s, %s, %s)",
            (
                deps.ctx.role,
                deps.ctx.actor_id,
                tool,
                json.dumps(args or {}),
                "ok" if ok else "error",
            ),
        )
