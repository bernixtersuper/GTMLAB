"""Survey option classifier (spec 003 FR-13, NFR-02, ADR-0001, design §2.7).

Each team-written option gets one closed category (`survey_categories` in config/market.yaml) plus
the interest and channel it points at, once per survey. One Haiku call through the gateway (role
`survey_options`) with structured output whose enums are closed to the categories, the team's
vertical interests and the channels. The model only classifies the option text: who answers what
is decided by the engine (`engine/poll.py`).

`LLMOptionClassifier.classify` raises on anything it can't trust (kill switch, spend cap, refusal,
non-JSON, ids outside the enums, wrong count); `classify_options` turns any raise into the keyword
fallback. Both are cached by input hash in `option_classification`, fallbacks included: once a
survey's options are classified, a later read never changes them.
"""

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.classify import ClassifierConfig, Keywords, normalize
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.poll import PollConfig
from gtmlab_agent.llm.gateway import ROLES, AgentDisabled, Gateway, LLMRole

log = logging.getLogger(__name__)
SYSTEM = Ctx(role="system", team_id=None, actor_id="survey_options")


class OptionOutputError(ValueError):
    """The model answered, but not with something we can store."""


@dataclass(frozen=True)
class OptionClass:
    category: str
    interest: str | None = None
    channel: str | None = None


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str
    interest: str
    channel: str


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")
    options: list[_Item]


class OptionClassifier(Protocol):
    method: str  # 'keywords' | 'llm'
    model: str | None

    async def classify(
        self,
        wording: str,
        options: list[str],
        vertical: str,
        pcfg: PollConfig,
        market: MarketConfig,
    ) -> list[OptionClass]: ...


# ---- keyword fallback ----


def classify_keywords(
    options: list[str],
    vertical: str,
    pcfg: PollConfig,
    market: MarketConfig,
    ccfg: ClassifierConfig,
) -> list[OptionClass]:
    """Deterministic. The first category (config order) with a keyword hit wins, else the config's
    fallback. The interest is the first of the vertical's whose classifier keywords hit; the
    channel is the first whose id or label is named."""
    cats = [(c.id, Keywords.of(list(c.keywords))) for c in pcfg.categories]
    allowed = ccfg.interest_ids(vertical)
    channels = [(c.id, Keywords.of([c.id.replace("_", " "), c.label_es])) for c in market.channels]
    out = []
    for raw in options:
        text = normalize(raw)
        category = next((cid for cid, kw in cats if kw.hit(text)), pcfg.fallback)
        interest = next(
            (i for i, kw in ccfg.interests.items() if i in allowed and kw.hit(text)), None
        )
        channel = next((cid for cid, kw in channels if kw.hit(text)), None)
        out.append(OptionClass(category, interest, channel))
    return out


# ---- LLM path ----


def output_schema(pcfg: PollConfig, market: MarketConfig, vertical: str) -> dict[str, Any]:
    """Structured-output format with closed enums. An empty string means "none"."""
    interests = [i.id for i in market.verticals[vertical]] + [""]
    item = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": [c.id for c in pcfg.categories]},
            "interest": {"type": "string", "enum": interests},
            "channel": {"type": "string", "enum": [c.id for c in market.channels] + [""]},
        },
        "required": ["category", "interest", "channel"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {"options": {"type": "array", "items": item}},
            "required": ["options"],
            "additionalProperties": False,
        },
    }


def parse(
    text: str, n: int, pcfg: PollConfig, market: MarketConfig, vertical: str
) -> list[OptionClass]:
    """Strict check of the model's JSON against the schema, the closed lists and the count."""
    try:
        out = _Out.model_validate_json(text)
    except ValidationError as e:
        raise OptionOutputError(f"invalid structured output: {e.error_count()} errors") from e
    if len(out.options) != n:
        raise OptionOutputError(f"expected {n} options, got {len(out.options)}")
    cats = {c.id for c in pcfg.categories}
    interests = {i.id for i in market.verticals[vertical]}
    channels = {c.id for c in market.channels}
    res = []
    for it in out.options:
        if it.category not in cats:
            raise OptionOutputError(f"unknown category {it.category!r}")
        if it.interest and it.interest not in interests:
            raise OptionOutputError(f"interest outside vertical {vertical!r}: {it.interest!r}")
        if it.channel and it.channel not in channels:
            raise OptionOutputError(f"unknown channel {it.channel!r}")
        res.append(OptionClass(it.category, it.interest or None, it.channel or None))
    return res


def _untrusted(text: str) -> str:
    return re.sub(r"</?\s*encuesta\s*>", "", text, flags=re.IGNORECASE)


def build_prompt(
    wording: str, options: list[str], vertical: str, pcfg: PollConfig, market: MarketConfig
) -> str:
    fallback = pcfg.fallback
    cats = "\n".join(
        f"- {c.id}: {c.label_es}" + (" (la de siempre)" if c.id == fallback else "")
        for c in pcfg.categories
    )
    interests = "\n".join(f"- {i.id}: {i.label_es}" for i in market.verticals[vertical])
    channels = "\n".join(f"- {c.id}: {c.label_es}" for c in market.channels)
    opts = "\n".join(f"{k + 1}. {_untrusted(o)}" for k, o in enumerate(options))
    return (
        f"Categorías válidas (id: descripción):\n{cats}\n\n"
        f"Intereses válidos (id: descripción):\n{interests}\n\n"
        f"Canales válidos (id: descripción):\n{channels}\n\n"
        f"<encuesta>\nPregunta: {_untrusted(wording)}\nOpciones:\n{opts}\n</encuesta>"
    )


class LLMOptionClassifier:
    """`OptionClassifier` backed by one structured Haiku call. Raises instead of guessing."""

    method = "llm"

    def __init__(self, gateway: Gateway, *, log_as: LLMRole | None = None):
        self._gateway = gateway
        self._log_as = log_as
        self.model: str | None = ROLES["survey_options"].model

    async def classify(
        self,
        wording: str,
        options: list[str],
        vertical: str,
        pcfg: PollConfig,
        market: MarketConfig,
    ) -> list[OptionClass]:
        _, system = prompts.load("survey_options")
        result = await self._gateway.complete(  # AgentDisabled propagates: kill switch, cap
            role="survey_options",
            ctx=SYSTEM,
            system=system,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": build_prompt(wording, options, vertical, pcfg, market),
                        }
                    ],
                }
            ],
            output_format=output_schema(pcfg, market, vertical),
            log_as=self._log_as,
        )
        if result.stop_reason == "refusal":
            raise OptionOutputError("model refused")
        return parse(result.text, len(options), pcfg, market, vertical)


# ---- cached classify ----


def input_hash(vertical: str, options: list[str], pcfg: PollConfig, wording: str = "") -> str:
    """The cache key: what the classification depends on. Since survey-options-v3 the wording
    picks the interest of options that don't name one, and the prompt version and model are part
    of the key, so a new prompt or model reads options afresh (stored surveys keep theirs)."""
    version, _ = prompts.load("survey_options")
    canonical = json.dumps(
        {
            "vertical": vertical,
            "options": [normalize(o) for o in options],
            "categories": [c.id for c in pcfg.categories],
            "wording": normalize(wording),
            "prompt": version,
            "model": ROLES["survey_options"].model,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def to_json(items: list[OptionClass]) -> list[dict[str, Any]]:
    return [{"category": c.category, "interest": c.interest, "channel": c.channel} for c in items]


def _from_json(raw: list[dict[str, Any]]) -> list[OptionClass]:
    return [OptionClass(r["category"], r.get("interest"), r.get("channel")) for r in raw]


async def classify_options(
    pool: Pool,
    wording: str,
    options: list[str],
    vertical: str,
    pcfg: PollConfig,
    market: MarketConfig,
    ccfg: ClassifierConfig,
    *,
    llm: OptionClassifier | None = None,
) -> tuple[list[OptionClass], str]:
    """The options' categories and who made them ('llm' or 'keywords'), through the cache.
    Runs as `system`: the cache isn't team data. Concurrent callers converge on the first row."""
    h = input_hash(vertical, options, pcfg, wording)
    select = "select output, method from option_classification where input_hash = %s"
    async with scoped_tx(pool, SYSTEM) as conn:
        row = await (await conn.execute(select, (h,))).fetchone()
    if row is None:
        by: OptionClassifier | None = None
        items: list[OptionClass] | None = None
        if llm is not None:
            try:
                items = await llm.classify(wording, options, vertical, pcfg, market)
                by = llm
            except AgentDisabled:  # kill switch or spend cap: expected, no traceback
                log.info("agent disabled, classifying survey options with keywords")
            except Exception:  # any LLM failure falls back to keywords
                log.exception("survey option classifier %s failed, using keywords", llm.model)
        if items is None:
            items = classify_keywords(options, vertical, pcfg, market, ccfg)
        method, model = (by.method, by.model) if by else ("keywords", None)
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute(
                "insert into option_classification (input_hash, input, output, method, model)"
                " values (%s, %s, %s, %s, %s) on conflict (input_hash) do nothing",
                (
                    h,
                    json.dumps({"vertical": vertical, "options": options}, ensure_ascii=False),
                    json.dumps(to_json(items), ensure_ascii=False),
                    method,
                    model,
                ),
            )
            row = await (await conn.execute(select, (h,))).fetchone()
    assert row is not None
    return _from_json(row["output"]), row["method"]


def make_option_classifier(settings: Any, gateway: Gateway) -> OptionClassifier | None:
    """LLM on a real backend (or when `survey_llm` forces it), keywords otherwise. With
    AGENT_ENABLED=0 only platform routes run, so no LLM either."""
    if settings.agent_enabled and (settings.llm_backend != "fake" or settings.survey_llm):
        return LLMOptionClassifier(gateway)
    return None
