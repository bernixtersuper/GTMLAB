"""Galería: what teams published, grouped by team, with predefined reactions (spec 006).

Visible to teams only while `app_flag.gallery_open` is true; staff (juror, mentor, organizer)
always see it. A team's pitch is listed only after the team publishes it (`gallery_entry`);
social posts are already public (003/BR-10). Reactions are append-only events, one per
(item, person, reaction); a team logs in as one person, so "person" is the actor id.
"""

import json
import re
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

from gtmlab_agent.company import Conn

# Fixed set. The ids are stable; the web app draws one SVG per id (components/gallery-icons.tsx).
REACTIONS: tuple[tuple[str, str], ...] = (
    ("me-encanta", "Me encanta"),
    ("lo-compraria", "Lo compraría"),
    ("buena-validacion", "Buena validación"),
    ("gran-pitch", "Gran pitch"),
    ("me-sorprendio", "Me sorprendió"),
    ("se-entiende", "Se entiende al toque"),
)
REACTION_IDS = [r[0] for r in REACTIONS]
FLAG = "gallery_open"
ITEM_KEY = re.compile(r"^(post|pitch):([A-Za-z0-9-]{1,60})$")


class PitchIn(BaseModel):
    pitch_line: str = ""
    video_url: str | None = None


async def is_open(conn: Conn) -> bool:
    row = await (
        await conn.execute("select value from app_flag where key = %s", (FLAG,))
    ).fetchone()
    return bool(row and row["value"] is True)


async def set_open(conn: Conn, open_: bool, *, by: str) -> None:
    """Needs a connection outside `scoped_tx`: the app role only reads app_flag. Logged."""
    await conn.execute(
        "insert into app_flag (key, value, updated_by) values (%s, %s, %s)"
        " on conflict (key) do update set value = excluded.value, updated_at = now(),"
        " updated_by = excluded.updated_by",
        (FLAG, json.dumps(open_), by),
    )
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, kind, input) values"
        " ('organizer', %s, 'gallery_switch', %s)",
        (by, json.dumps({"open": open_})),
    )


async def log_denied(conn: Conn, role: str, actor_id: str, team_id: str | None, what: str) -> None:
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, team_id, kind, input) values"
        " (%s, %s, %s, 'gallery_denied', %s)",
        (role, actor_id, team_id, json.dumps({"what": what})),
    )


async def current_entry(conn: Conn, team_id: str) -> dict[str, Any] | None:
    """The team's published pitch, or None when never published or unpublished since."""
    row = await (
        await conn.execute(
            "select id, action, pitch_line, deck_path, video_url, created_at from gallery_entry"
            " where team_id = %s order by id desc limit 1",
            (team_id,),
        )
    ).fetchone()
    return row if row and row["action"] == "publish" else None


async def publish(
    conn: Conn, team_id: str, body: PitchIn, deck_path: str | None, by: str
) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "insert into gallery_entry (team_id, action, pitch_line, deck_path, video_url,"
            " created_by) values (%s, 'publish', %s, %s, %s, %s) returning id",
            (team_id, body.pitch_line.strip(), deck_path, body.video_url, by),
        )
    ).fetchone()
    assert row
    entry = await current_entry(conn, team_id)
    assert entry
    return entry


async def unpublish(conn: Conn, team_id: str, by: str) -> bool:
    if await current_entry(conn, team_id) is None:
        return False
    await conn.execute(
        "insert into gallery_entry (team_id, action, created_by) values (%s, 'unpublish', %s)",
        (team_id, by),
    )
    return True


async def item_exists(conn: Conn, item_key: str) -> str | None:
    """The owning team id of a listed item, or None when it isn't listed (unknown, withdrawn,
    never published)."""
    m = ITEM_KEY.match(item_key)
    if not m:
        return None
    kind, ref = m.groups()
    if kind == "pitch":
        return ref if await current_entry(conn, ref) else None
    row = await (
        await conn.execute(
            "select p.team_id from post p left join post_withdrawal w on w.post_id = p.id"
            " where p.id::text = %s and w.post_id is null",
            (ref,),
        )
    ).fetchone()
    return row["team_id"] if row else None


async def _active(conn: Conn, item_key: str, actor_id: str, reaction: str) -> bool:
    row = await (
        await conn.execute(
            "select action from gallery_reaction_event where item_key = %s and actor_id = %s"
            " and reaction = %s order by id desc limit 1",
            (item_key, actor_id, reaction),
        )
    ).fetchone()
    return row is not None and row["action"] == "add"


async def set_reaction(
    conn: Conn,
    item_key: str,
    *,
    actor_id: str,
    role: str,
    team_id: str | None,
    reaction: str,
    on: bool,
) -> None:
    """Add or take back a reaction. Already in that state: nothing is written."""
    await conn.execute(
        "select pg_advisory_xact_lock(hashtext('gallery:' || %s || ':' || %s))",
        (item_key, actor_id),
    )
    if await _active(conn, item_key, actor_id, reaction) == on:
        return
    await conn.execute(
        "insert into gallery_reaction_event (item_key, actor_id, actor_role, team_id, reaction,"
        " action) values (%s, %s, %s, %s, %s, %s)",
        (item_key, actor_id, role, team_id, reaction, "add" if on else "remove"),
    )


async def _reactions(
    conn: Conn, keys: list[str], viewer: str
) -> tuple[dict[str, dict[str, int]], dict[str, list[str]]]:
    counts = {k: dict.fromkeys(REACTION_IDS, 0) for k in keys}
    mine: dict[str, list[str]] = {k: [] for k in keys}
    if keys:
        rows = await (
            await conn.execute(
                "select item_key, actor_id, reaction from ("
                " select distinct on (item_key, actor_id, reaction) item_key, actor_id, reaction,"
                "  action from gallery_reaction_event where item_key = any(%s)"
                " order by item_key, actor_id, reaction, id desc) latest where action = 'add'",
                (keys,),
            )
        ).fetchall()
        for r in rows:
            if r["reaction"] not in counts[r["item_key"]]:
                continue
            counts[r["item_key"]][r["reaction"]] += 1
            if r["actor_id"] == viewer:
                mine[r["item_key"]].append(r["reaction"])
    return counts, mine


async def listing(
    conn: Conn, viewer_id: str, vertical_ids: Mapping[str, str]
) -> list[dict[str, Any]]:
    """Teams with at least one listed item, each with its pitch line and items. Read as the
    service, after the visibility check, never as a team (RLS hides other teams' entries)."""
    entries = await (
        await conn.execute(
            "select distinct on (e.team_id) e.team_id, e.action, e.pitch_line, e.deck_path,"
            " e.video_url, e.created_at from gallery_entry e order by e.team_id, e.id desc"
        )
    ).fetchall()
    pitches = {e["team_id"]: e for e in entries if e["action"] == "publish"}
    posts = await (
        await conn.execute(
            "select p.id::text, p.team_id, p.kind, p.url, p.caption, p.created_at from post p"
            " left join post_withdrawal w on w.post_id = p.id where w.post_id is null"
            " order by p.created_at desc, p.id limit 500"
        )
    ).fetchall()
    team_ids = sorted({*pitches, *(p["team_id"] for p in posts)})
    if not team_ids:
        return []
    teams = await (
        await conn.execute(
            "select id, name from team where id = any(%s) order by name, id", (team_ids,)
        )
    ).fetchall()
    keys = [f"pitch:{t}" for t in pitches] + [f"post:{p['id']}" for p in posts]
    counts, mine = await _reactions(conn, keys, viewer_id)

    def item(key: str, **fields: Any) -> dict[str, Any]:
        return {"key": key, **fields, "reactions": counts[key], "mine": mine[key]}

    out = []
    for t in teams:
        tid = t["id"]
        items: list[dict[str, Any]] = []
        if tid in pitches:
            e = pitches[tid]
            items.append(
                item(
                    f"pitch:{tid}",
                    kind="pitch",
                    has_deck=e["deck_path"] is not None,
                    video_url=e["video_url"],
                    created_at=e["created_at"].isoformat(),
                )
            )
        items += [
            item(
                f"post:{p['id']}",
                kind=p["kind"],
                url=p["url"],
                caption=p["caption"],
                created_at=p["created_at"].isoformat(),
            )
            for p in posts
            if p["team_id"] == tid
        ]
        out.append(
            {
                "team": {"id": tid, "name": t["name"], "vertical": vertical_ids.get(tid)},
                "pitch_line": pitches[tid]["pitch_line"] if tid in pitches else "",
                "items": items,
            }
        )
    return out
