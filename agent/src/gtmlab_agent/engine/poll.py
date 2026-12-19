"""Encuestas con opciones y arquetipos (spec 003 FR-13, NFR-02, design §2.7). Pure: no I/O.

A survey is a question with 2 to 6 team-written options, answered by `sample_size` personas drawn
from the whole market. Each option has one closed category (`survey_categories` in
config/market.yaml, chosen by the classifier in `poll_options.py`), and the category's rule says
which personas answer yes. The engine never asks an LLM who answers what (ADR-0001).

Mom Test: an option in a `hypothetical` category ("lo compraría") flips a "no" to "yes" with
probability `surveys.hypothetical_inflation`, drawn from a hash of team, survey, option and persona,
so it comes back inflated but the same every time (NFR-02). Past-behaviour options stay faithful.

Archetypes are the vertical's fixed groups (`archetypes` in the config): the first rule whose
conditions all hold gives the persona its archetype, and the last rule is a catch-all, so every
persona belongs to exactly one and every team sees the same groups.
"""

import dataclasses
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from gtmlab_agent.engine.affinity import affinity
from gtmlab_agent.engine.attributes import band_id
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona, hash01
from gtmlab_agent.engine.survey import AnswerCtx, SurveyConfig, normalize

__all__ = [
    "ANSWER_MODES",
    "ENGINE_VERSION",
    "OPTION_MAX_CHARS",
    "RULE_KINDS",
    "Archetype",
    "Category",
    "Option",
    "PollConfig",
    "PollConfigError",
    "PollError",
    "affected_by_fix",
    "archetype_cards",
    "assign",
    "load_poll_config",
    "parse_poll_config",
    "run_poll",
    "sample",
    "says_yes",
    "survey_key",
    "twin_keep_rates",
    "validate_poll",
]

ANSWER_MODES = ("single", "multiple")
OPTION_MAX_CHARS = 100
WORDING_MAX_CHARS = 300
RULE_KINDS = (
    "interest",
    "interest_and_price_fit",
    "affinity",
    "price_stretch",
    "channel",
    "adopter",
    "no_interest",
)
CONDITIONS = ("zones", "age_min", "age_max", "nse", "interests_any", "budget_min", "adopters")
NONE_ES = "Ninguna de estas"


class PollConfigError(ValueError):
    pass


class PollError(ValueError):
    """A survey the API refuses (422). The message is product copy."""


@dataclass(frozen=True)
class Category:
    id: str
    label_es: str
    hypothetical: bool
    rule: str  # one of RULE_KINDS
    adopters: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class Archetype:
    id: str
    label_es: str
    description_es: str
    zones: frozenset[str] = frozenset()
    age_min: int | None = None
    age_max: int | None = None
    nse: frozenset[str] = frozenset()
    interests_any: frozenset[str] = frozenset()
    budget_min: float | None = None
    adopters: frozenset[str] = frozenset()

    @property
    def has_conditions(self) -> bool:
        return bool(
            self.zones
            or self.nse
            or self.interests_any
            or self.adopters
            or self.age_min is not None
            or self.age_max is not None
            or self.budget_min is not None
        )

    def matches(self, p: Persona) -> bool:
        return (
            (not self.zones or p.zone in self.zones)
            and (self.age_min is None or p.age >= self.age_min)
            and (self.age_max is None or p.age <= self.age_max)
            and (not self.nse or p.nse in self.nse)
            and (not self.interests_any or bool(p.interests & self.interests_any))
            and (self.budget_min is None or p.budget_usd >= self.budget_min)
            and (not self.adopters or p.adopter in self.adopters)
        )


@dataclass(frozen=True)
class PollConfig:
    categories: tuple[Category, ...]
    archetypes: dict[str, tuple[Archetype, ...]]  # vertical id → rules, in order
    fallback: str = ""  # the category an option gets when no keyword hits

    def category(self, category_id: str) -> Category | None:
        return next((c for c in self.categories if c.id == category_id), None)


@dataclass(frozen=True)
class Option:
    """A team-written option with the closed category the classifier gave it. `interest` and
    `channel` are the market ids the option points at, when it does."""

    text: str
    category: str
    interest: str | None = None
    channel: str | None = None


def parse_poll_config(doc: Mapping[str, Any], market: MarketConfig) -> PollConfig:
    adopter_ids = {a.id for a in market.adopters}
    zone_ids = {z.id for z in market.zones}
    nse_ids = {n.id for n in market.nse}
    try:
        cats = []
        for raw in doc.get("survey_categories") or []:
            rule = raw["rule"]
            kind = rule["kind"]
            if kind not in RULE_KINDS:
                raise PollConfigError(f"survey_categories {raw['id']}: unknown rule {kind!r}")
            adopters = tuple(str(a) for a in rule.get("adopters") or [])
            if set(adopters) - adopter_ids or (kind == "adopter" and not adopters):
                raise PollConfigError(f"survey_categories {raw['id']}: bad adopters {adopters}")
            cats.append(
                Category(
                    id=str(raw["id"]),
                    label_es=str(raw["label_es"]),
                    hypothetical=bool(raw.get("hypothetical", False)),
                    rule=kind,
                    adopters=adopters,
                    keywords=tuple(str(k) for k in raw.get("keywords") or []),
                )
            )
        if len({c.id for c in cats}) != len(cats):
            raise PollConfigError("survey_categories: repeated id")
        archetypes: dict[str, tuple[Archetype, ...]] = {}
        raw_arch = doc.get("archetypes") or {}
        for vertical, rules in raw_arch.items():
            if vertical not in market.verticals:
                raise PollConfigError(f"archetypes: unknown vertical {vertical!r}")
            vertical_interests = {i.id for i in market.verticals[vertical]}
            out = []
            for r in rules:
                when = r.get("when") or {}
                if set(when) - set(CONDITIONS):
                    raise PollConfigError(f"archetype {r['id']}: unknown conditions {set(when)}")
                a = Archetype(
                    id=str(r["id"]),
                    label_es=str(r["label_es"]),
                    description_es=str(r["description_es"]),
                    zones=frozenset(when.get("zones") or []),
                    age_min=when.get("age_min"),
                    age_max=when.get("age_max"),
                    nse=frozenset(when.get("nse") or []),
                    interests_any=frozenset(when.get("interests_any") or []),
                    budget_min=when.get("budget_min"),
                    adopters=frozenset(when.get("adopters") or []),
                )
                if (
                    a.zones - zone_ids
                    or a.nse - nse_ids
                    or a.adopters - adopter_ids
                    or a.interests_any - vertical_interests
                ):
                    raise PollConfigError(
                        f"archetype {a.id}: unknown zone, nse, adopter or interest"
                    )
                out.append(a)
            if not 4 <= len(out) <= 6:
                raise PollConfigError(f"archetypes {vertical}: need 4 to 6, got {len(out)}")
            if out[-1].has_conditions or any(not a.has_conditions for a in out[:-1]):
                raise PollConfigError(f"archetypes {vertical}: only the last one is a catch-all")
            if len({a.id for a in out}) != len(out):
                raise PollConfigError(f"archetypes {vertical}: repeated id")
            archetypes[vertical] = tuple(out)
    except (KeyError, TypeError, AttributeError) as e:
        raise PollConfigError(f"poll config: missing or malformed {e}") from e
    fallback = str(doc.get("survey_fallback_category") or (cats[0].id if cats else ""))
    if cats and fallback not in {c.id for c in cats}:
        raise PollConfigError(f"survey_fallback_category: unknown category {fallback!r}")
    return PollConfig(tuple(cats), archetypes, fallback)


def load_poll_config(path: Path, market: MarketConfig) -> PollConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise PollConfigError(f"{path}: not a mapping")
    return parse_poll_config(doc, market)


# ---- validation and identity ----


def validate_poll(wording: str, mode: str, options: Sequence[str], scfg: SurveyConfig) -> None:
    """Refuses what can't be a survey. The messages are product copy."""
    if not normalize(wording):
        raise PollError("Escribí la pregunta que querés hacer.")
    if len(wording.strip()) > WORDING_MAX_CHARS:
        raise PollError(f"La pregunta puede tener hasta {WORDING_MAX_CHARS} caracteres.")
    if mode not in ANSWER_MODES:
        raise PollError("Elegí si cada persona responde una sola opción o varias.")
    if not scfg.options_min <= len(options) <= scfg.options_max:
        raise PollError(f"Armá entre {scfg.options_min} y {scfg.options_max} opciones.")
    keys = [normalize(o) for o in options]
    if not all(keys):
        raise PollError("Hay una opción vacía. Escribila o sacala.")
    if any(len(o.strip()) > OPTION_MAX_CHARS for o in options):
        raise PollError(f"Cada opción puede tener hasta {OPTION_MAX_CHARS} caracteres.")
    if len(set(keys)) != len(keys):
        raise PollError("Hay dos opciones iguales. Cambiá una.")


def survey_key(wording: str, mode: str, options: Sequence[str]) -> str:
    """The survey's identity and sampling seed: wording, mode and options, in order."""
    return "|".join([normalize(wording), mode, *(normalize(o) for o in options)])


def sample(personas: Sequence[Persona], team_id: str, key: str, n: int) -> list[Persona]:
    """The first `n` personas of the whole market ranked by hash for this team and survey."""
    ranked = sorted(personas, key=lambda p: (hash01(team_id, "poll", key, p.id), p.id))
    return ranked[:n]


# ---- answers ----


def says_yes(
    cat: Category,
    opt: Option,
    persona: Persona,
    ctx: AnswerCtx,
    vertical_interests: frozenset[str],
) -> bool:
    """The persona's base answer to an option, before the Mom Test inflation. Deterministic."""
    if ctx.form is None:
        raise ValueError("a survey option needs the team's classified form")
    if opt.interest:
        wanted = frozenset({opt.interest})
    else:
        wanted = ctx.form.interests or vertical_interests
    interested = bool(persona.interests & wanted)
    budget = persona.budget_usd * ctx.budget_factor
    fits = ctx.price_usd <= ctx.survey.behaviour_budget_share * budget
    rule = cat.rule
    if rule == "interest":
        return interested
    if rule == "interest_and_price_fit":
        return interested and fits
    if rule == "affinity":
        form = dataclasses.replace(ctx.form, interests=wanted)
        score = affinity(persona, form, budget_factor=ctx.budget_factor, cfg=ctx.affinity).score
        return score >= ctx.survey.hypothetical_threshold
    if rule == "price_stretch":
        return interested and not fits
    if rule == "channel":
        # a channel the market doesn't model (X, YouTube, "redes", the news) reads as "interested
        # and on some channel": before engine 3 it was 0% for everyone
        if opt.channel:
            return opt.channel in persona.channels
        return interested and bool(persona.channels)
    if rule == "adopter":
        return persona.adopter in cat.adopters
    if rule == "no_interest":
        # "no invierto" is the complement of the interest it denies (or the product's), not of the
        # whole vertical: almost everyone has some interest of the vertical (engine 3)
        return not interested
    raise ValueError(f"unknown rule {rule!r}")


def assign(persona: Persona, rules: Sequence[Archetype]) -> str:
    """The persona's archetype id: the first rule that matches (the last matches everyone)."""
    for r in rules:
        if r.matches(persona):
            return r.id
    return rules[-1].id


# Options that share category, interest and channel get the same yes/no from every persona, so a
# survey with several of them shows identical bars. Each of those options keeps a persona's yes
# with a rate drawn from a hash of the vertical and the option text, between these bounds, and
# the persona's draw is a hash of the option text and the persona: the same option means the same
# thing to the same person across teams. Options that don't collide are untouched (NFR-02).
# Bump when a fix changes what some stored survey would answer; `affected_by_fix` says which.
#   2: first poll engine (#78)
#   3: twin options told apart (#190); "no lo necesita" and unknown channels no longer 0%
ENGINE_VERSION = 3
TWIN_KEEP_MIN = 0.35
TWIN_KEEP_MAX = 0.95


def twin_keep_rates(options: Sequence[Option], vertical: str) -> list[float | None]:
    """Per option, the share of its yes answers it keeps, or None if no other option shares its
    category, interest and channel."""
    anchors = Counter((o.category, o.interest, o.channel) for o in options)
    return [
        TWIN_KEEP_MIN
        + (TWIN_KEEP_MAX - TWIN_KEEP_MIN) * hash01(vertical, "poll-twin", normalize(o.text))
        if anchors[(o.category, o.interest, o.channel)] > 1
        else None
        for o in options
    ]


def affected_by_fix(result: Mapping[str, Any], options: Sequence[Option], cfg: PollConfig) -> bool:
    """A stored poll the current engine would answer differently because of a fix (not because
    the market or the team's product moved since)."""
    version = result.get("engine") or 2  # results from #190/#191 have twin_rates but no engine
    if version >= ENGINE_VERSION:
        return False
    if "twin_rates" not in result and any(r is not None for r in twin_keep_rates(options, "")):
        return True
    for o in options:
        cat = cfg.category(o.category)
        if cat is None:
            continue
        if cat.rule == "no_interest" or (cat.rule == "channel" and not o.channel):
            return True
    return False


def _pct(yes: int, n: int) -> float:
    return round(100 * yes / n, 1) if n else 0.0


def _segment_keys(
    p: Persona, rules: Sequence[Archetype], market: MarketConfig
) -> dict[str, str | None]:
    return {
        "by_archetype": assign(p, rules),
        "by_zone": p.zone,
        "by_age": band_id(p.age, market.age_bands),
        "by_nse": p.nse,
    }


def run_poll(
    personas: Sequence[Persona],
    team_id: str,
    key: str,
    mode: str,
    options: Sequence[Option],
    ctx: AnswerCtx,
    cfg: PollConfig,
    market: MarketConfig,
    vertical: str,
) -> dict[str, Any]:
    """Sample, answer and break down by archetype, zone, age band and NSE. Assumes `validate_poll`
    passed. The result is plain JSON (stored in `survey.result`)."""
    rules = cfg.archetypes[vertical]
    cats = []
    for o in options:
        c = cfg.category(o.category)
        if c is None:
            raise PollError(f"No conocemos la categoría «{o.category}».")
        cats.append(c)
    vertical_interests = frozenset(i.id for i in market.verticals[vertical])
    drawn = sample(personas, team_id, key, ctx.survey.sample_size)
    keep = twin_keep_rates(options, vertical)
    twin_text = [normalize(o.text) for o in options]

    dims: dict[str, list[str]] = {
        "by_archetype": [r.id for r in rules],
        "by_zone": [z.id for z in market.zones],
        "by_age": [b.id for b in market.age_bands],
        "by_nse": [n.id for n in market.nse],
    }
    # one slot per option, plus a last one for "ninguna de estas" (single answer only)
    slots = len(options) + 1
    counts: list[dict[str, dict[str, int]]] = [
        {d: {s: 0 for s in segs} for d, segs in dims.items()} for _ in range(slots)
    ]
    sizes: dict[str, dict[str, int]] = {d: {s: 0 for s in segs} for d, segs in dims.items()}
    yes_total = [0] * slots

    for p in drawn:
        yes = []
        for i, (o, c) in enumerate(zip(options, cats, strict=True)):
            said = says_yes(c, o, p, ctx, vertical_interests)
            rate = keep[i]
            if said and rate is not None:
                said = hash01(vertical, "poll-twin-keep", twin_text[i], p.id) < rate
            if not said and c.hypothetical:
                said = (
                    hash01(team_id, "poll-inflate", key, i, p.id)
                    < ctx.survey.hypothetical_inflation
                )
            yes.append(said)
        if mode == "single":
            picked = [i for i, y in enumerate(yes) if y]
            if picked:
                chosen = picked[
                    min(int(hash01(team_id, "poll-pick", key, p.id) * len(picked)), len(picked) - 1)
                ]
            else:
                chosen = len(options)
            marks = [chosen]
        else:
            marks = [i for i, y in enumerate(yes) if y]
        keys = _segment_keys(p, rules, market)
        for d, k in keys.items():
            if k is not None:
                sizes[d][k] = sizes[d].get(k, 0) + 1
        for i in marks:
            yes_total[i] += 1
            for d, k in keys.items():
                if k is not None:
                    counts[i][d][k] = counts[i][d].get(k, 0) + 1

    n = len(drawn)

    def breakdown(slot: int) -> dict[str, list[dict[str, Any]]]:
        return {
            d: [
                {
                    "id": s,
                    "n": sizes[d][s],
                    "yes": counts[slot][d][s],
                    "pct": _pct(counts[slot][d][s], sizes[d][s]),
                }
                for s in sizes[d]
            ]
            for d in dims
        }

    out_options = [
        {
            "index": i,
            "text": o.text,
            "category": o.category,
            "interest": o.interest,
            "channel": o.channel,
            "hypothetical": cats[i].hypothetical,
            "yes": yes_total[i],
            "pct": _pct(yes_total[i], n),
            **breakdown(i),
        }
        for i, o in enumerate(options)
    ]
    none = (
        {"text": NONE_ES, "yes": yes_total[-1], "pct": _pct(yes_total[-1], n), **breakdown(-1)}
        if mode == "single"
        else None
    )
    return {
        "version": 2,
        "sample_size": n,
        "answer_mode": mode,
        "archetypes": [
            {"id": r.id, "label_es": r.label_es, "n": sizes["by_archetype"][r.id]} for r in rules
        ],
        "options": out_options,
        "none": none,
        "twin_rates": keep,
        "engine": ENGINE_VERSION,  # per option, the share of yes kept for twins (None: not a twin)
    }


# ---- reading a stored result ----

MIN_ARCHETYPE_N = (
    5  # a group this small in the sample doesn't get called "the one that answered best"
)


def digest(result: Mapping[str, Any]) -> dict[str, Any]:
    """A stored version-2 result in a few lines for jurors, the brief and the Q&A tool: each
    option with its share and the archetype that said yes most often to it."""
    labels = {a["id"]: a.get("label_es", a["id"]) for a in result.get("archetypes", [])}
    options = []
    for o in result.get("options", []):
        groups = [b for b in o.get("by_archetype", []) if b["n"] >= MIN_ARCHETYPE_N]
        best = max(groups, key=lambda b: (b["pct"], b["n"]), default=None)
        options.append(
            {
                "text": o["text"],
                "category": o["category"],
                "hypothetical": o["hypothetical"],
                "pct": o["pct"],
                "best_archetype": (
                    {
                        "id": best["id"],
                        "label_es": labels.get(best["id"], best["id"]),
                        "pct": best["pct"],
                    }
                    if best and best["pct"] > 0
                    else None
                ),
            }
        )
    none = result.get("none")
    return {
        "answer_mode": result.get("answer_mode"),
        "sample_size": result.get("sample_size"),
        "options": options,
        "none_pct": none["pct"] if none else None,
        "archetypes": [
            {"id": a["id"], "label_es": a.get("label_es", a["id"]), "n": a["n"]}
            for a in result.get("archetypes", [])
        ],
    }


# ---- archetype cards ----


def archetype_cards(
    personas: Sequence[Persona], vertical: str, cfg: PollConfig, market: MarketConfig
) -> list[dict[str, Any]]:
    """The characterisation card of each archetype of `vertical`, over the whole market: share,
    typical (most frequent) zone, age band and NSE, top 3 interests, and the description."""
    rules = cfg.archetypes[vertical]
    labels = {i.id: i.label_es for i in market.verticals[vertical]}
    members: dict[str, list[Persona]] = {r.id: [] for r in rules}
    for p in personas:
        members[assign(p, rules)].append(p)
    zone_order = {z.id: k for k, z in enumerate(market.zones)}
    band_order = {b.id: k for k, b in enumerate(market.age_bands)}
    nse_order = {x.id: k for k, x in enumerate(market.nse)}

    def mode(values: list[str], order: Mapping[str, int]) -> str:
        counts = Counter(values)
        return min(counts, key=lambda v: (-counts[v], order.get(v, 0)))

    total = len(personas) or 1
    cards = []
    for r in rules:
        ps = members[r.id]
        top = Counter(i for p in ps for i in p.interests if i in labels)
        ranked = sorted(top, key=lambda i: (-top[i], i))[:3]
        cards.append(
            {
                "id": r.id,
                "label_es": r.label_es,
                "description_es": r.description_es,
                "share_pct": _pct(len(ps), total),
                "zone": mode([p.zone for p in ps], zone_order) if ps else None,
                "age_band": (
                    mode([band_id(p.age, market.age_bands) or "" for p in ps], band_order)
                    if ps
                    else None
                ),
                "nse": mode([p.nse for p in ps], nse_order) if ps else None,
                "top_interests": [
                    {"id": i, "label_es": labels[i], "pct": _pct(top[i], len(ps))} for i in ranked
                ],
            }
        )
    return cards
