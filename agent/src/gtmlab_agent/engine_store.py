"""DB adapter for the market engine (spec 003 design §1, §2.1). The engine itself stays pure."""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.engine.attributes import Attribute
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.events import MarketEvent
from gtmlab_agent.engine.market import Persona, dataset_hash, generate, persona_record

log = logging.getLogger(__name__)

SYSTEM = Ctx(role="system", team_id=None, actor_id="engine")
LOCK = "market:load"

# COPY FROM is not allowed on tables under row-level security, so the whole market goes in as
# one INSERT from a JSON array (about 0.2 s for 10,000 rows, generation included).
INSERT_PERSONAS = """
insert into persona (id, zone, age, nse, budget_usd, adopter, interests, channels)
select id, zone, age, nse, budget_usd, adopter, interests, channels
from jsonb_to_recordset(%s::jsonb) as x(id text, zone text, age int, nse text,
  budget_usd numeric, adopter text, interests text[], channels text[])
"""


@dataclass(frozen=True)
class MarketVersion:
    seed: int
    config_hash: str
    n: int
    dataset_hash: str
    loaded_at: datetime
    loaded: bool  # True when this call wrote the personas


async def _latest(pool: Pool) -> MarketVersion | None:
    async with scoped_tx(pool, SYSTEM) as conn:
        row = await (
            await conn.execute(
                "select seed, config_hash, n, dataset_hash, loaded_at from market_version"
                " order by id desc limit 1"
            )
        ).fetchone()
    return MarketVersion(**row, loaded=False) if row else None


async def ensure_market(pool: Pool, cfg: MarketConfig) -> MarketVersion:
    """Load the personas once (boot or `make market`), recording seed and hashes (NFR-02).

    Idempotent: when a market is already loaded it is returned untouched, even if the config
    changed since (personas are immutable; a changed config is only logged).
    """
    current = await _latest(pool)
    if current is None:
        personas = await asyncio.to_thread(generate, cfg, cfg.seed, cfg.n)
        digest = dataset_hash(personas)
        payload = json.dumps([persona_record(p) for p in personas], ensure_ascii=False)
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute("select pg_advisory_xact_lock(hashtext(%s))", (LOCK,))
            row = await (await conn.execute("select 1 from market_version limit 1")).fetchone()
            if row is None:  # nobody loaded it while we generated
                await conn.execute(INSERT_PERSONAS, (payload,))
                row = await (
                    await conn.execute(
                        "insert into market_version (seed, config_hash, n, dataset_hash)"
                        " values (%s, %s, %s, %s)"
                        " returning seed, config_hash, n, dataset_hash, loaded_at",
                        (cfg.seed, cfg.config_hash, cfg.n, digest),
                    )
                ).fetchone()
                assert row is not None
                log.info("market loaded: %s personas, dataset %s", cfg.n, digest[:12])
                return MarketVersion(**row, loaded=True)
        current = await _latest(pool)
        assert current is not None
    if (current.config_hash, current.seed, current.n) != (cfg.config_hash, cfg.seed, cfg.n):
        log.warning(
            "market.yaml changed since the market was loaded (%s); personas are immutable,"
            " keeping dataset %s",
            current.config_hash[:12],
            current.dataset_hash[:12],
        )
    return current


async def load_personas(pool: Pool) -> list[Persona]:
    """The loaded market, in id order."""
    async with scoped_tx(pool, SYSTEM) as conn:
        rows = await (await conn.execute("select * from persona order by id")).fetchall()
    return [
        Persona(
            id=r["id"],
            zone=r["zone"],
            age=r["age"],
            nse=r["nse"],
            budget_usd=float(r["budget_usd"]),
            adopter=r["adopter"],
            interests=frozenset(r["interests"]),
            channels=frozenset(r["channels"]),
        )
        for r in rows
    ]


def attribute_from_row(row: dict[str, Any]) -> Attribute:
    return Attribute(
        key=row["key"],
        label_es=row["label_es"],
        prevalence=float(row["prevalence"]),
        by_segment=row["by_segment"] or {},
        source=row["source"],
        added_by=row["added_by"],
        added_at=row["added_at"],
    )


async def load_attributes(pool: Pool, ctx: Ctx) -> list[Attribute]:
    """Appended market attributes (FR-12, BR-09), in insertion order. Read fresh every time:
    organizers add them mid-event."""
    async with scoped_tx(pool, ctx) as conn:
        rows = await (await conn.execute("select * from market_attribute order by id")).fetchall()
    return [attribute_from_row(r) for r in rows]


def event_from_row(row: dict[str, Any]) -> MarketEvent:
    """A `market_event` row (020) as the pure engine type (design §2.6)."""
    return MarketEvent(
        id=row["id"],
        kind=row["kind"],
        params=row["params"] or {},
        headline_es=row["headline_es"],
        body_es=row["body_es"],
        published_by=row["published_by"],
        published_at=row["published_at"],
        withdraws=row["withdraws"],
    )
