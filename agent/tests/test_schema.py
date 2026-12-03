"""Schema guarantees (design §2, §3). Tested through `scoped_tx`, the only way the service opens
a team-scoped transaction."""

import psycopg
import pytest

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

TEAM_A = Ctx(role="team", team_id="team-a", actor_id="team-a")
TEAM_B = Ctx(role="team", team_id="team-b", actor_id="team-b")
JUROR = Ctx(role="juror", team_id=None, actor_id="juror-1")

INSERT_DECISION = """
insert into decision (team_id, kind, summary, rationale, author, source)
values (%s, 'channel', 'Instagram a eventos universitarios', 'CAC alto en IG', 'team', 'chat')
returning id
"""


async def _insert(pool, ctx, team_id):
    async with scoped_tx(pool, ctx) as conn:
        return (await (await conn.execute(INSERT_DECISION, (team_id,))).fetchone())["id"]


async def test_br09_decision_update_and_delete_rejected(pool):
    decision_id = await _insert(pool, TEAM_A, "team-a")
    for stmt in (
        "update decision set summary = 'x' where id = %s",
        "delete from decision where id = %s",
    ):
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            async with scoped_tx(pool, TEAM_A) as conn:
                await conn.execute(stmt, (decision_id,))


async def test_nfr05_rls_hides_other_teams_rows(pool):
    await _insert(pool, TEAM_A, "team-a")
    await _insert(pool, TEAM_B, "team-b")
    async with scoped_tx(pool, TEAM_A) as conn:
        rows = await (await conn.execute("select distinct team_id from decision")).fetchall()
    assert [r["team_id"] for r in rows] == ["team-a"]


async def test_nfr05_rls_blocks_insert_for_other_team(pool):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        await _insert(pool, TEAM_A, "team-b")


async def test_fr10_juror_reads_all_teams(pool):
    await _insert(pool, TEAM_A, "team-a")
    await _insert(pool, TEAM_B, "team-b")
    async with scoped_tx(pool, JUROR) as conn:
        rows = await (
            await conn.execute("select distinct team_id from decision order by 1")
        ).fetchall()
    assert {"team-a", "team-b"} <= {r["team_id"] for r in rows}  # other suites add teams too
