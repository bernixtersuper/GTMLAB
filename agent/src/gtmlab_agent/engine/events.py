"""Broadcast market events, the diario de la noche (spec 003 FR-14, BR-11, design §2.6). Pure.

An event is a row of the append-only `market_event` table. The only kind is `budget_shift`: every
persona's budget is multiplied by `params.factor` for launches (and encuestas) that run at or after
`published_at`. Nothing is ever deleted: staff withdraw an event by appending a new one with
`withdraws = <id>`. The withdrawal row stores the inverse factor in `params` so the log reads on
its own, but `budget_factor_at` doesn't multiply by it: it drops the withdrawn event instead, so
withdrawing restores exactly 1.0 with no floating-point residue (0.85 × 1/0.85 ≠ 1.0 in floats).
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

Kind = Literal["budget_shift"]
KINDS: tuple[Kind, ...] = ("budget_shift",)
FACTOR_MIN, FACTOR_MAX = 0.5, 1.5  # accepted by POST /organizer/market/events


@dataclass(frozen=True)
class MarketEvent:
    id: int
    kind: Kind
    params: dict[str, Any]
    headline_es: str
    body_es: str
    published_by: str
    published_at: datetime
    withdraws: int | None = None  # set on a withdrawal: the id of the event it cancels

    @property
    def factor(self) -> float:
        return float(self.params.get("factor", 1.0))


def in_force(events: Iterable[MarketEvent], at: datetime) -> list[MarketEvent]:
    """The non-withdrawal events published at or before `at` and not withdrawn by then, in
    publication order."""
    seen = sorted((e for e in events if e.published_at <= at), key=lambda e: e.id)
    withdrawn = {e.withdraws for e in seen if e.withdraws is not None}
    return [e for e in seen if e.withdraws is None and e.id not in withdrawn]


def budget_factor_at(events: Iterable[MarketEvent], at: datetime) -> float:
    """Product of the `budget_shift` factors in force at `at`; 1.0 when there are none."""
    return math.prod(e.factor for e in in_force(events, at) if e.kind == "budget_shift")


def pct_change_es(factor: float) -> str:
    """'bajó un 15 %' for 0.85, 'subió un 12,5 %' for 1.125, 'no cambió' for 1.0."""
    pct = round(abs(factor - 1) * 100, 1)
    if pct == 0:
        return "no cambió"
    n = f"{pct:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{'bajó' if factor < 1 else 'subió'} un {n} %"
