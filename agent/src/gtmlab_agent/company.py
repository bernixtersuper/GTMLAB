"""The team's company: form versions, cash ledger, launches, hypotheses, retros, workspace
(spec 002 design §2, BR-04, BR-10, BR-11, FR-08, FR-18, FR-22, FR-23, FR-26).

All functions take a connection opened by `scoped_tx`, so RLS scopes them to the caller.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import DictRow

Conn = AsyncConnection[DictRow]

FORM_FIELDS = (
    "name",
    "problem",
    "value_prop",
    "icp",
    "price_usd",
    "pricing_model",
    "card_fee_pct",
    "variable_cost_usd",
    "zones",
    "channels",
)


@dataclass(frozen=True)
class Game:
    starting_cash_usd: Decimal = Decimal("10000")
    expansion_cost_usd: Decimal = Decimal("500")
    # Market-wide unit economics the teams no longer type in (issue #80): config/cases.yaml game.
    card_fee_pct: Decimal = Decimal("6")
    variable_cost_usd: Decimal = Decimal("5")
    launch_closes: list[datetime] = field(default_factory=list)
    zones: list[str] = field(default_factory=list)
    # spec 002 FR-30: config/schedule.yaml, used until an organizer saves a schedule
    schedule_default: list[Any] = field(default_factory=list)


class InsufficientCash(Exception):
    def __init__(self, balance: Decimal, needed: Decimal) -> None:
        super().__init__(f"balance {balance} < {needed}")
        self.balance = balance
        self.needed = needed


async def lock_team(conn: Conn, team_id: str) -> None:
    """Serialise writes that read-then-write team state (cash balance, versions)."""
    await conn.execute("select pg_advisory_xact_lock(hashtext('team:' || %s))", (team_id,))


# ---- cash (BR-10, BR-11, FR-26) ----


async def ensure_started(conn: Conn, team_id: str, game: Game) -> None:
    """Every team starts with the same cash, written once as the first ledger entry (BR-10)."""
    await lock_team(conn, team_id)
    row = await (
        await conn.execute(
            "select 1 from cash_entry where team_id = %s and category = 'initial'", (team_id,)
        )
    ).fetchone()
    if row is None:
        await conn.execute(
            "insert into cash_entry (team_id, amount_usd, category, reason)"
            " values (%s, %s, 'initial', 'Caja inicial, igual para todos los equipos')",
            (team_id, game.starting_cash_usd),
        )


async def balance(conn: Conn, team_id: str) -> Decimal:
    row = await (
        await conn.execute(
            "select coalesce(sum(amount_usd), 0) as b from cash_entry where team_id = %s",
            (team_id,),
        )
    ).fetchone()
    return Decimal(row["b"]) if row else Decimal(0)


async def charge(
    conn: Conn, team_id: str, amount: Decimal, category: str, reason: str, ref: str | None = None
) -> None:
    """Spend cash. Refused, never put on credit, when the balance can't cover it (BR-10)."""
    await lock_team(conn, team_id)
    b = await balance(conn, team_id)
    if amount > b:
        raise InsufficientCash(b, amount)
    await conn.execute(
        "insert into cash_entry (team_id, amount_usd, category, reason, ref)"
        " values (%s, %s, %s, %s, %s)",
        (team_id, -amount, category, reason, ref),
    )


async def cash_report(conn: Conn, team_id: str) -> dict[str, Any]:
    rows = await (
        await conn.execute(
            "select at, amount_usd, category, reason, ref from cash_entry where team_id = %s"
            " order by at, id",
            (team_id,),
        )
    ).fetchall()
    bal = sum((Decimal(r["amount_usd"]) for r in rows), Decimal(0))
    spend: dict[str, Decimal] = {}
    for r in rows:
        # an organizer's adjustment (039) moves the balance but isn't the team's spend
        if r["amount_usd"] < 0 and r["category"] != "adjustment":
            spend[r["category"]] = spend.get(r["category"], Decimal(0)) - Decimal(r["amount_usd"])
    # One launch is every spend line booked under its `launch:<n>` ref (spec 003: ads, events
    # and influencers are separate lines). A launch entry without that ref counts on its own.
    per_launch: dict[str, Decimal] = {}
    for i, r in enumerate(rows):
        ref = r["ref"] or ""
        is_launch = r["category"] == "launch" or (
            r["category"] == "influencer" and ref.startswith("launch:")
        )
        if is_launch and r["amount_usd"] < 0:
            key = ref if ref.startswith("launch:") else f"#{i}"
            per_launch[key] = per_launch.get(key, Decimal(0)) - Decimal(r["amount_usd"])
    avg = sum(per_launch.values(), Decimal(0)) / len(per_launch) if per_launch else None
    return {
        "balance_usd": float(bal),
        "entries": [
            {**r, "at": r["at"].isoformat(), "amount_usd": float(r["amount_usd"])} for r in rows
        ],
        "spend_by_category": {k: float(v) for k, v in spend.items()},
        "avg_launch_spend_usd": float(avg) if avg else None,
        "runway_launches": round(float(bal / avg), 1) if avg else None,
    }


# ---- form versions (BR-04, FR-08) ----


async def form_versions(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            "select version, created_at, fields, case_instance_id::text, decision_id::text,"
            " created_by from form_version where team_id = %s order by version",
            (team_id,),
        )
    ).fetchall()
    return [{**r, "created_at": r["created_at"].isoformat()} for r in rows]


async def current_form(conn: Conn, team_id: str) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select version, fields from form_version where team_id = %s"
            " order by version desc limit 1",
            (team_id,),
        )
    ).fetchone()
    return (
        {"version": row["version"], "fields": row["fields"]}
        if row
        else {"version": 0, "fields": {}}
    )


def clean_fields(changes: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in changes.items() if k in FORM_FIELDS}


async def new_form_version(
    conn: Conn,
    team_id: str,
    changes: dict[str, Any],
    *,
    game: Game,
    created_by: str,
    case_instance_id: str | None = None,
    decision_id: str | None = None,
) -> int:
    """Current fields merged with `changes`. Adding zones costs expansion cash (FR-12, FR-26)."""
    await lock_team(conn, team_id)
    cur = await current_form(conn, team_id)
    fields = {**cur["fields"], **clean_fields(changes)}
    version = int(cur["version"]) + 1
    old_zones = cur["fields"].get("zones") or []
    if old_zones:  # the first zones a team picks are where it starts: free (FR-29 rev 3)
        new_zones = [z for z in fields.get("zones", []) if z not in old_zones]
        if new_zones:
            await charge(
                conn,
                team_id,
                game.expansion_cost_usd * len(new_zones),
                "expansion",
                f"Expansión a {', '.join(new_zones)}",
                f"form:v{version}",
            )
    await conn.execute(
        "insert into form_version (team_id, version, fields, case_instance_id, decision_id,"
        " created_by) values (%s, %s, %s, %s, %s, %s)",
        (
            team_id,
            version,
            json.dumps(fields, ensure_ascii=False),
            case_instance_id,
            decision_id,
            created_by,
        ),
    )
    return version


# ---- launches (spec 003 FR-17: written by launches.book) ----


def launch_view(row: dict[str, Any]) -> dict[str, Any]:
    """The `Launch` shape (web/lib/types.ts). `budget` is null on pre-engine rows."""
    return {**row, "ran_at": row["ran_at"].isoformat(), "budget_usd": float(row["budget_usd"])}


async def launches(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            "select launch_no, form_version, budget_usd, ran_at, traction, budget from launch"
            " where team_id = %s order by launch_no",
            (team_id,),
        )
    ).fetchall()
    return [launch_view(r) for r in rows]


# ---- hypotheses (FR-22) ----


async def hypotheses(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            """
            with bet as (  -- FR-22 rev 3: the latest main bet wins over the creation flag
              select hypothesis_id from hypothesis_bet where team_id = %s
              order by seq desc limit 1
            )
            select h.id::text, h.statement, h.created_at,
                   case when exists (select 1 from bet) then
                     h.id = (select hypothesis_id from bet) is true
                   else h.riskiest end as riskiest,
                   coalesce(s.status, 'open') as status, s.note, s.evidence, s.created_at as changed_at
            from hypothesis h
            left join lateral (
              select status, note, evidence, created_at from hypothesis_status
              where hypothesis_id = h.id order by created_at desc limit 1) s on true
            where h.team_id = %s order by h.created_at
            """,
            (team_id, team_id),
        )
    ).fetchall()
    return [
        {
            **r,
            "created_at": r["created_at"].isoformat(),
            "changed_at": r["changed_at"].isoformat() if r["changed_at"] else None,
            "evidence": r["evidence"] or [],
        }
        for r in rows
    ]


# ---- retros (FR-23) ----


async def retros(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            "select distinct on (launch_no) launch_no, expected, happened, change, created_at"
            " from retro where team_id = %s order by launch_no, created_at desc",
            (team_id,),
        )
    ).fetchall()
    return [{**r, "created_at": r["created_at"].isoformat()} for r in rows]


# ---- workspace (FR-18) ----


async def workspace(conn: Conn, team_id: str) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select version, fields, deck_path, created_at from workspace_version"
            " where team_id = %s order by version desc limit 1",
            (team_id,),
        )
    ).fetchone()
    if not row:
        return {"version": 0, "fields": {}, "has_deck": False}
    return {
        "version": row["version"],
        "fields": row["fields"],
        "has_deck": bool(row["deck_path"]),
        "deck_path": row["deck_path"],
        "updated_at": row["created_at"].isoformat(),
    }


async def save_workspace(
    conn: Conn, team_id: str, fields: dict[str, Any] | None, deck_path: str | None = None
) -> int:
    await lock_team(conn, team_id)
    cur = await workspace(conn, team_id)
    version = int(cur["version"]) + 1
    await conn.execute(
        "insert into workspace_version (team_id, version, fields, deck_path)"
        " values (%s, %s, %s, %s)",
        (
            team_id,
            version,
            json.dumps({**cur["fields"], **(fields or {})}, ensure_ascii=False),
            deck_path or cur.get("deck_path"),
        ),
    )
    return version
