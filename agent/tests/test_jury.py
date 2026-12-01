"""Timeline (FR-09, FR-11) and rulings (FR-12, BR-04, OQ-04)."""

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM

NOW = datetime(2026, 12, 19, 1, 0, tzinfo=UTC)
CP1 = {
    "checkpoint_id": "cp1",
    "deliverables": {"icp": "a", "beachhead": "b", "riskiest_hypothesis": "c"},
}
DECISION = {
    "kind": "icp",
    "summary": "ICP: estudiantes de UBA",
    "rationale": "Encuesta s1",
    "author": "team",
}


@pytest.fixture
def c(settings, checkpoints_loaded):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        client.app.state.clock = lambda: NOW
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
def submitted(c):
    """team-b decides and submits CP1."""
    h = auth(c, "BBB222")
    c.post("/decisions", headers=h, json=DECISION)
    sub = c.post("/submissions", headers=h, json=CP1).json()

    return sub


def test_fr12_juror_rules_and_team_sees_status_and_comment_only(c, submitted):
    juror = auth(c, "JURY01")
    r = c.post(
        f"/jury/submissions/{submitted['id']}/ruling",
        headers=juror,
        json={"verdict": "needs_work", "comment": "Falta el tamaño del beachhead"},
    )
    assert r.status_code == 201
    assert r.json()["juror_id"] == "juror-1"
    team = auth(c, "BBB222")
    cp1 = next(cp for cp in c.get("/checkpoints", headers=team).json() if cp["id"] == "cp1")
    assert cp1["status"] == "a mejorar" and cp1["juror_comment"] == "Falta el tamaño del beachhead"
    assert "assessment" not in json.dumps(c.get("/checkpoints", headers=team).json())
    assert "assessment" not in json.dumps(c.get("/timeline", headers=team).json())


def test_fr12_mentor_and_team_cannot_rule(c, submitted):
    for code in ("MENT01", "BBB222"):
        r = c.post(
            f"/jury/submissions/{submitted['id']}/ruling",
            headers=auth(c, code),
            json={"verdict": "approved"},
        )
        assert r.status_code == 403


def test_fr12_ruling_on_unknown_submission_404(c):
    r = c.post(
        "/jury/submissions/00000000-0000-0000-0000-000000000000/ruling",
        headers=auth(c, "JURY01"),
        json={"verdict": "approved"},
    )
    assert r.status_code == 404


def test_fr11_jury_timeline_merges_events_in_time_order(c, submitted):
    c.post(
        f"/jury/submissions/{submitted['id']}/ruling",
        headers=auth(c, "JURY01"),
        json={"verdict": "approved"},
    )
    items = c.get("/jury/teams/team-b/timeline", headers=auth(c, "MENT01")).json()
    kinds = [i["kind"] for i in items]
    assert {"decision", "submission", "ruling"} <= set(kinds)
    times = [i["at"] for i in items]
    assert times == sorted(times)


def test_fr09_team_timeline_is_own_only(c, submitted):
    c.post("/decisions", headers=auth(c, "AAA111"), json={**DECISION, "summary": "solo de A"})
    items = c.get("/timeline", headers=auth(c, "BBB222")).json()
    assert all(i["team_id"] == "team-b" for i in items)
    assert "solo de A" not in json.dumps(items)


def test_fr12_jury_submission_view_shows_assessment_alongside(c, submitted):
    r = c.get("/jury/teams/team-b/submissions", headers=auth(c, "JURY01")).json()
    s = next(x for x in r if x["id"] == submitted["id"])
    assert "assessment" in s and "rulings" in s
    assert c.get("/jury/teams/team-b/submissions", headers=auth(c, "MENT01")).status_code == 403
