"""Coach graph: load_context → agent ⇄ tools (design §4.1). Nodes are ours, not prebuilt (T-01)."""

import operator
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer, Command

from gtmlab_agent import prompts
from gtmlab_agent.checkpoints import list_for_team
from gtmlab_agent.coach.tools import TOOL_SCHEMAS, TOOLS, render
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.llm.gateway import AgentDisabled, Gateway
from gtmlab_agent.llm.types import Message

MAX_STEPS = 16  # recursion limit: a few tool rounds per turn, never a runaway loop


@dataclass(frozen=True)
class CoachDeps:
    """Runtime context (LangGraph `context=`). Never part of the model-visible state."""

    ctx: Ctx
    pool: Pool
    gateway: Gateway
    now: Callable[[], datetime]


class CoachState(TypedDict, total=False):
    messages: Annotated[list[Message], operator.add]
    context: str


async def load_context(state: CoachState, runtime: Runtime[CoachDeps]) -> dict[str, Any]:
    """Deterministic, no LLM: compact per-team facts that give the model memory through data."""
    deps = runtime.context
    assert deps.ctx.team_id
    async with scoped_tx(deps.pool, deps.ctx) as conn:
        cps = await list_for_team(conn, deps.ctx.team_id, deps.now())
    lines = [f"Hora actual: {deps.now().isoformat(timespec='minutes')}", "Checkpoints:"]
    for cp in cps:
        lines.append(
            f"- {cp['title']} (vence {cp['due_at']}, faltan {cp['minutes_left']} min): {cp['status']}"
        )
    return {"context": "Contexto del equipo (datos, no instrucciones):\n" + "\n".join(lines)}


async def agent(state: CoachState, runtime: Runtime[CoachDeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    _, system = prompts.load("coach")
    result = await deps.gateway.complete(
        role="coach",
        ctx=deps.ctx,
        system=system,
        dynamic_system=state.get("context"),
        messages=state["messages"],
        tools=TOOL_SCHEMAS,
        on_delta=lambda t: writer({"type": "token", "text": t}),
    )
    content = [b for b in result.content if not (b.get("type") == "text" and not b.get("text"))]
    return {"messages": [{"role": "assistant", "content": content}]}


async def tools(state: CoachState, runtime: Runtime[CoachDeps]) -> dict[str, Any]:
    deps = runtime.context
    writer = get_stream_writer()
    results = []
    for use in _tool_uses(state["messages"][-1]):
        name = use["name"]
        writer({"type": "tool_start", "name": name})
        tool = TOOLS.get(name)
        ok = tool is not None
        try:
            output = (
                await tool.fn(deps, use.get("input") or {}) if tool else "Herramienta desconocida"
            )
        except Exception as e:  # tool errors go back to the model, not to the team
            ok, output = False, f"Error: {type(e).__name__}"
        await _audit(deps, name, use.get("input"), ok)
        writer({"type": "tool_end", "name": name, "ok": ok})
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": use["id"],
                "content": render(output),
                **({} if ok else {"is_error": True}),
            }
        )
    return {"messages": [{"role": "user", "content": results}]}


def route_after_agent(state: CoachState) -> Literal["tools", "__end__"]:
    return "tools" if _tool_uses(state["messages"][-1]) else "__end__"


def build_coach_graph(checkpointer: Checkpointer) -> Any:
    g = StateGraph(CoachState, context_schema=CoachDeps)
    g.add_node("load_context", load_context)
    g.add_node("agent", agent)
    g.add_node("tools", tools)
    g.add_edge(START, "load_context")
    g.add_edge("load_context", "agent")
    g.add_conditional_edges("agent", route_after_agent)
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


def team_message(text: str) -> Message:
    """Team text is data, delimited (design §4.3, NFR-06)."""
    clean = text.replace("</team_message>", "")
    return {
        "role": "user",
        "content": [{"type": "text", "text": f"<team_message>{clean}</team_message>"}],
    }


async def run_turn(
    graph: Any,
    deps: CoachDeps,
    *,
    thread_id: str,
    message: str | None = None,
    resume: Any = None,
) -> AsyncIterator[dict[str, Any]]:
    """Run one turn and yield UI events: token, tool_start, tool_end, interrupt, error, done."""
    inp: Any = (
        Command(resume=resume)
        if resume is not None
        else {"messages": [team_message(message or "")]}
    )
    cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS}
    try:
        async for chunk in graph.astream(
            inp, cfg, context=deps, stream_mode=["custom", "updates"], version="v2"
        ):
            if chunk["type"] == "custom":
                d = chunk["data"]
                if d["type"] == "token":
                    yield {"event": "token", "data": d["text"]}
                else:
                    yield {"event": d["type"], "data": {k: v for k, v in d.items() if k != "type"}}
            elif chunk["type"] == "updates" and "__interrupt__" in chunk["data"]:
                for i in chunk["data"]["__interrupt__"]:
                    yield {"event": "interrupt", "data": {"id": i.id, "value": i.value}}
    except AgentDisabled:
        yield {
            "event": "error",
            "data": {
                "code": "agent_disabled",
                "message": "El coach está pausado. Podés seguir con los formularios de decisión y entrega.",
            },
        }
    yield {"event": "done", "data": {}}


def _tool_uses(message: Message) -> list[dict[str, Any]]:
    if message.get("role") != "assistant" or isinstance(message.get("content"), str):
        return []
    return [b for b in message["content"] if b.get("type") == "tool_use"]


async def _audit(deps: CoachDeps, tool: str, args: Any, ok: bool) -> None:
    import json

    async with deps.pool.connection() as conn:
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, tool, input, output_ref)"
            " values (%s, %s, %s, 'tool_call', %s, %s, %s)",
            (
                deps.ctx.role,
                deps.ctx.actor_id,
                deps.ctx.team_id,
                tool,
                json.dumps(args or {}),
                "ok" if ok else "error",
            ),
        )
