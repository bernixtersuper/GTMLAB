"""Appended market attributes (spec 003 design §2.2, FR-12, BR-09). Pure: no I/O.

Values are never stored. A persona has an attribute when its stable hash falls under the
prevalence that applies to it, so the same persona gets the same value forever and the persona
table is never rewritten.

`by_segment` holds optional per-segment prevalences, `{"zone": {id: p}, "age_band": {id: p},
"nse": {id: p}}`. When several match a persona, the most specific one wins, in the order
zone > age_band > nse; with no match the overall `prevalence` applies.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from gtmlab_agent.engine.config import AgeBand, MarketConfig
from gtmlab_agent.engine.market import Persona, hash01

__all__ = [
    "PRECEDENCE",
    "Attribute",
    "AttributeInputError",
    "active_at",
    "band_id",
    "has_attr",
    "prevalence_for",
    "validate_by_segment",
    "validate_key",
]

PRECEDENCE = ("zone", "age_band", "nse")  # most specific first
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


class AttributeInputError(ValueError):
    pass


@dataclass(frozen=True)
class Attribute:
    key: str
    label_es: str
    prevalence: float
    by_segment: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    source: str = ""
    added_by: str | None = None
    added_at: datetime | None = None


def band_id(age: int, age_bands: Sequence[AgeBand]) -> str | None:
    for b in age_bands:
        if b.min <= age <= b.max:
            return b.id
    return None


def prevalence_for(persona: Persona, attr: Attribute, age_bands: Sequence[AgeBand]) -> float:
    """The prevalence that applies to `persona`: the first matching override in PRECEDENCE order,
    else the attribute's overall prevalence."""
    segment_of = {
        "zone": persona.zone,
        "age_band": band_id(persona.age, age_bands),
        "nse": persona.nse,
    }
    for dim in PRECEDENCE:
        overrides = attr.by_segment.get(dim) or {}
        value = segment_of[dim]
        if value is not None and value in overrides:
            return float(overrides[value])
    return attr.prevalence


def has_attr(persona: Persona, attr: Attribute, age_bands: Sequence[AgeBand]) -> bool:
    """Deterministic: same persona and attribute key give the same answer, always (BR-09)."""
    return hash01(persona.id, "attr", attr.key) < prevalence_for(persona, attr, age_bands)


def active_at(attrs: Iterable[Attribute], t: datetime) -> list[Attribute]:
    """Attributes that existed at `t`. A launch reads only these, so a later append never changes
    a launch that already ran (BR-09)."""
    return [a for a in attrs if a.added_at is not None and a.added_at <= t]


def validate_key(key: str) -> str:
    if not KEY_RE.fullmatch(key):
        raise AttributeInputError(
            "La clave tiene que ser un slug: minúsculas, números y guion bajo, empezando con"
            " una letra (2 a 40 caracteres)."
        )
    return key


def _check_prob(what: str, v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise AttributeInputError(f"{what}: la prevalencia tiene que ser un número entre 0 y 1.")
    f = float(v)
    if not 0 <= f <= 1:
        raise AttributeInputError(f"{what}: la prevalencia tiene que estar entre 0 y 1.")
    return f


def validate_by_segment(raw: Mapping[str, Any] | None, cfg: MarketConfig) -> dict[str, Any]:
    """Checks dimensions and segment ids against config/market.yaml; returns a clean copy."""
    if not raw:
        return {}
    known = {
        "zone": [z.id for z in cfg.zones],
        "age_band": [b.id for b in cfg.age_bands],
        "nse": [n.id for n in cfg.nse],
    }
    out: dict[str, dict[str, float]] = {}
    for dim, overrides in raw.items():
        if dim not in known:
            raise AttributeInputError(
                f"No conocemos el segmento «{dim}». Usá zone, age_band o nse."
            )
        if not isinstance(overrides, Mapping):
            raise AttributeInputError(f"{dim}: tiene que ser un mapa de id a prevalencia.")
        clean: dict[str, float] = {}
        for sid, p in overrides.items():
            if sid not in known[dim]:
                raise AttributeInputError(
                    f"{dim}: «{sid}» no existe. Valores posibles: {', '.join(known[dim])}."
                )
            clean[sid] = _check_prob(f"{dim} {sid}", p)
        if clean:
            out[dim] = clean
    return out
