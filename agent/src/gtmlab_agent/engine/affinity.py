"""Affinity: how much a persona wants a classified product, 0–100 (spec 003 design §2.3, FR-17).

Pure and deterministic (NFR-02, ADR-0001): no I/O, no randomness, no LLM. The score is a sum of
config points (`affinity:` in config/market.yaml) clamped to 0–100:

    base + interest + age fit + price vs effective budget + adopter × innovation + NSE targeting
    + B2B

Every component that pulls the score down adds a `Reason`, except NSE targeting, which is a small
nudge with no reason code of its own. B2B (the classifier says the canvas sells to companies) is
a large penalty with the `low_affinity` reason: a consumer doesn't buy a product made for a
company (consigna, BR-07). Zone is not part of the score: a persona outside the
canvas zones is never reached (`reachable`), whatever its affinity.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from gtmlab_agent.engine.market import Persona
from gtmlab_agent.engine.types import Affinity, ClassifiedForm, Reason

__all__ = [
    "BUY_THRESHOLD",
    "REASONS",
    "REFERRAL_THRESHOLD",
    "AffinityConfig",
    "AffinityConfigError",
    "affinity",
    "buys",
    "count_reasons",
    "load_affinity_config",
    "parse_affinity_config",
    "reachable",
    "refers",
]

BUY_THRESHOLD = 70  # roadmap C3: a reached persona buys from 70
REFERRAL_THRESHOLD = 90  # roadmap C3: a buyer from 90 refers two more

REASONS: dict[str, Reason] = {
    r.code: r
    for r in (
        Reason("low_affinity", "No le interesa lo que ofrecés"),
        Reason("age_mismatch", "No está en la edad a la que apuntás"),
        Reason("price_vs_income", "El precio pesa sobre su presupuesto"),
        Reason("late_adopter", "Prefiere esperar a que otros lo prueben"),
    )
}

INNOVATION_LEVELS = ("low", "mid", "high")


class AffinityConfigError(ValueError):
    pass


def _default_innovation() -> dict[str, dict[str, float]]:
    return {
        "high": {
            "innovator": 8,
            "early_adopter": 6,
            "early_majority": 0,
            "late_majority": -8,
            "laggard": -15,
        },
        "mid": {
            "innovator": 4,
            "early_adopter": 3,
            "early_majority": 0,
            "late_majority": -3,
            "laggard": -6,
        },
        "low": {},
    }


@dataclass(frozen=True)
class AffinityConfig:
    """Points per component. Defaults equal the `affinity:` section shipped in market.yaml."""

    base: float = 30
    interest_one: float = 45  # persona has one of the product's interests
    interest_two_or_more: float = 52
    age_inside: float = 5  # inside [target_age_min, target_age_max], bounds inclusive
    age_per_year_outside: float = 2  # penalty per year of distance to the range
    age_max_penalty: float = 25
    # (price / effective budget, points), ratios ascending from 0, linear in between, flat
    # after the last point. Price 0 is ratio 0, so a free product is never penalised.
    price_curve: tuple[tuple[float, float], ...] = (
        (0.0, 5),
        (0.10, 5),
        (0.30, -5),
        (0.60, -20),
        (1.00, -35),
    )
    # innovation level -> adopter id -> points; an adopter not listed scores 0
    innovation: dict[str, dict[str, float]] = field(default_factory=_default_innovation)
    nse_mismatch: float = -8  # cf.nse non-empty and the persona's NSE not in it
    b2b: float = -45  # cf.market == "b2b": personas are consumers (NFR-04 calibration)
    buy_threshold: float = BUY_THRESHOLD
    referral_threshold: float = REFERRAL_THRESHOLD


_KEYS = {
    "base",
    "interest",
    "age",
    "price_curve",
    "innovation",
    "nse_mismatch",
    "b2b",
    "buy_threshold",
    "referral_threshold",
}


def _num(what: str, v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise AffinityConfigError(f"affinity.{what}: expected a number, got {v!r}")
    return float(v)


def _section(doc: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    v = doc.get(name, {})
    if not isinstance(v, Mapping):
        raise AffinityConfigError(f"affinity.{name}: expected a mapping")
    return v


def parse_affinity_config(doc: Mapping[str, Any]) -> AffinityConfig:
    """`AffinityConfig` from the whole market.yaml document; a missing section means defaults."""
    raw = doc.get("affinity") or {}
    if not isinstance(raw, Mapping):
        raise AffinityConfigError("affinity: expected a mapping")
    unknown = set(raw) - _KEYS
    if unknown:
        raise AffinityConfigError(f"affinity: unknown keys {sorted(unknown)}")
    d = AffinityConfig()
    interest, age = _section(raw, "interest"), _section(raw, "age")

    curve = d.price_curve
    if "price_curve" in raw:
        pts = raw["price_curve"]
        if not isinstance(pts, list) or not pts:
            raise AffinityConfigError("affinity.price_curve: expected a non-empty list")
        parsed: list[tuple[float, float]] = []
        for p in pts:
            if not isinstance(p, list | tuple) or len(p) != 2:
                raise AffinityConfigError(f"affinity.price_curve: bad point {p!r}")
            parsed.append((_num("price_curve", p[0]), _num("price_curve", p[1])))
        curve = tuple(parsed)
    if curve[0][0] != 0:
        raise AffinityConfigError("affinity.price_curve: must start at ratio 0")
    if curve[0][1] < 0:
        raise AffinityConfigError("affinity.price_curve: a free product can't be penalised")
    if any(b[0] <= a[0] for a, b in zip(curve, curve[1:], strict=False)):
        raise AffinityConfigError("affinity.price_curve: ratios must be strictly ascending")

    innovation = d.innovation
    if "innovation" in raw:
        levels = _section(raw, "innovation")
        bad = set(levels) - set(INNOVATION_LEVELS)
        if bad:
            raise AffinityConfigError(f"affinity.innovation: unknown levels {sorted(bad)}")
        innovation = {
            lvl: {
                str(k): _num(f"innovation.{lvl}", v)
                for k, v in (_section(levels, lvl) if lvl in levels else {}).items()
            }
            for lvl in INNOVATION_LEVELS
        }

    def pick(src: Mapping[str, Any], key: str, default: float, what: str) -> float:
        return _num(what, src[key]) if key in src else default

    cfg = AffinityConfig(
        base=pick(raw, "base", d.base, "base"),
        interest_one=pick(interest, "one", d.interest_one, "interest.one"),
        interest_two_or_more=pick(
            interest, "two_or_more", d.interest_two_or_more, "interest.two_or_more"
        ),
        age_inside=pick(age, "inside", d.age_inside, "age.inside"),
        age_per_year_outside=pick(
            age, "per_year_outside", d.age_per_year_outside, "age.per_year_outside"
        ),
        age_max_penalty=pick(age, "max_penalty", d.age_max_penalty, "age.max_penalty"),
        price_curve=curve,
        innovation=innovation,
        nse_mismatch=pick(raw, "nse_mismatch", d.nse_mismatch, "nse_mismatch"),
        b2b=pick(raw, "b2b", d.b2b, "b2b"),
        buy_threshold=pick(raw, "buy_threshold", d.buy_threshold, "buy_threshold"),
        referral_threshold=pick(
            raw, "referral_threshold", d.referral_threshold, "referral_threshold"
        ),
    )
    if not 0 <= cfg.buy_threshold <= cfg.referral_threshold <= 100:
        raise AffinityConfigError("affinity: need 0 <= buy_threshold <= referral_threshold <= 100")
    return cfg


def load_affinity_config(path: Path) -> AffinityConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise AffinityConfigError(f"{path}: not a mapping")
    return parse_affinity_config(doc)


def _price_points(ratio: float, curve: tuple[tuple[float, float], ...]) -> float:
    if ratio >= curve[-1][0]:
        return curve[-1][1]
    for (x0, y0), (x1, y1) in zip(curve, curve[1:], strict=False):
        if ratio <= x1:
            return y0 + (y1 - y0) * (ratio - x0) / (x1 - x0)
    return curve[-1][1]  # pragma: no cover - unreachable, the loop covers [0, last)


def affinity(
    persona: Persona,
    cf: ClassifiedForm,
    *,
    budget_factor: float = 1.0,
    cfg: AffinityConfig,
) -> Affinity:
    """Score 0–100 plus the reasons that pulled it down, in component order.

    `budget_factor` scales the persona's budget (broadcast market events, design §2.6); the
    caller multiplies the factors of every event in force.
    """
    reasons: list[Reason] = []
    score = cfg.base

    matches = len(persona.interests & cf.interests)
    if matches == 0:
        reasons.append(REASONS["low_affinity"])
    else:
        score += cfg.interest_one if matches == 1 else cfg.interest_two_or_more

    lo, hi = cf.target_age_min, cf.target_age_max
    distance = max(lo - persona.age, persona.age - hi, 0)
    if distance == 0:
        score += cfg.age_inside
    else:
        score -= min(cfg.age_max_penalty, distance * cfg.age_per_year_outside)
        reasons.append(REASONS["age_mismatch"])

    if cf.price_usd <= 0:
        ratio = 0.0
    else:
        budget = persona.budget_usd * budget_factor
        ratio = cf.price_usd / budget if budget > 0 else float("inf")
    price = _price_points(ratio, cfg.price_curve)
    score += price
    if price < 0:
        reasons.append(REASONS["price_vs_income"])

    adopter = cfg.innovation.get(cf.innovation, {}).get(persona.adopter, 0.0)
    score += adopter
    if adopter < 0:
        reasons.append(REASONS["late_adopter"])

    if cf.nse and persona.nse not in cf.nse:
        score += cfg.nse_mismatch

    if cf.market == "b2b" and cfg.b2b < 0:
        score += cfg.b2b
        if REASONS["low_affinity"] not in reasons:
            reasons.append(REASONS["low_affinity"])

    return Affinity(score=round(min(100.0, max(0.0, score)), 2), reasons=tuple(reasons))


def reachable(persona: Persona, cf: ClassifiedForm) -> bool:
    """A persona outside the zones the team sells in is never reached (design §2.3)."""
    return persona.zone in cf.zones


def buys(score: float, cfg: AffinityConfig | None = None) -> bool:
    return score >= (cfg.buy_threshold if cfg else BUY_THRESHOLD)


def refers(score: float, cfg: AffinityConfig | None = None) -> bool:
    return score >= (cfg.referral_threshold if cfg else REFERRAL_THRESHOLD)


def count_reasons(results: Iterable[Affinity]) -> dict[str, int]:
    """Reason code -> how many personas it applies to, most common first (ties: first seen)."""
    return dict(Counter(r.code for a in results for r in a.reasons).most_common())
