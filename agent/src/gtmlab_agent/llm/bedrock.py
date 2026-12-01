"""Claude on Amazon Bedrock through the mantle endpoint (ADR-0006, design §7, T-01).

The only module that imports `anthropic`. Credentials come from the default AWS chain (the Fargate
task role in the cloud, an SSO profile locally). Never set AWS_BEARER_TOKEN_BEDROCK: it overrides
the role.
"""

from typing import Any

from anthropic import AsyncAnthropicBedrockMantle

from gtmlab_agent.llm.types import Effort, LLMResult, Message, OnDelta


class BedrockMantle:
    def __init__(self, region: str = "us-east-1", client: Any = None):
        self._client = client or AsyncAnthropicBedrockMantle(aws_region=region)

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
        output_config: dict[str, Any] = {"effort": effort}
        if output_format:
            output_config["format"] = output_format
        kw: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "output_config": output_config,
        }
        if tools:
            kw["tools"] = tools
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
