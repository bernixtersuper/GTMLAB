"""Scripted model for tests and offline dev (CLAUDE.md: `make test` never reaches Bedrock)."""

from collections.abc import Callable, Sequence
from typing import Any

from gtmlab_agent.llm.types import LLMResult, Message, OnDelta

Reply = dict[str, Any]


def text_reply(
    text: str, *, input_tokens: int = 100, output_tokens: int = 20, cache_read: int = 0
) -> Reply:
    return {
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_input_tokens": cache_read,
        },
    }


def tool_reply(name: str, args: dict[str, Any], *, id: str = "toolu_1", text: str = "") -> Reply:
    content: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
    content.append({"type": "tool_use", "id": id, "name": name, "input": args})
    return {
        "content": content,
        "stop_reason": "tool_use",
        "usage": {"input_tokens": 100, "output_tokens": 20},
    }


class FakeLLM:
    """Replies from a script (list, consumed in order) or a function of the messages."""

    def __init__(self, script: Sequence[Reply] | Callable[[list[Message]], Reply]):
        self._script = list(script) if not callable(script) else script
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kw: Any) -> LLMResult:
        self.calls.append(kw)
        if callable(self._script):
            reply = self._script(kw["messages"])
        else:
            if not self._script:
                raise AssertionError("FakeLLM script exhausted")
            reply = self._script.pop(0)
        on_delta: OnDelta | None = kw.get("on_delta")
        if on_delta:
            for b in reply["content"]:
                if b.get("type") == "text":
                    for word in b["text"].split(" ")[:-1]:
                        on_delta(word + " ")
                    on_delta(b["text"].split(" ")[-1])
        return LLMResult(
            content=reply["content"],
            stop_reason=reply["stop_reason"],
            usage=reply["usage"],
            model=kw["model"],
        )


def dev_fake(messages: list[Message]) -> Reply:
    """Default for `make up` without Bedrock: answers in Spanish so the UI is testable end to end."""
    return text_reply(
        "Estoy en modo de prueba, sin modelo de lenguaje. Recibí tu mensaje; contame qué "
        "evidencia tenés y lo vemos juntos."
    )
