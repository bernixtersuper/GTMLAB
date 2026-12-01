"""Organizer controls (NFR-01, NFR-11, FR-18). Platform router: no LLM."""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx

router = APIRouter(prefix="/organizer")

Organizer = Annotated[Ctx, require("organizer")]


class AgentSwitch(BaseModel):
    enabled: bool


@router.get("/agent")
async def agent_status(ctx: Organizer, request: Request) -> dict[str, object]:
    gw = request.app.state.gateway
    return {"enabled": await gw.agent_enabled(), "spent_usd": str(await gw.spent_usd())}


@router.post("/agent")
async def set_agent(body: AgentSwitch, ctx: Organizer, request: Request) -> dict[str, bool]:
    await request.app.state.gateway.set_agent_enabled(body.enabled, by=ctx.actor_id)
    return {"enabled": body.enabled}


@router.post("/checkpoints/reload")
async def reload_checkpoints(ctx: Organizer, request: Request) -> dict[str, list[str]]:
    """Re-read config/checkpoints.yaml; changed checkpoints get a new version (FR-16)."""
    from pathlib import Path

    from gtmlab_agent.checkpoints import load_checkpoints

    path = Path(request.app.state.settings.checkpoints_path)
    return {"changed": await load_checkpoints(request.app.state.pool, path)}
