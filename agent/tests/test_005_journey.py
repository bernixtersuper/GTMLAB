"""Spec 005 guided journey: derivation (FR-02), staff override (FR-05), isolation (C-02)."""

import json
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.journey import STEP_IDS, Snapshot, compute
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

LAB = {"problem": "p", "icp": "i", "value_prop": "v"}


def statuses(s: Snapshot, unlocked: set[str] | None = None) -> dict[str, str]:
    return {x["id"]: x["status"] for x in compute(s, unlocked or set())}


# ---- pure derivation (FR-02) ----


def test_fr02_new_team_has_only_rules_open():
    assert statuses(Snapshot()) == {
        "rules": "current",
        "lab": "locked",
        "validate": "locked",
        "launch": "locked",
        "cases": "locked",
        "cash": "locked",
        "pitch": "locked",
    }


def test_fr02_order_follows_the_main_quest():
    assert STEP_IDS == ("rules", "lab", "validate", "launch", "cases", "cash", "pitch")


def test_fr02_reading_the_rules_unlocks_lab_only():
    st = statuses(Snapshot(rules_read=True))
    assert st["rules"] == "done" and st["lab"] == "current" and st["validate"] == "locked"


def test_fr02_rules_block_lab_with_a_reason():
    steps = {x["id"]: x for x in compute(Snapshot(), set())}
    assert steps["lab"]["blocked_by"] == "rules" and steps["rules"]["needs_es"]


def test_fr02_later_data_implies_the_rules_were_read():
    # teams that already have Lab data (DEMO01, existing teams) are not locked out
    assert statuses(Snapshot(form=LAB, form_versions=1))["lab"] == "done"
    assert statuses(Snapshot(launches=1))["rules"] == "done"
    assert statuses(Snapshot(validations=1))["rules"] == "done"


def test_fr02_a_partial_lab_form_does_not_unlock_validate():
    s = Snapshot(form={"problem": "p", "icp": "  "}, form_versions=1)
    assert statuses(s)["lab"] == "current"
    assert statuses(s)["validate"] == "locked"
    assert statuses(s)["rules"] == "done"


def test_fr02_each_step_unlocks_the_next():
    s = Snapshot(form=LAB, form_versions=1)
    assert statuses(s)["rules"] == "done"
    assert statuses(s)["lab"] == "done" and statuses(s)["validate"] == "current"
    s = Snapshot(form=LAB, form_versions=1, validations=1)
    assert statuses(s)["launch"] == "current" and statuses(s)["cases"] == "locked"
    s = Snapshot(form=LAB, form_versions=1, validations=1, launches=1, cases_shown=2)
    assert statuses(s)["cases"] == "current"
    s = Snapshot(
        form=LAB, form_versions=1, validations=1, launches=1, cases_shown=2, cases_resolved=1
    )
    assert statuses(s)["cases"] == "done" and statuses(s)["cash"] == "current"
    s = Snapshot(**{**s.__dict__, "retros": 1})
    assert statuses(s)["cash"] == "done" and statuses(s)["pitch"] == "current"
    s = Snapshot(**{**s.__dict__, "decks": 1})
    assert set(statuses(s).values()) == {"done"}


def test_fr02_cases_step_is_not_a_dead_end_when_none_fired():
    base = {"form": LAB, "form_versions": 1, "validations": 1, "launches": 1}
    assert statuses(Snapshot(**base))["cases"] == "done"  # nothing shown: nothing to resolve
    shown = Snapshot(**base, cases_shown=1)
    assert statuses(shown)["cases"] == "current" and statuses(shown)["cash"] == "locked"


def test_fr02_later_data_implies_earlier_steps_done():
    # DEMO01 launched without running a survey: Validar must not hold it back
    s = Snapshot(form=LAB, form_versions=1, launches=1, cases_shown=1, cases_resolved=1, retros=1)
    st = statuses(s)
    assert st["validate"] == "done" and st["cash"] == "done" and st["pitch"] == "current"
    assert statuses(Snapshot(decks=1))["lab"] == "done"


def test_fr02_locked_step_names_what_blocks_it():
    steps = {x["id"]: x for x in compute(Snapshot(rules_read=True), set())}
    assert steps["validate"]["blocked_by"] == "lab"
    assert steps["pitch"]["blocked_by"] == "lab"
    assert steps["lab"]["needs_es"]


def test_fr05_override_opens_lab_without_reading_the_rules():
    by = {x["id"]: x for x in compute(Snapshot(), {"lab"})}
    assert by["lab"]["status"] == "current" and by["lab"]["override"] is True
    assert by["rules"]["status"] == "current" and by["validate"]["status"] == "locked"


def test_fr05_override_opens_one_step_without_completing_the_path():
    st = compute(Snapshot(rules_read=True), {"pitch"})
    by = {x["id"]: x for x in st}
    assert by["pitch"]["status"] == "current" and by["pitch"]["override"] is True
    assert by["validate"]["status"] == "locked"
    assert by["lab"]["status"] == "current" and by["lab"]["override"] is False


def test_fr05_star_opens_every_step():
    st = compute(Snapshot(), {"*"})
    assert all(x["status"] != "locked" for x in st)


# ---- HTTP ----


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
    )
    try:
        with TestClient(create_app(s, backend=FakeLLM([]))):
            pass
        with psycopg.connect(s.database_url, autocommit=True) as conn:
            conn.execute(
                "insert into team (id, code, name) values"
                " ('j-a','JAA111','Equipo A'), ('j-b','JBB222','Equipo B')"
            )
            conn.execute(
                "insert into staff (id, role, code, name) values"
                " ('org-1','organizer','ORG001','Organizadora'),"
                " ('mentor-1','mentor','MENT01','Mentora'),"
                " ('juror-1','juror','JURY01','Jurado')"
            )
        yield s
    finally:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as cl:
        # pinned inside the night: on the real clock, cases start to show once their trigger
        # time passes and the "cases" step stops being trivially done
        cl.app.state.clock = lambda: datetime(
            2026, 12, 18, 21, 0, tzinfo=timezone(timedelta(hours=-3))
        )
        yield cl


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def mine(c, code) -> dict[str, dict]:
    r = c.get("/journey", headers=auth(c, code))
    assert r.status_code == 200
    return {s["id"]: s for s in r.json()["steps"]}


def sql(settings, q, *args):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute(q, args)


def test_fr02_http_rules_read_unlocks_lab_and_is_idempotent(c, settings):
    h = auth(c, "JAA111")
    st = mine(c, "JAA111")
    assert st["rules"]["status"] == "current" and st["lab"]["status"] == "locked"
    for _ in range(2):
        r = c.post("/journey/rules-read", headers=h)
        assert r.status_code == 200
        assert {s["id"]: s["status"] for s in r.json()["steps"]}["lab"] == "current"
    assert mine(c, "JAA111")["rules"]["status"] == "done"
    with psycopg.connect(settings.database_url) as conn:
        n = conn.execute("select count(*) from rules_read where team_id = 'j-a'").fetchone()
        a = conn.execute(
            "select count(*) from audit_event where kind = 'rules_read' and team_id = 'j-a'"
        ).fetchone()
    assert n == (1,) and a == (1,)
    assert mine(c, "JBB222")["lab"]["status"] == "locked"  # another team is untouched


def test_fr02_http_only_teams_mark_rules_read(c):
    assert c.post("/journey/rules-read").status_code == 401
    assert c.post("/journey/rules-read", headers=auth(c, "ORG001")).status_code == 403


def test_fr02_http_rules_read_is_append_only(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.Error):
            conn.execute("delete from rules_read")


def test_fr02_http_saving_the_lab_unlocks_validate(c):
    h = auth(c, "JAA111")
    st = mine(c, "JAA111")
    assert st["lab"]["status"] == "current" and st["validate"]["status"] == "locked"
    r = c.post("/form", headers=h, json={"fields": LAB})
    assert r.status_code == 201
    st = mine(c, "JAA111")
    assert st["lab"]["status"] == "done" and st["validate"]["status"] == "current"
    assert st["rules"]["status"] == "done"


def test_fr02_http_survey_launch_retro_and_deck_signals(c, settings):
    sql(
        settings,
        "insert into interview (team_id, launch_window, profile, profile_key,"
        " question_id, question_kind, wording, result) values"
        " ('j-a', 1, '{}', 'k', 'q', 'interest', 'w', '{}')",
    )
    sql(
        settings,
        "insert into launch (team_id, launch_no, form_version, budget_usd, traction)"
        " values ('j-a', 1, 1, 100, '{}')",
    )
    st = mine(c, "JAA111")
    assert st["validate"]["status"] == "done" and st["launch"]["status"] == "done"
    assert st["cases"]["status"] == "done"  # no case was ever shown
    assert st["cash"]["status"] == "current"
    sql(
        settings,
        "insert into retro (team_id, launch_no, expected, happened, change)"
        " values ('j-a', 1, 'a', 'b', 'c')",
    )
    sql(
        settings,
        "insert into workspace_version (team_id, version, fields, deck_path)"
        " values ('j-a', 1, '{}', 'j-a/deck.pdf')",
    )
    st = mine(c, "JAA111")
    assert {s["status"] for s in st.values()} == {"done"}


def test_c02_a_team_never_sees_another_teams_progress(c):
    assert mine(c, "JBB222")["lab"]["status"] == "locked"
    assert mine(c, "JBB222")["validate"]["status"] == "locked"


def test_fr05_only_an_organizer_can_unlock(c):
    body = {"step": "validate", "reason": "se trabó el formulario"}
    url = "/organizer/teams/j-b/journey/unlock"
    for code in ("JBB222", "MENT01", "JURY01"):
        assert c.post(url, headers=auth(c, code), json=body).status_code == 403
    assert c.post(url, json=body).status_code == 401


def test_fr05_unlock_one_step_is_logged_and_visible_to_the_team(c, settings):
    r = c.post(
        "/organizer/teams/j-b/journey/unlock",
        headers=auth(c, "ORG001"),
        json={"step": "validate", "reason": " se trabó el formulario "},
    )
    assert r.status_code == 201
    assert r.json()["created_by"] == "org-1" and r.json()["reason"] == "se trabó el formulario"
    st = mine(c, "JBB222")
    assert st["validate"]["status"] == "current" and st["validate"]["override"] is True
    assert st["launch"]["status"] == "locked"
    with psycopg.connect(settings.database_url) as conn:
        row = conn.execute(
            "select actor_role, actor_id, team_id, input from audit_event"
            " where kind = 'journey_unlock' and team_id = 'j-b'"
        ).fetchone()
    assert row is not None and row[:3] == ("organizer", "org-1", "j-b")
    payload = json.loads(row[3]) if isinstance(row[3], str) else row[3]
    assert payload["step"] == "validate"


def test_fr05_unlock_all_and_staff_view_lists_the_log(c):
    h = auth(c, "ORG001")
    r = c.post(
        "/organizer/teams/j-b/journey/unlock", headers=h, json={"step": "*", "reason": "ensayo"}
    )
    assert r.status_code == 201
    assert all(s["status"] != "locked" for s in mine(c, "JBB222").values())
    v = c.get("/organizer/teams/j-b/journey", headers=auth(c, "JURY01")).json()
    assert [u["step"] for u in v["unlocks"]] == ["*", "validate"]


def test_fr05_validation_and_unknown_team(c):
    h = auth(c, "ORG001")
    url = "/organizer/teams/j-b/journey/unlock"
    assert c.post(url, headers=h, json={"step": "nope", "reason": "x"}).status_code == 422
    assert c.post(url, headers=h, json={"step": "lab", "reason": "   "}).status_code == 422
    assert (
        c.post(
            "/organizer/teams/zzz/journey/unlock", headers=h, json={"step": "lab", "reason": "x"}
        ).status_code
        == 404
    )
    assert c.get("/organizer/teams/zzz/journey", headers=h).status_code == 404


def test_fr05_unlocks_are_append_only(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.Error):
            conn.execute("update journey_unlock set reason = 'x'")
        with pytest.raises(psycopg.errors.Error):
            conn.execute("delete from journey_unlock")
