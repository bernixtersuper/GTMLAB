"""LLM wording for influencer replies (spec 002 FR-14, BR-05, NFR-03, NFR-04).

The decision, the approach and the price are already fixed by `engine/approach.py` and written as
a Spanish template. The model may only reword that template in the influencer's voice. Its text is
used only when it keeps the facts: non-empty, short, no dashes as separators, and the exact price
(one amount, no other number) on an accept or counter, no number at all on a decline. Anything
else, and any model failure, falls back to the template. The chosen text is stored with the reply,
so a repeated approach never calls the model again.
"""

import re
from typing import Literal

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.engine.approach import Reply, usd_es
from gtmlab_agent.llm.gateway import Gateway

MAX_CHARS = 400
_FORBIDDEN = re.compile(r"[·\u2013\u2014]|--")
_NUMBER = re.compile(r"\d[\d.,]*\d|\d")
_TAG = re.compile(r"</?\s*respuesta_base\s*>", re.IGNORECASE)

By = Literal["template", "llm"]


def usable(text: str, reply: Reply) -> bool:
    """True when `text` keeps the reply's facts (see module docstring)."""
    if not text.strip() or len(text) > MAX_CHARS or _FORBIDDEN.search(text):
        return False
    numbers = _NUMBER.findall(text)
    if reply.price_usd is None:
        return not numbers
    return numbers == [usd_es(reply.price_usd).removeprefix("USD ")]


def _prompt(base: str, reply: Reply, approach_label: str) -> str:
    facts = {
        "accept": "Aceptás",
        "counter": "Contraproponés",
        "decline": "Rechazás",
    }[reply.decision]
    return (
        f"Decisión: {facts}.\nForma de trabajo: {approach_label}.\n"
        f"Precio: {usd_es(reply.price_usd) if reply.price_usd is not None else 'ninguno'}.\n\n"
        f"<respuesta_base>\n{_TAG.sub('', base)}\n</respuesta_base>"
    )


async def word(
    gateway: Gateway | None, ctx: Ctx, base: str, reply: Reply, approach_label: str
) -> tuple[str, By]:
    """(text, who wrote it). `gateway` None means the LLM wording is off."""
    if gateway is None:
        return base, "template"
    _, system = prompts.load("influencer")
    try:
        result = await gateway.complete(
            role="influencer",
            ctx=ctx,
            system=system,
            messages=[
                {
                    "role": "user",
                    "content": [{"type": "text", "text": _prompt(base, reply, approach_label)}],
                }
            ],
        )
    except Exception:  # noqa: BLE001  kill switch, cap, backend error: the template stands
        return base, "template"
    text = result.text.strip() if result.stop_reason != "refusal" else ""
    return (text, "llm") if usable(text, reply) else (base, "template")
