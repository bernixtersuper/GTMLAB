"""Entrevistas a perfiles (spec 002 FR-13, OQ-07; spec 003 design §2.7, §9). Platform router: no
LLM. Answers come from engine/interview.py over the loaded market (ADR-0001)."""

import asyncio
import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gtmlab_agent import classify, company, launches, schedule, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine.interview import (
    InterviewConfig,
    InterviewError,
    Profile,
    Question,
    ask,
    check_askable,
    icp_profile,
    load_interview_config,
    match,
    profile_key,
    resolve_profile,
)
from gtmlab_agent.engine.survey import AnswerCtx
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.routers.market import NO_MARKET_ES, cached_personas, market_cfg
from gtmlab_agent.routers.surveys import _affinity_cfg, _survey_cfg

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]

COLUMNS = (
    "id, team_id, launch_window, profile, question_id, question_kind, wording, result, created_at"
)


class ProfileIn(BaseModel):
    """`icp: true` takes the team's canvas; otherwise the filters below (all optional)."""

    icp: bool = False
    zone: str | None = Field(default=None, max_length=40)
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    nse: str | None = Field(default=None, max_length=40)
    interest: str | None = Field(default=None, max_length=80)


class InterviewIn(BaseModel):
    profile: ProfileIn
    question_id: str = Field(min_length=1, max_length=40)


def _interview_cfg(request: Request) -> InterviewConfig:
    """config/market.yaml `interviews:`, parsed once per app (tests may override it)."""
    cfg: InterviewConfig | None = getattr(request.app.state, "interview_cfg", None)
    if cfg is None:
        cfg = load_interview_config(Path(request.app.state.settings.market_path))
        request.app.state.interview_cfg = cfg
    return cfg


def _wording(q: Question, price_usd: float) -> str:
    return q.text_es.replace("{price}", f"{price_usd:,.0f}")


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "team_id": row["team_id"],
        "launch_window": row["launch_window"],
        "profile": row["profile"],
        "question_id": row["question_id"],
        "question_kind": row["question_kind"],
        "wording": row["wording"],
        "created_at": row["created_at"].isoformat(),
        **row["result"],
    }


def _cap_es(cap: int, window: int, closes: int) -> str:
    if window > closes:
        return (
            f"Ya tuviste {cap} respuestas de entrevistas después del último lanzamiento, que es"
            " el tope. Repetir un perfil con la misma pregunta no cuenta."
        )
    return (
        f"Ya tuviste {cap} respuestas de entrevistas en este lanzamiento, que es el tope. Repetir"
        f" un perfil con la misma pregunta no cuenta; las nuevas se habilitan cuando cierre el"
        f" lanzamiento {window}."
    )


async def _window(request: Request, conn: Any) -> tuple[int, int]:
    """(current launch window, number of launch closes)."""
    app = request.app
    _, items = await schedule.current(conn, app.state.game.schedule_default)
    closes = schedule.launch_closes(items) or sorted(app.state.game.launch_closes)
    return schedule.launch_window(closes, app.state.clock()), len(closes)


async def _used(conn: Any, team_id: str, window: int) -> int:
    row = await (
        await conn.execute(
            "select count(*) as n from interview where team_id = %s and launch_window = %s",
            (team_id, window),
        )
    ).fetchone()
    return int(row["n"]) if row else 0


async def _form(request: Request, conn: Any, team_id: str) -> tuple[ClassifiedForm, float]:
    """The team's classified canvas and price (same path as the surveys)."""
    ccfg = await asyncio.to_thread(
        classify.load_config, Path(request.app.state.settings.market_path)
    )
    form = await company.current_form(conn, team_id)
    chosen = (await verticals.current(conn, [team_id])).get(team_id)
    vertical = chosen["vertical_id"] if chosen else None
    inp = classify.canvas_input(
        form["fields"], vertical if vertical in ccfg.market.verticals else None
    )
    return classify.classify_keywords(inp, ccfg), float(inp["price_usd"] or 0.0)


@router.get("/interviews/options")
async def options(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """What the picker needs: the closed lists, the question menu, the cap used in this window
    (OQ-07) and the team's ICP, so the UI can describe it."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    icfg = await asyncio.to_thread(_interview_cfg, request)
    async with scoped_tx(app.state.pool, ctx) as conn:
        window, _ = await _window(request, conn)
        used = await _used(conn, ctx.team_id, window)
        cf, price = await _form(request, conn, ctx.team_id)
    return {
        "questions": [
            {"id": q.id, "kind": q.kind, "text_es": _wording(q, price)} for q in icfg.questions
        ],
        "zones": [z.id for z in market.zones],
        "nse": [{"id": x.id, "label_es": x.label_es} for x in market.nse],
        "interests": [
            {"id": i.id, "label_es": i.label_es, "vertical": i.vertical} for i in market.interests
        ],
        "icp": icp_profile(cf).as_dict(),
        "profile_size": icfg.profile_size,
        "cap_per_window": icfg.cap_per_window,
        "launch_window": window,
        "used": used,
    }


@router.get("/interviews")
async def history(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    """The team's interview answers, newest first."""
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                f"select {COLUMNS} from interview where team_id = %s order by id desc",
                (ctx.team_id,),
            )
        ).fetchall()
    return [_public(r) for r in rows]


@router.post("/interviews", status_code=201, response_model=None)
async def interview(
    body: InterviewIn, ctx: TeamCtx, request: Request
) -> dict[str, Any] | JSONResponse:
    """Ask a profile one question, or return the stored answer when the team already did."""
    app = request.app
    assert ctx.team_id
    market = await asyncio.to_thread(market_cfg, request)
    icfg = await asyncio.to_thread(_interview_cfg, request)
    scfg = await asyncio.to_thread(_survey_cfg, request)
    question = next((q for q in icfg.questions if q.id == body.question_id), None)
    if question is None:
        raise HTTPException(422, "Esa pregunta no está en el menú. Elegí una de la lista.")
    personas = await cached_personas(request)
    if not personas:
        raise HTTPException(503, NO_MARKET_ES)

    async with scoped_tx(app.state.pool, ctx) as conn:
        await company.lock_team(conn, ctx.team_id)
        cf, price = await _form(request, conn, ctx.team_id)
        p = body.profile
        profile: Profile
        try:
            profile = (
                icp_profile(cf)
                if p.icp
                else resolve_profile(
                    market,
                    zone=p.zone,
                    age_min=p.age_min,
                    age_max=p.age_max,
                    nse=p.nse,
                    interest=p.interest,
                )
            )
            check_askable(profile, question, cf)
        except InterviewError as e:
            raise HTTPException(422, str(e)) from e
        if not match(personas, profile):
            raise HTTPException(
                422,
                "No hay personas con ese perfil. Probá con filtros más amplios.",
            )
        key = profile_key(profile)
        prior = await (
            await conn.execute(
                f"select {COLUMNS} from interview where team_id = %s and profile_key = %s"
                " and question_id = %s order by id desc limit 1",
                (ctx.team_id, key, question.id),
            )
        ).fetchone()
        # Same team, profile and question: same answer, and it doesn't use up the window.
        if prior is not None:
            return JSONResponse(_public(prior) | {"repeated": True}, status_code=200)

        window, closes = await _window(request, conn)
        if await _used(conn, ctx.team_id, window) >= icfg.cap_per_window:
            raise HTTPException(409, _cap_es(icfg.cap_per_window, window, closes))

        now = app.state.clock()
        actx = AnswerCtx(
            survey=scfg,
            affinity=await asyncio.to_thread(_affinity_cfg, app.state.settings.market_path),
            age_bands=tuple(market.age_bands),
            form=cf,
            price_usd=price,
            attributes={},
            budget_factor=await launches.budget_factor(conn, now),  # the diario (FR-14)
        )
        result = await asyncio.to_thread(
            ask, personas, ctx.team_id, profile, question, actx, icfg.profile_size
        )
        row = await (
            await conn.execute(
                "insert into interview (team_id, launch_window, profile, profile_key, question_id,"
                " question_kind, wording, result) values (%s, %s, %s, %s, %s, %s, %s, %s)"
                f" returning {COLUMNS}",
                (
                    ctx.team_id,
                    window,
                    json.dumps(profile.as_dict()),
                    key,
                    question.id,
                    question.kind,
                    _wording(question, price),
                    json.dumps(result),
                ),
            )
        ).fetchone()
        assert row is not None
    return _public(row) | {"repeated": False}
