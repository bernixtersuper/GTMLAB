"""Slide sorpresa (spec 003 FR-10, design §7). Pure: same decisions and launches, same card.

Kind mapping. The decision log (`decisions.Kind`) has `pivot` but no `persevere` kind. Candidates
are decisions whose kind is in `CANDIDATE_KINDS`: `pivot` maps to itself, and `persevere` is kept
so a persevere kind counts as soon as the log has one. No other kind is read as a pivot or a
persevere call (a `channel` or `price` change is not a pivot unless the team logged it as one).

Rule, over decisions that no later decision supersedes, in chronological order:

1. the first candidate whose next launch converted less than the launch before it (a pivot or a
   persevere call that conversion moved against);
2. else the latest pivot;
3. else the latest decision of any kind;
4. no decisions: no card.

`before` is the latest launch that ran at or before the decision, `after` the first launch that
ran after it; either may be missing.
"""

from datetime import datetime
from typing import Any, TypedDict

CANDIDATE_KINDS = ("pivot", "persevere")


class LaunchNumbers(TypedDict):
    launch_no: int
    conversion: float | None
    buyers: int | None


class SlideDecision(TypedDict):
    id: str
    kind: str
    summary: str
    alternatives: list[str]
    rationale: str
    at: str


class Slide(TypedDict):
    decision: SlideDecision
    evidence: list[dict[str, Any]]
    before: LaunchNumbers | None
    after: LaunchNumbers | None
    reason_es: str


def pick(decisions: list[dict[str, Any]], launches: list[dict[str, Any]]) -> Slide | None:
    """`decisions` as `list_decisions` returns them; `launches` as `company.launches` does."""
    superseded = {d["supersedes"] for d in decisions if d.get("supersedes")}
    live = sorted(
        (d for d in decisions if d["id"] not in superseded),
        key=lambda d: (_ts(d["created_at"]), d["id"]),
    )
    if not live:
        return None
    runs = sorted(launches, key=lambda r: (_ts(r["ran_at"]), r["launch_no"]))

    for d in live:
        if d["kind"] not in CANDIDATE_KINDS:
            continue
        before, after = _around(d, runs)
        if before and after and _dropped(before, after):
            assert before["conversion"] is not None and after["conversion"] is not None
            verb = "Pivotaron" if d["kind"] == "pivot" else "Perseveraron"
            reason = (
                f"{verb} y en el lanzamiento {after['launch_no']} la conversión bajó de "
                f"{_pct(before['conversion'])} a {_pct(after['conversion'])}."
            )
            return _slide(d, before, after, reason)

    pivots = [d for d in live if d["kind"] == "pivot"]
    if pivots:
        d = pivots[-1]
        reason = (
            "Ninguna decisión empeoró la conversión del lanzamiento siguiente: es su último pivot."
        )
    else:
        d = live[-1]
        reason = "No registraron pivots: es su última decisión."
    return _slide(d, *_around(d, runs), reason)


def _around(
    d: dict[str, Any], runs: list[dict[str, Any]]
) -> tuple[LaunchNumbers | None, LaunchNumbers | None]:
    t = _ts(d["created_at"])
    prior = [r for r in runs if _ts(r["ran_at"]) <= t]
    later = [r for r in runs if _ts(r["ran_at"]) > t]
    return (_numbers(prior[-1]) if prior else None, _numbers(later[0]) if later else None)


def _numbers(run: dict[str, Any]) -> LaunchNumbers:
    traction = run.get("traction") or {}
    conversion = traction.get("conversion")
    buyers = traction.get("buyers")
    return {
        "launch_no": int(run["launch_no"]),
        "conversion": float(conversion) if conversion is not None else None,
        "buyers": int(buyers) if buyers is not None else None,
    }


def _dropped(before: LaunchNumbers, after: LaunchNumbers) -> bool:
    b, a = before["conversion"], after["conversion"]
    return b is not None and a is not None and a < b


def _slide(
    d: dict[str, Any], before: LaunchNumbers | None, after: LaunchNumbers | None, reason: str
) -> Slide:
    return {
        "decision": {
            "id": str(d["id"]),
            "kind": d["kind"],
            "summary": d["summary"],
            "alternatives": list(d.get("alternatives") or []),
            "rationale": d["rationale"],
            "at": d["created_at"],
        },
        "evidence": list(d.get("evidence") or []),
        "before": before,
        "after": after,
        "reason_es": reason,
    }


def _ts(value: str | datetime) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _pct(value: float) -> str:
    return f"{value:g}".replace(".", ",") + "%"
