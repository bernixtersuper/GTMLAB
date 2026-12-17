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


async def test_issue_144_team_scope_reads_no_audit_events(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
            " values ('juror', 'juror-1', 'team-b', 'case_ruling', '{\"comment\": \"secreto\"}')"
        )
    async with scoped_tx(pool, TEAM_A) as conn:
        assert (await (await conn.execute("select count(*) as n from audit_event")).fetchone())[
            "n"
        ] == 0
    for ctx in (
        JUROR,
        Ctx(role="organizer", team_id=None, actor_id="org-1"),
        Ctx(role="mentor", team_id=None, actor_id="mentor-1"),
        Ctx(role="system", team_id=None, actor_id="x"),
    ):
        async with scoped_tx(pool, ctx) as conn:
            row = await (
                await conn.execute(
                    "select max(at) as last from audit_event where team_id = 'team-b'"
                )
            ).fetchone()
        assert row["last"] is not None, ctx.role  # organizer panel "last activity"


async def test_issue_144_every_role_can_still_write_audit_events(pool):
    for ctx in (TEAM_A, JUROR, Ctx(role="system", team_id=None, actor_id="x")):
        async with scoped_tx(pool, ctx) as conn:
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, team_id, kind)"
                " values (%s, 'x', %s, 'probe')",
                (ctx.role, ctx.team_id),
            )


# Public by design: every team reads every team's rows, or the table is not read per team.
# `llm_call` is the spend meter: the gateway sums it across all teams from whatever scope the call
# runs in (kill switch, ADR-0007), so row-level security would blind it. No route returns it to teams.
PUBLIC_BY_DESIGN = {"post", "post_withdrawal", "reaction_event", "llm_call"}


async def test_nfr05_every_team_id_table_has_row_level_security(pool):
    async with pool.connection() as conn:
        rows = await (
            await conn.execute(
                "select c.relname, c.relrowsecurity from pg_class c"
                " join pg_namespace n on n.oid = c.relnamespace and n.nspname = 'public'"
                " join pg_attribute a on a.attrelid = c.oid and a.attname = 'team_id'"
                " and not a.attisdropped where c.relkind = 'r' order by 1"
            )
        ).fetchall()
    assert rows
    missing = [r["relname"] for r in rows if not r["relrowsecurity"]]
    assert set(missing) <= PUBLIC_BY_DESIGN, f"no row-level security: {sorted(missing)}"
