"""Influencer approach (spec 002 FR-14, BR-05, BR-06, NFR-03, design §10). Platform router.

The reply (accept, counter, decline) and its price come from `engine/approach.py` (ADR-0001); the
LLM only rewords the template, and only when `influencer_llm` or a real backend is on. The reply
is stored, so the same inputs always return the same stored reply. Cash moves at launch, not here.
"""

import asyncio
import functools
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gtmlab_agent import approaches, company, influencer_pitch, influencer_wording, launches
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine import approach as engine
from gtmlab_agent.engine import channels
from gtmlab_agent.engine.approach import ApproachError
from gtmlab_agent.routers.interviews import _form
from gtmlab_agent.routers.launches import _engine_cfg
from gtmlab_agent.routers.market import market_cfg

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]

PITCH_MAX = 500
HAS_DEAL_ES = (
    "Ya tenés un acuerdo con {name} para tu próximo lanzamiento. Sumalo al presupuesto"
    " cuando lances."
)
STALE_ES = "Esa propuesta ya no está vigente. Escribile de nuevo al influencer."
NOT_COUNTER_ES = "Solo se puede aceptar una contraoferta."


class ApproachIn(BaseModel):
    influencer_id: str = Field(min_length=1, max_length=60)
    approach: str = Field(min_length=1, max_length=40)
    pitch: str | None = Field(default=None, max_length=PITCH_MAX)


@functools.lru_cache(maxsize=4)
def _approach_cfg(market_path: str) -> engine.ApproachConfig:
    return engine.load(Path(market_path))


def _influencer(cfg: channels.ChannelConfig, influencer_id: str) -> channels.Influencer:
    inf = next((i for i in cfg.influencers if i.id == influencer_id), None)
    if inf is None:
        raise HTTPException(422, "Ese influencer no existe. Elegí uno de la lista.")
    return inf


def _wording_gateway(request: Request) -> Any:
    """The gateway when LLM wording is on, else None (template only)."""
    s = request.app.state.settings
    if s.agent_enabled and (s.llm_backend != "fake" or s.influencer_llm):
        return request.app.state.gateway
    return None


@router.get("/influencers/approaches/options")
async def options(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """The closed menu and, per influencer, the price of each approach (BR-06)."""
    path = request.app.state.settings.market_path
    acfg = await asyncio.to_thread(_approach_cfg, path)
    _, ccfg = await asyncio.to_thread(_engine_cfg, path)
    return {
        "approaches": [
            {"id": a.id, "label_es": a.label_es, "price_factor": a.price_factor}
            for a in acfg.approaches
        ],
        "pitch_max_chars": acfg.pitch_max_chars,
        "influencers": [
            {"id": i.id, "prices": {a.id: engine.price(ccfg, i, a) for a in acfg.approaches}}
            for i in ccfg.influencers
        ],
    }


@router.get("/influencers/approaches")
async def history(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    """The team's replies, newest first."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await approaches.history(conn, ctx.team_id)
    return [approaches.public(r) for r in rows]


@router.get("/influencers/deals")
async def deals(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    """Accepted deals the next launch that includes the influencer will use."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        found = await approaches.active_deals(conn, ctx.team_id)
    return [approaches.public(r) for r in found.values()]


@router.post("/influencers/approaches", status_code=201, response_model=None)
async def approach(
    body: ApproachIn, ctx: TeamCtx, request: Request
) -> dict[str, Any] | JSONResponse:
    """Approach an influencer: the stored reply when the inputs repeat, else a new one."""
    app = request.app
    team = ctx.team_id
    assert team
    path = app.state.settings.market_path
    acfg = await asyncio.to_thread(_approach_cfg, path)
    _, ccfg = await asyncio.to_thread(_engine_cfg, path)
    inf = _influencer(ccfg, body.influencer_id)
    try:
        acfg.approach(body.approach)
    except ApproachError as e:
        raise HTTPException(422, str(e)) from e
    if len(body.pitch or "") > acfg.pitch_max_chars:
        raise HTTPException(422, f"El mensaje puede tener hasta {acfg.pitch_max_chars} letras.")
    category = await influencer_pitch.read_pitch(
        app.state.pool,
        body.pitch,
        acfg,
        llm=influencer_pitch.make_pitch_classifier(app.state.settings, app.state.gateway),
    )
    market = await asyncio.to_thread(market_cfg, request)

    async with scoped_tx(app.state.pool, ctx) as conn:
        cf, _ = await _form(request, conn, team)
        done = await launches.launches_done(conn, team)
        key = approaches.input_key(inf.id, body.approach, category, cf, done)
        prior = await approaches.by_key(conn, team, key)
        if prior is not None:
            return JSONResponse(approaches.public(prior) | {"repeated": True}, status_code=200)
        if inf.id in await approaches.active_deals(conn, team):
            raise HTTPException(409, HAS_DEAL_ES.format(name=engine.short_name(inf)))
    in_vertical = market.verticals.get(cf.vertical or "", ())
    reply = engine.decide(
        inf,
        body.approach,
        body.pitch,
        cf,
        ccfg,
        acfg,
        vertical_interests=frozenset(i.id for i in in_vertical),
        pitch_category=category,
    )
    topics = {i.id: i.label_es for v in market.verticals.values() for i in v}
    base = engine.template_es(inf, reply, acfg, topics.get(inf.interest))
    text, by = await influencer_wording.word(
        _wording_gateway(request), ctx, base, reply, acfg.approach(reply.approach).label_es
    )

    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.lock_team(conn, team)
        prior = await approaches.by_key(conn, team, key)  # a concurrent identical request won
        if prior is not None:
            return JSONResponse(approaches.public(prior) | {"repeated": True}, status_code=200)
        row = await approaches.insert(
            conn,
            team,
            influencer_id=inf.id,
            approach=body.approach,
            key=key,
            reply=reply,
            wording=text,
            wording_by=by,
            after_launch=done,
        )
    return approaches.public(row) | {"repeated": False}


@router.post("/influencers/approaches/{approach_id}/accept", status_code=201, response_model=None)
async def accept_counter(
    approach_id: int, ctx: TeamCtx, request: Request
) -> dict[str, Any] | JSONResponse:
    """Take the influencer's counter: it becomes a deal at the countered price."""
    app = request.app
    team = ctx.team_id
    assert team
    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.lock_team(conn, team)
        counter = await approaches.get(conn, team, approach_id)
        if counter is None:
            raise HTTPException(404, "No encontramos esa propuesta.")
        if counter["decision"] != "counter":
            raise HTTPException(422, NOT_COUNTER_ES)
        taken = await approaches.child_of(conn, team, approach_id)
        if taken is not None:
            return JSONResponse(approaches.public(taken) | {"repeated": True}, status_code=200)
        done = await launches.launches_done(conn, team)
        last = await approaches.latest(conn, team, counter["influencer_id"])
        if last is None or last["id"] != approach_id or counter["after_launch"] != done:
            raise HTTPException(409, STALE_ES)
        reply = engine.Reply(
            "accept",
            counter["offered_approach"],
            counter["pitch_category"],
            float(counter["fit"]),
            float(counter["price_factor"]),
            float(counter["price_usd"]),
        )
        row = await approaches.insert(
            conn,
            team,
            influencer_id=counter["influencer_id"],
            approach=counter["offered_approach"],
            key=f"counter:{approach_id}",
            reply=reply,
            wording=(
                f"Trato hecho: {_label(request, counter['offered_approach']).lower()} por"
                f" {engine.usd_es(reply.price_usd or 0)}. Lo sumamos a tu próximo lanzamiento."
            ),
            wording_by="template",
            after_launch=done,
            counter_of=approach_id,
        )
    return approaches.public(row) | {"repeated": False}


def _label(request: Request, approach_id: str) -> str:
    return _approach_cfg(request.app.state.settings.market_path).approach(approach_id).label_es
