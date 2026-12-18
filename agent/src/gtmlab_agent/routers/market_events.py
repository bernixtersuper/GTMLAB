"""Diario de la noche: broadcast market events (spec 003 FR-14, BR-11, design §2.6, §4
`/organizer/market/events`). Platform router: no LLM.

Publishing writes the event and a live case for every team (002 `case_def` source `live`,
`targets` null) in one transaction. Withdrawing appends a withdrawal event and its own news case;
nothing is updated or deleted. Launches and encuestas read the factor through
`launches.budget_factor`.
"""

import json
from typing import Annotated, Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import engine_store
from gtmlab_agent.auth import require
from gtmlab_agent.cases import service as cases
from gtmlab_agent.company import Conn
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine.events import (
    FACTOR_MAX,
    FACTOR_MIN,
    MarketEvent,
    budget_factor_at,
    pct_change_es,
)

router = APIRouter()

Viewer = Annotated[Ctx, require("organizer", "mentor")]
Organizer = Annotated[Ctx, require("organizer")]

NOT_FOUND_ES = "No encontramos esa noticia."
ALREADY_ES = "Esa noticia ya se retiró."
IS_WITHDRAWAL_ES = "Eso ya es un retiro; no se puede retirar."
CLASH_ES = "Se publicó otra noticia con el mismo título recién. Esperá un segundo y probá de nuevo."

COLUMNS = (
    "e.id, e.kind, e.params, e.headline_es, e.body_es, e.published_by, e.published_at,"
    " e.withdraws, e.case_id, w.id as withdrawn_by"
)


class BudgetShift(BaseModel):
    factor: float = Field(ge=FACTOR_MIN, le=FACTOR_MAX)


class EventIn(BaseModel):
    kind: Literal["budget_shift"]
    params: BudgetShift
    headline_es: str = Field(min_length=3, max_length=200)
    body_es: str = Field(default="", max_length=3000)


def _public(row: dict[str, Any]) -> dict[str, Any]:
    """A withdrawal carries no factor: the engine ignores the inverse stored in the log (#170)."""
    params = {} if row["withdraws"] is not None else row["params"]
    return {**row, "params": params, "published_at": row["published_at"].isoformat()}


def _factor_es(factor: float) -> str:
    """'× 0,765', '× 0,90', '× 1,00': two decimals at least, three at most, decimal comma."""
    n = f"{factor:.3f}".rstrip("0")
    n = n + "0" * (2 - len(n.split(".")[1]))
    return "× " + n.replace(".", ",")


async def _factor_in_force(conn: Conn, at: Any, withdrawing: int | None = None) -> float:
    """The engine's factor at `at` (`budget_factor_at`); with `withdrawing`, as it will be once
    that event is withdrawn."""
    rows = await (await conn.execute("select * from market_event")).fetchall()
    evs = [engine_store.event_from_row(r) for r in rows]
    if withdrawing is not None:
        last = max((e.id for e in evs), default=0) + 1
        evs.append(MarketEvent(last, "budget_shift", {}, "", "", "", at, withdraws=withdrawing))
    return budget_factor_at(evs, at)


def _narrative(body_es: str, factor: float) -> str:
    impact = (
        f"El presupuesto de los consumidores {pct_change_es(factor)}."
        " Impacta en tus próximos lanzamientos y encuestas, no en los que ya corriste."
    )
    return f"{body_es.strip()}\n\n{impact}" if body_es.strip() else impact


async def _one(conn: Conn, id: int) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            f"select {COLUMNS} from market_event e"
            " left join market_event w on w.withdraws = e.id where e.id = %s",
            (id,),
        )
    ).fetchone()


async def _insert(
    conn: Conn,
    ctx: Ctx,
    request: Request,
    *,
    factor: float,
    headline_es: str,
    body_es: str,
    narrative_es: str,
    withdraws: int | None = None,
) -> dict[str, Any]:
    now = request.app.state.clock()
    case = cases.LiveCase(
        title_es=headline_es, narrative_es=narrative_es, category="mercado", required=False
    )
    case_id = await cases.publish_live(conn, case, ctx.actor_id, now, due="next_launch_close")
    row = await (
        await conn.execute(
            "insert into market_event (kind, params, headline_es, body_es, published_by,"
            " published_at, withdraws, case_id) values ('budget_shift', %s::jsonb, %s, %s, %s, %s, %s, %s)"
            " returning id",
            (
                json.dumps({"factor": factor}),
                headline_es,
                body_es,
                ctx.actor_id,
                now,
                withdraws,
                case_id,
            ),
        )
    ).fetchone()
    assert row is not None
    out = await _one(conn, row["id"])
    assert out is not None
    return _public(out)


@router.get("/organizer/market/events")
async def list_events(ctx: Viewer, request: Request) -> list[dict[str, Any]]:
    """Every event and withdrawal, newest first, with who published it and when (BR-11).
    `withdrawn_by` is the id of the withdrawal that cancelled the event, or null."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                f"select {COLUMNS} from market_event e"
                " left join market_event w on w.withdraws = e.id order by e.id desc"
            )
        ).fetchall()
    return [_public(r) for r in rows]


@router.get("/organizer/market/budget-factor")
async def budget_factor_now(ctx: Viewer, request: Request) -> dict[str, float]:
    """The consumer budget factor in force right now, from the engine's `budget_factor_at`."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return {"factor": await _factor_in_force(conn, request.app.state.clock())}


@router.post("/organizer/market/events", status_code=201)
async def publish(body: EventIn, ctx: Organizer, request: Request) -> dict[str, Any]:
    """Publish a budget shift for every team plus its news case (FR-14). Applies to launches and
    encuestas that run from now on."""
    f = body.params.factor
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            return await _insert(
                conn,
                ctx,
                request,
                factor=f,
                headline_es=body.headline_es.strip(),
                body_es=body.body_es.strip(),
                narrative_es=_narrative(body.body_es, f),
            )
    except psycopg.errors.UniqueViolation as e:  # same headline, same second: same case id
        raise HTTPException(409, CLASH_ES) from e


@router.post("/organizer/market/events/{event_id}/withdraw", status_code=201)
async def withdraw(event_id: int, ctx: Organizer, request: Request) -> dict[str, Any]:
    """Append a withdrawal (no deletes). It carries the inverse factor for the log; the engine
    drops the withdrawn event from then on (engine/events.py). Teams get a news case."""
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            target = await _one(conn, event_id)
            if target is None:
                raise HTTPException(404, NOT_FOUND_ES)
            if target["withdraws"] is not None:
                raise HTTPException(409, IS_WITHDRAWAL_ES)
            if target["withdrawn_by"] is not None:
                raise HTTPException(409, ALREADY_ES)
            f = float(target["params"]["factor"])
            after = await _factor_in_force(conn, request.app.state.clock(), withdrawing=event_id)
            narrative = (
                f"Se retira la noticia «{target['headline_es']}». Con las noticias que siguen"
                f" vigentes, el presupuesto de los consumidores queda en {_factor_es(after)}."
                " Impacta en tus próximos lanzamientos y encuestas, no en los que ya corriste."
            )
            return await _insert(
                conn,
                ctx,
                request,
                factor=1 / f,
                headline_es=f"Se retira: {target['headline_es']}"[:200],
                body_es="",
                narrative_es=narrative,
                withdraws=event_id,
            )
    except psycopg.errors.UniqueViolation as e:  # the partial unique index: withdrawn already
        raise HTTPException(409, ALREADY_ES) from e
