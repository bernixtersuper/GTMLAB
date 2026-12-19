"""Encuestas al mercado (spec 003 FR-13, OQ-08, BR-09, design §2.7, §4 `/surveys`).

A survey is a question with team-written options (`engine/poll.py`); the LLM only classifies the
option text (`poll_options.py`), the answers come from the engine over the loaded market. Rows from
before #78 (kinds interest, behaviour, hypothetical, attribute) keep their shape, marked `legacy`,
and the API still accepts the old body.
"""

import asyncio
import functools
import json
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gtmlab_agent import classify, company, launches, poll_options, schedule, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine.affinity import AffinityConfig, load_affinity_config
from gtmlab_agent.engine.attributes import active_at
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.poll import (
    ANSWER_MODES,
    OPTION_MAX_CHARS,
    Option,
    PollConfig,
    PollError,
    affected_by_fix,
    archetype_cards,
    load_poll_config,
    run_poll,
    survey_key,
    validate_poll,
)
from gtmlab_agent.engine.survey import (
    KINDS,
    AnswerCtx,
    SurveyConfig,
    SurveyError,
    load_survey_config,
    normalize,
    run_survey,
    validate,
)
from gtmlab_agent.engine_store import attribute_from_row
from gtmlab_agent.routers.market import NO_MARKET_ES, cached_personas, market_cfg

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]

# market_attribute is staff-only (016); the survey reads it on the team's behalf.
SYSTEM = Ctx(role="system", team_id=None, actor_id="surveys")

COLUMNS = (
    "id, team_id, launch_window, question_kind, target, wording, result, gap, created_at,"
    " answer_mode, options, vertical"
)

NO_VERTICAL_ES = "Elegí tu vertical antes de hacer una encuesta."


class SurveyIn(BaseModel):
    """The new body is `wording`, `answer_mode` and `options`; the old one (`question_kind`,
    `target`, `wording`) still works for legacy kinds."""

    question_kind: str | None = Field(default=None, max_length=20)
    target: str | None = Field(default=None, max_length=80)
    wording: str = Field(min_length=1, max_length=300)
    answer_mode: str | None = Field(default=None, max_length=10)
    options: list[str] | None = Field(default=None, max_length=12)


def _survey_cfg(request: Request) -> SurveyConfig:
    """config/market.yaml `surveys:`, parsed once per app (tests may override it)."""
    cfg: SurveyConfig | None = getattr(request.app.state, "survey_cfg", None)
    if cfg is None:
        cfg = load_survey_config(Path(request.app.state.settings.market_path))
        request.app.state.survey_cfg = cfg
    return cfg


def _poll_cfg(request: Request) -> PollConfig:
    """config/market.yaml `survey_categories:` and `archetypes:`, parsed once per app."""
    cfg: PollConfig | None = getattr(request.app.state, "poll_cfg", None)
    if cfg is None:
        market = market_cfg(request)
        cfg = load_poll_config(Path(request.app.state.settings.market_path), market)
        request.app.state.poll_cfg = cfg
    return cfg


@functools.lru_cache(maxsize=4)
def _affinity_cfg(market_path: str) -> AffinityConfig:
    return load_affinity_config(Path(market_path))


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "team_id": row["team_id"],
        "launch_window": row["launch_window"],
        "question_kind": row["question_kind"],
        "target": row["target"],
        "wording": row["wording"],
        "created_at": row["created_at"].isoformat(),
        "legacy": row["question_kind"] != "poll",
        "vertical": row["vertical"],
        **row["result"],
        "gap": row["gap"],
    }


def _cap_es(cap: int, window: int, closes: int) -> str:
    if window > closes:
        return (
            f"Ya hiciste {cap} encuestas después del último lanzamiento, que es el tope."
            " Repetir una pregunta no cuenta."
        )
    return (
        f"Ya hiciste {cap} encuestas en este lanzamiento, que es el tope. Repetir una pregunta"
        f" no cuenta; las nuevas se habilitan cuando cierre el lanzamiento {window}."
    )


async def _list(request: Request, ctx: Ctx, team_id: str) -> list[dict[str, Any]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                f"select {COLUMNS} from survey where team_id = %s order by id desc", (team_id,)
            )
        ).fetchall()
    pcfg = await asyncio.to_thread(_poll_cfg, request)
    return [_public(r) | {"recalculable": _stale(r, pcfg)} for r in rows]


@router.post("/surveys", status_code=201, response_model=None)
async def ask(body: SurveyIn, ctx: TeamCtx, request: Request) -> dict[str, Any] | JSONResponse:
    """Run an encuesta, or return the stored one when the team already asked this survey."""
    if body.options is not None:
        return await _ask_poll(body, ctx, request)
    return await _ask_legacy(body, ctx, request)


async def _form_ctx(
    conn: Any, request: Request, team_id: str, scfg: SurveyConfig, market: MarketConfig, now: Any
) -> tuple[AnswerCtx, classify.ClassifierConfig]:
    """The team's classified product (keywords: deterministic) and the market rules answers read."""
    app = request.app
    async with scoped_tx(app.state.pool, SYSTEM) as sconn:
        rows = await (await sconn.execute("select * from market_attribute order by id")).fetchall()
    attrs = {a.key: a for a in active_at((attribute_from_row(r) for r in rows), now)}
    form = await company.current_form(conn, team_id)
    ccfg = await asyncio.to_thread(classify.load_config, Path(app.state.settings.market_path))
    # the product's interests stay inside the team's vertical (spec 004); none picked yet, or one
    # the market doesn't know, reads across every interest
    chosen = (await verticals.current(conn, [team_id])).get(team_id)
    vertical = chosen["vertical_id"] if chosen else None
    inp = classify.canvas_input(
        form["fields"], vertical if vertical in ccfg.market.verticals else None
    )
    actx = AnswerCtx(
        survey=scfg,
        affinity=await asyncio.to_thread(_affinity_cfg, app.state.settings.market_path),
        age_bands=tuple(market.age_bands),
        form=classify.classify_keywords(inp, ccfg),
        price_usd=float(inp["price_usd"] or 0.0),
        attributes=attrs,
        budget_factor=await launches.budget_factor(conn, now),  # the diario (FR-14)
    )
    return actx, ccfg


async def _window(request: Request, conn: Any, now: Any) -> tuple[int, int]:
    """(launch window the clock is in, number of launch closes)."""
    app = request.app
    _, items = await schedule.current(conn, app.state.game.schedule_default)
    closes = schedule.launch_closes(items) or sorted(app.state.game.launch_closes)
    return schedule.launch_window(closes, now), len(closes)


async def _ask_poll(body: SurveyIn, ctx: Ctx, request: Request) -> dict[str, Any] | JSONResponse:
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    pcfg = await asyncio.to_thread(_poll_cfg, request)
    mode, texts = body.answer_mode or "", [o.strip() for o in body.options or []]
    wording = body.wording.strip()
    try:
        validate_poll(wording, mode, texts, scfg)
    except PollError as e:
        raise HTTPException(422, str(e)) from e
    key = survey_key(wording, mode, texts)

    async with scoped_tx(app.state.pool, ctx) as conn:
        chosen = (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id)
        prior = await (
            await conn.execute(
                f"select {COLUMNS} from survey where team_id = %s and question_key = %s"
                " and question_kind = 'poll' order by id desc limit 1",
                (ctx.team_id, key),
            )
        ).fetchone()
    if prior is not None and not _stale(prior, pcfg):  # same survey, same answer; nothing to spend
        return JSONResponse(_public(prior) | {"repeated": True}, status_code=200)
    vertical = chosen["vertical_id"] if chosen else None
    if vertical not in pcfg.archetypes:
        raise HTTPException(422, NO_VERTICAL_ES)

    # One classification per survey, cached by input hash. Before the team lock: the model call
    # must not hold it, and a refused survey costs at most one cached Haiku call.
    ccfg = await asyncio.to_thread(classify.load_config, Path(app.state.settings.market_path))
    classified, method = await poll_options.classify_options(
        app.state.pool,
        wording,
        texts,
        vertical,
        pcfg,
        market,
        ccfg,
        llm=poll_options.make_option_classifier(app.state.settings, app.state.gateway),
    )
    options = [
        Option(t, c.category, c.interest, c.channel) for t, c in zip(texts, classified, strict=True)
    ]

    now = app.state.clock()
    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.lock_team(conn, ctx.team_id)
        prior = await (
            await conn.execute(
                f"select {COLUMNS} from survey where team_id = %s and question_key = %s"
                " and question_kind = 'poll' order by id desc limit 1",
                (ctx.team_id, key),
            )
        ).fetchone()
        redo = prior is not None and _stale(prior, pcfg)
        if prior is not None and not redo:  # a concurrent request stored it first
            return JSONResponse(_public(prior) | {"repeated": True}, status_code=200)
        if redo and prior is not None:
            # A survey stored by an older engine that a fix changes: answered again in its own window,
            # without using the cap or charging again. The old row stays as history.
            window = prior["launch_window"]
        else:
            window, closes = await _window(request, conn, now)
            used = await (
                await conn.execute(
                    "select count(distinct question_key) as n from survey"
                    " where team_id = %s and launch_window = %s"
                    " and not gap",
                    (ctx.team_id, window),
                )
            ).fetchone()
            if used and used["n"] >= scfg.cap_per_window:
                raise HTTPException(409, _cap_es(scfg.cap_per_window, window, closes))
        personas = await cached_personas(request)
        if not personas:
            raise HTTPException(503, NO_MARKET_ES)
        actx, _ = await _form_ctx(conn, request, ctx.team_id, scfg, market, now)
        result = await asyncio.to_thread(
            run_poll, personas, ctx.team_id, key, mode, options, actx, pcfg, market, vertical
        )
        result["classified_by"] = method
        row = await (
            await conn.execute(
                "insert into survey (team_id, launch_window, question_kind, target, wording,"
                " question_key, result, gap, answer_mode, options, vertical)"
                " values (%s, %s, 'poll', null, %s, %s, %s, false, %s, %s, %s)"
                f" returning {COLUMNS}",
                (
                    ctx.team_id,
                    window,
                    wording,
                    key,
                    json.dumps(result, ensure_ascii=False),
                    mode,
                    json.dumps(
                        [
                            {
                                "text": o.text,
                                "category": o.category,
                                "interest": o.interest,
                                "channel": o.channel,
                            }
                            for o in options
                        ],
                        ensure_ascii=False,
                    ),
                    vertical,
                ),
            )
        ).fetchone()
        assert row is not None
        if scfg.cost_usd > 0 and not redo:
            await _charge(conn, app, ctx.team_id, scfg, row["id"], wording)
    return _public(row) | {"repeated": False}


def _stale(prior: Mapping[str, Any], pcfg: PollConfig) -> bool:
    """A poll stored by an older engine that a fix would answer differently (twin options, "no lo
    necesita", channels the market doesn't model): asking it again answers it again, once."""
    if prior.get("question_kind") != "poll":
        return False
    options = [
        Option(o["text"], o["category"], o.get("interest"), o.get("channel"))
        for o in prior.get("options") or []
    ]
    return affected_by_fix(prior.get("result") or {}, options, pcfg)


async def _charge(
    conn: Any, app: Any, team_id: str, scfg: SurveyConfig, survey_id: int, wording: str
) -> None:
    await company.ensure_started(conn, team_id, app.state.game)
    try:
        await company.charge(
            conn,
            team_id,
            Decimal(str(scfg.cost_usd)),
            "interviews",
            f"Encuesta al mercado: {wording[:120]}",
            f"survey:{survey_id}",
        )
    except company.InsufficientCash as e:
        raise HTTPException(
            409,
            f"No te alcanza la caja: tenés USD {e.balance:,.0f} y la encuesta cuesta"
            f" USD {e.needed:,.0f}.",
        ) from e


async def _ask_legacy(body: SurveyIn, ctx: Ctx, request: Request) -> dict[str, Any] | JSONResponse:
    """The pre-#78 questions (interest, behaviour, hypothetical, attribute), kept for data gaps."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    kind, target = body.question_kind or "", (body.target or "").strip() or None
    key = normalize(body.wording)
    if not key:
        raise HTTPException(422, "Escribí la pregunta que querés hacer.")
    try:
        validate(kind, target, market)
    except SurveyError as e:
        raise HTTPException(422, str(e)) from e

    now = app.state.clock()
    async with scoped_tx(app.state.pool, SYSTEM) as conn:
        rows = await (await conn.execute("select * from market_attribute order by id")).fetchall()
    attrs = {a.key: a for a in active_at((attribute_from_row(r) for r in rows), now)}
    gap = kind == "attribute" and target not in attrs

    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.lock_team(conn, ctx.team_id)
        prior = await (
            await conn.execute(
                f"select {COLUMNS} from survey where team_id = %s and question_key = %s"
                " and question_kind = %s and target is not distinct from %s"
                " order by id desc limit 1",
                (ctx.team_id, key, kind, target),
            )
        ).fetchone()
        # Same question, same answer. A gap is asked again once the attribute exists (BR-09).
        if prior is not None and (not prior["gap"] or gap):
            return JSONResponse(_public(prior) | {"repeated": True}, status_code=200)

        window, n_closes = await _window(request, conn, now)
        if not gap:  # a question the market can't answer yet doesn't use up the window
            used = await (
                await conn.execute(
                    "select count(distinct question_key) as n from survey"
                    " where team_id = %s and launch_window = %s"
                    " and not gap",
                    (ctx.team_id, window),
                )
            ).fetchone()
            if used and used["n"] >= scfg.cap_per_window:
                raise HTTPException(409, _cap_es(scfg.cap_per_window, window, n_closes))

        personas = await cached_personas(request)
        if not personas:
            raise HTTPException(503, NO_MARKET_ES)
        actx, _ = await _form_ctx(conn, request, ctx.team_id, scfg, market, now)
        result = await asyncio.to_thread(
            run_survey, personas, ctx.team_id, kind, target, key, actx, market
        )
        row = await (
            await conn.execute(
                "insert into survey (team_id, launch_window, question_kind, target, wording,"
                f" question_key, result, gap) values (%s, %s, %s, %s, %s, %s, %s, %s)"
                f" returning {COLUMNS}",
                (
                    ctx.team_id,
                    window,
                    kind,
                    target,
                    body.wording.strip(),
                    key,
                    json.dumps({k: v for k, v in result.items() if k != "gap"}),
                    gap,
                ),
            )
        ).fetchone()
        assert row is not None
        if scfg.cost_usd > 0 and not gap:
            await _charge(conn, app, ctx.team_id, scfg, row["id"], body.wording.strip())
    return _public(row) | {"repeated": False}


@router.get("/surveys/options")
async def options(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """What the builder needs: the answer modes, option limits, the closed categories (so the team
    sees how each option will be read), sample size, cost, and the cap used in the current window
    (OQ-08). The legacy `kinds` and `interests` stay for the old question form."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    pcfg = await asyncio.to_thread(_poll_cfg, request)
    async with scoped_tx(app.state.pool, ctx) as conn:
        window, _ = await _window(request, conn, app.state.clock())
        used = await (
            await conn.execute(
                "select count(distinct question_key) as n from survey"
                " where team_id = %s and launch_window = %s"
                " and not gap",
                (ctx.team_id, window),
            )
        ).fetchone()
        chosen = (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id)
    vertical = chosen["vertical_id"] if chosen else None
    return {
        "kinds": list(KINDS),
        "interests": [
            {"id": i.id, "label_es": i.label_es, "vertical": i.vertical} for i in market.interests
        ],
        "answer_modes": list(ANSWER_MODES),
        "options_min": scfg.options_min,
        "options_max": scfg.options_max,
        "option_max_chars": OPTION_MAX_CHARS,
        "categories": [
            {"id": c.id, "label_es": c.label_es, "hypothetical": c.hypothetical}
            for c in pcfg.categories
        ],
        "vertical": vertical if vertical in pcfg.archetypes else None,
        "sample_size": scfg.sample_size,
        "cost_usd": scfg.cost_usd,
        "cap_per_window": scfg.cap_per_window,
        "launch_window": window,
        "used": used["n"] if used else 0,
    }


@router.get("/surveys/archetypes")
async def archetypes(
    ctx: Annotated[Ctx, require("team", "juror", "mentor", "organizer")],
    request: Request,
    vertical: str | None = None,
) -> dict[str, Any]:
    """The characterisation cards of a vertical's archetypes, over the whole market (FR-13): share,
    typical zone, age band and NSE, top interests, one line. A team gets its own vertical's; staff
    pass `?vertical=`."""
    app = request.app
    pcfg = await asyncio.to_thread(_poll_cfg, request)
    market = await asyncio.to_thread(market_cfg, request)
    if ctx.role == "team":
        assert ctx.team_id
        async with scoped_tx(app.state.pool, ctx) as conn:
            chosen = (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id)
        vertical = chosen["vertical_id"] if chosen else None
    if vertical is None or vertical not in pcfg.archetypes:
        if ctx.role == "team":
            return {"vertical": None, "archetypes": []}
        raise HTTPException(422, "Decinos una vertical que exista.")
    personas = await cached_personas(request)
    if not personas:
        raise HTTPException(503, NO_MARKET_ES)
    cache: dict[str, list[dict[str, Any]]] = app.state.__dict__.setdefault("archetype_cards", {})
    if vertical not in cache:  # personas never change once loaded (design §2.1)
        cache[vertical] = await asyncio.to_thread(archetype_cards, personas, vertical, pcfg, market)
    return {"vertical": vertical, "archetypes": cache[vertical]}


@router.get("/surveys")
async def history(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    """The team's encuestas, newest first."""
    assert ctx.team_id
    return await _list(request, ctx, ctx.team_id)


@router.get("/jury/teams/{team_id}/surveys")
async def team_surveys(team_id: str, ctx: Staff, request: Request) -> list[dict[str, Any]]:
    """A team's encuestas for the jury view and evidence (FR-03), newest first."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        found = await (
            await conn.execute("select 1 from team where id = %s", (team_id,))
        ).fetchone()
    if found is None:
        raise HTTPException(404, "No encontramos ese equipo.")
    return await _list(request, ctx, team_id)
