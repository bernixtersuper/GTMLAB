"""Organizer controls (NFR-01, NFR-11, FR-18). Platform router: no LLM, except the canvas
classifier (spec 003 FR-18), which goes through the gateway and falls back to keywords."""

import asyncio
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from gtmlab_agent import classify, classify_llm, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.checkpoints import list_for_team
from gtmlab_agent.company import current_form, launches
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.decisions import list_decisions
from gtmlab_agent.routers.strategy import team_summaries
from gtmlab_agent.surprise import Slide, pick

router = APIRouter(prefix="/organizer")

Organizer = Annotated[Ctx, require("organizer")]
Staff = Annotated[Ctx, require("organizer", "mentor")]  # mentors read (design §4 Staff)
StaffReader = Annotated[Ctx, require("organizer", "mentor")]  # 004 design §1: mentors read-only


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
async def panel(ctx: StaffReader, request: Request) -> list[dict[str, Any]]:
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
                from team t order by length(t.id), t.id
                """
            )
        ).fetchall()
        summary = await team_summaries(conn, app.state.achievements, [t["id"] for t in teams])
        out = []
        for t in teams:
            cps = await list_for_team(conn, t["id"], app.state.clock())
            out.append(
                {
                    **t,
                    "vertical_id": summary[t["id"]]["vertical_id"],
                    "specialization": summary[t["id"]]["specialization"],
                    "unlocked_count": summary[t["id"]]["unlocked_count"],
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


@router.get("/teams/{team_id}/classification")
async def team_classification(
    team_id: str, ctx: Staff, request: Request, vertical: str | None = None
) -> dict[str, Any]:
    """The team's current canvas in closed categories, with method and cache key (spec 003
    FR-18, BR-07, design §3). A B2B or injection reading raises a staff flag once.

    The vertical is the team's current one (spec 004 `team_vertical`); the `vertical` query
    parameter overrides it so staff can see how the canvas reads in another vertical. A team
    vertical the market config doesn't know classifies across every interest.
    """
    app = request.app
    cfg = getattr(app.state, "classifier", None)
    if cfg is None:
        path = Path(app.state.settings.market_path)
        cfg = app.state.classifier = await asyncio.to_thread(classify.load_config, path)
    if vertical is not None and vertical not in cfg.market.verticals:
        raise HTTPException(422, "Esa vertical no existe.")
    async with scoped_tx(app.state.pool, ctx) as conn:
        team = await (await conn.execute("select 1 from team where id = %s", (team_id,))).fetchone()
        if team is None:
            raise HTTPException(404, "No encontramos ese equipo.")
        form = await current_form(conn, team_id)
        if vertical is None:
            chosen = (await verticals.current(conn, [team_id])).get(team_id)
            if chosen and chosen["vertical_id"] in cfg.market.verticals:
                vertical = chosen["vertical_id"]
    if not form["version"]:
        raise HTTPException(404, "Este equipo todavía no completó el canvas.")
    inp = classify.canvas_input(form["fields"], vertical)
    llm = classify_llm.make_classifier(app.state.settings, app.state.gateway)
    out = await classify.classify_with_meta(app.state.pool, inp, cfg, team_id=team_id, llm=llm)
    return {
        **classify.form_to_json(out.form),
        "method": out.method,
        "model": out.model,
        "created_at": out.created_at.isoformat(),
    }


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
