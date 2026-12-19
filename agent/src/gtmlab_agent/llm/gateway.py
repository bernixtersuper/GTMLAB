"""LLM gateway: the only path to a model (design §7, NFR-07, NFR-01, ADR-0007).

Picks model and effort per role, adds the cache breakpoint, refuses calls when the kill switch is
off, logs every call with its USD cost to `llm_call`, and trips the switch at the spend cap.
"""

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.llm import pricing
from gtmlab_agent.llm.types import Backend, Effort, LLMResult, Message, OnDelta

log = logging.getLogger(__name__)

LLMRole = Literal[
    "assessor",
    "brief",
    "jury_qa",
    "classifier",
    "market_chat",
    "influencer",
    "survey_options",
    "influencer_pitch",
    "case_wording",
    "eval",
]


@dataclass(frozen=True)
class RetryPolicy:
    """Retries of a throttled call (#183): `retries` more attempts, sleeping about
    min(cap_s, base_s * 2**n) each, half fixed and half random so callers spread out."""

    retries: int
    base_s: float
    cap_s: float

    def delay(self, attempt: int, rand: Callable[[], float] = random.random) -> float:
        d = min(self.cap_s, self.base_s * 2.0**attempt)
        return d / 2 + rand() * d / 2


# Prod quotas are 25 requests/min for Opus 4.6 and 50 for Sonnet 4.6 (#182), so ten teams acting
# at once get throttled. Nobody waits on a background call: its sleeps add up to 50-100 s, enough to
# outlast a one-minute quota window. A call a person waits on keeps under ~6 s of sleep (CloudFront
# closes the request at 60 s, and these roles fall back to a template or a retry button). A stream
# gets one short retry, only before its first token.
BACKGROUND = RetryPolicy(retries=5, base_s=4.0, cap_s=40.0)
WAITING = RetryPolicy(retries=2, base_s=1.0, cap_s=4.0)
INTERACTIVE = RetryPolicy(retries=1, base_s=1.0, cap_s=1.0)

# Bedrock throttling and overload: HTTP status, or the stream's error frame (status 200, the error
# type in the body). anthropic is imported only in llm/bedrock.py, so this reads attributes.
THROTTLE_STATUS = frozenset({429, 503, 529})
THROTTLE_TYPES = frozenset(
    {"throttlingexception", "serviceunavailableexception", "rate_limit_error", "overloaded_error"}
)


def is_throttle(e: BaseException) -> bool:
    if getattr(e, "status_code", None) in THROTTLE_STATUS:
        return True
    body = getattr(e, "body", None)
    err = body.get("error") if isinstance(body, dict) else None
    kind = err.get("type") if isinstance(err, dict) else None
    return isinstance(kind, str) and kind.lower() in THROTTLE_TYPES


@dataclass(frozen=True)
class RoleConfig:
    model: str
    effort: Effort
    max_tokens: int
    # 0.0 for pure classification (two runs must agree). Ignored where the model or `thinking`
    # rules it out (llm/bedrock.py).
    temperature: float | None = None
    # Adaptive thinking: single-shot smart roles only. Roles with a tool loop keep it off, so no
    # thinking blocks travel through the stored message history.
    thinking: bool = False
    retry: RetryPolicy = WAITING


# Owner decision, 17 Dec: reasoning quality over cost. Smart roles run at high effort and pure
# classification at temperature 0 (ADR-0011). 18 Dec, during the event: the fast roles moved from
# medium to high effort too (answers read thin), with room in max_tokens; `eval` stays at medium.
# Survey options run on the smart model: low volume, cached, and a wrong reading costs a team a
# survey. The canvas classifier stays fast: it feeds launches, so it doesn't move mid-event.
ROLES: dict[LLMRole, RoleConfig] = {
    # tool loop: no thinking blocks
    "jury_qa": RoleConfig(pricing.SMART, "high", 1500, retry=INTERACTIVE),
    "market_chat": RoleConfig(pricing.FAST, "high", 2000, retry=INTERACTIVE),
    # max_tokens covers the thinking tokens as well as the answer
    # runs after the response (FR-07, 002 FR-09): it can wait out the quota window
    "assessor": RoleConfig(pricing.SMART, "high", 8000, thinking=True, retry=BACKGROUND),
    "brief": RoleConfig(pricing.SMART, "high", 8000, thinking=True),
    # spec 003 FR-18: one short structured answer per canvas, cached by input hash
    "classifier": RoleConfig(pricing.FAST, "high", 900, temperature=0.0),
    # spec 002 FR-14: one short reply wording per approach, stored with the reply
    "influencer": RoleConfig(pricing.FAST, "high", 600),
    # spec 003 FR-13: one structured answer per survey (its options), cached by input hash
    "survey_options": RoleConfig(pricing.SMART, "high", 800, temperature=0.0),
    # spec 002 FR-14: one category per influencer pitch, cached by input hash (18 Dec)
    "influencer_pitch": RoleConfig(pricing.SMART, "high", 300, temperature=0.0),
    # spec 002 FR-07: short rewrite of one case narrative, cached by input hash
    "case_wording": RoleConfig(pricing.FAST, "high", 1200),
    "eval": RoleConfig(pricing.FAST, "medium", 1500),
}

# Haiku 5.5 bills the whole request at 5x above 100k input tokens (design §7). Conservative guess:
# ~3 characters per token for Spanish text and JSON.
WARN_RATIO = Decimal("0.8")  # the organizer panel warns at this share of the spend cap
CRITICAL_RATIO = Decimal("0.95")  # banner turns red, toast and an organizers-only staff message
CAP_FLAG = "spend_cap_usd"  # effective cap, editable at runtime (#162)
CRITICAL_FLAG = "spend_warned_95"  # the cap value the 95% message was already sent for
CAP_CACHE_S = 5.0
ORGANIZERS_ONLY = ["__organizers__"]  # staff_message.targets no team can match (migration 035)

# One sentence for every LLM-backed feature that falls back while the agent is off (#162).
AI_PAUSED_NOTE = "La IA está pausada por la organización; el juego sigue."
MAX_PROMPT_TOKENS = 90_000
CHARS_PER_TOKEN = 3

REFUSAL_TEXT = (
    "Perdón, no puedo ayudarte con eso. Si es sobre tu idea, tus lanzamientos o las reglas, "
    "reformulalo y seguimos."
)


class AgentDisabled(Exception):
    """The kill switch is off (organizer toggle or spend cap). Platform routes keep working."""


class PromptTooLarge(Exception):
    pass


class Gateway:
    def __init__(
        self,
        pool: Pool,
        backend: Backend,
        *,
        spend_cap_usd: Decimal,
        meter_since: datetime | None = None,
        max_cap_usd: Decimal = Decimal("400"),
        cap_cache_s: float = CAP_CACHE_S,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._pool = pool
        self._backend = backend
        self._cap = spend_cap_usd  # the env value: seed and fallback when the flag is missing
        self._since = meter_since
        self._max_cap = max_cap_usd
        self._cache_s = cap_cache_s
        self._cached: tuple[float, Decimal] | None = None
        self.sleep = sleep  # tests replace it so a throttle retry does not wait

    async def agent_enabled(self) -> bool:
        async with self._pool.connection() as conn:
            row = await (
                await conn.execute("select value from app_flag where key = 'agent_enabled'")
            ).fetchone()
        return bool(row and row["value"] is True)

    async def set_agent_enabled(self, enabled: bool, *, by: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "update app_flag set value = %s, updated_at = now(), updated_by = %s"
                " where key = 'agent_enabled'",
                (json.dumps(enabled), by),
            )

    async def spent_usd(self) -> Decimal:
        async with self._pool.connection() as conn:
            row = await (
                await conn.execute(
                    "select coalesce(sum(usd), 0) as s from llm_call"
                    " where %s::timestamptz is null or at >= %s",
                    (self._since, self._since),
                )
            ).fetchone()
        return Decimal(row["s"]) if row else Decimal(0)

    @property
    def max_cap_usd(self) -> Decimal:
        return self._max_cap

    async def seed_cap(self) -> None:
        """First boot: store the env cap in `app_flag`. Later boots keep the organizer's value."""
        async with self._pool.connection() as conn:
            await conn.execute(
                "insert into app_flag (key, value, updated_by) values (%s, %s::jsonb, 'boot')"
                " on conflict (key) do nothing",
                (CAP_FLAG, json.dumps(str(self._cap))),
            )

    async def cap_usd(self) -> Decimal:
        """The effective cap: the `app_flag` value, cached for a few seconds."""
        now = time.monotonic()
        if self._cached and now - self._cached[0] < self._cache_s:
            return self._cached[1]
        async with self._pool.connection() as conn:
            row = await (
                await conn.execute("select value from app_flag where key = %s", (CAP_FLAG,))
            ).fetchone()
        try:
            cap = Decimal(str(row["value"])) if row else self._cap
        except ArithmeticError:
            cap = self._cap
        self._cached = (now, cap)
        return cap

    async def raise_cap(self, new_cap: Decimal, *, by: str, reason: str) -> tuple[Decimal, Decimal]:
        """Raise the cap, audited, in one transaction. Returns (old, new). The caller validated the
        range; the row lock makes two organizers raising at once apply one after the other."""
        async with self._pool.connection() as conn, conn.transaction():
            await conn.execute(
                "insert into app_flag (key, value, updated_by) values (%s, %s::jsonb, 'boot')"
                " on conflict (key) do nothing",
                (CAP_FLAG, json.dumps(str(self._cap))),
            )
            row = await (
                await conn.execute(
                    "select value from app_flag where key = %s for update", (CAP_FLAG,)
                )
            ).fetchone()
            assert row
            old = Decimal(str(row["value"]))
            if not old < new_cap <= self._max_cap:
                raise ValueError("cap out of range")
            await conn.execute(
                "update app_flag set value = %s::jsonb, updated_at = now(), updated_by = %s"
                " where key = %s",
                (json.dumps(str(new_cap)), by, CAP_FLAG),
            )
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, kind, input)"
                " values ('organizer', %s, 'spend_cap_raised', %s::jsonb)",
                (by, json.dumps({"from": str(old), "to": str(new_cap), "reason": reason})),
            )
        self._cached = None
        return old, new_cap

    async def spend_status(self) -> dict[str, Any]:
        """Spend against the effective cap for the organizer panel. `warning` turns on at 80% of
        the cap, `critical` at 95%."""
        spent = await self.spent_usd()
        cap = await self.cap_usd()
        return {
            "spent_usd": str(spent),
            "cap_usd": str(cap),
            "max_cap_usd": str(self._max_cap),
            "warning": spent >= cap * WARN_RATIO,
            "critical": spent >= cap * CRITICAL_RATIO,
            "over_cap": spent >= cap,
        }

    async def _warn_organizers(self, spent: Decimal, cap: Decimal) -> None:
        """One staff message to organizers when spend crosses 95% of this cap value."""
        async with self._pool.connection() as conn:
            fresh = await conn.execute(
                "insert into app_flag (key, value, updated_by) values (%s, %s::jsonb, 'spend')"
                " on conflict (key) do update set value = excluded.value, updated_at = now()"
                " where app_flag.value is distinct from excluded.value returning key",
                (CRITICAL_FLAG, json.dumps(str(cap))),
            )
            if fresh.rowcount == 0:
                return
        pct = int(spent * 100 / cap)
        body = (
            f"El gasto de IA llegó al {pct}% del tope (USD {spent:.2f} de USD {cap:.0f}). "
            "Subí el tope desde el panel del organizador o la IA se pausa sola; el juego sigue."
        )
        ctx = Ctx(role="organizer", team_id=None, actor_id="spend_cap")
        try:
            async with scoped_tx(self._pool, ctx) as conn:
                await conn.execute(
                    "insert into staff_message (body, level, targets, sent_by, sent_by_role)"
                    " values (%s, 'urgent', %s, 'spend_cap', 'organizer')",
                    (body, ORGANIZERS_ONLY),
                )
        except Exception:
            async with self._pool.connection() as conn:  # re-arm: the next call tries again
                await conn.execute("delete from app_flag where key = %s", (CRITICAL_FLAG,))
            raise

    async def complete(
        self,
        *,
        role: LLMRole,
        ctx: Ctx | None,
        system: str | list[dict[str, Any]],
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        on_delta: OnDelta | None = None,
        dynamic_system: str | None = None,
        trace_id: str | None = None,
        log_as: LLMRole | None = None,
    ) -> LLMResult:
        if not await self.agent_enabled():
            raise AgentDisabled()
        cfg = ROLES[role]
        system_blocks: list[dict[str, Any]] = (
            [{"type": "text", "text": system}] if isinstance(system, str) else list(system)
        )
        size = len(
            json.dumps([system_blocks, dynamic_system, messages, tools or []], ensure_ascii=False)
        )
        if size / CHARS_PER_TOKEN > MAX_PROMPT_TOKENS:
            raise PromptTooLarge(f"~{size // CHARS_PER_TOKEN} tokens")
        # Cache breakpoint at the end of the stable prefix (tools + system). Per-team context goes
        # in the messages, after it (design §7).
        system_blocks[-1] = {**system_blocks[-1], "cache_control": {"type": "ephemeral"}}
        if dynamic_system:  # per-turn facts, after the breakpoint so they never break the cache
            system_blocks.append({"type": "text", "text": dynamic_system})

        result = await self._create(
            role,
            cfg,
            model=cfg.model,
            effort=cfg.effort,
            system=system_blocks,
            messages=messages,
            tools=tools,
            output_format=output_format,
            max_tokens=cfg.max_tokens,
            on_delta=on_delta,
            temperature=cfg.temperature,
            thinking=cfg.thinking,
        )
        # One llm_call row per answered call: a throttled attempt has no usage and costs nothing
        result.usd = pricing.usd(cfg.model, result.usage)
        await self._log(log_as or role, ctx, cfg.model, result, trace_id)  # evals log as 'eval'
        if result.stop_reason == "refusal":
            result.content = [{"type": "text", "text": REFUSAL_TEXT}]
            if on_delta:
                on_delta(REFUSAL_TEXT)
        spent, cap = await self.spent_usd(), await self.cap_usd()
        if spent >= cap:
            await self.set_agent_enabled(False, by="spend_cap")
        if spent >= cap * CRITICAL_RATIO:
            try:
                await self._warn_organizers(spent, cap)
            except Exception:  # the call already succeeded and is logged; never fail it for this
                log.exception("could not send the 95% spend warning")
        return result

    async def _create(
        self, role: LLMRole, cfg: RoleConfig, *, on_delta: OnDelta | None, **kw: Any
    ) -> LLMResult:
        """The backend call, retried on throttling per the role's policy (#183). Never retried once
        a token reached `on_delta` (it would repeat text), nor after the kill switch turns off."""
        streamed = False

        def relay(text: str) -> None:
            nonlocal streamed
            streamed = True
            assert on_delta
            on_delta(text)

        attempt = 0
        while True:
            try:
                return await self._backend.create(on_delta=relay if on_delta else None, **kw)
            except Exception as e:
                if attempt >= cfg.retry.retries or streamed or not is_throttle(e):
                    raise
                delay = cfg.retry.delay(attempt)
                attempt += 1
                log.warning(
                    "%s throttled (%s), retry %d of %d in %.1f s",
                    role,
                    type(e).__name__,
                    attempt,
                    cfg.retry.retries,
                    delay,
                )
                await self.sleep(delay)
                if not await self.agent_enabled():
                    raise AgentDisabled() from e

    async def _log(
        self, role: LLMRole, ctx: Ctx | None, model: str, r: LLMResult, trace_id: str | None
    ) -> None:
        u = r.usage
        async with self._pool.connection() as conn:
            await conn.execute(
                "insert into llm_call (role, team_id, model, input_tokens, cache_read_tokens,"
                " cache_write_tokens, output_tokens, usd, stop_reason, trace_id)"
                " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    role,
                    ctx.team_id if ctx else None,
                    model,
                    u.get("input_tokens", 0),
                    u.get("cache_read_input_tokens", 0),
                    u.get("cache_creation_input_tokens", 0),
                    u.get("output_tokens", 0),
                    r.usd,
                    r.stop_reason,
                    trace_id,
                ),
            )
