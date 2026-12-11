"""Canvas classifier: Lab canvas → closed categories the engine reads (spec 003 FR-18, BR-07,
NFR-02, design §3).

`classify` looks the canvas up in the `classification` cache by input hash and only computes on a
miss, so the same canvas always classifies the same (NFR-02). This ticket (T-07) ships the
deterministic keyword fallback; the LLM path (T-08, `classify_llm.py`) plugs in through the
`Classifier` protocol and falls back to keywords when it fails. The fallback is cached too.

A canvas that doesn't read as B2C (BR-07) or that tries to instruct the classifier (BR-08) raises
one staff flag per team and canvas. The classification still stands: staff decide, not the system.
"""

import dataclasses
import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol, cast

import yaml

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.types import ClassifiedForm, Innovation, MarketKind
from gtmlab_agent.llm.gateway import AgentDisabled

log = logging.getLogger(__name__)

SYSTEM = Ctx(role="system", team_id=None, actor_id="classifier")

TEXT_FIELDS = ("problem", "value_prop", "icp", "pricing_model")
LIST_FIELDS = ("zones", "channels")


class ClassifierConfigError(ValueError):
    pass


# ---- matching ----


def normalize(text: str) -> str:
    """Lower case, no accents, words separated by single spaces."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


@dataclass(frozen=True)
class Keywords:
    """Whole-word phrases, matched on normalised text; `foo*` matches words starting with foo."""

    pattern: re.Pattern[str] | None

    @classmethod
    def of(cls, words: list[Any]) -> "Keywords":
        parts = []
        for w in words:
            raw = str(w).strip()
            star = raw.endswith("*")
            norm = normalize(raw.rstrip("*"))
            if norm:
                parts.append(re.escape(norm) + (r"\w*" if star else ""))
        if not parts:
            return cls(None)
        return cls(re.compile(r"\b(?:" + "|".join(sorted(parts)) + r")\b"))

    def hit(self, text: str) -> bool:
        return bool(self.pattern and self.pattern.search(text))


@dataclass(frozen=True)
class ClassifierConfig:
    """The `classifier:` section of config/market.yaml, checked against the market's ids."""

    market: MarketConfig
    interests: dict[str, Keywords]  # interest id → keywords
    b2b: Keywords
    b2c: Keywords
    injection: Keywords
    age_default: tuple[int, int]
    age: tuple[tuple[Keywords, int, int], ...]
    nse: dict[str, Keywords]
    innovation_high: Keywords
    innovation_low: Keywords

    def interest_ids(self, vertical: str | None) -> frozenset[str]:
        if vertical is None:
            return frozenset(i.id for i in self.market.interests)
        if vertical not in self.market.verticals:
            raise ValueError(f"unknown vertical {vertical!r}")
        return frozenset(i.id for i in self.market.verticals[vertical])


def parse_config(doc: dict[str, Any], market: MarketConfig) -> ClassifierConfig:
    try:
        sec = doc["classifier"]
        interest_ids = {i.id for i in market.interests}
        unknown = sorted(set(sec["keywords"]) - interest_ids)
        if unknown:
            raise ClassifierConfigError(f"classifier keywords: unknown interests {unknown}")
        nse_ids = {n.id for n in market.nse}
        bad_nse = sorted(set(sec.get("nse") or {}) - nse_ids)
        if bad_nse:
            raise ClassifierConfigError(f"classifier nse: unknown levels {bad_nse}")
        lo, hi = (int(x) for x in sec["age_default"])
        ages = []
        for entry in sec.get("age") or []:
            a, b = (int(x) for x in entry["range"])
            if not 0 <= a <= b <= 120:
                raise ClassifierConfigError(f"classifier age: bad range {entry['range']}")
            ages.append((Keywords.of(entry["keywords"]), a, b))
        innovation = sec.get("innovation") or {}
        return ClassifierConfig(
            market=market,
            interests={k: Keywords.of(v) for k, v in sec["keywords"].items()},
            b2b=Keywords.of(sec.get("b2b_markers") or []),
            b2c=Keywords.of(sec.get("b2c_markers") or []),
            injection=Keywords.of(sec.get("injection_markers") or []),
            age_default=(lo, hi),
            age=tuple(ages),
            nse={k: Keywords.of(v) for k, v in (sec.get("nse") or {}).items()},
            innovation_high=Keywords.of(innovation.get("high") or []),
            innovation_low=Keywords.of(innovation.get("low") or []),
        )
    except (KeyError, TypeError) as e:
        raise ClassifierConfigError(f"classifier config: missing or malformed {e}") from e


@lru_cache(maxsize=4)
def _load(path: str) -> ClassifierConfig:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ClassifierConfigError(f"{path}: not a mapping")
    return parse_config(doc, market_config.parse(doc))


def load_config(path: Path) -> ClassifierConfig:
    return _load(str(path.resolve()))


# ---- input ----


def _price(v: Any) -> float | None:
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def canvas_input(form_fields: dict[str, Any], vertical: str | None) -> dict[str, Any]:
    """The canvas fields the classifier reads, in a canonical shape (lists sorted, text trimmed).

    TODO(004): `vertical` comes from the caller until the `team_vertical` table (spec 004, PR #6)
    lands on main; then resolve it from the team instead.
    """
    out: dict[str, Any] = {k: str(form_fields.get(k) or "").strip() for k in TEXT_FIELDS}
    for k in LIST_FIELDS:
        raw = form_fields.get(k) or []
        items = raw if isinstance(raw, list) else [raw]
        out[k] = sorted({str(x).strip() for x in items if str(x).strip()})
    out["price_usd"] = _price(form_fields.get("price_usd"))
    out["vertical"] = vertical
    return out


def input_hash(inp: dict[str, Any]) -> str:
    canonical = json.dumps(inp, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


# ---- keyword fallback ----


def classify_keywords(inp: dict[str, Any], cfg: ClassifierConfig) -> ClassifiedForm:
    """Deterministic: same input and config → same form. Interests stay inside the vertical."""
    vertical = inp.get("vertical")
    allowed = cfg.interest_ids(vertical)
    text = normalize(" ".join(str(inp.get(k) or "") for k in TEXT_FIELDS))

    interests = frozenset(i for i, kw in cfg.interests.items() if i in allowed and kw.hit(text))

    bands = [(a, b) for kw, a, b in cfg.age if kw.hit(text)]
    age_min, age_max = (
        (min(a for a, _ in bands), max(b for _, b in bands)) if bands else cfg.age_default
    )

    b2b, b2c = cfg.b2b.hit(text), cfg.b2c.hit(text)
    market: MarketKind = "unclear" if b2b and b2c else "b2b" if b2b else "b2c"

    innovation: Innovation = (
        "high"
        if cfg.innovation_high.hit(text)
        else "low"
        if cfg.innovation_low.hit(text)
        else "mid"
    )

    return ClassifiedForm(
        vertical=vertical,
        interests=interests,
        target_age_min=age_min,
        target_age_max=age_max,
        nse=frozenset(n for n, kw in cfg.nse.items() if kw.hit(text)),
        innovation=innovation,
        market=market,
        price_usd=float(inp.get("price_usd") or 0.0),
        pricing_model=str(inp.get("pricing_model") or ""),
        zones=frozenset(inp.get("zones") or []),
        injection_suspected=cfg.injection.hit(text),
        input_hash=input_hash(inp),
    )


class Classifier(Protocol):
    """One way to classify a canvas. `method` is stored with the cached row."""

    method: str  # 'keywords' | 'llm'
    model: str | None

    async def classify(self, inp: dict[str, Any], cfg: ClassifierConfig) -> ClassifiedForm: ...


class KeywordClassifier:
    method = "keywords"
    model: str | None = None

    async def classify(self, inp: dict[str, Any], cfg: ClassifierConfig) -> ClassifiedForm:
        return classify_keywords(inp, cfg)


# ---- serialisation (cache rows, HTTP) ----


def form_to_json(f: ClassifiedForm) -> dict[str, Any]:
    return {
        "vertical": f.vertical,
        "interests": sorted(f.interests),
        "target_age": {"min": f.target_age_min, "max": f.target_age_max},
        "nse": sorted(f.nse),
        "innovation": f.innovation,
        "market": f.market,
        "injection_suspected": f.injection_suspected,
        "price_usd": f.price_usd,
        "pricing_model": f.pricing_model,
        "zones": sorted(f.zones),
        "input_hash": f.input_hash,
    }


def form_from_json(d: dict[str, Any]) -> ClassifiedForm:
    return ClassifiedForm(
        vertical=d["vertical"],
        interests=frozenset(d["interests"]),
        target_age_min=int(d["target_age"]["min"]),
        target_age_max=int(d["target_age"]["max"]),
        nse=frozenset(d["nse"]),
        innovation=cast(Innovation, d["innovation"]),
        market=cast(MarketKind, d["market"]),
        price_usd=float(d["price_usd"]),
        pricing_model=str(d["pricing_model"]),
        zones=frozenset(d["zones"]),
        injection_suspected=bool(d["injection_suspected"]),
        input_hash=str(d["input_hash"]),
    )


# ---- cached classify ----


@dataclass(frozen=True)
class Classification:
    form: ClassifiedForm
    method: str
    model: str | None
    created_at: datetime


def _flag(form: ClassifiedForm, inp: dict[str, Any]) -> tuple[str, str] | None:
    """(kind, excerpt) for staff, or None when nothing needs a look."""
    reasons = []
    if form.injection_suspected:
        reasons.append("el canvas parece traer instrucciones para el clasificador")
    if form.market == "b2b":
        reasons.append("el canvas parece B2B (vende a empresas) y el mercado simulado es B2C")
    elif form.market == "unclear":
        reasons.append("no queda claro si el canvas es B2C o B2B (el mercado simulado es B2C)")
    if not reasons:
        return None
    kind = (
        "injection_suspected"
        if form.injection_suspected
        else "market_b2b"
        if form.market == "b2b"
        else "market_unclear"
    )
    canvas = " | ".join(f"{k}: {inp[k]}" for k in ("problem", "value_prop", "icp") if inp.get(k))
    note = "Clasificador: " + "; ".join(reasons) + ". Revisalo vos; el lanzamiento sigue."
    return kind, f"{note} Canvas: {canvas}"[:500]


async def _compute(
    inp: dict[str, Any], cfg: ClassifierConfig, llm: Classifier | None
) -> tuple[ClassifiedForm, Classifier]:
    if llm is not None:
        try:
            form = await llm.classify(inp, cfg)
            if form.interests <= cfg.interest_ids(inp.get("vertical")):
                return form, llm
            log.warning("classifier %s returned interests outside the vertical", llm.model)
        except AgentDisabled:  # kill switch or spend cap: expected, no traceback
            log.info("agent disabled, classifying with keywords")
        except Exception:  # any LLM failure falls back to keywords (design §3)
            log.exception("classifier %s failed, using keywords", llm.model)
    kw = KeywordClassifier()
    return await kw.classify(inp, cfg), kw


async def classify_with_meta(
    pool: Pool,
    inp: dict[str, Any],
    cfg: ClassifierConfig,
    *,
    team_id: str | None = None,
    llm: Classifier | None = None,
) -> Classification:
    """Cached classification of `inp`, raising a staff flag for `team_id` when it applies.

    Runs as `system`: the cache isn't team data and mentors, who may trigger it, can't write flags.
    Concurrent callers converge on whichever row was stored first.
    """
    h = input_hash(inp)
    select = "select output, method, model, created_at from classification where input_hash = %s"
    async with scoped_tx(pool, SYSTEM) as conn:
        row = await (await conn.execute(select, (h,))).fetchone()
    if row is None:
        form, by = await _compute(inp, cfg, llm)
        form = dataclasses.replace(form, input_hash=h)
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute(
                "insert into classification (input_hash, input, output, method, model)"
                " values (%s, %s, %s, %s, %s) on conflict (input_hash) do nothing",
                (
                    h,
                    json.dumps(inp, ensure_ascii=False),
                    json.dumps(form_to_json(form), ensure_ascii=False),
                    by.method,
                    by.model,
                ),
            )
            row = await (await conn.execute(select, (h,))).fetchone()
    assert row is not None
    out = Classification(
        form=form_from_json(row["output"]),
        method=row["method"],
        model=row["model"],
        created_at=row["created_at"],
    )
    flag = _flag(out.form, inp) if team_id else None
    if flag:
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute(
                "insert into flag (team_id, kind, excerpt, input_hash) values (%s, %s, %s, %s)"
                " on conflict (team_id, input_hash) where input_hash is not null do nothing",
                (team_id, flag[0], flag[1], h),
            )
    return out


async def classify(
    pool: Pool,
    inp: dict[str, Any],
    cfg: ClassifierConfig,
    *,
    team_id: str | None = None,
    llm: Classifier | None = None,
) -> ClassifiedForm:
    """The engine's entry point (design §1 seam 3): `llm=None` uses the keyword fallback."""
    return (await classify_with_meta(pool, inp, cfg, team_id=team_id, llm=llm)).form
