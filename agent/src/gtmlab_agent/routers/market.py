"""Staff market tools: consultor's query and data-gap attributes (spec 003 FR-11, FR-12, BR-09,
design §2.2, §4 Staff). Platform router: no LLM."""

import asyncio
import json
from pathlib import Path
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.attributes import (
    Attribute,
    AttributeInputError,
    validate_by_segment,
    validate_key,
)
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona
from gtmlab_agent.engine.query import Query, QueryError, QueryResult, run_query, validate_query
from gtmlab_agent.engine_store import attribute_from_row, load_attributes, load_personas

router = APIRouter()

Consultor = Annotated[Ctx, require("organizer", "mentor")]
Organizer = Annotated[Ctx, require("organizer")]

DUPLICATE_ES = "Ya existe un atributo con esa clave. Los atributos no se editan: usá otra clave."
NO_MARKET_ES = "El mercado todavía no está cargado."


class QueryIn(BaseModel):
    zone: str | None = None
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    nse: list[str] = Field(default_factory=list, max_length=20)
    interests: list[str] = Field(default_factory=list, max_length=100)
    attributes: list[str] = Field(default_factory=list, max_length=50)

    def to_query(self) -> Query:
        return Query(
            zone=self.zone,
            age_min=self.age_min,
            age_max=self.age_max,
            nse=tuple(self.nse),
            interests=tuple(self.interests),
            attributes=tuple(self.attributes),
        )


class AttributeIn(BaseModel):
    key: str = Field(max_length=40)
    label_es: str = Field(min_length=1, max_length=200)
    prevalence: float = Field(ge=0, le=1)
    by_segment: dict[str, Any] | None = None
    source: str = Field(min_length=1, max_length=500)


def market_cfg(request: Request) -> MarketConfig:
    """config/market.yaml, parsed once per app."""
    cfg: MarketConfig | None = getattr(request.app.state, "market_cfg", None)
    if cfg is None:
        cfg = market_config.load(Path(request.app.state.settings.market_path))
        request.app.state.market_cfg = cfg
    return cfg


async def cached_personas(request: Request) -> list[Persona]:
    """Personas are immutable once loaded (design §2.1), so they are read from the DB once and
    kept on app.state. An empty table is not cached: the market may be loaded later."""
    cached: list[Persona] | None = getattr(request.app.state, "personas", None)
    if cached:
        return cached
    personas = await load_personas(request.app.state.pool)
    if personas:
        request.app.state.personas = personas
    return personas


def _public(a: Attribute) -> dict[str, Any]:
    return {
        "key": a.key,
        "label_es": a.label_es,
        "prevalence": a.prevalence,
        "by_segment": a.by_segment,
        "source": a.source,
        "added_by": a.added_by,
        "added_at": a.added_at.isoformat() if a.added_at else None,
    }


def catalog(cfg: MarketConfig) -> dict[str, Any]:
    """The ids a query accepts, with their Spanish labels, in config order."""
    return {
        "zones": [{"id": z.id} for z in cfg.zones],
        "age_bands": [{"id": b.id, "min": b.min, "max": b.max} for b in cfg.age_bands],
        "nse": [{"id": n.id, "label_es": n.label_es} for n in cfg.nse],
        "interests": [
            {"id": i.id, "label_es": i.label_es, "vertical": i.vertical} for i in cfg.interests
        ],
    }


@router.get("/organizer/market/catalog")
async def get_catalog(ctx: Consultor, request: Request) -> dict[str, Any]:
    """Read-only filter options for the staff query form (FR-11): zones, age bands, NSE levels
    and interests from config/market.yaml. Appended attributes are listed by
    `GET /organizer/market/attributes`."""
    return catalog(await asyncio.to_thread(market_cfg, request))


@router.post("/organizer/market/query")
async def query(body: QueryIn, ctx: Consultor, request: Request) -> QueryResult:
    cfg = await asyncio.to_thread(market_cfg, request)
    attrs = await load_attributes(request.app.state.pool, ctx)
    q = body.to_query()
    try:
        validate_query(q, cfg, attrs)
    except QueryError as e:
        raise HTTPException(422, str(e)) from e
    personas = await cached_personas(request)
    if not personas:
        raise HTTPException(503, NO_MARKET_ES)
    return await asyncio.to_thread(run_query, personas, q, attrs, cfg)


@router.get("/organizer/market/attributes")
async def list_attributes(ctx: Consultor, request: Request) -> list[dict[str, Any]]:
    return [_public(a) for a in await load_attributes(request.app.state.pool, ctx)]


@router.post("/organizer/market/attributes", status_code=201)
async def add_attribute(body: AttributeIn, ctx: Organizer, request: Request) -> dict[str, Any]:
    """Append-only (BR-09): an attribute is never edited; a correction is a new key."""
    cfg = await asyncio.to_thread(market_cfg, request)
    try:
        key = validate_key(body.key)
        by_segment = validate_by_segment(body.by_segment, cfg)
    except AttributeInputError as e:
        raise HTTPException(422, str(e)) from e
    try:
        async with scoped_tx(request.app.state.pool, ctx) as conn:
            row = await (
                await conn.execute(
                    "insert into market_attribute"
                    " (key, label_es, prevalence, by_segment, source, added_by)"
                    " values (%s, %s, %s, %s::jsonb, %s, %s) returning *",
                    (
                        key,
                        body.label_es,
                        body.prevalence,
                        json.dumps(by_segment),
                        body.source,
                        ctx.actor_id,
                    ),
                )
            ).fetchone()
    except psycopg.errors.UniqueViolation as e:
        raise HTTPException(409, DUPLICATE_ES) from e
    assert row
    return _public(attribute_from_row(row))


@router.get("/organizer/market/gaps")
async def gaps(ctx: Consultor, request: Request) -> list[dict[str, Any]]:
    """Encuesta questions the market can't answer, for organizers to research and append
    (FR-12, BR-09, design §2.7). Shape: `[{team_id, question, asked_at, target, filled}]`,
    newest first. `target` is the attribute key the team asked about; `filled` turns true once an
    attribute with that key exists (the row stays: surveys are append-only)."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                "select s.team_id, s.wording, s.target, s.created_at,"
                " exists (select 1 from market_attribute a where a.key = s.target) as filled"
                " from survey s where s.gap order by s.id desc"
            )
        ).fetchall()
    return [
        {
            "team_id": r["team_id"],
            "question": r["wording"],
            "asked_at": r["created_at"].isoformat(),
            "target": r["target"],
            "filled": r["filled"],
        }
        for r in rows
    ]
