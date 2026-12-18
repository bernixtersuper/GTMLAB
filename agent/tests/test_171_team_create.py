# ruff: noqa: F811
"""Organizers add a team during the event (#171). Fixtures are shared with the accounts tests."""

import re

import psycopg
import pytest

from gtmlab_agent import codes
from tests.test_157_accounts import PEPPER, auth, c, login, rows, settings  # noqa: F401


def test_171_organizer_creates_a_team_that_can_log_in_and_is_listed(c, settings):
    h = auth(c, "ORG001")
    r = c.post("/organizer/teams", headers=h, json={"name": "  Equipo 11  "})
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["id"].startswith("team-") and made["name"] == "Equipo 11"
    assert re.fullmatch(f"[{codes.ALPHABET}]{{8}}", made["code"])
    assert made["code_hint"] == made["code"][-2:] and made["status"] == "active"
    ok = login(c, made["code"].lower())
    assert ok.status_code == 200 and ok.json()["role"] == "team"
    assert made["id"] in {t["id"] for t in c.get("/organizer/teams/accounts", headers=h).json()}
    jury = c.get("/jury/teams", headers=auth(c, "JURY01")).json()
    assert made["id"] in {t["id"] for t in (jury["teams"] if isinstance(jury, dict) else jury)}
    stored = rows(settings, "select code, code_hash from team where id = %s", made["id"])[0]
    assert stored["code"] is None and stored["code_hash"] == codes.hash_code(PEPPER, made["code"])


def test_171_second_team_gets_the_next_id_and_duplicate_names_are_allowed(c):
    h = auth(c, "ORG001")
    a = c.post("/organizer/teams", headers=h, json={"name": "Repetido"}).json()
    b = c.post("/organizer/teams", headers=h, json={"name": "Repetido"}).json()
    assert int(b["id"].removeprefix("team-")) == int(a["id"].removeprefix("team-")) + 1
    assert a["code"] != b["code"]


def test_171_team_and_juror_tokens_get_403_and_nothing_is_created(c, settings):
    before = rows(settings, "select count(*) as n from team")[0]["n"]
    for code in ("JURY01", "MENT01", "TEAM01"):
        r = c.post("/organizer/teams", headers=auth(c, code), json={"name": "Colado"})
        assert r.status_code == 403, code
    assert c.post("/organizer/teams", json={"name": "x"}).status_code == 401
    assert (
        c.post("/organizer/teams", headers=auth(c, "ORG001"), json={"name": " "}).status_code == 422
    )
    assert rows(settings, "select count(*) as n from team")[0]["n"] == before


def test_171_team_insert_is_blocked_by_rls_for_non_organizers(settings):
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("set role gtmlab_app")
        conn.execute("select set_config('app.role', 'team', true)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into team (id, name, code_hash) values ('x-1','X','h')")


def test_171_audit_has_the_team_but_never_the_code(c, settings):
    made = c.post("/organizer/teams", headers=auth(c, "ORG001"), json={"name": "Auditado"}).json()
    ev = rows(settings, "select * from audit_event where kind = 'team_create' and team_id = %s",
              made["id"])  # fmt: skip
    assert len(ev) == 1 and ev[0]["actor_id"] == "org-1"
    assert ev[0]["input"] == {"team_id": made["id"], "name": "Auditado"}
    assert made["code"] not in str(ev) and codes.hash_code(PEPPER, made["code"]) not in str(ev)
