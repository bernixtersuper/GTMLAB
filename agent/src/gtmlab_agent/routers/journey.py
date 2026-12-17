"""Guided journey API (spec 005 FR-02, FR-05; design §2): `GET /journey`, and for staff
`GET /organizer/teams/{team_id}/journey` and `POST /organizer/teams/{team_id}/journey/unlock`.
Platform router: no LLM."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import journey
from gtmlab_agent.auth import require
from gtmlab_agent.company import Conn
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
StaffReader = Annotated[Ctx, require("organizer", "mentor", "juror")]
Organizer = Annotated[Ctx, require("organizer")]


class UnlockIn(BaseModel):
    step: Literal["*", "rules", "lab", "validate", "launch", "cases", "cash", "pitch"]
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")


async def _require_team(conn: Conn, team_id: str) -> None:
    row = await (await conn.execute("select 1 from team where id = %s", (team_id,))).fetchone()
    if row is None:
        raise HTTPException(404, "Ese equipo no existe.")


@router.get("/journey")
async def my_journey(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """`{steps: [{id, status, override, blocked_by, needs_es}]}` in path order."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return {"steps": await journey.view(conn, ctx.team_id)}


@router.post("/journey/rules-read")
async def rules_read(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """The team marked the rules as read (005 FR-02). Idempotent; returns the fresh path."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await journey.mark_rules_read(conn, ctx.team_id, ctx.actor_id)
        return {"steps": await journey.view(conn, ctx.team_id)}


@router.get("/organizer/teams/{team_id}/journey")
async def team_journey(team_id: str, ctx: StaffReader, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _require_team(conn, team_id)
        rows = await (
            await conn.execute(
                "select id, step, reason, created_by, created_at from journey_unlock"
                " where team_id = %s order by id desc",
                (team_id,),
            )
        ).fetchall()
        return {
            "steps": await journey.view(conn, team_id),
            "unlocks": [{**r, "created_at": r["created_at"].isoformat()} for r in rows],
        }


@router.post("/organizer/teams/{team_id}/journey/unlock", status_code=201)
async def unlock(team_id: str, body: UnlockIn, ctx: Organizer, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _require_team(conn, team_id)
        return await journey.unlock(
            conn, team_id, body.step, body.reason.strip(), ctx.actor_id, ctx.role
        )
