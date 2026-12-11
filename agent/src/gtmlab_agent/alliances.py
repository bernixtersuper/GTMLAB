"""Alliances between two teams (spec 003 FR-16, BR-12, OQ-09; design §2.4).

Agreed in person and registered by an organizer. Their only engine effect is the cost split of a
shared influencer or event buy (`launches.shared_cost_factor`); they never merge markets, cash or
data. One active alliance per team for the whole night (OQ-09). Rows are append-only: an alliance
is active until staff dissolve it, which exists to undo a registration made by mistake.

All functions take a connection opened by `scoped_tx`, so RLS scopes them to the caller.
"""

from typing import Any

from gtmlab_agent.company import Conn

SHARE = 0.5  # each allied team pays half of a shared buy (FR-16)

SAME_TEAM_ES = "Una alianza es entre dos equipos distintos, no con el mismo equipo."
UNKNOWN_TEAM_ES = "Ese equipo no existe."
UNKNOWN_ALLIANCE_ES = "Esa alianza no existe."
DISSOLVED_ES = "Esa alianza ya estaba disuelta."

_ACTIVE = "not exists (select 1 from alliance_dissolution d where d.alliance_id = a.id)"
_VIEW = f"""
    select a.id, a.created_at, {_ACTIVE} as active,
           ta.id as a_id, ta.name as a_name, tb.id as b_id, tb.name as b_name
    from alliance a join team ta on ta.id = a.team_a join team tb on tb.id = a.team_b
"""


class AllianceError(Exception):
    """Refused; the message is Spanish product copy."""


class UnknownTeam(AllianceError):
    pass


class UnknownAlliance(AllianceError):
    pass


class Conflict(AllianceError):
    pass


def _view(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "teams": [{"id": r["a_id"], "name": r["a_name"]}, {"id": r["b_id"], "name": r["b_name"]}],
        "created_at": r["created_at"].isoformat(),
        "active": bool(r["active"]),
    }


async def _lock(conn: Conn) -> None:
    """One lock for every alliance write: registrations are rare, and a pair touches two teams."""
    await conn.execute("select pg_advisory_xact_lock(hashtext('alliance'))")


async def list_all(conn: Conn) -> list[dict[str, Any]]:
    rows = await (await conn.execute(_VIEW + " order by a.created_at, a.id")).fetchall()
    return [_view(r) for r in rows]


async def get(conn: Conn, alliance_id: int) -> dict[str, Any] | None:
    row = await (await conn.execute(_VIEW + " where a.id = %s", (alliance_id,))).fetchone()
    return _view(row) if row else None


async def active_ally(conn: Conn, team_id: str) -> dict[str, Any] | None:
    """`{id, name}` of the team's ally, or None when it has no active alliance."""
    return await (
        await conn.execute(
            "select t.id, t.name from alliance a"
            " join team t on t.id = case when a.team_a = %s then a.team_b else a.team_a end"
            f" where %s in (a.team_a, a.team_b) and {_ACTIVE}"
            " order by a.id desc limit 1",
            (team_id, team_id),
        )
    ).fetchone()


async def register(conn: Conn, team_a: str, team_b: str, by: str) -> dict[str, Any]:
    """Insert the alliance; refuses the same team twice, an unknown team, or a team that already
    has an active alliance (OQ-09)."""
    if team_a == team_b:
        raise Conflict(SAME_TEAM_ES)
    a, b = sorted((team_a, team_b))
    teams = await (
        await conn.execute("select id, name from team where id = any(%s)", ([a, b],))
    ).fetchall()
    names = {r["id"]: r["name"] for r in teams}
    if len(names) != 2:
        raise UnknownTeam(UNKNOWN_TEAM_ES)
    await _lock(conn)
    for t in (a, b):
        if (other := await active_ally(conn, t)) is not None:
            raise Conflict(
                f"{names[t]} ya tiene una alianza con {other['name']}. Es una por equipo"
                " en toda la noche."
            )
    row = await (
        await conn.execute(
            "insert into alliance (team_a, team_b, created_by) values (%s, %s, %s) returning id",
            (a, b, by),
        )
    ).fetchone()
    assert row is not None
    view = await get(conn, row["id"])
    assert view is not None
    return view


async def dissolve(conn: Conn, alliance_id: int, reason: str, by: str) -> dict[str, Any]:
    await _lock(conn)
    current = await get(conn, alliance_id)
    if current is None:
        raise UnknownAlliance(UNKNOWN_ALLIANCE_ES)
    if not current["active"]:
        raise Conflict(DISSOLVED_ES)
    await conn.execute(
        "insert into alliance_dissolution (alliance_id, reason, created_by) values (%s, %s, %s)",
        (alliance_id, reason, by),
    )
    return {**current, "active": False}
