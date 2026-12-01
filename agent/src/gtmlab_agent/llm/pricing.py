"""Bedrock us-east-1 regional list prices, USD per million tokens (design §7, checked 2026-12-01).

The mantle endpoint most likely bills regional rates; confirm on the first dev bill.
"""

from decimal import Decimal

HAIKU = "anthropic.claude-haiku-5-5"
SONNET = "anthropic.claude-sonnet-5-5"

# input, output, cache write (5 min TTL), cache read
PRICES: dict[str, tuple[Decimal, Decimal, Decimal, Decimal]] = {
    HAIKU: (Decimal("0.11"), Decimal("0.55"), Decimal("0.1375"), Decimal("0.011")),
    SONNET: (Decimal("2.2"), Decimal("11"), Decimal("2.75"), Decimal("0.11")),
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
