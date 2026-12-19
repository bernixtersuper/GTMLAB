"""Influencer pitch reader (spec 002 FR-14, ADR-0001, NFR-03).

A team's pitch to an influencer gets one closed category (`influencer_approach.pitch_categories` in
config/market.yaml, or `none`). Keywords alone missed rephrased pitches and punished a good one for a
stray word ("aprovechá"), so one structured call through the gateway (role `influencer_pitch`)
reads it by meaning. The model only picks the category: the reply comes from the fit rules
(`engine/approach.py`).

`LLMPitchClassifier.classify` raises on anything it can't trust (kill switch, spend cap, refusal,
ids outside the enum); `read_pitch` turns any raise into the keyword fallback. Both are cached by
input hash in `pitch_classification`, so the same pitch always reads the same (NFR-03).
"""

import hashlib
import json
import logging
import re
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.classify import normalize
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.engine.approach import NO_PITCH, ApproachConfig, classify_pitch
from gtmlab_agent.llm.gateway import ROLES, AgentDisabled, Gateway, LLMRole

log = logging.getLogger(__name__)
SYSTEM = Ctx(role="system", team_id=None, actor_id="influencer_pitch")


class PitchOutputError(ValueError):
    """The model answered, but not with something we can store."""


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str


class PitchClassifier(Protocol):
    method: str  # 'keywords' | 'llm'
    model: str | None

    async def classify(self, pitch: str, cfg: ApproachConfig) -> str: ...


def category_ids(cfg: ApproachConfig) -> list[str]:
    return [c.id for c in cfg.pitch_categories] + [NO_PITCH]


def output_schema(cfg: ApproachConfig) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {"category": {"type": "string", "enum": category_ids(cfg)}},
            "required": ["category"],
            "additionalProperties": False,
        },
    }


def parse(text: str, cfg: ApproachConfig) -> str:
    try:
        out = _Out.model_validate_json(text)
    except ValidationError as e:
        raise PitchOutputError(f"invalid structured output: {e.error_count()} errors") from e
    if out.category not in category_ids(cfg):
        raise PitchOutputError(f"unknown category {out.category!r}")
    return out.category


def _untrusted(text: str) -> str:
    return re.sub(r"</?\s*mensaje\s*>", "", text, flags=re.IGNORECASE)


def build_prompt(pitch: str, cfg: ApproachConfig) -> str:
    cats = "\n".join(f"- {c.id}: {c.description_es or c.id}" for c in cfg.pitch_categories)
    return (
        f"Categorías válidas (id: descripción):\n{cats}\n"
        f"- {NO_PITCH}: ninguna de las anteriores se nota en el mensaje\n\n"
        f"<mensaje>\n{_untrusted(pitch)}\n</mensaje>"
    )


class LLMPitchClassifier:
    """`PitchClassifier` backed by one structured call. Raises instead of guessing."""

    method = "llm"

    def __init__(self, gateway: Gateway, *, log_as: LLMRole | None = None):
        self._gateway = gateway
        self._log_as = log_as
        self.model: str | None = ROLES["influencer_pitch"].model

    async def classify(self, pitch: str, cfg: ApproachConfig) -> str:
        _, system = prompts.load("influencer_pitch")
        result = await self._gateway.complete(  # AgentDisabled propagates: kill switch, cap
            role="influencer_pitch",
            ctx=SYSTEM,
            system=system,
            messages=[
                {"role": "user", "content": [{"type": "text", "text": build_prompt(pitch, cfg)}]}
            ],
            output_format=output_schema(cfg),
            log_as=self._log_as,
        )
        if result.stop_reason == "refusal":
            raise PitchOutputError("model refused")
        return parse(result.text, cfg)


def input_hash(pitch: str, cfg: ApproachConfig) -> str:
    """The cache key: the pitch, the categories, the prompt version and the model."""
    version, _ = prompts.load("influencer_pitch")
    canonical = json.dumps(
        {
            "pitch": normalize(pitch),
            "categories": category_ids(cfg),
            "prompt": version,
            "model": ROLES["influencer_pitch"].model,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def read_pitch(
    pool: Pool, pitch: str | None, cfg: ApproachConfig, *, llm: PitchClassifier | None = None
) -> str:
    """The pitch's category through the cache: the LLM's, or keywords when it's off or fails.
    No pitch is `none` without a call. Runs as `system`: the cache isn't team data."""
    if not normalize(pitch or ""):
        return NO_PITCH
    assert pitch is not None
    if llm is None:
        return classify_pitch(pitch, cfg)
    h = input_hash(pitch, cfg)
    select = "select output, method from pitch_classification where input_hash = %s"
    async with scoped_tx(pool, SYSTEM) as conn:
        row = await (await conn.execute(select, (h,))).fetchone()
    if row is None:
        category: str | None = None
        try:
            category = await llm.classify(pitch, cfg)
        except AgentDisabled:  # kill switch or spend cap: expected, no traceback
            log.info("agent disabled, reading the influencer pitch with keywords")
        except Exception:  # any LLM failure falls back to keywords
            log.exception("influencer pitch reader %s failed, using keywords", llm.model)
        method, model = ("llm", llm.model) if category is not None else ("keywords", None)
        if category is None:
            category = classify_pitch(pitch, cfg)
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute(
                "insert into pitch_classification (input_hash, input, output, method, model)"
                " values (%s, %s, %s, %s, %s) on conflict (input_hash) do nothing",
                (
                    h,
                    json.dumps({"pitch": pitch}, ensure_ascii=False),
                    json.dumps({"category": category}),
                    method,
                    model,
                ),
            )
            row = await (await conn.execute(select, (h,))).fetchone()
    assert row is not None
    return str(row["output"]["category"])


def make_pitch_classifier(settings: Any, gateway: Gateway) -> PitchClassifier | None:
    """LLM on a real backend (or when `survey_llm` forces it, like the option reader), keywords
    otherwise. With AGENT_ENABLED=0 only platform routes run, so no LLM either."""
    if settings.agent_enabled and (settings.llm_backend != "fake" or settings.survey_llm):
        return LLMPitchClassifier(gateway)
    return None
