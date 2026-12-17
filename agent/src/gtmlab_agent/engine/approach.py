"""Influencer approach: fit, reply and price (spec 002 FR-14, BR-05, BR-06, NFR-03). Pure: no I/O.

The team picks an approach and optionally writes a pitch. The pitch is classified by keywords into
one closed category; its text never reaches the reply. The reply comes from fit alone (ADR-0001):

    fit = weights.interest × (the influencer's interest is one of the team's)
        + weights.zone     × (the influencer's community overlaps the team's zones)
        + the pitch category's bonus

`fit >= accept_at` accepts at the approach's price, `fit >= counter_at` counters with the
`counter_to` approach at its own price, anything lower declines. Price is the published formula
(`ChannelConfig.influencer_cost`) times the approach's `price_factor`, so no reply offers a price
the formula doesn't. Same canvas, influencer, approach and pitch category give the same reply.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import yaml

from gtmlab_agent.classify import Keywords, normalize
from gtmlab_agent.engine.channels import ChannelConfig, Influencer
from gtmlab_agent.engine.types import ClassifiedForm

__all__ = [
    "Approach",
    "ApproachConfig",
    "ApproachConfigError",
    "ApproachError",
    "Reply",
    "classify_pitch",
    "decide",
    "fit",
    "load",
    "parse",
    "price",
    "template_es",
    "usd_es",
]

SECTION = "influencer_approach"
NO_PITCH = "none"
Decision = Literal["accept", "counter", "decline"]


class ApproachConfigError(ValueError):
    pass


class ApproachError(ValueError):
    """A request the API refuses (422). The message is product copy."""


@dataclass(frozen=True)
class Approach:
    id: str
    label_es: str
    price_factor: float
    accept_at: float
    counter_at: float | None


@dataclass(frozen=True)
class PitchCategory:
    id: str
    bonus: float
    keywords: Keywords


@dataclass(frozen=True)
class ApproachConfig:
    interest_weight: float
    zone_weight: float
    counter_to: str
    pitch_max_chars: int
    approaches: tuple[Approach, ...]
    pitch_categories: tuple[PitchCategory, ...]

    def approach(self, approach_id: str) -> Approach:
        for a in self.approaches:
            if a.id == approach_id:
                return a
        raise ApproachError("Esa forma de acercarte no está en la lista. Elegí una.")


@dataclass(frozen=True)
class Reply:
    decision: Decision
    approach: str  # the approach the reply is about: the team's, or `counter_to` on a counter
    pitch_category: str
    fit: float
    price_factor: float | None  # None when declined
    price_usd: float | None


def parse(doc: Mapping[str, Any]) -> ApproachConfig:
    raw = doc.get(SECTION)
    if not isinstance(raw, Mapping):
        raise ApproachConfigError(f"no {SECTION} section")
    try:
        approaches = tuple(
            Approach(
                str(a["id"]),
                str(a["label_es"]),
                float(a["price_factor"]),
                float(a["accept_at"]),
                None if a["counter_at"] is None else float(a["counter_at"]),
            )
            for a in raw["approaches"]
        )
        cats = tuple(
            PitchCategory(str(c["id"]), float(c["bonus"]), Keywords.of(list(c["keywords"])))
            for c in raw["pitch_categories"]
        )
        weights = raw["weights"]
        cfg = ApproachConfig(
            float(weights["interest"]),
            float(weights["zone"]),
            str(raw["counter_to"]),
            int(raw.get("pitch_max_chars", 500)),
            approaches,
            cats,
        )
    except (KeyError, TypeError, ValueError) as e:
        raise ApproachConfigError(f"{SECTION}: missing or malformed {e!r}") from e
    ids = [a.id for a in approaches]
    if len(set(ids)) != len(ids) or cfg.counter_to not in ids:
        raise ApproachConfigError(f"{SECTION}: approach ids must be unique and include counter_to")
    if any(a.price_factor <= 0 or a.price_factor > 1 for a in approaches):
        raise ApproachConfigError(f"{SECTION}: price_factor must be in (0, 1]")
    for a in approaches:
        if a.counter_at is not None and a.counter_at > a.accept_at:
            raise ApproachConfigError(f"{SECTION}: {a.id} counter_at is above accept_at")
    cat_ids = [c.id for c in cats]
    if len(set(cat_ids)) != len(cat_ids) or NO_PITCH in cat_ids:
        raise ApproachConfigError(f"{SECTION}: pitch category ids must be unique, not 'none'")
    if cfg.interest_weight < 0 or cfg.zone_weight < 0 or cfg.pitch_max_chars < 1:
        raise ApproachConfigError(f"{SECTION}: weights must be >= 0 and pitch_max_chars >= 1")
    return cfg


def load(path: Path) -> ApproachConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ApproachConfigError(f"{path}: not a mapping")
    return parse(doc)


def classify_pitch(pitch: str | None, cfg: ApproachConfig) -> str:
    """The pitch's closed category: the first in config order with a keyword hit, else `none`."""
    text = normalize(pitch or "")
    if not text:
        return NO_PITCH
    for c in cfg.pitch_categories:
        if c.keywords.hit(text):
            return c.id
    return NO_PITCH


def fit(inf: Influencer, cf: ClassifiedForm, pitch_category: str, cfg: ApproachConfig) -> float:
    score = 0.0
    if inf.interest in cf.interests:
        score += cfg.interest_weight
    if inf.zones is None:
        reaches = bool(cf.zones)
    else:
        reaches = bool(cf.zones & set(inf.zones))
    if reaches:
        score += cfg.zone_weight
    score += next((c.bonus for c in cfg.pitch_categories if c.id == pitch_category), 0.0)
    return round(max(0.0, score), 4)


def price(channels: ChannelConfig, inf: Influencer, approach: Approach) -> float:
    """Formula price × the approach's factor, rounded to the cent like the launch does."""
    list_usd = channels.influencer_cost(inf)
    return float(
        (Decimal(str(list_usd)) * Decimal(str(approach.price_factor))).quantize(Decimal("0.01"))
    )


def decide(
    inf: Influencer,
    approach_id: str,
    pitch: str | None,
    cf: ClassifiedForm,
    channels: ChannelConfig,
    cfg: ApproachConfig,
) -> Reply:
    approach = cfg.approach(approach_id)
    category = classify_pitch(pitch, cfg)
    score = fit(inf, cf, category, cfg)
    if score >= approach.accept_at:
        offered = approach
        decision: Decision = "accept"
    elif approach.counter_at is not None and score >= approach.counter_at:
        offered = cfg.approach(cfg.counter_to)
        decision = "counter"
    else:
        return Reply("decline", approach.id, category, score, None, None)
    return Reply(
        decision, offered.id, category, score, offered.price_factor, price(channels, inf, offered)
    )


# ---- wording ----


def usd_es(amount: float) -> str:
    """`USD 1.234,50`; whole amounts without decimals."""
    whole, cents = f"{amount:.2f}".split(".")
    grouped = re.sub(r"(?<=\d)(?=(\d{3})+$)", ".", whole)
    return f"USD {grouped}" if cents == "00" else f"USD {grouped},{cents}"


def short_name(inf: Influencer) -> str:
    return inf.name.split(",")[0].strip()


def template_es(inf: Influencer, reply: Reply, cfg: ApproachConfig) -> str:
    """The deterministic Spanish reply. The LLM may only reword it (never change the facts)."""
    who = short_name(inf)
    label = cfg.approach(reply.approach).label_es.lower()
    if reply.decision == "accept":
        return (
            f"Hola, soy {who}. Me copa lo que hacen y me va bien con tu propuesta: {label} por"
            f" {usd_es(reply.price_usd or 0)}. Cuando lancen, lo armamos."
        )
    if reply.decision == "counter":
        return (
            f"Hola, soy {who}. Me interesa, pero así no me cierra. Lo que puedo hacer es"
            f" {label} por {usd_es(reply.price_usd or 0)}. Si les sirve, avancemos."
        )
    return (
        f"Hola, soy {who}. Gracias por escribirme, pero esta vez no encaja con mi comunidad."
        " Si cambian la propuesta o el público, charlamos."
    )
