"""Wipe event data on an existing database and leave it as after a fresh boot (issue #156).

    python -m gtmlab_agent.reset            reads GTMLAB_DATABASE_URL (the owner / migration role)

Used by `infra/scripts/reset-event-data.sh` (one-off ECS task) and `make reset-local`.

Why TRUNCATE and not DROP DATABASE: dropping needs every connection closed (the running service
holds a pool), a connection to another database, and a full re-migration plus market load on the
next boot. TRUNCATE ... RESTART IDENTITY CASCADE runs in one transaction, keeps the schema, and
needs no downtime coordination. It does not fire row-level triggers, so the append-only triggers
(`forbid_change`, BEFORE UPDATE OR DELETE) need no disabling; they are never touched and the
script asserts they are still enabled before it commits.

Kept (reference data, same as after a boot): `schema_migration`, LangGraph's
`checkpoint_migrations`, `persona`, `market_version`, `checkpoint_def`, `case_def` (library rows).
Every other table in `public` is event data and is truncated, so a table added by a later
migration is wiped by default. Rows that boot would have created are put back: live cases
(`case_def.source = 'live'`) are deleted, and `app_flag` goes back to its migration defaults.
`llm_call` is the spend meter the kill switch sums (`Gateway.spent_usd`), so wiping it resets it.
"""

import os
import sys

import psycopg
from psycopg import sql

KEEP = (
    "schema_migration",
    "checkpoint_migrations",
    "persona",
    "market_version",
    "checkpoint_def",
    "case_def",
    "app_flag",
)

# defaults the migrations insert (001, 013, 030)
FLAG_DEFAULTS = {"agent_enabled": "true", "scoring_closed": "false", "gallery_open": "false"}


def _tables(conn: psycopg.Connection) -> list[str]:
    rows = conn.execute(
        "select tablename from pg_tables where schemaname = 'public' and tablename <> all(%s)"
        " order by 1",
        (list(KEEP),),
    ).fetchall()
    return [r[0] for r in rows]


def _triggers(conn: psycopg.Connection) -> list[tuple[str, str, str]]:
    return [
        (r[0], r[1], r[2])
        for r in conn.execute(
            "select tgrelid::regclass::text, tgname, tgenabled::text from pg_trigger"
            " where not tgisinternal order by 1, 2"
        ).fetchall()
    ]


def reset_event_data(conn: psycopg.Connection) -> list[str]:
    """Wipe event data in one transaction. Returns the truncated tables."""
    with conn.transaction():
        before = _triggers(conn)
        tables = _tables(conn)
        stmt = sql.SQL("truncate {} restart identity cascade").format(
            sql.SQL(", ").join(sql.Identifier(t) for t in tables)
        )
        conn.execute(stmt)
        conn.execute("delete from case_def where source = 'live'")
        # the cap goes back to the env value (reseeded on next boot), the 95% message re-arms
        conn.execute("delete from app_flag where key in ('spend_cap_usd', 'spend_warned_95')")
        for key, value in FLAG_DEFAULTS.items():
            conn.execute(
                "update app_flag set value = %s::jsonb, updated_by = null, updated_at = now()"
                " where key = %s",
                (value, key),
            )
        left = conn.execute("select name from schema_migration limit 1").fetchone()
        if left is None or _triggers(conn) != before:
            raise RuntimeError("reset aborted: migrations table or triggers changed")
    return tables


def main() -> int:
    dsn = os.environ.get("GTMLAB_DATABASE_URL")
    if not dsn:
        print("GTMLAB_DATABASE_URL is not set", file=sys.stderr)
        return 2
    with psycopg.connect(dsn, autocommit=True) as conn:
        tables = reset_event_data(conn)
    print(f"event data wiped: {len(tables)} tables truncated, spend meter cleared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
