"""Jury rubric config and score aggregation (spec 003 FR-02, FR-04, FR-05, OQ-01, OQ-05, design §5).

`config/rubric.yaml` mirrors `rubrica-jurado.md`. Scores live in the append-only `rubric_score`
table; the latest row per (juror, team, criterion) counts. Aggregation is a pure function.
"""

import asyncio
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml
from psycopg import AsyncConnection
from psycopg.rows import DictRow

Conn = AsyncConnection[DictRow]
ScoreRow = tuple[str, str, str, int]  # (juror_id, team_id, criterion, score), latest rows only


@dataclass(frozen=True)
class Criterion:
    id: str
    title_es: str
    question_es: str
    anchors: dict[int, str]
    evidence: list[str]
    weight: float = 1


@dataclass(frozen=True)
class Rubric:
    criteria: list[Criterion] = field(default_factory=list)
    tie_margin: float = 2

    @property
    def weights(self) -> dict[str, float]:
        return {c.id: c.weight for c in self.criteria}

    def has(self, criterion: str) -> bool:
        return any(c.id == criterion for c in self.criteria)

    def public(self) -> dict[str, Any]:
        return {
            "criteria": [
                {
                    "id": c.id,
                    "title_es": c.title_es,
                    "question_es": c.question_es,
                    "anchors": c.anchors,
                    "evidence": c.evidence,
                }
                for c in self.criteria
            ],
            "weights": self.weights,
            "tie_margin": self.tie_margin,
        }


def load_rubric(path: Path) -> Rubric:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    criteria = [
        Criterion(
            id=c["id"],
            title_es=c["title_es"],
            question_es=c["question_es"],
            anchors={int(k): str(v) for k, v in c["anchors"].items()},
            evidence=list(c.get("evidence") or []),
            weight=c.get("weight", 1),
        )
        for c in doc.get("criteria", [])
    ]
    ids = [c.id for c in criteria]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate criterion ids in {path}")
    for c in criteria:
        if sorted(c.anchors) != [1, 2, 3, 4, 5]:
            raise ValueError(f"criterion {c.id} needs anchors 1..5")
    return Rubric(criteria=criteria, tie_margin=doc.get("tie_margin", 2))


async def load(path: Path) -> Rubric:
    """App startup: the rubric from config, or an empty one if the file is missing."""
    if not await asyncio.to_thread(path.exists):
        return Rubric()
    return await asyncio.to_thread(load_rubric, path)


def aggregate(
    rubric: Rubric, teams: Iterable[tuple[str, str]], rows: Iterable[ScoreRow]
) -> dict[str, Any]:
    """Juror total = Σ weight × score over every criterion, complete sheets only (FR-04).
    Team total = mean of its complete juror totals (OQ-05: any subset of jurors works).
    `by_criterion` averages the same complete sheets, so it adds up to the total.
    Ties: any pair of scored teams with |diff| <= tie_margin (FR-05)."""
    ids = [c.id for c in rubric.criteria]
    weights = rubric.weights
    sheets: dict[str, dict[str, dict[str, int]]] = {}  # team -> juror -> criterion -> score
    for juror, team, criterion, score in rows:
        if criterion in weights:
            sheets.setdefault(team, {}).setdefault(juror, {})[criterion] = score

    out: list[dict[str, Any]] = []
    for team_id, name in teams:
        complete = [s for s in sheets.get(team_id, {}).values() if ids and len(s) == len(ids)]
        totals = [sum(weights[k] * s[k] for k in ids) for s in complete]
        out.append(
            {
                "id": team_id,
                "name": name,
                "total": round(sum(totals) / len(totals), 2) if totals else None,
                "by_criterion": (
                    {k: round(sum(s[k] for s in complete) / len(complete), 2) for k in ids}
                    if complete
                    else {}
                ),
                "jurors_scored": len(complete),
            }
        )
    scored = [t for t in out if t["total"] is not None]
    ties = [
        [a["id"], b["id"], round(abs(a["total"] - b["total"]), 2)]
        for a, b in combinations(sorted(scored, key=lambda t: t["id"]), 2)
        if abs(a["total"] - b["total"]) <= rubric.tie_margin
    ]
    out.sort(key=lambda t: (t["total"] is None, -(t["total"] or 0), t["id"]))
    return {"teams": out, "ties": ties}


# ---- storage (connections from scoped_tx; RLS keeps teams out) ----


async def latest_rows(conn: Conn) -> list[ScoreRow]:
    rows = await (
        await conn.execute(
            "select distinct on (juror_id, team_id, criterion) juror_id, team_id, criterion, score"
            " from rubric_score order by juror_id, team_id, criterion, id desc"
        )
    ).fetchall()
    return [(r["juror_id"], r["team_id"], r["criterion"], r["score"]) for r in rows]


async def is_closed(conn: Conn) -> bool:
    row = await (
        await conn.execute("select value from app_flag where key = 'scoring_closed'")
    ).fetchone()
    return bool(row and row["value"] is True)


async def set_closed(conn: Conn, closed: bool, *, by: str) -> None:
    """Needs a connection outside `scoped_tx`: the app role only reads app_flag (like the agent
    kill switch in the gateway)."""
    await conn.execute(
        "insert into app_flag (key, value, updated_by) values ('scoring_closed', %s, %s)"
        " on conflict (key) do update set value = excluded.value, updated_at = now(),"
        " updated_by = excluded.updated_by",
        (json.dumps(closed), by),
    )
