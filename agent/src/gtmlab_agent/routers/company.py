"""Spec 002 platform routers (design §4): cases, form, cash, launches, hypotheses, retros,
workspace. Never blocked by the kill switch (001 design §4.4). The only LLM call is the advisory
assessment of a resolution (FR-09), run after the response and skipped when the agent is off."""

import asyncio
import dataclasses
import functools
import json
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, Field

from gtmlab_agent import company, uploads
from gtmlab_agent.auth import require
from gtmlab_agent.bodylimit import MAX_DECK_BYTES
from gtmlab_agent.cases import service as cases
from gtmlab_agent.cases import wording
from gtmlab_agent.cases.assessor import assess_once, backfill, latest_assessment
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.decisions import list_decisions
from gtmlab_agent.engine import channels
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.llm.gateway import AI_PAUSED_NOTE

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]
Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]
Publisher = Annotated[Ctx, require("juror", "organizer")]
Organizer = Annotated[Ctx, require("organizer")]

# Product copy for decision summaries (NFR-08); keys match company.FORM_FIELDS
FIELD_ES = {
    "name": "nombre",
    "problem": "problema",
    "value_prop": "propuesta de valor",
    "icp": "cliente ideal",
    "price_usd": "precio",
    "pricing_model": "modelo de precio",
    "card_fee_pct": "comisión de tarjeta",
    "variable_cost_usd": "costo variable",
    "zones": "zonas",
    "channels": "canales",
}


def _no_cash(e: company.InsufficientCash) -> HTTPException:
    return HTTPException(
        409,
        f"No te alcanza la caja: tenés USD {e.balance:,.0f} y esto cuesta USD {e.needed:,.0f}.",
    )


# ---- cases ----


@router.get("/cases")
async def list_cases(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    app = request.app
    assert ctx.team_id
    now = app.state.clock()
    async with scoped_tx(app.state.pool, ctx) as conn:
        await cases.sync(conn, ctx.team_id, now, app.state.game)
        # FR-10, OQ-08: rulings stay hidden from the team until the event is over
        over = await cases.event_over(conn, app.state.game, now)
        items = await cases.list_cases(conn, ctx.team_id, now, rulings="team" if over else "hide")
    # FR-07: outside the transaction, so a slow model call never holds a connection
    return await wording.apply(
        app.state.pool, app.state.gateway, items, enabled=app.state.settings.case_wording_llm
    )


@router.post("/cases/{instance_id}/resolution", status_code=201)
async def resolve(
    instance_id: str,
    body: cases.ResolutionIn,
    ctx: TeamCtx,
    request: Request,
    background: BackgroundTasks,
) -> dict[str, Any]:
    app = request.app
    assert ctx.team_id
    try:
        async with scoped_tx(app.state.pool, ctx) as conn:
            out = await cases.resolve(
                conn, ctx.team_id, instance_id, body, now=app.state.clock(), game=app.state.game
            )
    except cases.CaseNotFound as e:
        raise HTTPException(404, "Ese caso no existe.") from e
    except company.InsufficientCash as e:
        raise _no_cash(e) from e
    # FR-09: advisory assessment after the response; skipped silently if the agent is off
    background.add_task(assess_once, app.state.pool, app.state.gateway, out["id"])
    return out


# ---- form (FR-08) ----


@router.get("/form")
async def form(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return {
            **await company.current_form(conn, ctx.team_id),
            "versions": await company.form_versions(conn, ctx.team_id),
            "zones": request.app.state.game.zones,
            "expansion_cost_usd": request.app.state.game.expansion_cost_usd,
            "card_fee_pct": request.app.state.game.card_fee_pct,
            "variable_cost_usd": request.app.state.game.variable_cost_usd,
        }


class FormIn(BaseModel):
    fields: dict[str, Any]
    rationale: str | None = Field(default=None, max_length=2000)


@router.post("/form", status_code=201)
async def save_form(
    body: FormIn, ctx: TeamCtx, request: Request, response: Response
) -> dict[str, Any]:
    app = request.app
    assert ctx.team_id
    changes = company.clean_fields(body.fields)
    if not changes:
        raise HTTPException(422, "No hay cambios para guardar.")
    try:
        async with scoped_tx(app.state.pool, ctx) as conn:
            await company.ensure_started(conn, ctx.team_id, app.state.game)
            decision_id = None
            cur = await company.current_form(conn, ctx.team_id)
            if cur["version"] > 0 and {**cur["fields"], **changes} == cur["fields"]:
                # nothing changes: no new version, no decision (the log records real changes)
                response.status_code = 200
                return {"version": cur["version"], "decision_id": None, "unchanged": True}
            if body.rationale and cur["version"] > 0:  # a change with a reason is a decision
                row = await (
                    await conn.execute(
                        "insert into decision (team_id, kind, summary, rationale, evidence, author,"
                        " source) values (%s, 'product', %s, %s, %s, 'team', 'manual_form')"
                        " returning id::text",
                        (
                            ctx.team_id,
                            "Cambio en el producto: "
                            + ", ".join(FIELD_ES.get(k, k) for k in sorted(changes)),
                            body.rationale,
                            json.dumps([{"type": "form", "id": str(cur["version"] + 1)}]),
                        ),
                    )
                ).fetchone()
                decision_id = row["id"] if row else None
            v = await company.new_form_version(
                conn,
                ctx.team_id,
                changes,
                game=app.state.game,
                created_by="team",
                decision_id=decision_id,
            )
            await cases.sync(conn, ctx.team_id, app.state.clock(), app.state.game)
            return {"version": v, "decision_id": decision_id}
    except company.InsufficientCash as e:
        raise _no_cash(e) from e


# ---- launches and cash (FR-11, FR-17, FR-26) ----


@router.get("/launches")
async def launches(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await company.launches(conn, ctx.team_id)


@router.get("/cash")
async def cash(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await company.ensure_started(conn, ctx.team_id, request.app.state.game)
        return await company.cash_report(conn, ctx.team_id)


# ---- hypotheses (FR-22) ----


class HypothesisIn(BaseModel):
    statement: str = Field(min_length=5, max_length=500)
    riskiest: bool = False


class StatusIn(BaseModel):
    status: Literal["open", "validated", "invalidated"]
    note: str = Field(min_length=3, max_length=2000)
    evidence: list[cases.EvidenceIn] = Field(default_factory=list, max_length=10)


@router.get("/hypotheses")
async def hypotheses(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await company.hypotheses(conn, ctx.team_id)


@router.post("/hypotheses", status_code=201)
async def add_hypothesis(body: HypothesisIn, ctx: TeamCtx, request: Request) -> dict[str, str]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        row = await (
            await conn.execute(
                "insert into hypothesis (team_id, statement, riskiest) values (%s, %s, %s)"
                " returning id::text",
                (ctx.team_id, body.statement, body.riskiest),
            )
        ).fetchone()
    assert row
    return {"id": row["id"]}


@router.post("/hypotheses/{hid}/status", status_code=201)
async def set_status(hid: str, body: StatusIn, ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """A status change writes a decision (FR-22, BR-03)."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        h = await (
            await conn.execute(
                "select statement from hypothesis where id::text = %s and team_id = %s",
                (hid, ctx.team_id),
            )
        ).fetchone()
        if not h:
            raise HTTPException(404, "Esa hipótesis no existe.")
        evidence = [{"type": "hypothesis", "id": hid}] + [e.model_dump() for e in body.evidence]
        label = {"open": "reabierta", "validated": "validada", "invalidated": "descartada"}
        d = await (
            await conn.execute(
                "insert into decision (team_id, kind, summary, rationale, evidence, author,"
                " source) values (%s, %s, %s, %s, %s, 'team', 'manual_form') returning id::text",
                (
                    ctx.team_id,
                    "hypothesis_dropped" if body.status == "invalidated" else "hypothesis",
                    f"Hipótesis {label[body.status]}: {h['statement']}"[:500],
                    body.note,
                    json.dumps(evidence),
                ),
            )
        ).fetchone()
        assert d
        await conn.execute(
            "insert into hypothesis_status (hypothesis_id, team_id, status, note, evidence,"
            " decision_id) values (%s, %s, %s, %s, %s, %s)",
            (hid, ctx.team_id, body.status, body.note, json.dumps(evidence), d["id"]),
        )
    return {"decision_id": d["id"]}


class BetIn(BaseModel):
    hypothesis_id: str | None = None  # null clears the main bet


@router.post("/hypotheses/bet", status_code=201)
async def set_bet(body: BetIn, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    """The team's main bet (FR-22 rev 3). Latest row wins; history stays."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        if body.hypothesis_id:
            h = await (
                await conn.execute(
                    "select 1 from hypothesis where id::text = %s and team_id = %s",
                    (body.hypothesis_id, ctx.team_id),
                )
            ).fetchone()
            if not h:
                raise HTTPException(404, "Esa hipótesis no existe.")
        await conn.execute(
            "insert into hypothesis_bet (team_id, hypothesis_id) values (%s, %s)",
            (ctx.team_id, body.hypothesis_id),
        )
    return {"ok": True}


# ---- retros (FR-23) ----


class RetroIn(BaseModel):
    launch_no: int = Field(ge=1, le=3)
    expected: str = Field(min_length=3, max_length=2000)
    happened: str = Field(min_length=3, max_length=2000)
    change: str = Field(min_length=3, max_length=2000)


@router.get("/retros")
async def retros(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await company.retros(conn, ctx.team_id)


@router.post("/retros", status_code=201)
async def add_retro(body: RetroIn, ctx: TeamCtx, request: Request) -> dict[str, bool]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await conn.execute(
            "insert into retro (team_id, launch_no, expected, happened, change)"
            " values (%s, %s, %s, %s, %s)",
            (ctx.team_id, body.launch_no, body.expected, body.happened, body.change),
        )
    return {"ok": True}


# ---- workspace (FR-18) ----


class WorkspaceIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    tagline: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    landing_url: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=8000)  # Lab canvas notes (FR-29 rev 3)


@router.get("/workspace")
async def get_workspace(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        ws = await company.workspace(conn, ctx.team_id)
    ws.pop("deck_path", None)
    return ws


@router.post("/workspace", status_code=201)
async def save_workspace(body: WorkspaceIn, ctx: TeamCtx, request: Request) -> dict[str, int]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        v = await company.save_workspace(conn, ctx.team_id, body.model_dump(exclude_none=True))
    return {"version": v}


@router.post("/workspace/deck", status_code=201)
async def upload_deck(ctx: TeamCtx, request: Request) -> dict[str, int]:
    """Raw PDF body (Content-Type: application/pdf), ≤ 20 MB (FR-18). Stored in Postgres
    (`upload_blob`, 039): the task's disk doesn't survive a deploy."""
    assert ctx.team_id
    data = await request.body()
    if len(data) > MAX_DECK_BYTES:
        raise HTTPException(413, "El deck pesa más de 20 MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "Subí el deck en PDF.")
    path = f"{ctx.team_id}/deck-{uuid.uuid4().hex[:8]}.pdf"
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await uploads.save(conn, ctx.team_id, path, data)
        v = await company.save_workspace(conn, ctx.team_id, None, path)
    return {"version": v}


DECK_LOST_ES = "No encontramos el archivo del deck. Volvé a subirlo."


async def _deck(request: Request, ctx: Ctx, team_id: str) -> Response:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        ws = await company.workspace(conn, team_id)
        if not ws.get("deck_path"):
            raise HTTPException(404, "Todavía no hay deck.")
        data = await uploads.load(conn, ws["deck_path"], request.app.state.settings.upload_dir)
    if data is None:  # stored on a task's disk before 039 and lost in a deploy
        raise HTTPException(404, DECK_LOST_ES)
    return Response(data, media_type=uploads.PDF)


@router.get("/workspace/deck")
async def my_deck(ctx: TeamCtx, request: Request) -> Response:
    assert ctx.team_id
    return await _deck(request, ctx, ctx.team_id)


# ---- jury reads (FR-20) ----


@router.get("/jury/teams/{team_id}/company")
async def team_company(team_id: str, ctx: Staff, request: Request) -> dict[str, Any]:
    now = request.app.state.clock()
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        ws = await company.workspace(conn, team_id)
        ws.pop("deck_path", None)
        case_items = await cases.list_cases(
            conn, team_id, now, rulings="staff" if ctx.role != "mentor" else "hide"
        )
        result = {
            "cases": case_items,
            "form": await company.current_form(conn, team_id),
            "versions": await company.form_versions(conn, team_id),
            "launches": await company.launches(conn, team_id),
            "cash": await company.cash_report(conn, team_id),
            "hypotheses": await company.hypotheses(conn, team_id),
            "retros": await company.retros(conn, team_id),
            "workspace": ws,
        }
    # FR-07: staff see the wording the team saw (cache only), never a paid call
    await wording.apply(
        request.app.state.pool,
        request.app.state.gateway,
        case_items,
        enabled=request.app.state.settings.case_wording_llm,
        cache_only=True,
    )
    return result


@router.post("/jury/case-resolutions/{resolution_id}/ruling", status_code=201)
async def rule_resolution(
    resolution_id: str, body: cases.CaseRulingIn, ctx: Publisher, request: Request
) -> dict[str, Any]:
    """A human juror or organizer rules on a case resolution (FR-10, ADR-0004). Append-only."""
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            team_id, row = await cases.rule(conn, resolution_id, body, ctx.actor_id)
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, team_id, kind, input, output_ref)"
                " values (%s, %s, %s, 'case_ruling', %s, %s)",
                (ctx.role, ctx.actor_id, team_id, body.model_dump_json(), row["id"]),
            )
    except cases.CaseNotFound as e:
        raise HTTPException(404, "Esa resolución no existe.") from e
    return row


@router.get("/jury/teams/{team_id}/case-rulings")
async def team_case_rulings(
    team_id: str, ctx: Publisher, request: Request
) -> dict[str, list[dict[str, Any]]]:
    """Rulings per resolution id, oldest first (FR-10)."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await cases.rulings_for(conn, team_id, staff=True)


@router.get("/jury/teams/{team_id}/decisions")
async def team_decisions(team_id: str, ctx: Staff, request: Request) -> list[dict[str, Any]]:
    """The team's decision log, oldest first, for the decision tree (FR-16, FR-20). Read-only."""
    return await list_decisions(request.app.state.pool, ctx, team_id)


CASE_ASSESSMENT_OFF = f"{AI_PAUSED_NOTE} Sugerencia no disponible: decidí con la evidencia."
CASE_ASSESSMENT_PENDING = (
    "La sugerencia de la IA se está generando. Volvé a abrir el caso en un minuto para verla."
)


@router.get("/jury/case-resolutions/{resolution_id}/assessment")
async def resolution_assessment(
    resolution_id: str, ctx: Publisher, request: Request
) -> dict[str, Any] | None:
    """AI suggestion for a resolution, or null (FR-09). Jurors and organizers only, never teams.
    A resolution without one (the call was throttled, #183) gets one more try in the background."""
    app = request.app
    async with scoped_tx(app.state.pool, ctx) as conn:
        found = await latest_assessment(conn, resolution_id)
        exists = found is not None or bool(
            await (
                await conn.execute(
                    "select 1 from case_resolution where id::text = %s", (resolution_id,)
                )
            ).fetchone()
        )
    if found is None and not await app.state.gateway.agent_enabled():
        # the jury rules without it; the web shows the note instead of an empty card (#162)
        return {"available": False, "note": CASE_ASSESSMENT_OFF}
    if found is None and exists and backfill(app.state.pool, app.state.gateway, resolution_id):
        return {"available": False, "note": CASE_ASSESSMENT_PENDING}
    return found


@router.get("/jury/teams/{team_id}/deck")
async def team_deck(team_id: str, ctx: Staff, request: Request) -> Response:
    return await _deck(request, ctx, team_id)


# ---- organizer (FR-01, FR-03, FR-21) ----


@router.get("/organizer/cases")
async def organizer_cases(ctx: Publisher, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        library = await (
            await conn.execute(
                "select distinct on (id) id, version, source, title_es, category, required,"
                " trigger, targets, published_by from case_def order by id, version desc"
            )
        ).fetchall()
        fired = await (
            await conn.execute(
                "select i.team_id, i.case_id, i.fired_at, i.shown_at, i.due_at, i.trigger_values,"
                " exists (select 1 from case_resolution r where r.instance_id = i.id) as resolved"
                " from case_instance i order by i.fired_at"
            )
        ).fetchall()
    return {
        "library": [dict(r) for r in library],
        "fired": [
            {
                **r,
                "fired_at": r["fired_at"].isoformat(),
                "shown_at": r["shown_at"].isoformat() if r["shown_at"] else None,
                "due_at": r["due_at"].isoformat() if r["due_at"] else None,
            }
            for r in fired
        ],
    }


@router.post("/organizer/cases", status_code=201)
async def publish(body: cases.LiveCase, ctx: Publisher, request: Request) -> dict[str, str]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        id = await cases.publish_live(conn, body, ctx.actor_id, request.app.state.clock())
    return {"id": id}


@router.post("/organizer/cases/reload")
async def reload(ctx: Organizer, request: Request) -> dict[str, list[str]]:
    app = request.app
    game, changed = await cases.load_library(app.state.pool, Path(app.state.settings.cases_path))
    app.state.game = dataclasses.replace(game, schedule_default=app.state.game.schedule_default)
    return {"changed": changed}


# ---- channels catalogue (spec 003 FR-17, design §2.4, §4) ----

TeamOrStaff = Annotated[Ctx, require("team", "juror", "mentor", "organizer")]


@functools.lru_cache(maxsize=4)
def _channel_catalogue(market_path: str) -> dict[str, Any]:
    """`GET /channels` body from config/market.yaml. Pure config, so built once per path."""
    path = Path(market_path)
    market = market_config.load(path)
    cfg = channels.load(path, market)
    labels = {i.id: i.label_es for i in market.interests}
    return {
        "ads": [
            {"id": a.id, "label_es": a.label_es, "cpc_usd": a.cpc_usd, "ctr": a.ctr}
            for a in cfg.ads
        ],
        "influencers": [
            {
                "id": i.id,
                "name": i.name,
                "interest": i.interest,
                "interest_label_es": labels[i.interest],
                "followers": i.followers,
                "tier": i.tier,
                "zones": list(i.zones) if i.zones is not None else None,
                "cost_usd": cfg.influencer_cost(i),
                "est_reach": cfg.influencer_reach(i),
            }
            for i in cfg.influencers
        ],
        "events": [
            {
                "id": e.id,
                "label_es": e.label_es,
                "zone": e.zone,
                "cost_usd": e.cost_usd,
                "reach": e.reach,
            }
            for e in cfg.events
        ],
    }


@router.get("/channels")
async def list_channels(ctx: TeamOrStaff, request: Request) -> dict[str, Any]:
    """What a launch budget can buy: ads, fictitious influencers, university events."""
    return await asyncio.to_thread(_channel_catalogue, request.app.state.settings.market_path)
