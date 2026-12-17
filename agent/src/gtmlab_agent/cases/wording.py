"""Optional LLM wording pass over a case narrative (spec 002 FR-07, design §9.4).

The deterministic narrative (`service.fill`) is the source of truth: every number and name in it
comes from data (ADR-0001). The pass only rewrites the tone. It is off by default
(`Settings.case_wording_llm`) and never blocks a read: on any failure (kill switch, spend cap,
refusal, timeout, or output that drops or adds a number or changes a value) the reader gets the
deterministic text.

Caching: the rewrite is stored in `case_wording` under the hash of (prompt version, model,
deterministic text), so the same inputs give the same text. Fallbacks aren't stored, so a later
read retries; a hash that failed is remembered in-process to avoid a paid call on every poll.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Iterable
from typing import Any, Literal

from gtmlab_agent import prompts
from gtmlab_agent.cases.service import fmt_value
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.llm.gateway import ROLES, Gateway, LLMRole

log = logging.getLogger(__name__)

SYSTEM = Ctx(role="system", team_id=None, actor_id="case_wording")
TIMEOUT_S = 8.0
MAX_GROWTH = 1.5  # the prompt asks for at most +30%; this is the hard check
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_FAILED: set[str] = set()  # hashes the model got wrong, this process only

Source = Literal["template", "llm"]


class WordingError(ValueError):
    """The model answered, but not with a faithful rewrite."""


def numbers(text: str) -> set[str]:
    return set(NUMBER.findall(text))


def check(original: str, rewritten: str, keep: Iterable[str] = ()) -> str:
    """Return the rewrite if it preserves the original's facts, else raise `WordingError`.

    Every number must appear verbatim and no new one may appear; every `keep` value (zone and
    channel names, formatted values from the trigger) must still be in the text.
    """
    out = rewritten.strip()
    if not out:
        raise WordingError("empty")
    if numbers(out) != numbers(original):
        raise WordingError(f"numbers changed: {sorted(numbers(original) ^ numbers(out))}")
    if re.search(r"[{}]|</?narrative>", out):
        raise WordingError("placeholder or tag in output")
    if missing := [k for k in keep if k and k not in out]:
        raise WordingError(f"values missing: {missing}")
    if len(out) > len(original) * MAX_GROWTH + 20:
        raise WordingError("too long")
    return out


def input_hash(text: str) -> str:
    version, _ = prompts.load("case_wording")
    payload = {"prompt": version, "model": ROLES["case_wording"].model, "text": text}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _untrusted(text: str) -> str:
    return re.sub(r"</?\s*narrative\s*>", "", text, flags=re.IGNORECASE)


async def rewrite(
    gateway: Gateway, text: str, keep: Iterable[str] = (), *, log_as: LLMRole | None = None
) -> str:
    """One LLM call. Raises on kill switch, refusal or an unfaithful answer."""
    _, system = prompts.load("case_wording")
    result = await gateway.complete(  # AgentDisabled propagates
        role="case_wording",
        ctx=SYSTEM,
        system=system,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"<narrative>\n{_untrusted(text)}\n</narrative>"}
                ],
            }
        ],
        log_as=log_as,
    )
    if result.stop_reason == "refusal":
        raise WordingError("model refused")
    return check(text, result.text, keep)


async def reword(
    pool: Pool,
    gateway: Gateway,
    text: str,
    keep: Iterable[str] = (),
    *,
    cache_only: bool = False,
) -> tuple[str, Source]:
    """The text to show for deterministic narrative `text`, and where it came from.

    Never raises: any failure returns `(text, "template")`. `cache_only` serves staff views: they
    see the wording the team saw, and never trigger a paid call.
    """
    keep = list(keep)
    try:
        h = input_hash(text)
        async with scoped_tx(pool, SYSTEM) as conn:
            row = await (
                await conn.execute("select output from case_wording where input_hash = %s", (h,))
            ).fetchone()
        if row:
            return row["output"], "llm"
        if cache_only or h in _FAILED:
            return text, "template"
        try:
            out = await asyncio.wait_for(rewrite(gateway, text, keep), TIMEOUT_S)
        except Exception as e:
            if type(e).__name__ != "AgentDisabled":  # kill switch is expected, retry later
                _FAILED.add(h)
                log.warning("case wording failed (%s), using the template text", e)
            return text, "template"
        async with scoped_tx(pool, SYSTEM) as conn:
            await conn.execute(
                "insert into case_wording (input_hash, output, model, prompt_version)"
                " values (%s, %s, %s, %s) on conflict (input_hash) do nothing",
                (h, out, ROLES["case_wording"].model, prompts.load("case_wording")[0]),
            )
            row = await (
                await conn.execute("select output from case_wording where input_hash = %s", (h,))
            ).fetchone()
        return (row["output"] if row else out), "llm"
    except Exception:  # cache or DB trouble must not break the case list
        log.exception("case wording lookup failed, using the template text")
        return text, "template"


async def apply(
    pool: Pool,
    gateway: Gateway,
    items: list[dict[str, Any]],
    *,
    enabled: bool,
    cache_only: bool = False,
) -> list[dict[str, Any]]:
    """Reword the narrative of each open case in `items` (output of `service.list_cases`).

    Adds `narrative_source` (`template` or `llm`) to every item. Only open cases can trigger a
    model call; resolved and expired ones show the cached wording if the team saw one.
    """

    async def one(item: dict[str, Any]) -> None:
        item["narrative_source"] = "template"
        if not enabled:
            return
        keep = [
            fmt_value(v) for v in (item.get("trigger_values") or {}).values() if isinstance(v, str)
        ]
        item["narrative"], item["narrative_source"] = await reword(
            pool,
            gateway,
            item["narrative"],
            keep,
            cache_only=cache_only or item["status"] != "open",
        )

    await asyncio.gather(*(one(i) for i in items))
    return items
