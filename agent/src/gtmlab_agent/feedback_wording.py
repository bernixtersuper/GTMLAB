"""Optional LLM wording for buyer feedback (spec 002 FR-25).

The deterministic Spanish templates in `engine/feedback.py` are the feedback. This hook can
reword their text with a model, and only when the backend is real (`llm_backend == "bedrock"`)
and a wording client is given. It is off by default and nothing in the app wires a client yet
(waiting on the real backend, #66). Rewording never changes `code`, `kind`, zone or age, so every
item still maps to its engine reason code. Results are cached by a hash of the items, so the same
launch gives the same wording on every read. Any failure or unusable output falls back to the
templates.
"""

import hashlib
import json
import re
from collections.abc import MutableMapping
from typing import Any, Protocol

Item = dict[str, Any]
_FORBIDDEN = re.compile(r"[·\u2013\u2014]|--")


class FeedbackWorder(Protocol):
    """One text per item, same order, same meaning, Rioplatense Spanish with voseo."""

    async def word(self, items: list[Item]) -> list[str]: ...


def input_hash(items: list[Item]) -> str:
    """Cache key: the parts of each item that decide its wording."""
    keys = ("code", "kind", "zone", "age", "text_es")
    payload = [{k: i.get(k) for k in keys} for i in items]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _usable(texts: Any, n: int) -> bool:
    return (
        isinstance(texts, list)
        and len(texts) == n
        and all(isinstance(t, str) and t.strip() and not _FORBIDDEN.search(t) for t in texts)
    )


async def reword(
    items: list[Item],
    *,
    backend: str,
    worder: FeedbackWorder | None,
    cache: MutableMapping[str, list[str]],
) -> list[Item]:
    """`items` with the model's wording, or `items` as they are when the hook is off or fails."""
    if backend != "bedrock" or worder is None or not items:
        return items
    key = input_hash(items)
    texts = cache.get(key)
    if texts is None:
        try:
            fresh = await worder.word(items)
        except Exception:  # noqa: BLE001  any model failure keeps the templates
            return items
        if not _usable(fresh, len(items)):
            return items
        texts = cache[key] = list(fresh)
    return [{**i, "text_es": t} for i, t in zip(items, texts, strict=True)]
