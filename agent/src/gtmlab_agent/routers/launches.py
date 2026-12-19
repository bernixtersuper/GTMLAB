"""Launch API (spec 003 FR-17, NFR-03, design §2.5, §2.8, §4 Team): `GET /launches/window` and
`POST /launches`. `GET /launches` stays in routers/company.py (same `Launch` shape).

Platform router: the deterministic engine decides the traction (ADR-0001). The only LLM call is
the cached canvas classification, which falls back to keywords (design §3).
"""

import asyncio
import functools
from pathlib import Path
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import alliances, approaches, classify, classify_llm, company, launches, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.cases import service as cases
from gtmlab_agent.company import Conn
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine import channels
from gtmlab_agent.engine.affinity import AffinityConfig, load_affinity_config
from gtmlab_agent.engine.launch import run_launch
from gtmlab_agent.routers.company import _no_cash
from gtmlab_agent.routers.market import NO_MARKET_ES, cached_personas, market_cfg

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]

NO_VERTICAL_ES = "Primero elegí la vertical de tu equipo."
NO_FORM_ES = "Primero completá el canvas en el Lab."
NO_ALLY_ES = "Todavía no tenés una alianza registrada."
NOT_ALLY_ES = "Ese equipo no es tu aliado."
AD_SHARE_ES = (
    "Los anuncios de Instagram y TikTok no se pueden compartir: solo influencers y eventos."
)
UNKNOWN_VERTICAL_ES = "Tu vertical no está en el mercado simulado. Avisale a la organización."
RACE_ES = "Se registró otro lanzamiento tuyo recién. Mirá el resultado antes de volver a lanzar."
ALLIANCE_MOVED_ES = "Tu alianza cambió mientras se lanzaba. Volvé a lanzar."
FORM_MOVED_ES = "Cambiaste el canvas mientras se lanzaba. Volvé a lanzar con la versión nueva."


class BuyIn(BaseModel):
    id: str = Field(min_length=1, max_length=60)
    shared_with: str | None = Field(default=None, max_length=40)


class LaunchIn(BaseModel):
    instagram_usd: float = Field(default=0, ge=0, le=1_000_000)
    tiktok_usd: float = Field(default=0, ge=0, le=1_000_000)
    influencers: list[BuyIn] = Field(default_factory=list, max_length=30)
    events: list[BuyIn] = Field(default_factory=list, max_length=30)

    def to_budget(self) -> channels.Budget:
        return channels.Budget(
            instagram_usd=self.instagram_usd,
            tiktok_usd=self.tiktok_usd,
            influencers=tuple(
                channels.InfluencerBuy(b.id, b.shared_with) for b in self.influencers
            ),
            events=tuple(channels.EventBuy(b.id, b.shared_with) for b in self.events),
        )


@functools.lru_cache(maxsize=4)
def _engine_cfg(market_path: str) -> tuple[AffinityConfig, channels.ChannelConfig]:
    """Affinity and channel config from config/market.yaml, parsed once per path."""
    from gtmlab_agent.engine import config as market_config

    path = Path(market_path)
    return load_affinity_config(path), channels.load(path, market_config.load(path))


def _window_view(w: launches.Window, cash_usd: float) -> dict[str, Any]:
    return {
        "next_launch_no": w.next_launch_no,
        "window_no": w.window_no,
        "closes_at": w.closes_at.isoformat() if w.closes_at else None,
        "open": w.open,
        "can_launch": w.can_launch,
        "launched_in_window": w.launched_in_window,
        "next_opens_at": w.next_opens_at.isoformat() if w.next_opens_at else None,
        "cash_usd": cash_usd,
        "launches_done": w.launches_done,
        "max_launches": w.max_launches,
        "windows": launches.MAX_LAUNCHES,
        "extra_launches": w.extra,
        "available": w.available,
    }


async def _cost_factors(conn: Conn, team: str, budget: channels.Budget) -> dict[str, float]:
    """channel id -> share of its list price this team pays: the ally split (FR-16, 409 when a
    shared buy names a team that isn't the caller's active ally) times an influencer deal (FR-14)."""
    out: dict[str, float] = {}
    for channel_id, ally in launches.shared_allies(budget).items():
        factor = await launches.shared_cost_factor(conn, team, ally)
        if factor is None:
            no_ally = await alliances.active_ally(conn, team) is None
            raise HTTPException(409, NO_ALLY_ES if no_ally else NOT_ALLY_ES)
        out[channel_id] = factor
    # an accepted influencer deal (FR-14) prices the buy at the deal's share of the list price
    deals = await approaches.active_deals(conn, team) if budget.influencers else {}
    for buy in budget.influencers:
        if deal := deals.get(buy.id):
            out[buy.id] = round(out.get(buy.id, 1.0) * float(deal["price_factor"]), 6)
    return out


@router.get("/launches/window")
async def launch_window(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """`{next_launch_no, window_no, closes_at, open, can_launch, launched_in_window,
    next_opens_at, cash_usd, launches_done, max_launches}`."""
    app = request.app
    assert ctx.team_id
    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.ensure_started(conn, ctx.team_id, app.state.game)
        w = await launches.team_window(conn, ctx.team_id, app.state.game, app.state.clock())
        cash = await company.balance(conn, ctx.team_id)
    return _window_view(w, float(cash))


@router.post("/launches", status_code=201)
async def create_launch(body: LaunchIn, ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """Run the team's current canvas through the engine and book it (design §2.5).

    Checks and classification run first; the engine runs in a worker thread with no
    transaction open; then one transaction under the team lock re-checks the launch count and
    form version and writes spend, launch and revenue. A concurrent second POST finds the count
    moved and gets 409, so a launch number is never duplicated.
    """
    app = request.app
    team = ctx.team_id
    assert team
    settings = app.state.settings
    market = await asyncio.to_thread(market_cfg, request)
    affinity_cfg, channel_cfg = await asyncio.to_thread(_engine_cfg, settings.market_path)
    budget = body.to_budget()
    ad_ids = {a.id for a in channel_cfg.ads}
    if any(b.id in ad_ids and b.shared_with for b in (*body.influencers, *body.events)):
        raise HTTPException(422, AD_SHARE_ES)
    try:
        launches.check_budget(budget, channel_cfg)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    now = app.state.clock()
    async with scoped_tx(app.state.pool, ctx) as conn:
        w = await launches.team_window(conn, team, app.state.game, now)
        if (why := w.refusal()) is not None:
            raise HTTPException(409, why)
        form = await company.current_form(conn, team)
        if not form["version"]:
            raise HTTPException(409, NO_FORM_ES)
        chosen = (await verticals.current(conn, [team])).get(team)
        if chosen is None:
            raise HTTPException(409, NO_VERTICAL_ES)
        cost_factors = await _cost_factors(conn, team, budget)  # refuse before the engine runs
        budget_factor = await launches.budget_factor(conn, now)

    vertical = chosen["vertical_id"]
    ccfg = await asyncio.to_thread(classify.load_config, Path(settings.market_path))
    if vertical not in ccfg.market.verticals:
        raise HTTPException(409, UNKNOWN_VERTICAL_ES)
    inp = classify.canvas_input(form["fields"], vertical)
    llm = classify_llm.make_classifier(settings, app.state.gateway)
    cls = await classify.classify_with_meta(app.state.pool, inp, ccfg, team_id=team, llm=llm)

    personas = await cached_personas(request)
    if not personas:
        raise HTTPException(503, NO_MARKET_ES)
    n = w.next_launch_no
    assert n is not None and w.window_no is not None
    try:
        result = await asyncio.to_thread(
            functools.partial(
                run_launch,
                personas,
                cls.form,
                budget,
                team_id=team,
                launch_no=n,
                market_cfg=market,
                affinity_cfg=affinity_cfg,
                channel_cfg=channel_cfg,
                budget_factor=budget_factor,
                cost_factors=cost_factors,
            )
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    try:
        async with scoped_tx(app.state.pool, ctx) as conn:
            await company.ensure_started(conn, team, app.state.game)  # takes the team lock
            if await launches.launches_done(conn, team) != w.launches_done:
                raise HTTPException(409, RACE_ES)  # also covers the same window twice
            if (await company.current_form(conn, team))["version"] != form["version"]:
                raise HTTPException(409, FORM_MOVED_ES)
            # an alliance may be gone (409 inside) or changed since the engine priced the buys
            if await _cost_factors(conn, team, budget) != cost_factors:
                raise HTTPException(409, ALLIANCE_MOVED_ES)
            row = await launches.book(
                conn,
                team,
                n,
                w.window_no,
                result,
                budget=budget,
                form_version=form["version"],
                classification_hash=cls.form.input_hash,
                ran_at=now,
            )
            await cases.sync(conn, team, now, app.state.game)  # launch-triggered cases fire now
    except company.InsufficientCash as e:
        raise _no_cash(e) from e
    except psycopg.errors.UniqueViolation as e:  # backstop: the primary key
        raise HTTPException(409, RACE_ES) from e
    return {**row, "warnings": list(result.warnings)}
