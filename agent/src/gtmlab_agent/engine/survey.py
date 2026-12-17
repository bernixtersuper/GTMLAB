"""Encuestas al mercado (spec 003 FR-13, OQ-08, BR-09, design §2.7). Pure: no I/O.

A survey asks `sample_size` personas drawn from the whole market, not the team's ICP (roster
§2.3). The draw ranks every persona by `hash01(team_id, 'survey', question_key, persona.id)`, so
the same team asking the same normalized question gets the same sample and the same answer.

Answers come from persona data, never from an LLM (ADR-0001), and follow The Mom Test:

- `interest`: the persona has the interest.
- `behaviour` ("¿pagaste por esto?"): has the interest and the team's price fits
  `behaviour_budget_share` of the persona's budget. Faithful.
- `hypothetical` ("¿lo comprarías?"): affinity to the team's product is at least
  `hypothetical_threshold`, a lower bar than purchase, so the share comes back inflated on purpose.
  A target interest, when given, stands in for the product's interests.
- `attribute`: an appended market attribute (BR-09). A key the market doesn't have is a `gap`:
  nobody says yes, and staff get the question to research.
"""

import dataclasses
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

import yaml

from gtmlab_agent.engine.affinity import AffinityConfig, affinity
from gtmlab_agent.engine.attributes import Attribute, band_id, has_attr
from gtmlab_agent.engine.config import AgeBand, MarketConfig
from gtmlab_agent.engine.market import Persona, hash01
from gtmlab_agent.engine.types import ClassifiedForm

__all__ = [
    "INTEREST_KINDS",
    "KINDS",
    "AnswerCtx",
    "Bucket",
    "SurveyConfig",
    "SurveyConfigError",
    "SurveyError",
    "SurveyResult",
    "answer",
    "load_survey_config",
    "normalize",
    "parse_survey_config",
    "run_survey",
    "sample",
    "validate",
]

KINDS = ("interest", "behaviour", "hypothetical", "attribute")
INTEREST_KINDS = ("interest", "behaviour", "hypothetical")  # target is an interest id


class SurveyConfigError(ValueError):
    pass


class SurveyError(ValueError):
    """A question the API refuses (422). The message is product copy."""


@dataclass(frozen=True)
class SurveyConfig:
    """The `surveys:` section of config/market.yaml. Defaults are OQ-08's."""

    sample_size: int = 100
    cap_per_window: int = 3
    cost_usd: float = 0.0
    hypothetical_threshold: float = 50.0
    behaviour_budget_share: float = 0.30
    hypothetical_inflation: float = 0.25  # poll options: chance a "no" flips to "yes" (Mom Test)
    options_min: int = 2
    options_max: int = 6


def parse_survey_config(doc: Mapping[str, Any]) -> SurveyConfig:
    raw = doc.get("surveys") or {}
    if not isinstance(raw, Mapping):
        raise SurveyConfigError("surveys: expected a mapping")
    fields = {f.name for f in dataclasses.fields(SurveyConfig)}
    unknown = set(raw) - fields
    if unknown:
        raise SurveyConfigError(f"surveys: unknown keys {sorted(unknown)}")
    d = SurveyConfig()
    try:
        cfg = SurveyConfig(
            sample_size=int(raw.get("sample_size", d.sample_size)),
            cap_per_window=int(raw.get("cap_per_window", d.cap_per_window)),
            cost_usd=float(raw.get("cost_usd", d.cost_usd)),
            hypothetical_threshold=float(
                raw.get("hypothetical_threshold", d.hypothetical_threshold)
            ),
            behaviour_budget_share=float(
                raw.get("behaviour_budget_share", d.behaviour_budget_share)
            ),
            hypothetical_inflation=float(
                raw.get("hypothetical_inflation", d.hypothetical_inflation)
            ),
            options_min=int(raw.get("options_min", d.options_min)),
            options_max=int(raw.get("options_max", d.options_max)),
        )
    except (TypeError, ValueError) as e:
        raise SurveyConfigError(f"surveys: {e}") from e
    if cfg.sample_size < 1 or cfg.cap_per_window < 0 or cfg.cost_usd < 0:
        raise SurveyConfigError("surveys: need sample_size >= 1, cap_per_window >= 0, cost >= 0")
    if not 0 <= cfg.hypothetical_threshold <= 100 or not 0 < cfg.behaviour_budget_share <= 1:
        raise SurveyConfigError("surveys: threshold in [0, 100], budget share in (0, 1]")
    if not 0 <= cfg.hypothetical_inflation <= 1 or not 2 <= cfg.options_min <= cfg.options_max:
        raise SurveyConfigError("surveys: inflation in [0, 1], 2 <= options_min <= options_max")
    return cfg


def load_survey_config(path: Path) -> SurveyConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SurveyConfigError(f"{path}: not a mapping")
    return parse_survey_config(doc)


def normalize(wording: str) -> str:
    """Lower case, no accents, no punctuation, single spaces: the question's identity."""
    decomposed = unicodedata.normalize("NFKD", wording.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def sample(personas: Sequence[Persona], team_id: str, question_key: str, n: int) -> list[Persona]:
    """The first `n` personas of the whole market ranked by their hash for this team and question.
    Ties (never seen in practice) break by persona id, so input order doesn't matter."""
    ranked = sorted(personas, key=lambda p: (hash01(team_id, "survey", question_key, p.id), p.id))
    return ranked[:n]


def validate(kind: str, target: str | None, market: MarketConfig) -> None:
    """Refuses unknown kinds, unknown interests and a missing target. An unknown attribute key is
    not an error: it's a data gap (BR-09)."""
    if kind not in KINDS:
        raise SurveyError(
            "No conocemos ese tipo de pregunta. Usá interest, behaviour, hypothetical o attribute."
        )
    if not target:
        if kind == "hypothetical":
            return
        what = "el atributo" if kind == "attribute" else "el interés"
        raise SurveyError(f"Decinos {what} por el que preguntás.")
    if kind in INTEREST_KINDS and target not in {i.id for i in market.interests}:
        raise SurveyError(f"No conocemos el interés «{target}».")


@dataclass(frozen=True)
class AnswerCtx:
    """What the answers need besides the persona."""

    survey: SurveyConfig
    affinity: AffinityConfig
    age_bands: Sequence[AgeBand]
    form: ClassifiedForm | None  # the team's classified product; hypothetical needs it
    price_usd: float  # the team's current price; behaviour compares it with the budget
    attributes: Mapping[str, Attribute]  # appended attributes active now, by key
    budget_factor: float = 1.0  # broadcast market events in force (design §2.6)


def answer(kind: str, target: str | None, persona: Persona, ctx: AnswerCtx) -> bool:
    """Does this persona say yes? Deterministic (BR-07)."""
    if kind == "interest":
        return target in persona.interests
    if kind == "behaviour":
        budget = persona.budget_usd * ctx.budget_factor
        fits = ctx.price_usd <= ctx.survey.behaviour_budget_share * budget
        return target in persona.interests and fits
    if kind == "hypothetical":
        if ctx.form is None:
            raise ValueError("a hypothetical question needs the team's classified form")
        cf = (
            ctx.form if not target else dataclasses.replace(ctx.form, interests=frozenset({target}))
        )
        score = affinity(persona, cf, budget_factor=ctx.budget_factor, cfg=ctx.affinity).score
        return score >= ctx.survey.hypothetical_threshold
    if kind == "attribute":
        attr = ctx.attributes.get(target or "")
        return attr is not None and has_attr(persona, attr, ctx.age_bands)
    raise ValueError(f"unknown question kind {kind!r}")


class Bucket(TypedDict):
    id: str
    n: int  # sampled personas in this segment
    yes: int


class SurveyResult(TypedDict):
    sample_size: int
    yes: int
    share: float  # yes / sample_size, 4 decimals
    by_zone: list[Bucket]  # every zone, age band and NSE level of the config, in config order
    by_age: list[Bucket]
    by_nse: list[Bucket]
    gap: bool  # the question needs an attribute the market doesn't have (BR-09)


def run_survey(
    personas: Sequence[Persona],
    team_id: str,
    kind: str,
    target: str | None,
    question_key: str,
    ctx: AnswerCtx,
    market: MarketConfig,
) -> SurveyResult:
    """Sample, answer and break down. Assumes `validate` passed."""
    gap = kind == "attribute" and (target or "") not in ctx.attributes
    drawn = sample(personas, team_id, question_key, ctx.survey.sample_size)
    zones = {z.id: [0, 0] for z in market.zones}
    ages = {b.id: [0, 0] for b in market.age_bands}
    nses = {x.id: [0, 0] for x in market.nse}
    yes = 0
    for p in drawn:
        said = not gap and answer(kind, target, p, ctx)
        yes += said
        for counts, key in (
            (zones, p.zone),
            (ages, band_id(p.age, market.age_bands)),
            (nses, p.nse),
        ):
            if key is not None:
                cell = counts.setdefault(key, [0, 0])
                cell[0] += 1
                cell[1] += said

    def buckets(counts: dict[str, list[int]]) -> list[Bucket]:
        return [{"id": k, "n": n, "yes": y} for k, (n, y) in counts.items()]

    size = len(drawn)
    return {
        "sample_size": size,
        "yes": yes,
        "share": round(yes / size, 4) if size else 0.0,
        "by_zone": buckets(zones),
        "by_age": buckets(ages),
        "by_nse": buckets(nses),
        "gap": gap,
    }
