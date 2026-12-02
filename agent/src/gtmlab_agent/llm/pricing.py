"""Bedrock list prices, USD per million tokens (design §7, ADR-0009, checked 2026-12-01).

Global cross-region inference profiles bill the base on-demand rate (geographic profiles add 10%).
Cache write is 1.25x input (5 min TTL), cache read is 0.1x input. Confirm on the first bill.
"""

from decimal import Decimal

HAIKU = "global.anthropic.claude-haiku-5-5"
SONNET = "global.anthropic.claude-sonnet-5-5"

# input, output, cache write (5 min TTL), cache read
PRICES: dict[str, tuple[Decimal, Decimal, Decimal, Decimal]] = {
    HAIKU: (Decimal("0.10"), Decimal("0.50"), Decimal("0.125"), Decimal("0.01")),
    SONNET: (Decimal("2"), Decimal("10"), Decimal("2.5"), Decimal("0.2")),
}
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
