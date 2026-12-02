"""Prompt files. Each starts with a `prompt_version` comment, stored with every LLM call."""

import re
from functools import cache
from importlib import resources


@cache
def load(name: str) -> tuple[str, str]:
    """Return (prompt_version, text without the header)."""
    raw = resources.files(__name__).joinpath(f"{name}.md").read_text(encoding="utf-8")
    m = re.match(r"<!-- prompt_version: (\S+) -->\n", raw)
    if not m:
        raise ValueError(f"prompt {name} has no prompt_version header")
    return m.group(1), raw[m.end() :]
