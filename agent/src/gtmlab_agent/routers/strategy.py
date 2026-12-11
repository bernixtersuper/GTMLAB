"""Spec 004 platform routes (design §4): verticals and achievements. No LLM, never blocked by the
kill switch. Achievements are recognition only (BR-03): nothing here touches scoring."""

import json
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import achievements, verticals
from gtmlab_agent.achievements import AchievementConfig, ConfigError
from gtmlab_agent.auth import CurrentCtx, require
from gtmlab_agent.company import Conn, lock_team
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]
StaffPanel = Annotated[Ctx, require("organizer", "mentor")]
Organizer = Annotated[Ctx, require("organizer")]

SYSTEM = Ctx(role="system", team_id=None, actor_id="verticals")


async def team_summaries(
    conn: Conn, cfg: AchievementConfig, team_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """Per team: vertical_id, specialization, unlocked_count, unlocked (design §4 team lists)."""
    chosen = await verticals.current(conn, team_ids)
    snaps = await achievements.fetch_snapshots(conn, team_ids)
    out = {}
    for t in team_ids:
        tree = achievements.evaluate(cfg, snaps[t])
        out[t] = {
            "vertical_id": chosen[t]["vertical_id"] if t in chosen else None,
            "specialization": tree["specialization"],
            "unlocked_count": tree["unlocked_count"],
            "unlocked": achievements.unlocked_ids(tree),
        }
    return out


async def _require_team(conn: Conn, team_id: str) -> dict[str, Any]:
    row = await (
        await conn.execute("select id, name from team where id = %s", (team_id,))
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Ese equipo no existe.")
    return row


async def _taken(request: Request) -> dict[str, int]:
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        return await verticals.counts(conn)


def _chosen_view(request: Request, chosen: dict[str, Any], taken: dict[str, int]) -> dict[str, Any]:
    return {
        "vertical": verticals.view(request.app.state.verticals, chosen["vertical_id"], taken),
        "chosen_at": chosen["chosen_at"].isoformat(),
    }


# ---- verticals (FR-01..FR-04) ----


@router.get("/verticals")
async def list_verticals(ctx: CurrentCtx, request: Request) -> dict[str, Any]:
    cfg = request.app.state.verticals
    taken = await _taken(request)
    return {"verticals": [verticals.view(cfg, v.id, taken) for v in cfg.verticals]}


@router.get("/vertical")
async def my_vertical(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        chosen = (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id)
    if chosen is None:
        return {"vertical": None, "chosen_at": None}
    return _chosen_view(request, chosen, await _taken(request))


class ChooseIn(BaseModel):
    vertical_id: str = Field(min_length=1, max_length=40)


@router.post("/vertical", status_code=201)
async def choose_vertical(body: ChooseIn, ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """Once per team (BR-02). Only staff can change it afterwards."""
    assert ctx.team_id
    cfg = request.app.state.verticals
    v = cfg.get(body.vertical_id)
    if v is None:
        raise HTTPException(404, "Esa vertical no existe.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await lock_team(conn, ctx.team_id)
        if (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id):
            raise HTTPException(409, "Ya eligieron vertical.")
        if v.max_teams is not None and (await _taken(request)).get(v.id, 0) >= v.max_teams:
            raise HTTPException(409, "Esa vertical ya está completa. Elegí otra.")
        chosen = await verticals.choose(conn, ctx.team_id, v.id, by_role="team", by=ctx.actor_id)
    return _chosen_view(request, chosen, await _taken(request))


class OverrideIn(BaseModel):
    vertical_id: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=1, max_length=500)


@router.post("/organizer/teams/{team_id}/vertical", status_code=201)
async def override_vertical(
    team_id: str, body: OverrideIn, ctx: Organizer, request: Request
) -> dict[str, Any]:
    """Staff override (FR-04): a new row; the old choice stays. Ignores the team cap."""
    if request.app.state.verticals.get(body.vertical_id) is None:
        raise HTTPException(404, "Esa vertical no existe.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _require_team(conn, team_id)
        await lock_team(conn, team_id)
        chosen = await verticals.choose(
            conn,
            team_id,
            body.vertical_id,
            by_role="organizer",
            by=ctx.actor_id,
            reason=body.reason,
        )
    return _chosen_view(request, chosen, await _taken(request))


@router.post("/organizer/verticals/reload")
async def reload_verticals(ctx: Organizer, request: Request) -> dict[str, int]:
    app = request.app
    try:
        app.state.verticals = await verticals.load_config(Path(app.state.settings.verticals_path))
    except ConfigError as e:
        raise HTTPException(422, f"No se recargó: {e}") from e
    return {"verticals": len(app.state.verticals.verticals)}


# ---- achievements (FR-05..FR-09) ----


async def _tree(request: Request, ctx: Ctx, team_id: str) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        if ctx.role != "team":
            await _require_team(conn, team_id)
        snap = await achievements.fetch_snapshot(conn, team_id)
    return achievements.evaluate(request.app.state.achievements, snap)


@router.get("/achievements")
async def my_achievements(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    return await _tree(request, ctx, ctx.team_id)


@router.get("/jury/teams/{team_id}/achievements")
async def team_achievements(team_id: str, ctx: Staff, request: Request) -> dict[str, Any]:
    return await _tree(request, ctx, team_id)


@router.get("/organizer/achievements")
async def achievements_overview(ctx: StaffPanel, request: Request) -> dict[str, Any]:
    cfg: AchievementConfig = request.app.state.achievements
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        teams = await (
            await conn.execute("select id, name from team order by length(id), id")
        ).fetchall()
        summary = await team_summaries(conn, cfg, [t["id"] for t in teams])
    return {
        "branches": [b.model_dump() for b in cfg.branches],
        "achievements": [
            {"id": n.id, "branch": n.branch, "title_es": n.title_es, "kind": n.kind}
            for n in cfg.achievements
        ],
        "teams": [
            {
                "team_id": t["id"],
                "name": t["name"],
                "vertical_id": summary[t["id"]]["vertical_id"],
                "unlocked": summary[t["id"]]["unlocked"],
                "specialization": summary[t["id"]]["specialization"],
                "unlocked_count": summary[t["id"]]["unlocked_count"],
            }
            for t in teams
        ],
    }


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


async def _award(
    request: Request,
    ctx: Ctx,
    team_id: str,
    achievement_id: str,
    action: Literal["award", "revoke"],
    body: NoteIn | None,
) -> dict[str, Any]:
    node = request.app.state.achievements.node(achievement_id)
    if node is None:
        raise HTTPException(404, "Ese logro no existe.")
    if node.kind != "staff":
        raise HTTPException(400, "Ese logro se desbloquea solo con los datos del equipo.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _require_team(conn, team_id)
        note = body.note if body else None
        if await achievements.record(conn, team_id, achievement_id, action, ctx.actor_id, note):
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
                " values (%s, %s, %s, %s, %s)",
                (
                    ctx.role,
                    ctx.actor_id,
                    team_id,
                    f"achievement_{action}",
                    json.dumps(
                        {"achievement_id": achievement_id, "note": note}, ensure_ascii=False
                    ),
                ),
            )
        snap = await achievements.fetch_snapshot(conn, team_id)
    return achievements.evaluate(request.app.state.achievements, snap)


@router.post("/organizer/teams/{team_id}/achievements/{achievement_id}/award", status_code=201)
async def award(
    team_id: str,
    achievement_id: str,
    ctx: Organizer,
    request: Request,
    body: NoteIn | None = None,
) -> dict[str, Any]:
    """Staff award (FR-07). Awarding twice is a no-op."""
    return await _award(request, ctx, team_id, achievement_id, "award", body)


@router.post("/organizer/teams/{team_id}/achievements/{achievement_id}/revoke", status_code=201)
async def revoke(
    team_id: str,
    achievement_id: str,
    ctx: Organizer,
    request: Request,
    body: NoteIn | None = None,
) -> dict[str, Any]:
    """Append-only revocation (FR-07)."""
    return await _award(request, ctx, team_id, achievement_id, "revoke", body)


@router.post("/organizer/achievements/reload")
async def reload_achievements(ctx: Organizer, request: Request) -> dict[str, int]:
    app = request.app
    try:
        app.state.achievements = await achievements.load_config(
            Path(app.state.settings.achievements_path)
        )
    except ConfigError as e:
        raise HTTPException(422, f"No se recargó: {e}") from e
    return {"achievements": len(app.state.achievements.achievements)}
