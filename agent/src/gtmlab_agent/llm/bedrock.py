"""Claude on Amazon Bedrock through InvokeModel with global inference profiles (ADR-0009).

The only module that imports `anthropic`. Bedrock's mantle endpoint has no Claude in sa-east-1, so the
service calls `bedrock-runtime` in its own region with `global.` profile IDs; Bedrock routes the request
to any commercial region. Credentials come from the default AWS chain (the Fargate task role in the
cloud, a profile locally). Never set AWS_BEARER_TOKEN_BEDROCK: it overrides the role.
"""

from typing import Any

from anthropic import AsyncAnthropicBedrock

from gtmlab_agent.llm.types import Effort, LLMResult, Message, OnDelta

# Models whose API rejects `output_config.effort`: Haiku 4.5 (effort starts at Opus 4.5 and Sonnet 4.6
# and is on every 5.5 model). Structured outputs (`output_config.format`) work on all of them.
NO_EFFORT = ("anthropic.claude-haiku-4-5",)


def supports_effort(model: str) -> bool:
    return not any(m in model for m in NO_EFFORT)


def build_request(
    *,
    model: str,
    effort: Effort,
    system: list[dict[str, Any]],
    messages: list[Message],
    tools: list[dict[str, Any]] | None,
    output_format: dict[str, Any] | None,
    max_tokens: int,
) -> dict[str, Any]:
    """Keyword arguments for `messages.stream`, adapted to what `model` accepts."""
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
    ) -> LLMResult:
        kw = build_request(
            model=model,
            effort=effort,
            system=system,
            messages=messages,
            tools=tools,
            output_format=output_format,
            max_tokens=max_tokens,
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
