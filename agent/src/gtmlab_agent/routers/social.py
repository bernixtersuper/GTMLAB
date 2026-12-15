"""Social tab: feed, posts, reactions, stickers (spec 003 design §4, §6; FR-06, FR-08, FR-09).

Platform router: no LLM, never blocked by the kill switch. Posts and reactions are public to
every role (BR-10); nothing else of a team is exposed through them.
"""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import social, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
Anyone = Annotated[Ctx, require("team", "juror", "mentor", "organizer")]
Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]

NOT_FOUND = "Ese post no existe."
SYSTEM = Ctx(role="system", team_id=None, actor_id="social")


class PostIn(BaseModel):
    kind: str = Field(max_length=20)
    # https only, no spaces; shown as a link, never fetched or embedded server-side (design §6)
    url: str = Field(max_length=500, pattern=r"^https://[^\s/?#]+[^\s]*$")
    caption: str = Field(default="", max_length=280)


class ReactionIn(BaseModel):
    sticker: str = Field(max_length=40)


def _cfg(request: Request) -> social.SocialConfig:
    cfg: social.SocialConfig = request.app.state.social
    return cfg


async def _vertical_ids(request: Request) -> dict[str, str]:
    """Every team's current vertical for the feed's `team.vertical` (spec 004). RLS hides other
    teams' `team_vertical` rows from a team, so this reads as `system`."""
    async with scoped_tx(request.app.state.pool, SYSTEM) as conn:
        return await verticals.vertical_ids(conn)


def _check_sticker(cfg: social.SocialConfig, sticker: str) -> None:
    if sticker not in cfg.sticker_ids():
        raise HTTPException(422, "Ese sticker no existe.")


@router.get("/stickers")
async def stickers(ctx: Anyone, request: Request) -> list[dict[str, str]]:
    return [s.model_dump() for s in _cfg(request).stickers]


@router.get("/feed")
async def feed(ctx: Anyone, request: Request) -> list[dict[str, Any]]:
    vids = await _vertical_ids(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await social.feed(conn, _cfg(request), ctx.team_id, vertical_ids=vids)


@router.post("/posts", status_code=201)
async def create_post(body: PostIn, ctx: TeamCtx, request: Request) -> dict[str, Any]:
    cfg = _cfg(request)
    if body.kind not in cfg.kinds:
        raise HTTPException(422, f"El tipo tiene que ser uno de: {', '.join(cfg.kinds)}.")
    assert ctx.team_id
    vids = await _vertical_ids(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        post_id = await social.create_post(conn, ctx.team_id, body.kind, body.url, body.caption)
        (item,) = await social.feed(conn, cfg, ctx.team_id, post_id=post_id, vertical_ids=vids)
    return item


@router.post("/posts/{post_id}/withdraw")
async def withdraw(post_id: str, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        post = await social.get_post(conn, post_id)
        if not post:
            raise HTTPException(404, NOT_FOUND)
        if post["team_id"] != ctx.team_id:
            raise HTTPException(403, "Solo podés retirar los posts de tu equipo.")
        if not await social.withdraw(conn, post["id"], ctx.actor_id):
            raise HTTPException(409, "Ese post ya lo retiraron.")
    return {"ok": True}


async def _react(request: Request, ctx: Ctx, post_id: str, sticker: str, on: bool) -> None:
    _check_sticker(_cfg(request), sticker)
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        post = await social.get_post(conn, post_id)
        if not post or post["withdrawn"]:
            raise HTTPException(404, NOT_FOUND)
        if post["team_id"] == ctx.team_id:
            raise HTTPException(403, "No podés reaccionar a tus propios posts.")
        await social.set_reaction(conn, post["id"], ctx.team_id, sticker, on)


@router.post("/posts/{post_id}/reactions")
async def react(post_id: str, body: ReactionIn, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    await _react(request, ctx, post_id, body.sticker, on=True)
    return {"ok": True}


@router.delete("/posts/{post_id}/reactions/{sticker}")
async def unreact(post_id: str, sticker: str, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    await _react(request, ctx, post_id, sticker, on=False)
    return {"ok": True}


# ---- jury (FR-06): read-only colour, never a rubric input ----


@router.get("/jury/teams/{team_id}/posts")
async def team_posts(team_id: str, ctx: Staff, request: Request) -> list[dict[str, Any]]:
    vids = await _vertical_ids(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        if not await social.team_exists(conn, team_id):
            raise HTTPException(404, "Ese equipo no existe.")
        return await social.feed(conn, _cfg(request), None, team_id=team_id, vertical_ids=vids)
