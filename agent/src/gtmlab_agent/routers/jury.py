"""Jury and mentor views (FR-10, FR-11). Platform router: no LLM."""

from typing import Annotated

from fastapi import APIRouter, Request

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter(prefix="/jury")

Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]


@router.get("/teams")
async def list_teams(ctx: Staff, request: Request) -> list[dict[str, str]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (await conn.execute("select id, name from team order by id")).fetchall()
    return [dict(r) for r in rows]
