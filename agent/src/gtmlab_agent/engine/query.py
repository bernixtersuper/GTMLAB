"""Consultor's market query (spec 003 design §4 Staff, FR-11). Pure: no I/O.

Filters combine with AND. Inside a filter: `nse` and `interests` match any of the listed ids,
`attributes` must all hold. Breakdowns list every zone, age band and NSE level of the config, in
config order, zeros included, so the shape never depends on the result.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TypedDict

from gtmlab_agent.engine.attributes import Attribute, band_id, has_attr
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona

__all__ = ["Query", "QueryError", "QueryResult", "run_query", "validate_query"]


class QueryError(ValueError):
    pass


@dataclass(frozen=True)
class Query:
    zone: str | None = None
    age_min: int | None = None
    age_max: int | None = None
    nse: Sequence[str] = field(default_factory=tuple)  # any of
    interests: Sequence[str] = field(default_factory=tuple)  # any of
    attributes: Sequence[str] = field(default_factory=tuple)  # all of, by key


class QueryResult(TypedDict):
    count: int
    total: int
    by_zone: dict[str, int]
    by_age: dict[str, int]  # age band id -> count
    by_nse: dict[str, int]


def _unknown(what: str, given: Iterable[str], known: Iterable[str]) -> None:
    missing = [g for g in given if g not in set(known)]
    if missing:
        raise QueryError(f"No conocemos {what}: {', '.join(missing)}.")


def validate_query(q: Query, cfg: MarketConfig, attrs: Iterable[Attribute]) -> None:
    """Every id must exist in config/market.yaml (or as an appended attribute)."""
    if q.zone is not None:
        _unknown("la zona", [q.zone], (z.id for z in cfg.zones))
    _unknown("el nivel socioeconómico", q.nse, (n.id for n in cfg.nse))
    _unknown("el interés", q.interests, (i.id for i in cfg.interests))
    _unknown("el atributo", q.attributes, (a.key for a in attrs))
    if q.age_min is not None and q.age_max is not None and q.age_min > q.age_max:
        raise QueryError("La edad mínima no puede ser mayor que la máxima.")


def run_query(
    personas: Sequence[Persona], q: Query, attrs: Iterable[Attribute], cfg: MarketConfig
) -> QueryResult:
    """Count the personas matching `q`, with breakdowns. Assumes `validate_query` passed."""
    by_key = {a.key: a for a in attrs}
    wanted = [by_key[k] for k in q.attributes]
    nse, interests = frozenset(q.nse), frozenset(q.interests)
    bands = cfg.age_bands
    by_zone = {z.id: 0 for z in cfg.zones}
    by_age = {b.id: 0 for b in bands}
    by_nse = {n.id: 0 for n in cfg.nse}
    count = 0
    for p in personas:
        if q.zone is not None and p.zone != q.zone:
            continue
        if q.age_min is not None and p.age < q.age_min:
            continue
        if q.age_max is not None and p.age > q.age_max:
            continue
        if nse and p.nse not in nse:
            continue
        if interests and not (p.interests & interests):
            continue
        if not all(has_attr(p, a, bands) for a in wanted):
            continue
        count += 1
        by_zone[p.zone] = by_zone.get(p.zone, 0) + 1
        b = band_id(p.age, bands)
        if b is not None:
            by_age[b] += 1
        by_nse[p.nse] = by_nse.get(p.nse, 0) + 1
    return {
        "count": count,
        "total": len(personas),
        "by_zone": by_zone,
        "by_age": by_age,
        "by_nse": by_nse,
    }
