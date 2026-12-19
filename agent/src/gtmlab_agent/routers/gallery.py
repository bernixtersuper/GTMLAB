"""Galería (spec 006): browse what every team published and react with fixed reactions.

Platform router: no LLM, never blocked by the kill switch. Teams get in only while the organizer
has the gallery open; staff always. Closed-gallery attempts are written to `audit_event`.
"""

import re
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from gtmlab_agent import company, gallery, uploads, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
Anyone = Annotated[Ctx, require("team", "juror", "mentor", "organizer")]
Organizer = Annotated[Ctx, require("organizer")]
SYSTEM = Ctx(role="system", team_id=None, actor_id="gallery")

CLOSED = "La galería todavía no está abierta. La abren al final de la noche."
NOT_LISTED = "Eso no está en la galería."


class PitchBody(BaseModel):
    pitch_line: str = Field(default="", max_length=140)
    # https only, shown as a link or embed in the browser, never fetched server-side
    video_url: str | None = Field(
        default=None, max_length=500, pattern=r"^https://[^\s/?#]+[^\s]*$"
    )


class ReactionIn(BaseModel):
    reaction: str = Field(max_length=40)


class OpenIn(BaseModel):
    open: bool


async def _gate(request: Request, ctx: Ctx, what: str) -> None:
    """Teams need the gallery open; staff never do. A refusal is logged."""
    if ctx.role != "team":
        return
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        if await gallery.is_open(conn):
            return
        await gallery.log_denied(conn, ctx.role, ctx.actor_id, ctx.team_id, what)
    raise HTTPException(403, CLOSED)


@router.get("/gallery/status")
async def status(ctx: Anyone, request: Request) -> dict[str, bool]:
    """For the hub tile and nav: no listing, nothing logged."""
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        is_open = await gallery.is_open(conn)
    return {"open": is_open, "can_view": is_open or ctx.role != "team"}


@router.get("/gallery/reactions")
async def reaction_set(ctx: Anyone) -> list[dict[str, str]]:
    return [{"id": i, "label_es": label} for i, label in gallery.REACTIONS]


@router.get("/gallery")
async def get_gallery(ctx: Anyone, request: Request) -> dict[str, Any]:
    await _gate(request, ctx, "list")
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        vids = await verticals.vertical_ids(conn)
        teams = await gallery.listing(conn, ctx.actor_id, vids)
    return {
        "reactions": [{"id": i, "label_es": label} for i, label in gallery.REACTIONS],
        "own_team_id": ctx.team_id,
        "teams": teams,
    }


async def _react(request: Request, ctx: Ctx, key: str, reaction: str, on: bool) -> None:
    await _gate(request, ctx, "react")
    if reaction not in gallery.REACTION_IDS:
        raise HTTPException(422, "Esa reacción no existe.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        owner = await gallery.item_exists(conn, key)
        if owner is None:
            raise HTTPException(404, NOT_LISTED)
        if ctx.team_id and owner == ctx.team_id:
            raise HTTPException(403, "No podés reaccionar a lo de tu propio equipo.")
        await gallery.set_reaction(
            conn,
            key,
            actor_id=ctx.actor_id,
            role=ctx.role,
            team_id=ctx.team_id,
            reaction=reaction,
            on=on,
        )


@router.post("/gallery/items/{key}/reactions")
async def react(key: str, body: ReactionIn, ctx: Anyone, request: Request) -> dict[str, bool]:
    await _react(request, ctx, key, body.reaction, on=True)
    return {"ok": True}


@router.delete("/gallery/items/{key}/reactions/{reaction}")
async def unreact(key: str, reaction: str, ctx: Anyone, request: Request) -> dict[str, bool]:
    await _react(request, ctx, key, reaction, on=False)
    return {"ok": True}


@router.get("/gallery/teams/{team_id}/deck")
async def deck(team_id: str, ctx: Anyone, request: Request) -> Response:
    """The deck snapshot the team published, never its latest draft."""
    await _gate(request, ctx, "deck")
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        entry = await gallery.current_entry(conn, team_id)
        if (
            not entry
            or not entry["deck_path"]
            or not re.fullmatch(r"[\w-]+/deck-\w+\.pdf", entry["deck_path"])
        ):
            raise HTTPException(404, NOT_LISTED)
        data = await uploads.load(conn, entry["deck_path"], request.app.state.settings.upload_dir)
    if data is None:
        raise HTTPException(404, NOT_LISTED)
    return Response(data, media_type=uploads.PDF)


# ---- a team's own publication ----


@router.get("/gallery/pitch")
async def my_pitch(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        entry = await gallery.current_entry(conn, ctx.team_id)
        ws = await company.workspace(conn, ctx.team_id)
    return {
        "published": entry is not None,
        "pitch_line": entry["pitch_line"] if entry else "",
        "video_url": entry["video_url"] if entry else None,
        "has_deck": bool(ws.get("deck_path")),
    }


@router.post("/gallery/pitch", status_code=201)
async def publish_pitch(body: PitchBody, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    """Publish the current deck and/or a video link. Allowed any time; it shows once the
    gallery opens."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        ws = await company.workspace(conn, ctx.team_id)
        deck_path = ws.get("deck_path")
        if not deck_path and not body.video_url:
            raise HTTPException(422, "Subí el deck en Pitch o pegá el link de un video.")
        await gallery.publish(
            conn,
            ctx.team_id,
            gallery.PitchIn(pitch_line=body.pitch_line, video_url=body.video_url),
            deck_path,
            ctx.actor_id,
        )
    return {"ok": True}


@router.delete("/gallery/pitch")
async def unpublish_pitch(ctx: TeamCtx, request: Request) -> dict[str, bool]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        if not await gallery.unpublish(conn, ctx.team_id, ctx.actor_id):
            raise HTTPException(409, "Tu pitch no está publicado.")
    return {"ok": True}


# ---- staff switch ----


@router.post("/organizer/gallery")
async def switch(body: OpenIn, ctx: Organizer, request: Request) -> dict[str, bool]:
    async with request.app.state.pool.connection() as conn:
        await gallery.set_open(conn, body.open, by=ctx.actor_id)
    return {"open": body.open}
