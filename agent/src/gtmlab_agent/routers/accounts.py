"""Organizer account management (#157): jurors, mentors and team access codes.

Organizer only, checked server-side and again by row-level security on `staff` and `team`. A code
is returned once, when it is created or rotated; it is stored only as a peppered hash, so no
endpoint can show it again. Organizers are not managed here: their code is rotated from the CLI
(`infra/scripts/rotate-organizer-code.sh`), so a stolen team or juror session cannot escalate.
No hard delete: scores and messages reference staff ids, so history stays intact.
"""

import json
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from psycopg import AsyncConnection
from psycopg.rows import DictRow
from pydantic import BaseModel, Field, StringConstraints

from gtmlab_agent import codes, trusted, verticals
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.routers.auth import client_ip
from gtmlab_agent.settings import Settings

router = APIRouter(prefix="/organizer")

Organizer = Annotated[Ctx, require("organizer")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class StaffIn(BaseModel):
    role: Literal["juror", "mentor"]
    name: Name


class TeamName(BaseModel):
    name: Name = Field(description="New display name")


def _pepper(request: Request) -> str:
    s: Settings = request.app.state.settings
    return s.code_pepper or s.jwt_secret


async def _fresh(request: Request, taken: set[str] | None = None) -> str:
    async with request.app.state.pool.connection() as conn:
        return await codes.fresh_code(conn, _pepper(request), taken)


async def _audit(
    conn: AsyncConnection[DictRow],
    ctx: Ctx,
    kind: str,
    data: dict[str, Any],
    team_id: str | None = None,
) -> None:
    # Never put a code or its hash in `input`.
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
        " values (%s, %s, %s, %s, %s::jsonb)",
        (ctx.role, ctx.actor_id, team_id, kind, json.dumps(data)),
    )


def _iso(v: Any) -> str | None:
    return v.isoformat() if v else None


def _staff_row(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "role": r["role"],
        "name": r["name"],
        "code_hint": r["code_hint"],
        "created_at": _iso(r["created_at"]),
        "created_by": r["created_by"],
        "last_login_at": _iso(r["last_login_at"]),
        "disabled_at": _iso(r["disabled_at"]),
        "status": "disabled" if r["disabled_at"] else "active",
    }


# code_hint is not selectable from the tables by the app role; the view serves organizer scopes only
STAFF_FROM = (
    "select s.id, s.role, s.name, h.code_hint, s.created_at, s.created_by, s.last_login_at,"
    " s.disabled_at from staff s left join account_hint h on h.kind = 'staff' and h.id = s.id"
    " where s.role in ('juror','mentor')"
)


async def _staff_target(conn: AsyncConnection[DictRow], staff_id: str) -> dict[str, Any]:
    row = await (
        await conn.execute(
            STAFF_FROM + " and s.id = %s",
            (staff_id,),
        )
    ).fetchone()
    if row is None:
        raise HTTPException(404, "No encontramos esa cuenta.")
    return row


# ---- jurors and mentors ----


@router.post("/staff", status_code=201)
async def create_staff(body: StaffIn, ctx: Organizer, request: Request) -> dict[str, Any]:
    pepper = _pepper(request)
    staff_id = f"{body.role}-{secrets.token_hex(4)}"
    code = await _fresh(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await conn.execute(
            "insert into staff (id, role, name, code_hash, code_hint, created_by)"
            " values (%s, %s, %s, %s, %s, %s)",
            (staff_id, body.role, body.name, codes.hash_code(pepper, code), codes.hint(code),
             ctx.actor_id),
        )  # fmt: skip
        await _audit(conn, ctx, "staff_create", {"staff_id": staff_id, "role": body.role,
                                                 "name": body.name})  # fmt: skip
        row = await _staff_target(conn, staff_id)
    return {**_staff_row(row), "code": code}


@router.get("/staff")
async def list_staff(ctx: Organizer, request: Request) -> list[dict[str, Any]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (await conn.execute(STAFF_FROM + " order by s.created_at, s.id")).fetchall()
    return [_staff_row(r) for r in rows]


@router.post("/staff/{staff_id}/rotate-code")
async def rotate_staff_code(staff_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    pepper = _pepper(request)
    code = await _fresh(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _staff_target(conn, staff_id)
        await conn.execute(
            "update staff set code_hash = %s, code_hint = %s, session_version = session_version + 1"
            " where id = %s",
            (codes.hash_code(pepper, code), codes.hint(code), staff_id),
        )
        await _audit(conn, ctx, "staff_rotate_code", {"staff_id": staff_id})
        row = await _staff_target(conn, staff_id)
    return {**_staff_row(row), "code": code}


@router.post("/staff/{staff_id}/disable")
async def disable_staff(staff_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _staff_target(conn, staff_id)
        await conn.execute(
            "update staff set disabled_at = coalesce(disabled_at, now()),"
            " session_version = session_version + 1 where id = %s",
            (staff_id,),
        )
        await _audit(conn, ctx, "staff_disable", {"staff_id": staff_id})
        row = await _staff_target(conn, staff_id)
    return _staff_row(row)


@router.post("/staff/{staff_id}/enable")
async def enable_staff(staff_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _staff_target(conn, staff_id)
        await conn.execute("update staff set disabled_at = null where id = %s", (staff_id,))
        await _audit(conn, ctx, "staff_enable", {"staff_id": staff_id})
        row = await _staff_target(conn, staff_id)
    return _staff_row(row)


# ---- teams ----

TEAM_FROM = (
    "select t.id, t.name, h.code_hint, t.created_at, t.last_login_at, t.disabled_at"
    " from team t left join account_hint h on h.kind = 'team' and h.id = t.id"
)


def _team_row(r: dict[str, Any], vertical: str | None = None) -> dict[str, Any]:
    return {
        "id": r["id"],
        "name": r["name"],
        "vertical_id": vertical,
        "code_hint": r["code_hint"],
        "last_login_at": _iso(r["last_login_at"]),
        "disabled_at": _iso(r["disabled_at"]),
        "status": "disabled" if r["disabled_at"] else "active",
    }


async def _team_target(conn: AsyncConnection[DictRow], team_id: str) -> dict[str, Any]:
    row = await (await conn.execute(TEAM_FROM + " where t.id = %s", (team_id,))).fetchone()
    if row is None:
        raise HTTPException(404, "No encontramos ese equipo.")
    return row


@router.get("/teams/accounts")
async def list_team_accounts(ctx: Organizer, request: Request) -> list[dict[str, Any]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (await conn.execute(TEAM_FROM + " order by length(t.id), t.id")).fetchall()
        chosen = await verticals.current(conn, [r["id"] for r in rows])
    return [_team_row(r, (chosen.get(r["id"]) or {}).get("vertical_id")) for r in rows]


async def _rotate_many(request: Request, ctx: Ctx, *, staff: bool) -> dict[str, Any]:
    """Fresh codes for every team (and every juror and mentor), applied in one transaction."""
    pepper = _pepper(request)
    pool = request.app.state.pool
    async with scoped_tx(pool, ctx) as conn:
        teams = await (
            await conn.execute("select id, name from team order by length(id), id")
        ).fetchall()
        people = (
            await (
                await conn.execute(
                    "select id, name, role from staff where role in ('juror','mentor')"
                    " order by role, created_at, id"
                )
            ).fetchall()
            if staff
            else []
        )
    taken: set[str] = set()
    fresh: dict[str, str] = {}
    for r in [*teams, *people]:
        fresh[r["id"]] = await _fresh(request, taken)
        taken.add(fresh[r["id"]])
    out: dict[str, list[dict[str, str]]] = {"teams": [], "staff": []}
    async with scoped_tx(pool, ctx) as conn:
        for r in teams:
            code = fresh[r["id"]]
            await conn.execute(
                "update team set code_hash = %s, code_hint = %s,"
                " session_version = session_version + 1 where id = %s",
                (codes.hash_code(pepper, code), codes.hint(code), r["id"]),
            )
            await _audit(conn, ctx, "team_rotate_code", {"team_id": r["id"], "bulk": True}, r["id"])
            out["teams"].append({"id": r["id"], "name": r["name"], "code": code})
        for r in people:
            code = fresh[r["id"]]
            await conn.execute(
                "update staff set code_hash = %s, code_hint = %s,"
                " session_version = session_version + 1 where id = %s",
                (codes.hash_code(pepper, code), codes.hint(code), r["id"]),
            )
            await _audit(conn, ctx, "staff_rotate_code", {"staff_id": r["id"], "bulk": True})
            out["staff"].append({"id": r["id"], "name": r["name"], "role": r["role"], "code": code})
    return out


@router.post("/teams", status_code=201)
async def create_team(body: TeamName, ctx: Organizer, request: Request) -> dict[str, Any]:
    """The next free `team-<n>` (#171). A seeded team is only this row, so nothing else is created.
    Names are not unique (same as rename), so a duplicate name is allowed."""
    pepper = _pepper(request)
    code = await _fresh(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await conn.execute("select pg_advisory_xact_lock(171)")  # two creates cannot take one id
        row = await (
            await conn.execute(
                "select coalesce(max(substring(id from '^team-([0-9]+)$')::int), 0) + 1 as n"
                " from team where id ~ '^team-[0-9]+$'"
            )
        ).fetchone()
        assert row is not None
        team_id = f"team-{row['n']}"
        await conn.execute(
            "insert into team (id, name, code_hash, code_hint) values (%s, %s, %s, %s)",
            (team_id, body.name, codes.hash_code(pepper, code), codes.hint(code)),
        )
        await _audit(conn, ctx, "team_create", {"team_id": team_id, "name": body.name}, team_id)
        out = await _team_target(conn, team_id)
    return {**_team_row(out), "code": code}


@router.post("/teams/rotate-all")
async def rotate_all_team_codes(ctx: Organizer, request: Request) -> dict[str, Any]:
    """Brand new codes for every team, shown once (hand-out list)."""
    out = await _rotate_many(request, ctx, staff=False)
    return {"teams": out["teams"]}


@router.post("/accounts/rotate-all")
async def rotate_all_accounts(ctx: Organizer, request: Request) -> dict[str, Any]:
    """Brand new codes for every team, juror and mentor (go-live), shown once. The organizer is
    not touched: its code only changes through the CLI."""
    return await _rotate_many(request, ctx, staff=True)


@router.post("/teams/{team_id}/rotate-code")
async def rotate_team_code(team_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    pepper = _pepper(request)
    code = await _fresh(request)
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_target(conn, team_id)
        await conn.execute(
            "update team set code_hash = %s, code_hint = %s, session_version = session_version + 1"
            " where id = %s",
            (codes.hash_code(pepper, code), codes.hint(code), team_id),
        )
        await _audit(conn, ctx, "team_rotate_code", {"team_id": team_id}, team_id)
        row = await _team_target(conn, team_id)
    return {**_team_row(row), "code": code}


@router.post("/teams/{team_id}/disable")
async def disable_team(team_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_target(conn, team_id)
        await conn.execute(
            "update team set disabled_at = coalesce(disabled_at, now()),"
            " session_version = session_version + 1 where id = %s",
            (team_id,),
        )
        await _audit(conn, ctx, "team_disable", {"team_id": team_id}, team_id)
        row = await _team_target(conn, team_id)
    return _team_row(row)


@router.post("/teams/{team_id}/enable")
async def enable_team(team_id: str, ctx: Organizer, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_target(conn, team_id)
        await conn.execute("update team set disabled_at = null where id = %s", (team_id,))
        await _audit(conn, ctx, "team_enable", {"team_id": team_id}, team_id)
        row = await _team_target(conn, team_id)
    return _team_row(row)


@router.post("/teams/{team_id}/rename")
async def rename_team(
    team_id: str, body: TeamName, ctx: Organizer, request: Request
) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        old = await _team_target(conn, team_id)
        await conn.execute("update team set name = %s where id = %s", (body.name, team_id))
        await _audit(
            conn, ctx, "team_rename", {"team_id": team_id, "from": old["name"], "to": body.name},
            team_id,
        )  # fmt: skip
        row = await _team_target(conn, team_id)
    return _team_row(row)


# ---- login failures ----


@router.get("/security")
async def security(ctx: Organizer, request: Request) -> dict[str, Any]:
    """Recent failed logins (no codes are stored). Organizer-shaped failures raise the alert."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        row = await (
            await conn.execute(
                """
                select
                  count(*) filter (where at > now() - interval '1 minute'
                                   and kind like 'login_%%' and kind <> 'login_blocked') as failed_1m,
                  count(*) filter (where at > now() - interval '1 hour'
                                   and kind in ('login_failed','login_disabled')) as failed_1h,
                  count(*) filter (where at > now() - interval '24 hours'
                                   and kind in ('login_failed','login_disabled')) as failed_24h,
                  count(*) filter (where at > now() - interval '24 hours'
                                   and kind = 'login_failed_organizer') as organizer_failed_24h,
                  max(at) filter (where kind like 'login_failed%%') as last_failed_at
                from audit_event where kind like 'login_%%'
                """
            )
        ).fetchone()
    assert row is not None
    return {
        "failed_logins_1h": row["failed_1h"],
        "failed_logins_24h": row["failed_24h"],
        "organizer_failed_24h": row["organizer_failed_24h"],
        "last_failed_at": _iso(row["last_failed_at"]),
        "organizer_alert": row["organizer_failed_24h"] > 0,
        "failed_logins_1m": row["failed_1m"],
        "flood_alert": row["failed_1m"] >= request.app.state.settings.login_fail_per_min_global,
    }


# ---- trusted event networks ----


class NetworkIn(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""


@router.get("/trusted-networks")
async def list_trusted_networks(ctx: Organizer, request: Request) -> dict[str, Any]:
    """Networks with the looser venue login limits, and the failed logins each one saw lately."""
    app = request.app
    async with scoped_tx(app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                "select id, cidr, label, created_by, created_at from trusted_network order by id"
            )
        ).fetchall()
        recent = await (
            await conn.execute(
                "select input->>'ip' as ip, at from audit_event"
                " where kind like 'login_failed%%' and at > now() - interval '5 minutes'"
            )
        ).fetchall()
    ips = [r["ip"] for r in recent if r["ip"]]
    entries = [
        {
            "id": r["id"],
            "cidr": r["cidr"],
            "label": r["label"],
            "source": "db",
            "created_at": _iso(r["created_at"]),
        }
        for r in rows
    ] + [
        {"id": None, "cidr": str(n), "label": "GTMLAB_TRUSTED_NETWORKS", "source": "env",
         "created_at": None}
        for n in trusted.parse_env(app.state.settings.trusted_networks)
    ]  # fmt: skip
    for e in entries:
        net = trusted.parse_cidr(e["cidr"])
        e["failed_5m"] = sum(1 for ip in ips if trusted.contains([net], ip))
    mine = client_ip(request)
    return {
        "networks": entries,
        "my_ip": mine,
        "my_ip_trusted": trusted.contains(app.state.trusted_nets, mine),
    }


@router.post("/trusted-networks/mine", status_code=201)
async def trust_my_network(ctx: Organizer, request: Request, body: NetworkIn) -> dict[str, Any]:
    """Remember the organizer's current viewer IP (/32, or the /64 for IPv6) as the event network."""
    ip = client_ip(request)
    try:
        net = trusted.mine(ip)
    except ValueError as e:
        raise HTTPException(422, "No pudimos leer tu dirección IP.") from e
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        row = await (
            await conn.execute(
                "insert into trusted_network (cidr, label, created_by) values (%s, %s, %s)"
                " on conflict (cidr) do update set label = excluded.label"
                " returning id, cidr, label, created_at",
                (str(net), body.label or None, ctx.actor_id),
            )
        ).fetchone()
        await _audit(conn, ctx, "trusted_network_add", {"cidr": str(net)})
    await trusted.load(request.app)
    assert row is not None
    return {"id": row["id"], "cidr": row["cidr"], "label": row["label"]}


@router.delete("/trusted-networks/{network_id}")
async def remove_trusted_network(
    network_id: int, ctx: Organizer, request: Request
) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        row = await (
            await conn.execute(
                "delete from trusted_network where id = %s returning cidr", (network_id,)
            )
        ).fetchone()
        if row is None:
            raise HTTPException(404, "No encontramos esa red.")
        await _audit(conn, ctx, "trusted_network_remove", {"cidr": row["cidr"]})
    await trusted.load(request.app)
    return {"removed": row["cidr"]}
