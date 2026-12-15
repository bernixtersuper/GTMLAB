"""Social tab: posts, withdrawals and sticker reactions (spec 003 design §6, FR-06, FR-08, FR-09).

Posts and reactions are the one exception to team isolation (BR-10): migration 014 lets every
role read them. Nothing else of a team goes into a feed item. URLs are stored and returned as
text, never fetched or embedded server-side.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator

from gtmlab_agent.company import Conn

FEED_LIMIT = 200


class Sticker(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    label_es: str = Field(min_length=2, max_length=40)
    emoji: str = Field(min_length=1, max_length=8)


class SocialConfig(BaseModel):
    kinds: list[str] = Field(min_length=1)
    stickers: list[Sticker] = Field(min_length=1)

    @model_validator(mode="after")
    def unique(self) -> "SocialConfig":
        ids = [s.id for s in self.stickers]
        if len(ids) != len(set(ids)):
            raise ValueError("repeated sticker id")
        return self

    def sticker_ids(self) -> list[str]:
        return [s.id for s in self.stickers]


# Used when config/social.yaml isn't there (the image ships only checkpoints.yaml). Keep in sync.
DEFAULT = SocialConfig(
    kinds=["reel", "video", "post"],
    stickers=[
        Sticker(id="me-encanta", label_es="Me encanta", emoji="😍"),
        Sticker(id="lo-usaria", label_es="Lo usaría", emoji="🙋"),
        Sticker(id="quiero-saber-mas", label_es="Quiero saber más", emoji="🤔"),
    ],
)


def load(path: Path) -> SocialConfig:
    if not path.exists():
        return DEFAULT
    return SocialConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


async def team_exists(conn: Conn, team_id: str) -> bool:
    row = await (await conn.execute("select 1 from team where id = %s", (team_id,))).fetchone()
    return row is not None


async def get_post(conn: Conn, post_id: str) -> dict[str, Any] | None:
    """The post with its withdrawal, or None. Bad ids are just "not found"."""
    return await (
        await conn.execute(
            "select p.id::text, p.team_id, w.post_id is not null as withdrawn from post p"
            " left join post_withdrawal w on w.post_id = p.id where p.id::text = %s",
            (post_id,),
        )
    ).fetchone()


async def create_post(conn: Conn, team_id: str, kind: str, url: str, caption: str) -> str:
    row = await (
        await conn.execute(
            "insert into post (team_id, kind, url, caption) values (%s, %s, %s, %s)"
            " returning id::text",
            (team_id, kind, url, caption),
        )
    ).fetchone()
    assert row
    return str(row["id"])


async def withdraw(conn: Conn, post_id: str, actor_id: str) -> bool:
    """False when the post was already withdrawn."""
    row = await (
        await conn.execute(
            "insert into post_withdrawal (post_id, withdrawn_by) values (%s, %s)"
            " on conflict do nothing returning post_id",
            (post_id, actor_id),
        )
    ).fetchone()
    return row is not None


async def _active(conn: Conn, post_id: str, team_id: str, sticker: str) -> bool:
    row = await (
        await conn.execute(
            "select action from reaction_event where post_id = %s::uuid and team_id = %s"
            " and sticker = %s order by id desc limit 1",
            (post_id, team_id, sticker),
        )
    ).fetchone()
    return row is not None and row["action"] == "add"


async def set_reaction(conn: Conn, post_id: str, team_id: str, sticker: str, on: bool) -> None:
    """Add or take back a sticker. Already in that state: nothing is written (FR-09)."""
    # Serialise per (post, team) so a double tap can't write the same event twice.
    await conn.execute(
        "select pg_advisory_xact_lock(hashtext('reaction:' || %s || ':' || %s))",
        (post_id, team_id),
    )
    if await _active(conn, post_id, team_id, sticker) == on:
        return
    await conn.execute(
        "insert into reaction_event (post_id, team_id, sticker, action) values (%s, %s, %s, %s)",
        (post_id, team_id, sticker, "add" if on else "remove"),
    )


async def feed(
    conn: Conn,
    cfg: SocialConfig,
    viewer_team: str | None,
    team_id: str | None = None,
    post_id: str | None = None,
    vertical_ids: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Live posts, newest first, with sticker counts and the viewer team's own stickers.

    `vertical_ids` is {team_id: vertical_id} (spec 004 `verticals.vertical_ids`); a team that
    hasn't picked one shows `vertical: null`."""
    posts = await (
        await conn.execute(
            "select p.id::text, p.team_id, t.name as team_name, p.kind, p.url, p.caption,"
            " p.created_at from post p join team t on t.id = p.team_id"
            " left join post_withdrawal w on w.post_id = p.id"
            " where w.post_id is null and (%(team)s::text is null or p.team_id = %(team)s)"
            " and (%(post)s::uuid is null or p.id = %(post)s::uuid)"
            " order by p.created_at desc, p.id limit %(limit)s",
            {"team": team_id, "post": post_id, "limit": FEED_LIMIT},
        )
    ).fetchall()
    stickers = cfg.sticker_ids()
    counts: dict[str, dict[str, int]] = {p["id"]: dict.fromkeys(stickers, 0) for p in posts}
    mine: dict[str, list[str]] = {p["id"]: [] for p in posts}
    if posts:
        active = await (
            await conn.execute(
                "select post_id, team_id, sticker from ("
                "  select distinct on (post_id, team_id, sticker) post_id::text, team_id,"
                "   sticker, action from reaction_event where post_id = any(%s::uuid[])"
                "  order by post_id, team_id, sticker, id desc"
                ") latest where action = 'add'",
                (list(counts),),
            )
        ).fetchall()
        for r in active:
            if r["sticker"] not in counts[r["post_id"]]:
                continue  # sticker dropped from config
            counts[r["post_id"]][r["sticker"]] += 1
            if r["team_id"] == viewer_team:
                mine[r["post_id"]].append(r["sticker"])
    return [
        {
            "id": p["id"],
            "team": {
                "id": p["team_id"],
                "name": p["team_name"],
                "vertical": (vertical_ids or {}).get(p["team_id"]),
            },
            "kind": p["kind"],
            "url": p["url"],
            "caption": p["caption"],
            "created_at": p["created_at"].isoformat(),
            "reactions": counts[p["id"]],
            "mine": sorted(mine[p["id"]], key=stickers.index),
        }
        for p in posts
    ]
