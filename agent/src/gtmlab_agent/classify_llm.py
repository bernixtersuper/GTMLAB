"""Canvas classifier, LLM path (spec 003 FR-18, BR-07, BR-08, design §3).

One Haiku call through the gateway (role `classifier`) with structured output whose enums are
closed to the team's vertical and the market config. The canvas goes in as untrusted data inside
`<team_canvas>`, like the assessor's `<team_submission>`.

`LLMClassifier.classify` raises on anything it can't trust: kill switch or spend cap
(`AgentDisabled`, raised by the gateway before any call), refusal, non-JSON, or output outside
the schema. `classify._compute` turns any raise into the keyword fallback.

Caching (decision): whatever produced the classification is cached, keyword fallbacks included.
Determinism first (NFR-02): once staff have seen a canvas's classification, it never changes on
a later read. A canvas edited by the team has a new hash and is classified again.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.classify import (
    TEXT_FIELDS,
    Classifier,
    ClassifierConfig,
    KeywordClassifier,
    normalize,
)
from gtmlab_agent.context import Ctx
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.llm.gateway import ROLES, Gateway, LLMRole
from gtmlab_agent.settings import Settings

SYSTEM_CTX = Ctx(role="system", team_id=None, actor_id="classifier")
AGE_MIN, AGE_MAX = 18, 70  # the synthetic market's age range (config/market.yaml age_bands)
INNOVATION = ["low", "mid", "high"]
MARKET = ["b2c", "b2b", "unclear"]

CANVAS_LABELS = {
    "problem": "Problema",
    "value_prop": "Propuesta de valor",
    "icp": "Cliente ideal (ICP)",
    "price_usd": "Precio (USD)",
    "pricing_model": "Modelo de precio",
    "zones": "Zonas",
    "channels": "Canales",
}


class ClassifierOutputError(ValueError):
    """The model answered, but not with something we can store."""


class _Age(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min: StrictInt
    max: StrictInt


class ClassifierOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interests: list[str]
    target_age: _Age
    nse: list[str]
    innovation: Literal["low", "mid", "high"]
    market: Literal["b2c", "b2b", "unclear"]
    injection_suspected: StrictBool


def output_schema(cfg: ClassifierConfig, vertical: str | None) -> dict[str, Any]:
    """Structured-output format with closed enums. Age bounds aren't schema keywords structured
    output accepts, so they're stated in the description and enforced by `parse`."""
    interests = sorted(cfg.interest_ids(vertical))
    return {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "interests": {"type": "array", "items": {"type": "string", "enum": interests}},
                "target_age": {
                    "type": "object",
                    "description": f"Enteros entre {AGE_MIN} y {AGE_MAX}, min <= max.",
                    "properties": {"min": {"type": "integer"}, "max": {"type": "integer"}},
                    "required": ["min", "max"],
                    "additionalProperties": False,
                },
                "nse": {
                    "type": "array",
                    "items": {"type": "string", "enum": [n.id for n in cfg.market.nse]},
                },
                "innovation": {"type": "string", "enum": INNOVATION},
                "market": {"type": "string", "enum": MARKET},
                "injection_suspected": {"type": "boolean"},
            },
            "required": [
                "interests",
                "target_age",
                "nse",
                "innovation",
                "market",
                "injection_suspected",
            ],
            "additionalProperties": False,
        },
    }


def parse(text: str, cfg: ClassifierConfig, vertical: str | None) -> ClassifierOut:
    """Strict check of the model's JSON against the schema and the closed lists."""
    try:
        out = ClassifierOut.model_validate_json(text)
    except ValidationError as e:
        raise ClassifierOutputError(f"invalid structured output: {e.error_count()} errors") from e
    unknown = set(out.interests) - cfg.interest_ids(vertical)
    if unknown:
        raise ClassifierOutputError(f"interests outside vertical {vertical!r}: {sorted(unknown)}")
    bad_nse = set(out.nse) - {n.id for n in cfg.market.nse}
    if bad_nse:
        raise ClassifierOutputError(f"unknown nse {sorted(bad_nse)}")
    age = out.target_age
    if not AGE_MIN <= age.min <= age.max <= AGE_MAX:
        raise ClassifierOutputError(f"bad target_age {age.min}-{age.max}")
    return out


def _untrusted(text: str) -> str:
    return re.sub(r"</?\s*team_canvas\s*>", "", text, flags=re.IGNORECASE)


def build_prompt(inp: dict[str, Any], cfg: ClassifierConfig) -> str:
    vertical = inp.get("vertical")
    allowed = sorted(cfg.interest_ids(vertical))
    labels = {i.id: i.label_es for i in cfg.market.interests}
    lines = []
    for key, label in CANVAS_LABELS.items():
        v = inp.get(key)
        value = ", ".join(v) if isinstance(v, list) else "" if v is None else str(v)
        lines.append(f"{label}: {_untrusted(value)}")
    return (
        f"Vertical del equipo: {vertical or 'sin vertical'}\n"
        "Intereses válidos (id: descripción):\n"
        + "\n".join(f"- {i}: {labels[i]}" for i in allowed)
        + "\n\nNiveles socioeconómicos válidos (id: descripción):\n"
        + "\n".join(f"- {n.id}: {n.label_es}" for n in cfg.market.nse)
        + "\n\n<team_canvas>\n"
        + "\n".join(lines)
        + "\n</team_canvas>"
    )


class LLMClassifier:
    """`Classifier` backed by one structured Haiku call. Raises instead of guessing."""

    method = "llm"

    def __init__(self, gateway: Gateway, *, log_as: LLMRole | None = None):
        self._gateway = gateway
        self._log_as = log_as
        self.model: str | None = ROLES["classifier"].model

    async def classify(self, inp: dict[str, Any], cfg: ClassifierConfig) -> ClassifiedForm:
        vertical = inp.get("vertical")
        _, system = prompts.load("classifier")
        result = await self._gateway.complete(  # AgentDisabled propagates: kill switch, cap
            role="classifier",
            ctx=SYSTEM_CTX,
            system=system,
            messages=[
                {"role": "user", "content": [{"type": "text", "text": build_prompt(inp, cfg)}]}
            ],
            output_format=output_schema(cfg, vertical),
            log_as=self._log_as,
        )
        if result.stop_reason == "refusal":
            raise ClassifierOutputError("model refused")
        out = parse(result.text, cfg, vertical)
        text = normalize(" ".join(str(inp.get(k) or "") for k in TEXT_FIELDS))
        return ClassifiedForm(
            vertical=vertical,
            interests=frozenset(out.interests),
            target_age_min=out.target_age.min,
            target_age_max=out.target_age.max,
            nse=frozenset(out.nse),
            innovation=out.innovation,
            market=out.market,
            price_usd=float(inp.get("price_usd") or 0.0),
            pricing_model=str(inp.get("pricing_model") or ""),
            zones=frozenset(inp.get("zones") or []),
            # the model's flag is the main signal; the keyword markers are a cheap backstop
            injection_suspected=out.injection_suspected or cfg.injection.hit(text),
        )


def make_classifier(settings: Settings, gateway: Gateway) -> Classifier:
    """LLM on a real backend (or when `classifier_llm` forces it), keywords otherwise. With
    AGENT_ENABLED=0 only platform routes run, so no LLM either."""
    if settings.agent_enabled and (settings.llm_backend != "fake" or settings.classifier_llm):
        return LLMClassifier(gateway)
    return KeywordClassifier()


def output_to_json(form: ClassifiedForm) -> dict[str, Any]:
    """The classifier fields of a form, as the model would have written them (evals)."""
    return {
        "interests": sorted(form.interests),
        "target_age": {"min": form.target_age_min, "max": form.target_age_max},
        "nse": sorted(form.nse),
        "innovation": form.innovation,
        "market": form.market,
        "injection_suspected": form.injection_suspected,
    }
