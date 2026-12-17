"""Shared fixtures.

Tests run against a real Postgres from `docker compose` (design §9: HTTP API seam),
each session in a fresh throwaway database. The LLM is always the fake one;
pytest-socket blocks every non-local host.
"""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest

from gtmlab_agent.settings import Settings

# The service defaults to production (no public dev codes, no short codes); tests use both.
os.environ.setdefault("GTMLAB_ENV", "local")

ADMIN_DSN = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql://gtmlab:gtmlab@localhost:5433/postgres"
)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    base = ADMIN_DSN.rsplit("/", 1)[0]
    yield f"{base}/{name}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
    )


@pytest.fixture(scope="session")
async def pool(settings: Settings):
    from gtmlab_agent.db import make_pool
    from gtmlab_agent.migrate import migrate

    p = make_pool(settings.database_url)
    await p.open()
    await migrate(p)
    async with p.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('team-a','AAA111','Equipo A'),"
            " ('team-b','BBB222','Equipo B'), ('team-c','CCC333','Equipo C (sin entregas)')"
            " on conflict do nothing"
        )
        await conn.execute(
            "insert into staff (id, role, code, name) values"
            " ('juror-1','juror','JURY01','Jurado Uno'),"
            " ('mentor-1','mentor','MENT01','Mentora Uno'),"
            " ('org-1','organizer','ORG001','Organizadora') on conflict do nothing"
        )
    yield p
    await p.close()


@pytest.fixture(scope="session")
async def checkpoints_loaded(pool):
    from pathlib import Path

    from gtmlab_agent.checkpoints import load_checkpoints

    await load_checkpoints(pool, Path(__file__).parents[2] / "config" / "checkpoints.yaml")
    return pool


@pytest.fixture(autouse=True)
def _fresh_spend_cap(database_url: str) -> None:
    """The cap lives in `app_flag` (#162) and the test database is shared by the session, so a
    test that raised it, or an app boot that seeded it, must not leak into the next test."""
    try:
        with psycopg.connect(database_url, autocommit=True) as conn:
            conn.execute("delete from app_flag where key in ('spend_cap_usd', 'spend_warned_95')")
    except psycopg.errors.UndefinedTable:  # migrations not applied yet
        pass
