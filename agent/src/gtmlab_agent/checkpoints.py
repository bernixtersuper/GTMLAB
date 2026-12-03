"""Checkpoint definitions and team status (FR-06, FR-16, BR-05, OQ-01)."""

import asyncio
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from psycopg import AsyncConnection
from psycopg.rows import DictRow

from gtmlab_agent.db import Pool
from gtmlab_agent.schedule import saved_checkpoint_dues

STATUS_ES = {
    None: "pendiente",
    "submitted": "entregado",
    "approved": "aprobado",
    "needs_work": "a mejorar",
    "rejected": "rechazado",
}


async def load_checkpoints(pool: Pool, path: Path) -> list[str]:
    """Load the YAML. A checkpoint whose content changed gets a new version; unchanged ones don't."""
    doc = yaml.safe_load(await asyncio.to_thread(path.read_text, encoding="utf-8"))
    changed: list[str] = []
    async with pool.connection() as conn, conn.transaction():
        for cp in doc["checkpoints"]:
            body = {
                k: cp.get(k)
                for k in ("title_es", "opens_at", "due_at", "launch_no", "deliverables")
            }
            latest = await (
                await conn.execute(
                    "select version, title_es, opens_at, due_at, launch_no, deliverables"
                    " from checkpoint_def where id = %s order by version desc limit 1",
                    (cp["id"],),
                )
            ).fetchone()
            if latest and _digest(latest) == _digest(body):
                continue
            await conn.execute(
                "insert into checkpoint_def (id, version, title_es, opens_at, due_at, launch_no,"
                " deliverables) values (%s, %s, %s, %s, %s, %s, %s)",
                (
                    cp["id"],
                    (latest["version"] + 1) if latest else 1,
                    body["title_es"],
                    body["opens_at"],
                    body["due_at"],
                    body["launch_no"],
                    json.dumps(body["deliverables"], ensure_ascii=False),
                ),
            )
            changed.append(cp["id"])
    return changed


def _digest(row: dict[str, Any]) -> str:
    def norm(v: Any) -> Any:
        if isinstance(v, datetime):
            return v.timestamp()
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v).timestamp()
            except ValueError:
                return v
        return v

    keys = ("title_es", "opens_at", "due_at", "launch_no", "deliverables")
    return hashlib.sha256(
        json.dumps({k: norm(row[k]) for k in keys}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


async def list_for_team(
    conn: AsyncConnection[DictRow], team_id: str, now: datetime
) -> list[dict[str, Any]]:
    """Latest version of each checkpoint plus this team's status. Runs inside a scoped_tx."""
    rows = await (
        await conn.execute(
            """
            with latest as (
              select distinct on (id) * from checkpoint_def order by id, version desc
            ), last_sub as (
              select distinct on (checkpoint_id) checkpoint_id, id, submitted_at, late
              from submission where team_id = %s order by checkpoint_id, submitted_at desc, seq desc
            ), last_ruling as (
              select distinct on (submission_id) submission_id, verdict, comment
              from ruling order by submission_id, created_at desc, seq desc
            )
            select l.id, l.version, l.title_es, l.opens_at, l.due_at, l.deliverables,
                   s.id as submission_id, s.submitted_at, s.late, r.verdict, r.comment
            from latest l
            left join last_sub s on s.checkpoint_id = l.id
            left join last_ruling r on r.submission_id = s.id
            order by l.due_at
            """,
            (team_id,),
        )
    ).fetchall()
    dues = await saved_checkpoint_dues(conn)  # FR-30: the schedule moves deadlines
    out = []
    for r in rows:
        due: datetime = dues.get(r["id"]) or r["due_at"]
        state = r["verdict"] or ("submitted" if r["submission_id"] else None)
        out.append(
            {
                "id": r["id"],
                "version": r["version"],
                "title": r["title_es"],
                "due_at": due.isoformat(),
                "minutes_left": int((due - now).total_seconds() // 60),
                "deliverables": r["deliverables"],
                "status": STATUS_ES[state],
                "late": bool(r["late"]),
                "juror_comment": r["comment"],
            }
        )
    return out
