"""LLM gateway: the only path to a model (design §7, NFR-07, NFR-01, ADR-0007).

Picks model and effort per role, adds the cache breakpoint, refuses calls when the kill switch is
off, logs every call with its USD cost to `llm_call`, and trips the switch at the spend cap.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool
from gtmlab_agent.llm import pricing
from gtmlab_agent.llm.types import Backend, Effort, LLMResult, Message, OnDelta

LLMRole = Literal[
    "assessor",
    "brief",
    "jury_qa",
    "classifier",
    "market_chat",
    "influencer",
    "survey_options",
    "case_wording",
    "eval",
]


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


# Owner decision, 17 Dec: reasoning quality over cost. Smart roles run at high effort, fast roles
# at medium, and pure classification at temperature 0 (ADR-0011).
ROLES: dict[LLMRole, RoleConfig] = {
    "jury_qa": RoleConfig(pricing.SMART, "high", 1500),  # tool loop: no thinking blocks
    "market_chat": RoleConfig(pricing.FAST, "medium", 1500),
    # max_tokens covers the thinking tokens as well as the answer
    "assessor": RoleConfig(pricing.SMART, "high", 8000, thinking=True),
    "brief": RoleConfig(pricing.SMART, "high", 8000, thinking=True),
    # spec 003 FR-18: one short structured answer per canvas, cached by input hash
    "classifier": RoleConfig(pricing.FAST, "medium", 600, temperature=0.0),
    # spec 002 FR-14: one short reply wording per approach, stored with the reply
    "influencer": RoleConfig(pricing.FAST, "medium", 400),
    # spec 003 FR-13: one structured answer per survey (its options), cached by input hash
    "survey_options": RoleConfig(pricing.FAST, "medium", 500, temperature=0.0),
    # spec 002 FR-07: short rewrite of one case narrative, cached by input hash
    "case_wording": RoleConfig(pricing.FAST, "medium", 800),
    "eval": RoleConfig(pricing.FAST, "medium", 1500),
}

# Haiku 5.5 bills the whole request at 5x above 100k input tokens (design §7). Conservative guess:
# ~3 characters per token for Spanish text and JSON.
WARN_RATIO = Decimal("0.8")  # the organizer panel warns at this share of the spend cap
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
    ):
        self._pool = pool
        self._backend = backend
        self._cap = spend_cap_usd
        self._since = meter_since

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
    def cap_usd(self) -> Decimal:
        return self._cap

    async def spend_status(self) -> dict[str, Any]:
        """Spend against the cap for the organizer panel. `warning` turns on at 80% of the cap."""
        spent = await self.spent_usd()
        return {
            "spent_usd": str(spent),
            "cap_usd": str(self._cap),
            "warning": spent >= self._cap * WARN_RATIO,
        }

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

        result = await self._backend.create(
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
        result.usd = pricing.usd(cfg.model, result.usage)
        await self._log(log_as or role, ctx, cfg.model, result, trace_id)  # evals log as 'eval'
        if result.stop_reason == "refusal":
            result.content = [{"type": "text", "text": REFUSAL_TEXT}]
            if on_delta:
                on_delta(REFUSAL_TEXT)
        if await self.spent_usd() >= self._cap:
            await self.set_agent_enabled(False, by="spend_cap")
        return result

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
