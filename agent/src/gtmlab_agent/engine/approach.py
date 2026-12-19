"""Influencer approach: fit, reply and price (spec 002 FR-14, BR-05, BR-06, NFR-03). Pure: no I/O.

The team picks an approach and optionally writes a pitch. The pitch is classified by keywords into
one closed category; its text never reaches the reply. The reply comes from fit alone (ADR-0001):

    fit = weights.interest × (the influencer's interest is one of the team's)
        + weights.vertical × (otherwise: the influencer's interest is in the team's vertical)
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
    "RULES_VERSION",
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
# Bump when the reply rules change: part of the stored reply's key (approaches.input_key), so a
# team that approaches again after a change gets a reply under the new rules.
#   1: first rules (spec 002 FR-14)
#   2: partial credit for the team's vertical, lower thresholds, LLM pitch reading (18 Dec)
RULES_VERSION = 2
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
    description_es: str = ""  # what the LLM pitch reader is told the category means


@dataclass(frozen=True)
class ApproachConfig:
    interest_weight: float
    zone_weight: float
    counter_to: str
    pitch_max_chars: int
    approaches: tuple[Approach, ...]
    pitch_categories: tuple[PitchCategory, ...]
    vertical_weight: float = 0.0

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
    topic: Literal["exact", "vertical", "none"] = "exact"  # how the influencer's interest matched
    reaches: bool = True  # the influencer's community overlaps the team's zones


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
            PitchCategory(
                str(c["id"]),
                float(c["bonus"]),
                Keywords.of(list(c["keywords"])),
                str(c.get("description_es") or ""),
            )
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
            float(weights.get("vertical", 0.0)),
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
    if (
        cfg.interest_weight < 0
        or cfg.zone_weight < 0
        or cfg.vertical_weight < 0
        or cfg.pitch_max_chars < 1
    ):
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


def topic_match(
    inf: Influencer, cf: ClassifiedForm, vertical_interests: frozenset[str] = frozenset()
) -> Literal["exact", "vertical", "none"]:
    if inf.interest in cf.interests:
        return "exact"
    return "vertical" if inf.interest in vertical_interests else "none"


def reaches(inf: Influencer, cf: ClassifiedForm) -> bool:
    return bool(cf.zones) if inf.zones is None else bool(cf.zones & set(inf.zones))


def fit(
    inf: Influencer,
    cf: ClassifiedForm,
    pitch_category: str,
    cfg: ApproachConfig,
    vertical_interests: frozenset[str] = frozenset(),
) -> float:
    """`vertical_interests`: the interests of the team's vertical, for the partial credit."""
    score = 0.0
    topic = topic_match(inf, cf, vertical_interests)
    if topic == "exact":
        score += cfg.interest_weight
    elif topic == "vertical":
        score += cfg.vertical_weight
    if reaches(inf, cf):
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
    *,
    vertical_interests: frozenset[str] = frozenset(),
    pitch_category: str | None = None,
) -> Reply:
    """`pitch_category`: the category an upstream reader (the LLM) gave the pitch; keywords
    otherwise."""
    approach = cfg.approach(approach_id)
    category = pitch_category if pitch_category is not None else classify_pitch(pitch, cfg)
    score = fit(inf, cf, category, cfg, vertical_interests)
    topic, reach = topic_match(inf, cf, vertical_interests), reaches(inf, cf)
    if score >= approach.accept_at:
        offered = approach
        decision: Decision = "accept"
    elif approach.counter_at is not None and score >= approach.counter_at:
        offered = cfg.approach(cfg.counter_to)
        decision = "counter"
    else:
        return Reply("decline", approach.id, category, score, None, None, topic, reach)
    return Reply(
        decision,
        offered.id,
        category,
        score,
        offered.price_factor,
        price(channels, inf, offered),
        topic,
        reach,
    )


# ---- wording ----


def usd_es(amount: float) -> str:
    """`USD 1.234,50`; whole amounts without decimals."""
    whole, cents = f"{amount:.2f}".split(".")
    grouped = re.sub(r"(?<=\d)(?=(\d{3})+$)", ".", whole)
    return f"USD {grouped}" if cents == "00" else f"USD {grouped},{cents}"


def short_name(inf: Influencer) -> str:
    return inf.name.split(",")[0].strip()


def _zones_es(zones: list[str]) -> str:
    return zones[0] if len(zones) == 1 else ", ".join(zones[:-1]) + " y " + zones[-1]


def template_es(
    inf: Influencer, reply: Reply, cfg: ApproachConfig, topic_es: str | None = None
) -> str:
    """The deterministic Spanish reply. The LLM may only reword it (never change the facts).
    A decline says why (topic, zones, tone) so the team knows what to change; `topic_es` is the
    label of the influencer's interest."""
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
    topic = topic_es or inf.interest
    where = "todo el país" if inf.zones is None else _zones_es(list(inf.zones))
    hints = []
    if reply.topic == "none":
        hints.append(f"mi comunidad habla de {topic.lower()} y tu producto va por otro lado")
    elif reply.topic == "vertical":
        hints.append(f"mi comunidad habla de {topic.lower()}, que no es justo lo tuyo")
    if not reply.reaches:
        hints.append(f"mis seguidores están en {where} y ustedes apuntan a otras zonas")
    if reply.pitch_category == "pushy":
        hints.append("y el mensaje me sonó apurado")
    why = ": " + ", ".join(hints) if hints else ""
    return (
        f"Hola, soy {who}. Gracias por escribirme, pero esta propuesta no me cierra{why}."
        " Si cambian el enfoque o el mensaje, charlamos."
    )
