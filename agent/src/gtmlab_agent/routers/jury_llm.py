"""Jury routes that use the LLM: team brief (FR-13) and Q&A (FR-14). Mounted only when the agent
is enabled at boot; the kill switch turns them off at runtime (NFR-01)."""

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.jury.brief import BriefRejected, get_or_create_brief, team_exists
from gtmlab_agent.jury.qa import QADeps, run_question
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
    deps = QADeps(ctx=ctx, team_id=team_id, pool=app.state.pool, gateway=app.state.gateway)
    async for e in run_question(app.state.jury_qa_graph, deps, body.question):
        yield ServerSentEvent(event=e["event"], data=e["data"])
