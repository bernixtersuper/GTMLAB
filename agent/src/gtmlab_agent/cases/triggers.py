"""Case triggers: a pure function of a team's data (spec 002 design §3.2–3.3, BR-01, BR-02).

Nothing here decides a market outcome. A trigger only reads engine output and the team's own form
and resolutions, and says which case applies and with which values.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

MAX_OPEN = 3
WAVE_REQUIRED = 1
WAVE_OPTIONAL = 2


@dataclass(frozen=True)
class CaseDef:
    id: str
    version: int
    required: bool
    trigger: dict[str, Any]
    ord: int = 0
    source: str = "library"


@dataclass(frozen=True)
class Snapshot:
    form: dict[str, Any]  # current form fields
    forms: list[dict[str, Any]] = field(default_factory=list)  # every version, oldest first
    launches: list[dict[str, Any]] = field(default_factory=list)  # {launch_no, traction}
    resolutions: dict[str, dict[str, Any]] = field(default_factory=dict)  # case_id → latest
    cash_usd: float = 0.0
    card_fee_pct: float = 0.0  # market-wide default from config game.card_fee_pct


@dataclass(frozen=True)
class Fired:
    case_id: str
    values: dict[str, Any]


Values = dict[str, Any] | None


def _latest(s: Snapshot) -> dict[str, Any] | None:
    return max(s.launches, key=lambda x: x["launch_no"]) if s.launches else None


def _at(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    at = datetime.fromisoformat(t["at"])
    return {} if now >= at else None


def _after_launch(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    n = int(t["n"])
    return {"launch_no": n} if any(x["launch_no"] >= n for x in s.launches) else None


def _zone_gap(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    last = _latest(s)
    if not last:
        return None
    tr = last["traction"]
    zones = [z for z in tr.get("by_zone", []) if z.get("reached", 0) > 0]
    if len(zones) < 2 or float(tr.get("conversion", 0)) < float(t.get("min_overall_pct", 0)):
        return None
    hi = max(zones, key=lambda z: z["conversion"])
    lo = min(zones, key=lambda z: z["conversion"])
    if hi["conversion"] <= 0 or lo["conversion"] / hi["conversion"] > float(t["max_zone_ratio"]):
        return None
    return {
        "launch_no": last["launch_no"],
        "zone_low": lo["zone"],
        "zone_low_conv": lo["conversion"],
        "zone_high": hi["zone"],
        "zone_high_conv": hi["conversion"],
    }


def _fee_share(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    fee = s.card_fee_pct
    price = s.form.get("price_usd")
    if not price or float(fee) < float(t["min_pct"]):
        return None
    return {"fee_pct": fee, "price_usd": price, "fee_usd": round(price * fee / 100, 2)}


def _zone_added(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    first = set(s.forms[0].get("zones", [])) if s.forms else set()
    added = [z for z in s.form.get("zones", []) if z not in first]
    if t.get("zones"):
        added = [z for z in added if z in t["zones"]]
    want = t.get("zone")
    if want:
        return {"zone": want} if want in added else None
    return {"zone": added[0]} if added else None


def _resolution_chosen(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    r = s.resolutions.get(t["case"])
    if not r or t["option"].casefold() not in str(r["chosen"]).casefold():
        return None
    if t.get("after_launch"):
        later = [x for x in s.launches if x["launch_no"] > int(r.get("after_launch_no") or 0)]
        if not later:
            return None
    return {"previous_case": t["case"], "previous_choice": r["chosen"]}


def _cash_below(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    return {"cash_usd": s.cash_usd} if s.cash_usd < float(t["usd"]) else None


def _all(t: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    out: dict[str, Any] = {}
    for sub in t["of"]:
        v = check(sub, s, now)
        if v is None:
            return None
        out |= v
    return out


TRIGGERS: dict[str, Callable[[dict[str, Any], Snapshot, datetime], Values]] = {
    "at": _at,
    "after_launch": _after_launch,
    "zone_conversion_gap": _zone_gap,
    "fee_share": _fee_share,
    "zone_added": _zone_added,
    "resolution_chosen": _resolution_chosen,
    "cash_below": _cash_below,
    "all": _all,
    "manual": lambda t, s, now: {},  # live cases: fire on the next read
}


def check(trigger: dict[str, Any], s: Snapshot, now: datetime) -> Values:
    fn = TRIGGERS.get(trigger.get("type", ""))
    return fn(trigger, s, now) if fn else None


def evaluate(defs: list[CaseDef], s: Snapshot, now: datetime) -> list[Fired]:
    """Every case whose trigger holds, in template order. The caller drops ones already fired."""
    out = []
    for c in sorted(defs, key=lambda c: (c.ord, c.id)):
        v = check(c.trigger, s, now)
        if v is not None:
            out.append(Fired(c.id, v))
    return out


def plan_wave(fired: list[CaseDef], open_count: int) -> tuple[list[CaseDef], list[CaseDef]]:
    """Which new cases show now and which wait (FR-04). Live cases always show (FR-03)."""
    shown: list[CaseDef] = [c for c in fired if c.source == "live"]
    rest = sorted((c for c in fired if c.source != "live"), key=lambda c: (not c.required, c.ord))
    queued: list[CaseDef] = []
    req = opt = 0
    slots = MAX_OPEN - open_count
    for c in rest:
        cap_ok = (req < WAVE_REQUIRED) if c.required else (opt < WAVE_OPTIONAL)
        if cap_ok and slots > 0:
            shown.append(c)
            slots -= 1
            req += c.required
            opt += not c.required
        else:
            queued.append(c)
    return shown, queued


def due_at(rule: Any, now: datetime, launch_closes: list[datetime]) -> datetime | None:
    if rule == "next_launch_close":
        return next((c for c in sorted(launch_closes) if c > now), None)
    if isinstance(rule, dict) and "hours" in rule:
        return now + timedelta(hours=float(rule["hours"]))
    if isinstance(rule, dict) and "at" in rule:
        return datetime.fromisoformat(rule["at"])
    return None
