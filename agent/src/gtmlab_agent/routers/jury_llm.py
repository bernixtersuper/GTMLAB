"""Jury routes that use the LLM: team brief (FR-13), Q&A (FR-14) and the Q&A thread history
(spec 004 FR-11). Mounted only when the agent is enabled at boot; the kill switch turns the LLM
calls off at runtime (NFR-01)."""

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.jury.brief import BriefRejected, get_or_create_brief, team_exists
from gtmlab_agent.jury.qa import QADeps, run_question, thread_id
from gtmlab_agent.llm.gateway import AgentDisabled

router = APIRouter(prefix="/jury")

Juror = Annotated[Ctx, require("juror", "organizer")]


async def known_team(team_id: str, request: Request) -> str:
    if not await team_exists(request.app.state.pool, team_id):
        raise HTTPException(404, "Ese equipo no existe.")
    return team_id


TeamId = Annotated[str, Depends(known_team)]


@router.get("/teams/{team_id}/brief")
async def brief(team_id: TeamId, ctx: Juror, request: Request) -> dict[str, Any]:
    """Cached per timeline state (NFR-08). A cached brief is served even with the agent paused."""
    app = request.app
    try:
        return await get_or_create_brief(app.state.pool, app.state.gateway, team_id)
    except AgentDisabled as e:
        raise HTTPException(503, "El agente está pausado y este resumen no está generado.") from e
    except BriefRejected as e:
        raise HTTPException(
            502, "No pudimos generar un resumen con todas sus citas. Probá de nuevo en un rato."
        ) from e


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


async def ask_guard(ctx: Juror, team_id: TeamId, request: Request) -> Ctx:
    if not await request.app.state.gateway.agent_enabled():
        raise HTTPException(503, "El agente está pausado. La línea de tiempo sigue disponible.")
    return ctx


@router.post("/teams/{team_id}/ask", response_class=EventSourceResponse)
async def ask(
    team_id: TeamId, body: AskIn, request: Request, ctx: Annotated[Ctx, Depends(ask_guard)]
) -> AsyncIterator[ServerSentEvent]:
    app = request.app
    deps = QADeps(
        ctx=ctx,
        team_id=team_id,
        pool=app.state.pool,
        gateway=app.state.gateway,
        achievements=app.state.achievements,
        rubric=app.state.rubric,
        social_cfg=app.state.social,
    )
    async for e in run_question(app.state.jury_qa_graph, deps, body.question):
        yield ServerSentEvent(event=e["event"], data=e["data"])


def fold_thread(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Checkpointed Q&A messages → chat turns. Tool-result-only user turns are dropped and the
    assistant turns around them become one message whose `tools` lists the tools it called."""
    out: list[dict[str, Any]] = []
    for m in messages:
        content = m.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
        if m.get("role") == "user":
            if any(b.get("type") == "tool_result" for b in blocks) and not text:
                continue
            out.append({"role": "user", "text": text, "tools": []})
            continue
        tools = [b["name"] for b in blocks if b.get("type") == "tool_use"]
        if out and out[-1]["role"] == "assistant":
            prev = out[-1]
            prev["text"] = "\n\n".join(t for t in (prev["text"], text) if t)
            prev["tools"] += tools
        else:
            out.append({"role": "assistant", "text": text, "tools": tools})
    return out


@router.get("/teams/{team_id}/thread")
async def thread(team_id: TeamId, ctx: Juror, request: Request) -> dict[str, Any]:
    """This juror's conversation about this team (FR-11). Reads the checkpointer only: no LLM
    call, so it works with the agent paused."""
    state = await request.app.state.jury_qa_graph.aget_state(
        {"configurable": {"thread_id": thread_id(ctx, team_id)}}
    )
    return {"messages": fold_thread((state.values or {}).get("messages", []))}
