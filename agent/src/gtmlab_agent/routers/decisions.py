"""Manual decision form and team timeline of decisions (FR-19, FR-09). Platform router: no LLM,
never blocked by the kill switch."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.decisions import DecisionDraft, SupersedeNotFound, insert_decision, list_decisions

router = APIRouter(prefix="/decisions")

TeamCtx = Annotated[Ctx, require("team")]


@router.post("", status_code=201)
async def create(body: DecisionDraft, ctx: TeamCtx, request: Request) -> dict[str, Any]:
    draft = body.model_copy(update={"author": "team"})  # a form is always the team's own entry
    try:
        return await insert_decision(request.app.state.pool, ctx, draft, source="manual_form")
    except SupersedeNotFound as e:
        raise HTTPException(404, "No encontramos la decisión que querés corregir.") from e


@router.get("")
async def mine(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    assert ctx.team_id
    return await list_decisions(request.app.state.pool, ctx, ctx.team_id)
