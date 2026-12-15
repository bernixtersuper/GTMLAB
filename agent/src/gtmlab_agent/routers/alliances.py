"""Alliances API (spec 003 FR-16, BR-12, OQ-09; design §4): `GET/POST /organizer/alliances`,
`POST /organizer/alliances/{id}/dissolve` and the team's `GET /alliance`. Platform router: no LLM.
"""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import alliances
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

Organizer = Annotated[Ctx, require("organizer")]
StaffReader = Annotated[Ctx, require("organizer", "mentor")]
TeamCtx = Annotated[Ctx, require("team")]


class AllianceIn(BaseModel):
    team_a: str = Field(min_length=1, max_length=40)
    team_b: str = Field(min_length=1, max_length=40)


class DissolveIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")


def _http(e: alliances.AllianceError) -> HTTPException:
    status = 404 if isinstance(e, alliances.UnknownTeam | alliances.UnknownAlliance) else 409
    return HTTPException(status, str(e))


@router.get("/organizer/alliances")
async def list_alliances(ctx: StaffReader, request: Request) -> list[dict[str, Any]]:
    """Every alliance, dissolved ones included: `[{id, teams: [{id, name}], created_at, active}]`."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await alliances.list_all(conn)


@router.post("/organizer/alliances", status_code=201)
async def register_alliance(body: AllianceIn, ctx: Organizer, request: Request) -> dict[str, Any]:
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            return await alliances.register(conn, body.team_a, body.team_b, ctx.actor_id)
    except alliances.AllianceError as e:
        raise _http(e) from e


@router.post("/organizer/alliances/{alliance_id}/dissolve")
async def dissolve_alliance(
    alliance_id: int, body: DissolveIn, ctx: Organizer, request: Request
) -> dict[str, Any]:
    """Undo an alliance registered by mistake. Launches already booked keep their split."""
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            return await alliances.dissolve(conn, alliance_id, body.reason.strip(), ctx.actor_id)
    except alliances.AllianceError as e:
        raise _http(e) from e


@router.get("/alliance")
async def my_alliance(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """`{ally: {id, name} | null}`."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return {"ally": await alliances.active_ally(conn, ctx.team_id)}
