"""Encuestas al mercado (spec 003 FR-13, OQ-08, BR-09, design §2.7, §4 `/surveys`). Platform
router: no LLM. Answers come from engine/survey.py over the loaded market."""

import asyncio
import functools
import json
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gtmlab_agent import classify, company, launches, schedule, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine.affinity import AffinityConfig, load_affinity_config
from gtmlab_agent.engine.attributes import active_at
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

COLUMNS = "id, team_id, launch_window, question_kind, target, wording, result, gap, created_at"


class SurveyIn(BaseModel):
    question_kind: str = Field(max_length=20)
    target: str | None = Field(default=None, max_length=80)
    wording: str = Field(min_length=1, max_length=300)


def _survey_cfg(request: Request) -> SurveyConfig:
    """config/market.yaml `surveys:`, parsed once per app (tests may override it)."""
    cfg: SurveyConfig | None = getattr(request.app.state, "survey_cfg", None)
    if cfg is None:
        cfg = load_survey_config(Path(request.app.state.settings.market_path))
        request.app.state.survey_cfg = cfg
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
    return [_public(r) for r in rows]


@router.post("/surveys", status_code=201, response_model=None)
async def ask(body: SurveyIn, ctx: TeamCtx, request: Request) -> dict[str, Any] | JSONResponse:
    """Run an encuesta, or return the stored one when the team already asked this question."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    kind, target = body.question_kind, (body.target or "").strip() or None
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

        _, items = await schedule.current(conn, app.state.game.schedule_default)
        closes = schedule.launch_closes(items) or sorted(app.state.game.launch_closes)
        window = schedule.launch_window(closes, now)
        if not gap:  # a question the market can't answer yet doesn't use up the window
            used = await (
                await conn.execute(
                    "select count(*) as n from survey where team_id = %s and launch_window = %s"
                    " and not gap",
                    (ctx.team_id, window),
                )
            ).fetchone()
            if used and used["n"] >= scfg.cap_per_window:
                raise HTTPException(409, _cap_es(scfg.cap_per_window, window, len(closes)))

        personas = await cached_personas(request)
        if not personas:
            raise HTTPException(503, NO_MARKET_ES)
        form = await company.current_form(conn, ctx.team_id)
        ccfg = await asyncio.to_thread(classify.load_config, Path(app.state.settings.market_path))
        # the product's interests stay inside the team's vertical (spec 004); none picked yet,
        # or one the market doesn't know, reads across every interest
        chosen = (await verticals.current(conn, [ctx.team_id])).get(ctx.team_id)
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
            await company.ensure_started(conn, ctx.team_id, app.state.game)
            try:
                await company.charge(
                    conn,
                    ctx.team_id,
                    Decimal(str(scfg.cost_usd)),
                    "interviews",
                    f"Encuesta al mercado: {body.wording.strip()[:120]}",
                    f"survey:{row['id']}",
                )
            except company.InsufficientCash as e:
                raise HTTPException(
                    409,
                    f"No te alcanza la caja: tenés USD {e.balance:,.0f} y la encuesta cuesta"
                    f" USD {e.needed:,.0f}.",
                ) from e
    return _public(row) | {"repeated": False}


@router.get("/surveys/options")
async def options(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """What the composer needs: the closed interest list (targets for interest, behaviour and
    hypothetical questions), sample size, cost, and the cap used in the current window (OQ-08)."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    async with scoped_tx(app.state.pool, ctx) as conn:
        _, items = await schedule.current(conn, app.state.game.schedule_default)
        closes = schedule.launch_closes(items) or sorted(app.state.game.launch_closes)
        window = schedule.launch_window(closes, app.state.clock())
        used = await (
            await conn.execute(
                "select count(*) as n from survey where team_id = %s and launch_window = %s"
                " and not gap",
                (ctx.team_id, window),
            )
        ).fetchone()
    return {
        "kinds": list(KINDS),
        "interests": [
            {"id": i.id, "label_es": i.label_es, "vertical": i.vertical} for i in market.interests
        ],
        "sample_size": scfg.sample_size,
        "cost_usd": scfg.cost_usd,
        "cap_per_window": scfg.cap_per_window,
        "launch_window": window,
        "used": used["n"] if used else 0,
    }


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
