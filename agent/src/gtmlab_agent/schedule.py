"""Event schedule (spec 002 FR-30, FR-31, BR-12, design §9.1).

The schedule is the source of truth for every time in the night. It lives in the append-only
`schedule_version` table; until an organizer saves one, version 0 comes from config/schedule.yaml.
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from gtmlab_agent.company import Conn

Kind = Literal["stage", "checkpoint", "launch_close", "event", "pitch"]
DEADLINE_KINDS = ("checkpoint", "launch_close")
LOCK_KEY = 2002_30  # one advisory lock for schedule saves


class Item(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")
    kind: Kind
    title_es: str = Field(min_length=2, max_length=120)
    starts_at: datetime
    ends_at: datetime | None = None
    checkpoint_id: str | None = Field(default=None, max_length=32)
    launch_no: int | None = Field(default=None, ge=1, le=3)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def aware(cls, v: datetime | None, info: ValidationInfo) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError(f"{info.field_name} needs a timezone")
        return v

    @model_validator(mode="after")
    def refs(self) -> "Item":
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError(f"{self.id}: ends_at must be after starts_at")
        if self.kind == "checkpoint" and not self.checkpoint_id:
            raise ValueError(f"{self.id}: a checkpoint item needs checkpoint_id")
        if self.kind == "launch_close" and not self.launch_no:
            raise ValueError(f"{self.id}: a launch_close item needs launch_no")
        return self


class ScheduleIn(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def unique(self) -> "ScheduleIn":
        for key in ("id", "checkpoint_id", "launch_no"):
            seen = [getattr(i, key) for i in self.items if getattr(i, key) is not None]
            dup = {v for v in seen if seen.count(v) > 1}
            if dup:
                raise ValueError(f"repeated {key}: {', '.join(map(str, sorted(dup)))}")
        return self

    def sorted_items(self) -> list[Item]:
        return sorted(self.items, key=lambda i: i.starts_at)


# ---- pure (FR-31) ----


def position(items: list[Item], now: datetime) -> dict[str, Any]:
    """Where the night is at `now`: the current stage or event, and the next deadline."""
    items = sorted(items, key=lambda i: i.starts_at)
    current = None
    for i in items:
        if i.kind in DEADLINE_KINDS or i.starts_at > now:
            continue
        end = i.ends_at or _next_start(items, i)
        if end is None or now < end:
            current = i  # later starts win, so an event during a stage shows the event
    nxt = next((i for i in items if i.kind in DEADLINE_KINDS and i.starts_at > now), None)
    return {
        "current": current.id if current else None,
        "next_deadline": nxt.id if nxt else None,
        "minutes_to_next": int((nxt.starts_at - now).total_seconds() // 60) if nxt else None,
        "started": bool(items) and now >= items[0].starts_at,
        "finished": bool(items) and now >= max((i.ends_at or i.starts_at) for i in items),
    }


def _next_start(items: list[Item], item: Item) -> datetime | None:
    return next((i.starts_at for i in items if i.starts_at > item.starts_at), None)


def checkpoint_dues(items: list[Item]) -> dict[str, datetime]:
    return {i.checkpoint_id: i.starts_at for i in items if i.checkpoint_id}


def launch_closes(items: list[Item]) -> list[datetime]:
    return sorted(i.starts_at for i in items if i.kind == "launch_close")


def launch_window(closes: list[datetime], now: datetime) -> int:
    """The launch the night is working towards at `now`: 1 + launch closes already passed. After
    the last close it is len(closes) + 1 (spec 003 FR-13: the encuesta cap counts per window)."""
    return 1 + sum(1 for c in closes if c <= now)


def moved_closes(old: list[Item], new: list[Item]) -> list[tuple[datetime, datetime]]:
    """(old time, new time) for each launch close whose time changed, matched by launch_no."""
    before = {i.launch_no: i.starts_at for i in old if i.kind == "launch_close"}
    return [
        (before[i.launch_no], i.starts_at)
        for i in new
        if i.kind == "launch_close" and i.launch_no in before and before[i.launch_no] != i.starts_at
    ]


# ---- storage ----


async def load_default(path: Path) -> list[Item]:
    if not await asyncio.to_thread(path.exists):
        return []
    doc = yaml.safe_load(await asyncio.to_thread(path.read_text, encoding="utf-8")) or {}
    return ScheduleIn.model_validate({"items": doc.get("items", [])}).sorted_items()


async def current(conn: Conn, default: list[Item]) -> tuple[int, list[Item]]:
    row = await (
        await conn.execute(
            "select version, items from schedule_version order by version desc limit 1"
        )
    ).fetchone()
    if not row:
        return 0, default
    return row["version"], [Item.model_validate(i) for i in row["items"]]


async def saved_checkpoint_dues(conn: Conn) -> dict[str, datetime]:
    """Checkpoint deadlines from the last saved schedule. Empty means use checkpoint_def.due_at,
    which matches the YAML default (design §9.1)."""
    version, items = await current(conn, [])
    return checkpoint_dues(items) if version else {}


async def save(conn: Conn, body: ScheduleIn, actor: str, default: list[Item]) -> int:
    """New version; open cases due at a moved launch close move with it (design §9.1)."""
    await conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
    version, old = await current(conn, default)
    new = body.sorted_items()
    await conn.execute(
        "insert into schedule_version (version, items, created_by) values (%s, %s, %s)",
        (version + 1, json.dumps([i.model_dump(mode="json") for i in new]), actor),
    )
    for before, after in moved_closes(old, new):
        await conn.execute(
            "update case_instance i set due_at = %s where i.due_at = %s"
            " and not exists (select 1 from case_resolution r where r.instance_id = i.id)",
            (after, before),
        )
    return version + 1


async def history(conn: Conn) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            "select version, items, created_by, created_at from schedule_version order by version desc"
        )
    ).fetchall()
    return [{**r, "created_at": r["created_at"].isoformat()} for r in rows]


def view(version: int, items: list[Item], now: datetime) -> dict[str, Any]:
    return {
        "version": version,
        "now": now.isoformat(),
        "items": [i.model_dump(mode="json") for i in items],
        **position(items, now),
    }
