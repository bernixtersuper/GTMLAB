"""Organizer controls (NFR-01, NFR-11, FR-18). Platform router: no LLM."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from gtmlab_agent.auth import require
from gtmlab_agent.checkpoints import list_for_team
from gtmlab_agent.company import launches
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.decisions import list_decisions
from gtmlab_agent.surprise import Slide, pick

router = APIRouter(prefix="/organizer")

Organizer = Annotated[Ctx, require("organizer")]
Staff = Annotated[Ctx, require("organizer", "mentor")]  # mentors read (design §4 Staff)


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


@router.get("/teams")
async def panel(ctx: Organizer, request: Request) -> list[dict[str, Any]]:
    """Per team: last activity, checkpoint status, open flags, LLM spend (FR-18, roadmap E4)."""
    app = request.app
    async with scoped_tx(app.state.pool, ctx) as conn:
        teams = await (
            await conn.execute(
                """
                select t.id, t.name,
                  (select max(at) from audit_event a where a.team_id = t.id) as last_activity,
                  (select count(*) from flag f where f.team_id = t.id and f.reviewed_by is null)
                    as open_flags,
                  (select coalesce(sum(usd), 0) from llm_call l where l.team_id = t.id)
                    as spent_usd
                from team t order by t.id
                """
            )
        ).fetchall()
        out = []
        for t in teams:
            cps = await list_for_team(conn, t["id"], app.state.clock())
            out.append(
                {
                    **t,
                    "last_activity": t["last_activity"].isoformat() if t["last_activity"] else None,
                    "spent_usd": str(t["spent_usd"]),
                    "checkpoints": [
                        {k: cp[k] for k in ("id", "status", "late", "minutes_left")} for cp in cps
                    ],
                }
            )
    return out


@router.get("/teams/{team_id}/surprise-slide")
async def surprise_slide(team_id: str, ctx: Staff, request: Request) -> Slide:
    """One plain card from the team's decision log and launches (spec 003 FR-10, design §7)."""
    pool = request.app.state.pool
    decisions = await list_decisions(pool, ctx, team_id)
    async with scoped_tx(pool, ctx) as conn:
        runs = await launches(conn, team_id)
    slide = pick(decisions, runs)
    if slide is None:
        raise HTTPException(404, "Este equipo todavía no registró decisiones.")
    return slide


@router.get("/flags")
async def open_flags(ctx: Organizer, request: Request) -> list[dict[str, Any]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                "select id::text, team_id, at, kind, excerpt from flag"
                " where reviewed_by is null order by at desc"
            )
        ).fetchall()
    return [{**r, "at": r["at"].isoformat()} for r in rows]


@router.post("/flags/{flag_id}/review")
async def review_flag(flag_id: str, ctx: Organizer, request: Request) -> dict[str, str]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        cur = await conn.execute(
            "update flag set reviewed_by = %s where id::text = %s and reviewed_by is null",
            (ctx.actor_id, flag_id),
        )
    if cur.rowcount == 0:
        raise HTTPException(404, "No hay un aviso pendiente con ese id.")
    return {"id": flag_id, "reviewed_by": ctx.actor_id}
