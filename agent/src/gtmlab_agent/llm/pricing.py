"""Bedrock list prices, USD per million tokens (design §7, ADR-0009, checked 2026-12-17).

Global cross-region inference profiles bill the base on-demand rate (geographic profiles add 10%).
Cache write is 1.25x input (5 min TTL), cache read is 0.1x input. Confirm on the first bill.
"""

import os
from decimal import Decimal

HAIKU_5_5 = "global.anthropic.claude-haiku-5-5"
SONNET_5_5 = "global.anthropic.claude-sonnet-5-5"
HAIKU_4_5 = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
SONNET_4_6 = "global.anthropic.claude-sonnet-4-6"
OPUS_4_6 = "global.anthropic.claude-opus-4-6-v1"

# ADR-0011: the 5.5 models need per-account enablement from AWS Sales, so the defaults are Sonnet 4.6
# (fast) and Opus 4.6 (smart): the owner prefers reasoning quality over cost (17 Dec). Haiku 4.5 and
# the 5.5 IDs stay selectable: set GTMLAB_MODEL_FAST / GTMLAB_MODEL_SMART to a PRICES key. Read once
# at import: the roles in gateway.py are built from these.
FAST = os.environ.get("GTMLAB_MODEL_FAST") or SONNET_4_6  # fast: classifier, wording, chat, ...
SMART = os.environ.get("GTMLAB_MODEL_SMART") or OPUS_4_6  # smart: assessor, brief, jury Q&A

# input, output, cache write (5 min TTL), cache read. 4.x rows: Anthropic model pricing,
# https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-17): Haiku 4.5 1 / 5,
# Sonnet 4.6 3 / 15, Opus 4.6 5 / 25 per MTok (cache write 1.25x, cache read 0.1x). Opus 4.6 is
# priced like Opus 4.5 and 4.7, not like Opus 4.1 (15 / 75). Bedrock global endpoints bill these base rates;
# regional endpoints add 10% (aws.amazon.com/bedrock/pricing).
PRICES: dict[str, tuple[Decimal, Decimal, Decimal, Decimal]] = {
    HAIKU_5_5: (Decimal("0.10"), Decimal("0.50"), Decimal("0.125"), Decimal("0.01")),
    SONNET_5_5: (Decimal("2"), Decimal("10"), Decimal("2.5"), Decimal("0.2")),
    HAIKU_4_5: (Decimal("1"), Decimal("5"), Decimal("1.25"), Decimal("0.10")),
    SONNET_4_6: (Decimal("3"), Decimal("15"), Decimal("3.75"), Decimal("0.30")),
    OPUS_4_6: (Decimal("5"), Decimal("25"), Decimal("6.25"), Decimal("0.50")),
}
for _name, _model in (("GTMLAB_MODEL_FAST", FAST), ("GTMLAB_MODEL_SMART", SMART)):
    if _model not in PRICES:
        raise RuntimeError(f"{_name}={_model!r} has no entry in llm/pricing.py PRICES")
MTOK = Decimal(1_000_000)


def usd(model: str, usage: dict[str, int]) -> Decimal:
    p_in, p_out, p_cw, p_cr = PRICES[model]
    total = (
        usage.get("input_tokens", 0) * p_in
        + usage.get("output_tokens", 0) * p_out
        + usage.get("cache_creation_input_tokens", 0) * p_cw
        + usage.get("cache_read_input_tokens", 0) * p_cr
    ) / MTOK
    return total.quantize(Decimal("0.000001"))
