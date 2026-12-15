"""Shared engine types (spec 003 design §2.3–2.5, §3).

`ClassifiedForm` is the only input the engine takes about a team's product: the classifier
(design §3) produces it from the Lab canvas, the engine never reads free text.
"""

from dataclasses import dataclass, field
from typing import Literal

Innovation = Literal["low", "mid", "high"]
MarketKind = Literal["b2c", "b2b", "unclear"]


@dataclass(frozen=True)
class ClassifiedForm:
    """Closed-category view of a canvas. Produced by `classify`, consumed by the engine."""

    vertical: str | None
    interests: frozenset[str]  # interest ids inside `vertical` (config/market.yaml)
    target_age_min: int
    target_age_max: int
    nse: frozenset[str]  # NSE ids the product targets; empty = no NSE targeting
    innovation: Innovation
    market: MarketKind
    price_usd: float
    pricing_model: str  # as written in the canvas (e.g. "suscripción mensual"); free label
    zones: frozenset[str]  # zones the team sells in; a persona elsewhere is never reached
    injection_suspected: bool = False
    input_hash: str = ""  # hash of the canvas fields that produced it (cache key)


@dataclass(frozen=True)
class Reason:
    code: str  # low_affinity | price_vs_income | age_mismatch | late_adopter | not_reached
    label_es: str


@dataclass(frozen=True)
class Affinity:
    score: float  # 0–100
    reasons: tuple[Reason, ...] = field(default_factory=tuple)
