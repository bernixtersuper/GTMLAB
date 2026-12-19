"""Influencer approaches and deals (spec 002 FR-14, design §10).

`influencer_approach` is append-only. A **deal** is the latest row of an influencer when it is an
`accept` and no launch has used it yet: a launch that includes the influencer after the team had
`after_launch` launches done. The launch router charges a deal's `price_factor` through the
existing per-channel cost factors, so the cash comes out at launch (BR-10), never at the reply.
"""

import hashlib
import json
from typing import Any

from gtmlab_agent.company import Conn
from gtmlab_agent.engine.approach import RULES_VERSION, Reply
from gtmlab_agent.engine.types import ClassifiedForm

COLUMNS = (
    "id, team_id, influencer_id, approach, pitch_category, fit, decision, offered_approach,"
    " price_factor, price_usd, wording, wording_by, counter_of, after_launch, created_at"
)

_LATEST = f"""
select distinct on (influencer_id) {COLUMNS} from influencer_approach
where team_id = %s order by influencer_id, id desc
"""

_UNUSED = """
not exists (
  select 1 from launch l where l.team_id = a.team_id and l.launch_no > a.after_launch
    and l.budget->'influencers' @> jsonb_build_array(jsonb_build_object('id', a.influencer_id)))
"""


def input_key(
    influencer_id: str, approach: str, pitch_category: str, cf: ClassifiedForm, after_launch: int
) -> str:
    """Everything that decides a reply: same key, same reply (NFR-03). The rules version is in it,
    so after a rules change the same inputs get a reply under the new rules."""
    doc = [
        RULES_VERSION,
        influencer_id,
        approach,
        pitch_category,
        sorted(cf.interests),
        sorted(cf.zones),
        after_launch,
    ]
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False).encode()).hexdigest()


def public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "influencer_id": row["influencer_id"],
        "approach": row["approach"],
        "pitch_category": row["pitch_category"],
        "fit": float(row["fit"]),
        "decision": row["decision"],
        "offered_approach": row["offered_approach"],
        "price_factor": None if row["price_factor"] is None else float(row["price_factor"]),
        "price_usd": None if row["price_usd"] is None else float(row["price_usd"]),
        "wording": row["wording"],
        "wording_by": row["wording_by"],
        "counter_of": row["counter_of"],
        "created_at": row["created_at"].isoformat(),
    }


async def by_key(conn: Conn, team_id: str, key: str) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            f"select {COLUMNS} from influencer_approach where team_id = %s and input_key = %s"
            " order by id desc limit 1",
            (team_id, key),
        )
    ).fetchone()


async def history(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    return await (
        await conn.execute(
            f"select {COLUMNS} from influencer_approach where team_id = %s order by id desc",
            (team_id,),
        )
    ).fetchall()


async def latest(conn: Conn, team_id: str, influencer_id: str) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            f"select {COLUMNS} from influencer_approach where team_id = %s and influencer_id = %s"
            " order by id desc limit 1",
            (team_id, influencer_id),
        )
    ).fetchone()


async def active_deals(conn: Conn, team_id: str) -> dict[str, dict[str, Any]]:
    """influencer id -> the deal row the next launch that includes them will use."""
    rows = await (
        await conn.execute(
            f"select * from ({_LATEST}) a where a.decision = 'accept' and {_UNUSED}",
            (team_id,),
        )
    ).fetchall()
    return {r["influencer_id"]: r for r in rows}


async def get(conn: Conn, team_id: str, approach_id: int) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            f"select {COLUMNS} from influencer_approach where team_id = %s and id = %s",
            (team_id, approach_id),
        )
    ).fetchone()


async def child_of(conn: Conn, team_id: str, counter_id: int) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            f"select {COLUMNS} from influencer_approach where team_id = %s and counter_of = %s",
            (team_id, counter_id),
        )
    ).fetchone()


async def insert(
    conn: Conn,
    team_id: str,
    *,
    influencer_id: str,
    approach: str,
    key: str,
    reply: Reply,
    wording: str,
    wording_by: str,
    after_launch: int,
    counter_of: int | None = None,
) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "insert into influencer_approach (team_id, influencer_id, approach, pitch_category,"
            " input_key, fit, decision, offered_approach, price_factor, price_usd, wording,"
            " wording_by, counter_of, after_launch)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            f" returning {COLUMNS}",
            (
                team_id,
                influencer_id,
                approach,
                reply.pitch_category,
                key,
                reply.fit,
                reply.decision,
                reply.approach,
                reply.price_factor,
                reply.price_usd,
                wording,
                wording_by,
                counter_of,
                after_launch,
            ),
        )
    ).fetchone()
    assert row is not None
    return row
