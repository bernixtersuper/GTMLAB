"""Claude on Amazon Bedrock through InvokeModel with global inference profiles (ADR-0009).

The only module that imports `anthropic`. Bedrock's mantle endpoint has no Claude in sa-east-1, so the
service calls `bedrock-runtime` in its own region with `global.` profile IDs; Bedrock routes the request
to any commercial region. Credentials come from the default AWS chain (the Fargate task role in the
cloud, a profile locally). Never set AWS_BEARER_TOKEN_BEDROCK: it overrides the role.
"""

from typing import Any

from anthropic import AsyncAnthropicBedrock

from gtmlab_agent.llm.types import Effort, LLMResult, Message, OnDelta

# What each model accepts on the request (docs: platform.claude.com/docs/en/build-with-claude/effort
# and /extended-thinking, checked 2026-12-17). Matching is by substring of the profile ID.
# - `output_config.effort`: every model except Haiku 4.5 (starts at Opus 4.5 and Sonnet 4.6, and is
#   on every 5.5 model). Structured outputs (`output_config.format`) work on all of them.
# - `temperature`: Bedrock answers 400 "temperature: Extra inputs are not permitted" for Haiku 4.5,
#   Sonnet 4.6 and Opus 4.6 (probed 2026-12-17, account 979627728565), and the 5.5 models fix
#   sampling. So no model takes it: the input-hash cache keeps production answers stable.
# - `thinking: {"type": "adaptive"}`: Sonnet 4.6 and Opus 4.6. The model decides how much to think,
#   scaled by `effort`. Haiku 4.5 only has budgeted thinking, and the 5.5 models manage their own.
NO_EFFORT = ("anthropic.claude-haiku-4-5",)
TAKES_TEMPERATURE: tuple[str, ...] = ()
ADAPTIVE_THINKING = ("anthropic.claude-sonnet-4-6", "anthropic.claude-opus-4-6")


def supports_effort(model: str) -> bool:
    return not any(m in model for m in NO_EFFORT)


def supports_temperature(model: str) -> bool:
    return any(m in model for m in TAKES_TEMPERATURE)


def supports_adaptive_thinking(model: str) -> bool:
    return any(m in model for m in ADAPTIVE_THINKING)


def build_request(
    *,
    model: str,
    effort: Effort,
    system: list[dict[str, Any]],
    messages: list[Message],
    tools: list[dict[str, Any]] | None,
    output_format: dict[str, Any] | None,
    max_tokens: int,
    temperature: float | None = None,
    thinking: bool = False,
) -> dict[str, Any]:
    """Keyword arguments for `messages.stream`, adapted to what `model` accepts.

    `thinking` asks for adaptive thinking and wins over `temperature` (the API rejects both).
    """
    output_config: dict[str, Any] = {}
    if supports_effort(model):
        output_config["effort"] = effort
    if output_format:
        output_config["format"] = output_format
    kw: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }
    if output_config:
        kw["output_config"] = output_config
    if tools:
        kw["tools"] = tools
    if thinking and supports_adaptive_thinking(model):
        kw["thinking"] = {"type": "adaptive"}
    elif temperature is not None and supports_temperature(model):
        # anthropic 2.16's `messages.stream` has no `temperature` parameter, so it would go in
        # the body. Unused while TAKES_TEMPERATURE is empty (see above).
        kw["extra_body"] = {"temperature": temperature}
    return kw


class BedrockRuntime:
    def __init__(self, region: str = "sa-east-1", client: Any = None):
        self._client = client or AsyncAnthropicBedrock(aws_region=region)

    async def create(
        self,
        *,
        model: str,
        effort: Effort,
        system: list[dict[str, Any]],
        messages: list[Message],
        tools: list[dict[str, Any]] | None,
        output_format: dict[str, Any] | None,
        max_tokens: int,
        on_delta: OnDelta | None,
        temperature: float | None = None,
        thinking: bool = False,
    ) -> LLMResult:
        kw = build_request(
            model=model,
            effort=effort,
            system=system,
            messages=messages,
            tools=tools,
            output_format=output_format,
            max_tokens=max_tokens,
            temperature=temperature,
            thinking=thinking,
        )
        async with self._client.messages.stream(**kw) as stream:
            async for event in stream:
                # the SDK's high-level "text" event carries each text delta
                if on_delta and event.type == "text":
                    on_delta(getattr(event, "text", ""))
            msg = await stream.get_final_message()
        return LLMResult(
            content=[b.model_dump(exclude_none=True) for b in msg.content],
            stop_reason=msg.stop_reason,
            usage=msg.usage.model_dump(exclude_none=True),
            model=model,
        )
