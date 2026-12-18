"""Scripted model for tests and offline dev (CLAUDE.md: `make test` never reaches Bedrock)."""

import inspect
import json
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


class FakeThrottle(Exception):
    """What Bedrock raises at its request quota (the SDK's RateLimitError carries status 429)."""

    status_code = 429


class FakeLLM:
    """Replies from a script (list, consumed in order) or a function of the messages. An exception
    in the script, or returned by the function, is raised instead of replying."""

    def __init__(
        self,
        script: Sequence[Reply | BaseException] | Callable[..., Reply | BaseException],
    ):
        self._script = list(script) if not callable(script) else script
        # A script function that declares a `tools` parameter also gets the request's tools.
        self._pass_tools = callable(script) and "tools" in inspect.signature(script).parameters
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kw: Any) -> LLMResult:
        self.calls.append(kw)
        if callable(self._script):
            extra = {"tools": kw.get("tools")} if self._pass_tools else {}
            reply = self._script(kw["messages"], **extra)
        else:
            if not self._script:
                raise AssertionError("FakeLLM script exhausted")
            reply = self._script.pop(0)
        if isinstance(reply, BaseException):
            raise reply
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


DEV_PREFIX = "Estoy en modo de prueba, sin modelo de lenguaje."


def dev_fake(messages: list[Message], tools: list[dict[str, Any]] | None = None) -> Reply:
    """Default for `make up` without Bedrock: answers in Spanish so the UI is testable end to end.

    With the jury Q&A tools it reads the team's timeline first and then answers from it, so the
    jury chat shows tool activity and a reply built from real rows.
    """
    names = {t.get("name") for t in tools or []}
    last = messages[-1] if messages else {}
    if isinstance(last.get("content"), list) and last["content"]:
        first = str(last["content"][0].get("text", ""))
        if first.startswith("<narrative>\n") and first.endswith("\n</narrative>"):
            # case wording pass (spec 002 FR-07): echo the narrative, so dev and fake evals
            # exercise the pipeline without changing a word
            return text_reply(first.removeprefix("<narrative>\n").removesuffix("\n</narrative>"))
    blocks = last.get("content") if isinstance(last.get("content"), list) else []
    results = [b for b in blocks or [] if b.get("type") == "tool_result"]
    if "get_timeline" in names and not results:
        return tool_reply("get_timeline", {}, id=f"toolu_dev_{len(messages)}")
    if results:
        try:
            rows = json.loads(results[0].get("content") or "null")
        except (TypeError, ValueError):
            rows = None
        if isinstance(rows, list) and rows:
            kinds: dict[str, int] = {}
            for r in rows:
                k = str(r.get("kind", "otro")) if isinstance(r, dict) else "otro"
                kinds[k] = kinds.get(k, 0) + 1
            detail = ", ".join(f"{n} de tipo {k}" for k, n in sorted(kinds.items()))
            return text_reply(
                f"{DEV_PREFIX} La línea de tiempo del equipo tiene {len(rows)} registros "
                f"({detail}). Con el modelo real te respondo la pregunta con citas a cada registro."
            )
        return text_reply(f"{DEV_PREFIX} No hay registro de eso: el equipo todavía no cargó nada.")
    return text_reply(
        f"{DEV_PREFIX} Recibí tu mensaje; contame qué evidencia tenés y lo vemos juntos."
    )
