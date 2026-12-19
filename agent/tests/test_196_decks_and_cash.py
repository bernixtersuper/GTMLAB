"""#196 (18 Dec, during the event): decks in Postgres, so a deploy doesn't lose them; organizer
cash adjustments; the one-off message to teams whose deck was lost (migration 039)."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.test_003_launch_http import auth, ba, fresh_db, ready, rows

PDF = b"%PDF-1.4 deck de prueba"
MIGRATION = (
    Path(__file__).parents[1]
    / "src/gtmlab_agent/migrations/039_upload_blob_and_cash_adjustment.sql"
)


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    with fresh_db() as s:
        yield s


def client(s: Settings, upload_dir: Path) -> TestClient:
    c = TestClient(
        create_app(s.model_copy(update={"upload_dir": str(upload_dir)}), backend=FakeLLM([]))
    )
    c.__enter__()
    c.app.state.clock = lambda: ba(18, "21:00")
    return c


def upload(c, h, data=PDF):
    return c.post("/workspace/deck", headers={**h, "Content-Type": "application/pdf"}, content=data)


def test_196_a_deck_survives_a_new_task_with_an_empty_disk(settings, tmp_path):
    first = client(settings, tmp_path / "task-1")
    try:
        h = ready(first, "LAA111")
        assert upload(first, h).status_code == 201
        assert not (tmp_path / "task-1").exists()  # nothing on the task's disk
    finally:
        first.__exit__(None, None, None)
    second = client(settings, tmp_path / "task-2")  # the next deploy: a fresh, empty disk
    try:
        h = auth(second, "LAA111")
        r = second.get("/workspace/deck", headers=h)
        assert r.status_code == 200 and r.content == PDF
        assert r.headers["content-type"] == "application/pdf"
        staff = second.get("/jury/teams/la-a/deck", headers=auth(second, "ORG001"))
        assert staff.status_code == 200 and staff.content == PDF
        other = second.get("/workspace/deck", headers=auth(second, "LAB222"))
        assert other.status_code == 404  # another team doesn't get it
    finally:
        second.__exit__(None, None, None)


def test_196_a_deck_lost_before_the_fix_is_a_404_that_asks_to_upload_again(settings, tmp_path):
    c = client(settings, tmp_path / "empty")
    try:
        h = ready(c, "LAB222")
        with psycopg.connect(settings.database_url) as conn:  # a path from the old disk days
            conn.execute("select set_config('app.role', 'system', false)")
            conn.execute(
                "insert into workspace_version (team_id, version, fields, deck_path)"
                " values ('la-b', 99, '{}', 'la-b/deck-0ld0ld00.pdf')"
            )
        r = c.get("/workspace/deck", headers=h)
        assert r.status_code == 404 and "Volvé a subirlo" in r.json()["detail"]
        assert upload(c, h).status_code == 201  # uploading again fixes it
        assert c.get("/workspace/deck", headers=h).content == PDF
    finally:
        c.__exit__(None, None, None)


def test_196_organizer_adds_removes_and_sets_cash(settings, tmp_path):
    c = client(settings, tmp_path / "u")
    try:
        h = ready(c, "LAC333", vertical=None)
        org = auth(c, "ORG001")
        start = c.get("/cash", headers=h).json()["balance_usd"]
        url = "/organizer/teams/la-c/cash"
        assert (
            c.post(
                url, headers=h, json={"mode": "add", "amount_usd": 1, "reason": "x y z"}
            ).status_code
            == 403
        )
        assert (
            c.post(
                url, headers=org, json={"mode": "add", "amount_usd": 1, "reason": ""}
            ).status_code
            == 422
        )
        assert (
            c.post(
                url, headers=org, json={"mode": "magia", "amount_usd": 1, "reason": "abc"}
            ).status_code
            == 422
        )
        assert (
            c.post(
                url, headers=org, json={"mode": "add", "amount_usd": -5, "reason": "abc"}
            ).status_code
            == 422
        )
        nobody = "/organizer/teams/nadie/cash"
        assert (
            c.post(
                nobody, headers=org, json={"mode": "add", "amount_usd": 1, "reason": "abc"}
            ).status_code
            == 404
        )
        add = c.post(
            url,
            headers=org,
            json={"mode": "add", "amount_usd": 2500, "reason": "devolvemos el lanzamiento 1"},
        )
        assert add.status_code == 201 and add.json()["cash_usd"] == start + 2500
        rem = c.post(
            url, headers=org, json={"mode": "remove", "amount_usd": 500.5, "reason": "corrección"}
        )
        assert rem.json()["cash_usd"] == start + 1999.5 and rem.json()["delta_usd"] == -500.5
        put = c.post(
            url, headers=org, json={"mode": "set", "amount_usd": 7000, "reason": "saldo acordado"}
        )
        assert put.json()["cash_usd"] == 7000 and put.json()["delta_usd"] == 7000 - (start + 1999.5)
        same = c.post(
            url, headers=org, json={"mode": "set", "amount_usd": 7000, "reason": "otra vez"}
        )
        assert same.status_code == 422
        cash = c.get("/cash", headers=h).json()
        assert cash["balance_usd"] == 7000
        adj = [e for e in cash["entries"] if e["category"] == "adjustment"]
        assert (
            len(adj) == 3
            and adj[0]["reason"] == "Ajuste de la organización: devolvemos el lanzamiento 1"
        )
        assert "adjustment" not in cash["spend_by_category"]  # a removal isn't the team's spend
        panel = {t["id"]: t for t in c.get("/organizer/teams", headers=org).json()}
        assert panel["la-c"]["cash_usd"] == 7000
        got = rows(
            settings,
            "select ref from cash_entry where team_id = 'la-c' and category = 'adjustment'",
        )
        assert {r[0] for r in got} == {"by:org-1"}
    finally:
        c.__exit__(None, None, None)


def test_196_migration_messages_only_teams_with_a_lost_deck(settings):
    """The message block of 039, run again on this database: teams with a stored deck path get
    one urgent message; the others don't."""
    block = MIGRATION.read_text().split("select set_config('app.role', 'organizer', true);")[1]
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("select set_config('app.role', 'system', true)")
        conn.execute(
            "insert into workspace_version (team_id, version, fields, deck_path)"
            " values ('la-d', 1, '{}', 'la-d/deck-aaaa1111.pdf')"
        )
        conn.execute("select set_config('app.role', 'organizer', true)")
        conn.execute(block)
        conn.execute("select set_config('app.role', 'system', true)")
        msg = conn.execute(
            "select targets, level, link from staff_message where body like 'Perdimos el deck%%'"
            " order by created_at desc limit 1"
        ).fetchone()
    assert msg is not None
    targets, level, link = msg
    assert "la-d" in targets and "la-e" not in targets
    assert level == "urgent" and link == "/equipo/demo"
