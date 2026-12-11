"""Tie-break on the scoreboard (spec 003 FR-05, OQ-02, design §4–§5)."""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.rubric import tie_details
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

IDS = ["problema", "icp", "precio_canales", "adaptabilidad", "pitch", "competencia"]


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: tie-breaks and scores are append-only and would leak into the
    scoreboards of other modules."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):  # boot runs the migrations
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('tb-a','TBA001','Equipo A'),"
            " ('tb-b','TBB001','Equipo B'), ('tb-c','TBC001','Equipo C'),"
            " ('tb-d','TBD001','Equipo D'), ('tb-e','TBE001','Equipo E')"
        )
        conn.execute(
            "insert into staff (id, role, code, name) values"
            " ('tb-juror','juror','TBJUR1','Jurado'),"
            " ('tb-mentor','mentor','TBMEN1','Mentora'),"
            " ('tb-org','organizer','TBORG1','Organizadora')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        # totals: A 20, B 22 (tied, diff 2), C 30 (alone), D 21 (tied with A and B), E unscored
        for team, scores in (
            ("tb-a", {**dict.fromkeys(IDS, 3), "pitch": 5}),
            ("tb-b", {**dict.fromkeys(IDS, 4), "pitch": 2}),
            ("tb-c", dict.fromkeys(IDS, 5)),
            ("tb-d", {**dict.fromkeys(IDS, 3), "pitch": 4, "icp": 4, "competencia": 4}),
        ):
            score_sheet(client, team, scores)
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def score_sheet(c, team, scores):
    h = auth(c, "TBJUR1")
    for crit, s in scores.items():
        r = c.put(f"/jury/teams/{team}/scores/{crit}", headers=h, json={"score": s})
        assert r.status_code == 200, r.text


def board(c, code="TBORG1"):
    r = c.get("/organizer/scores", headers=auth(c, code))
    assert r.status_code == 200
    return r.json()


def detail(b, a, z):
    return next(d for d in b["tie_details"] if d["teams"] == [a, z])


def post_tb(c, body, code="TBORG1"):
    return c.post("/organizer/tiebreaks", headers=auth(c, code), json=body)


def test_003_fr05_tie_details_pure():
    ties = [["a", "b", 1.0], ["a", "c", 2.0]]
    tbs = [  # newest first
        {"teams": ["b", "a"], "winner": "b", "reason": "nuevo"},
        {"teams": ["a", "b"], "winner": "a", "reason": "viejo"},
        {"teams": ["a", "b", "c"], "winner": "c", "reason": "trío"},
    ]
    assert tie_details(ties, tbs) == [
        {"teams": ["a", "b"], "diff": 1.0, "resolved": True, "winner": "b", "reason": "nuevo"},
        {"teams": ["a", "c"], "diff": 2.0, "resolved": False, "winner": None, "reason": None},
    ]


def test_003_fr05_pair_within_two_points_flagged_unresolved(c):
    b = board(c, "TBMEN1")
    assert ["tb-a", "tb-b", 2.0] in b["ties"]  # backward compatible shape
    assert detail(b, "tb-a", "tb-b") == {
        "teams": ["tb-a", "tb-b"],
        "diff": 2.0,
        "resolved": False,
        "winner": None,
        "reason": None,
    }
    assert not any("tb-c" in d["teams"] or "tb-e" in d["teams"] for d in b["tie_details"])
    assert len(b["tie_details"]) == len(b["ties"])


def test_003_fr05_tiebreak_recorded_with_reason_and_shows_resolved(c):
    reason = "Releyeron Adaptabilidad: B pivoteó con evidencia del lanzamiento 2."
    r = post_tb(c, {"teams": ["tb-b", "tb-a"], "winner": "tb-b", "reason": reason})
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["id"] and row["created_at"]
    assert row["teams"] == ["tb-a", "tb-b"]  # stored in a canonical order
    assert row["winner"] == "tb-b" and row["reason"] == reason and row["created_by"] == "tb-org"
    b = board(c)
    assert ["tb-a", "tb-b", 2.0] in b["ties"]
    d = detail(b, "tb-a", "tb-b")
    assert d["resolved"] is True and d["winner"] == "tb-b" and d["reason"] == reason
    assert detail(b, "tb-a", "tb-d")["resolved"] is False  # other pairs untouched


def test_003_fr05_three_way_tiebreak_and_list_newest_first(c):
    r = post_tb(c, {"teams": ["tb-a", "tb-b", "tb-d"], "winner": "tb-d", "reason": "Trío"})
    assert r.status_code == 201, r.text
    for code in ("TBORG1", "TBMEN1"):
        lst = c.get("/organizer/tiebreaks", headers=auth(c, code))
        assert lst.status_code == 200
        rows = lst.json()
        assert rows[0]["reason"] == "Trío" and rows[0]["teams"] == ["tb-a", "tb-b", "tb-d"]
        assert [x["id"] for x in rows] == sorted((x["id"] for x in rows), reverse=True)


def test_003_fr05_not_tied_teams_409(c, settings):
    with psycopg.connect(settings.database_url) as conn:
        before = conn.execute("select count(*) from rubric_tiebreak").fetchone()[0]
    for teams in (["tb-a", "tb-c"], ["tb-a", "tb-e"], ["tb-a", "tb-b", "tb-c"]):
        r = post_tb(c, {"teams": teams, "winner": "tb-a", "reason": "x"})
        assert r.status_code == 409, teams
        assert "empat" in r.json()["detail_es"] and r.json()["detail"] == r.json()["detail_es"]
    with psycopg.connect(settings.database_url) as conn:
        assert conn.execute("select count(*) from rubric_tiebreak").fetchone()[0] == before


@pytest.mark.parametrize(
    ("body", "needle"),
    [
        ({"teams": ["tb-a", "tb-b"], "winner": "tb-c", "reason": "x"}, "ganador"),
        ({"teams": ["tb-a", "tb-a"], "winner": "tb-a", "reason": "x"}, "dos equipos"),
        ({"teams": ["tb-a"], "winner": "tb-a", "reason": "x"}, "dos equipos"),
        ({"teams": ["tb-a", "nope"], "winner": "tb-a", "reason": "x"}, "nope"),
        ({"teams": ["tb-a", "tb-b"], "winner": "tb-a", "reason": "   "}, "motivo"),
        ({"teams": ["tb-a", "tb-b"], "winner": "tb-a"}, "motivo"),
        ({"teams": "tb-a", "winner": "tb-a", "reason": "x"}, "equipos"),
    ],
)
def test_003_fr05_invalid_body_422_in_spanish(c, body, needle):
    r = post_tb(c, body)
    assert r.status_code == 422, r.text
    assert needle in r.json()["detail"]


def test_003_fr05_role_guards(c):
    body = {"teams": ["tb-a", "tb-b"], "winner": "tb-a", "reason": "x"}
    for code in ("TBMEN1", "TBJUR1", "TBA001"):
        assert post_tb(c, body, code).status_code == 403, code
    for code in ("TBJUR1", "TBA001"):
        assert c.get("/organizer/tiebreaks", headers=auth(c, code)).status_code == 403, code


def test_003_fr05_tiebreak_rows_append_only(c, settings):
    with psycopg.connect(settings.database_url) as conn:
        assert conn.execute("select count(*) from rubric_tiebreak").fetchone()[0] >= 1
    for sql in (
        "update rubric_tiebreak set winner = 'tb-a'",
        "delete from rubric_tiebreak",
    ):
        with (
            psycopg.connect(settings.database_url) as conn,
            pytest.raises(psycopg.errors.RaiseException, match="append-only"),
        ):
            conn.execute(sql)
