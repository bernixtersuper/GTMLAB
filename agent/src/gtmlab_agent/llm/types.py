from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

Effort = Literal["low", "medium", "high"]
Message = dict[
    str, Any
]  # Anthropic MessageParam as a plain dict, so graph state stays serializable
OnDelta = Callable[[str], None]


@dataclass
class LLMResult:
    content: list[dict[str, Any]]
    stop_reason: str | None
    usage: dict[str, int]
    model: str = ""
    usd: Any = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.content if b.get("type") == "text")

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class Backend(Protocol):
    """The one thing that talks to a model. Real: Bedrock Mantle. Tests and dev: FakeLLM."""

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
    ) -> LLMResult: ...
