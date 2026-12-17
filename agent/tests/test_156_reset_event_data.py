"""Reset of event data on an existing database (issue #156, part of #68 and #43)."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.reset import KEEP, reset_event_data
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

MARKET = Path(__file__).parents[2] / "config" / "market.yaml"


@pytest.fixture
def db() -> Iterator[Settings]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
        market_path=str(MARKET),
    )
    try:
        with TestClient(create_app(s, backend=FakeLLM([]))):  # boot: migrate + market + configs
            pass
        yield s
    finally:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _one(conn: psycopg.Connection, sql: str):
    return conn.execute(sql).fetchone()[0]


def _event_tables(conn: psycopg.Connection) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "select tablename from pg_tables where schemaname = 'public' and tablename <> all(%s)",
            (list(KEEP),),
        ).fetchall()
    ]


def _triggers(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "select tgrelid::regclass::text, tgname, tgenabled from pg_trigger"
        " where not tgisinternal order by 1, 2"
    ).fetchall()


def _populate(conn: psycopg.Connection) -> None:
    conn.execute(
        "insert into team (id, code, name) values ('t1','AAA111','Uno'),('t2','BBB222','Dos')"
    )
    conn.execute(
        "insert into staff (id, role, code, name) values ('o1','organizer','ORG001','Org')"
    )
    conn.execute(
        "insert into decision (team_id, summary, rationale, author, source, kind)"
        " values ('t1','precio','porque','team','manual_form','price')"
    )
    conn.execute(
        "insert into llm_call (role, team_id, model, input_tokens, output_tokens, usd)"
        " values ('coach','t1','m',10,10,149.5)"
    )
    conn.execute(
        "insert into case_def (id, version, source, title_es, category, required, due, trigger,"
        " narrative_es) values ('live-1',1,'live','Caso','otro',false,'{}','{}','narrativa larga')"
    )
    conn.execute("update app_flag set value = 'false'::jsonb where key = 'agent_enabled'")
    conn.execute("update app_flag set value = 'true'::jsonb where key = 'gallery_open'")
    conn.execute(
        "insert into checkpoints (thread_id, checkpoint_ns, checkpoint_id, checkpoint,"
        " metadata) values ('th','','c1','{}','{}')"
    )


def test_156_reset_empties_event_tables_and_keeps_reference_data(db):
    with psycopg.connect(db.database_url, autocommit=True) as conn:
        personas = _one(conn, "select count(*) from persona")
        migrations = conn.execute("select name from schema_migration order by 1").fetchall()
        defs = _one(conn, "select count(*) from checkpoint_def")
        library = _one(conn, "select count(*) from case_def where source = 'library'")
        triggers = _triggers(conn)
        assert personas > 0 and defs > 0 and library > 0
        _populate(conn)
        assert _one(conn, "select count(*) from team") == 2
        assert _one(conn, "select sum(usd) from llm_call") == 149.5

        tables = reset_event_data(conn)

        assert "llm_call" in tables and "team" in tables and "decision" in tables
        for t in _event_tables(conn):
            assert _one(conn, f'select count(*) from "{t}"') == 0, t
        assert _one(conn, "select count(*) from persona") == personas
        assert _one(conn, "select count(*) from market_version") == 1
        assert conn.execute("select name from schema_migration order by 1").fetchall() == migrations
        assert _one(conn, "select count(*) from checkpoint_def") == defs
        assert _one(conn, "select count(*) from case_def where source = 'library'") == library
        assert _one(conn, "select count(*) from case_def where source = 'live'") == 0
        flags = dict(conn.execute("select key, value::text from app_flag").fetchall())
        assert flags == {
            "agent_enabled": "true",
            "scoring_closed": "false",
            "gallery_open": "false",
        }
        # append-only triggers are still there and enabled (tgenabled 'O' = fires on origin)
        assert _triggers(conn) == triggers
        assert all(t[2] == "O" for t in triggers)
        conn.execute("insert into team (id, code, name) values ('t1','AAA111','Uno')")
        conn.execute(
            "insert into decision (team_id, summary, rationale, author, source, kind)"
            " values ('t1','precio','porque','team','manual_form','price')"
        )
        with pytest.raises(psycopg.Error, match="append-only|forbid|not allowed"):
            conn.execute("update decision set summary = 'x'")
        with pytest.raises(psycopg.Error):
            conn.execute("delete from decision")


def test_156_identities_restart_and_spend_meter_is_zero(db):
    with psycopg.connect(db.database_url, autocommit=True) as conn:
        _populate(conn)
        reset_event_data(conn)
        conn.execute(
            "insert into llm_call (role, model, input_tokens, output_tokens, usd)"
            " values ('coach','m',1,1,0.01)"
        )
        assert _one(conn, "select id from llm_call") == 1
        reset_event_data(conn)
        assert _one(conn, "select coalesce(sum(usd), 0) from llm_call") == 0


def test_156_service_boots_after_reset_and_reports_no_spend(db):
    with psycopg.connect(db.database_url, autocommit=True) as conn:
        _populate(conn)
        reset_event_data(conn)
    with TestClient(create_app(db, backend=FakeLLM([]))) as c:
        assert c.get("/health").json()["status"] == "ok"
        gw = c.app.state.gateway
        assert asyncio.run(gw.spent_usd()) == 0


def test_156_failure_rolls_back_everything(db):
    with psycopg.connect(db.database_url, autocommit=True) as conn:
        _populate(conn)
        conn.execute("create table zz_event (n int)")  # truncatable
        conn.execute("alter table app_flag rename to app_flag_x")  # makes the flag update fail
        with pytest.raises(psycopg.Error):
            reset_event_data(conn)
        assert _one(conn, "select count(*) from team") == 2  # nothing was truncated
