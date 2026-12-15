"""Slide sorpresa (spec 003 FR-10, design §7): pure pick over the decision log and launches, and
the staff endpoint `GET /organizer/teams/{id}/surprise-slide`."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.surprise import pick

T0 = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)  # 20:00 in Buenos Aires


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def decision(id_, kind, minutes, supersedes=None, evidence=()):
    return {
        "id": id_,
        "kind": kind,
        "summary": f"Decisión {id_}",
        "alternatives": [],
        "rationale": f"Porque {id_}",
        "evidence": list(evidence),
        "created_at": at(minutes).isoformat(),
        "supersedes": supersedes,
    }


def launch(no, minutes, conversion, buyers):
    return {
        "launch_no": no,
        "ran_at": at(minutes).isoformat(),
        "traction": {"conversion": conversion, "buyers": buyers},
    }


# ---- pure pick ----


def test_003_fr10_pick_returns_none_without_decisions():
    assert pick([], [launch(1, 10, 1.9, 40)]) is None


def test_003_fr10_pick_prefers_first_decision_followed_by_worse_conversion():
    launches = [launch(1, 10, 3.2, 61), launch(2, 30, 1.1, 20), launch(3, 50, 0.5, 9)]
    decisions = [
        decision("d-ok", "channel", 5),
        decision("d-bad-1", "pivot", 20, evidence=[{"type": "launch", "id": "1"}]),
        decision("d-bad-2", "pivot", 40),
    ]
    slide = pick(decisions, launches)
    assert slide is not None
    assert slide["decision"]["id"] == "d-bad-1"
    assert slide["evidence"] == [{"type": "launch", "id": "1"}]
    assert slide["before"] == {"launch_no": 1, "conversion": 3.2, "buyers": 61}
    assert slide["after"] == {"launch_no": 2, "conversion": 1.1, "buyers": 20}
    assert "3,2%" in slide["reason_es"] and "1,1%" in slide["reason_es"]


def test_003_fr10_pick_counts_persevere_when_the_kind_exists():
    launches = [launch(1, 10, 2.0, 40), launch(2, 30, 1.0, 20)]
    slide = pick([decision("d-p", "persevere", 20)], launches)
    assert slide is not None and slide["decision"]["id"] == "d-p"
    assert slide["after"] == {"launch_no": 2, "conversion": 1.0, "buyers": 20}


def test_003_fr10_pick_skips_superseded_decisions():
    launches = [launch(1, 10, 3.2, 61), launch(2, 30, 1.1, 20)]
    decisions = [decision("d-old", "pivot", 20), decision("d-fix", "other", 25, supersedes="d-old")]
    slide = pick(decisions, launches)
    assert slide is not None and slide["decision"]["id"] == "d-fix"  # latest of any kind


def test_003_fr10_pick_falls_back_to_latest_pivot_then_latest_decision():
    better = [launch(1, 10, 1.0, 20), launch(2, 30, 3.0, 60)]
    decisions = [
        decision("p1", "pivot", 5),
        decision("p2", "pivot", 20),
        decision("c", "price", 35),
    ]
    slide = pick(decisions, better)
    assert slide is not None and slide["decision"]["id"] == "p2"
    assert slide["before"]["launch_no"] == 1 and slide["after"]["launch_no"] == 2

    slide = pick([decision("a", "icp", 5), decision("b", "price", 35)], better)
    assert slide is not None and slide["decision"]["id"] == "b"
    assert slide["before"]["launch_no"] == 2 and slide["after"] is None


# ---- HTTP ----


@pytest.fixture(scope="module")
async def teams(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('s17-a','S17A01','Sorpresa A'),"
            " ('s17-b','S17B01','Sorpresa B'), ('s17-c','S17C01','Sorpresa C')"
            " on conflict do nothing"
        )
        await seed_launch(conn, "s17-a", 1, at(10), 3.2, 61)
        await seed_launch(conn, "s17-a", 2, at(60), 1.1, 20)
        await seed_decision(conn, "s17-a", "channel", at(5), [])
        await seed_decision(conn, "s17-a", "pivot", at(30), [{"type": "launch", "id": "1"}])
        await seed_launch(conn, "s17-b", 1, at(10), 1.0, 20)
        await seed_launch(conn, "s17-b", 2, at(60), 2.5, 50)
        await seed_decision(conn, "s17-b", "pivot", at(30), [])
        await seed_decision(conn, "s17-b", "price", at(70), [])
    return pool


async def seed_launch(conn, team, no, ran_at, conversion, buyers):
    traction = {"reach": 2000, "buyers": buyers, "conversion": conversion, "cac": 30}
    await conn.execute(
        "insert into launch (team_id, launch_no, form_version, budget_usd, ran_at, traction)"
        " values (%s, %s, 1, 2000, %s, %s) on conflict do nothing",
        (team, no, ran_at, json.dumps(traction)),
    )


async def seed_decision(conn, team, kind, created_at, evidence):
    await conn.execute(
        "insert into decision (team_id, created_at, kind, summary, rationale, evidence, author,"
        " source) values (%s, %s, %s, %s, %s, %s, 'team', 'manual_form')",
        (
            team,
            created_at,
            kind,
            f"Cambio de {kind}",
            f"Lo decidimos por {kind}",
            json.dumps(evidence),
        ),
    )


@pytest.fixture
def c(settings, teams):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def test_003_fr10_pivot_followed_by_worse_launch_is_the_slide(c):
    r = c.get("/organizer/teams/s17-a/surprise-slide", headers=auth(c, "ORG001"))
    assert r.status_code == 200, r.text
    slide = r.json()
    assert slide["decision"]["kind"] == "pivot"
    assert slide["decision"]["rationale"] == "Lo decidimos por pivot"
    assert slide["evidence"] == [{"type": "launch", "id": "1"}]
    assert slide["before"] == {"launch_no": 1, "conversion": 3.2, "buyers": 61}
    assert slide["after"] == {"launch_no": 2, "conversion": 1.1, "buyers": 20}
    assert slide["reason_es"]


def test_003_fr10_without_bad_outcome_the_latest_pivot_is_picked(c):
    slide = c.get("/organizer/teams/s17-b/surprise-slide", headers=auth(c, "MENT01")).json()
    assert slide["decision"]["kind"] == "pivot"
    assert slide["before"]["conversion"] == 1.0 and slide["after"]["conversion"] == 2.5


def test_003_fr10_team_without_decisions_gets_404(c):
    r = c.get("/organizer/teams/s17-c/surprise-slide", headers=auth(c, "ORG001"))
    assert r.status_code == 404
    assert "decisiones" in r.json()["detail"]


def test_003_fr10_only_staff_can_pull_the_slide(c):
    for code in ("S17A01", "JURY01"):
        r = c.get("/organizer/teams/s17-a/surprise-slide", headers=auth(c, code))
        assert r.status_code == 403


def test_003_fr10_same_data_same_card(c):
    h = auth(c, "ORG001")
    first = c.get("/organizer/teams/s17-a/surprise-slide", headers=h).content
    assert c.get("/organizer/teams/s17-a/surprise-slide", headers=h).content == first
