"""Jury rubric, scores and aggregation (spec 003 FR-02, FR-04, FR-05, OQ-01, OQ-05, design §5)."""

import json
import re
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.rubric import Criterion, Rubric, aggregate, load_rubric
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
RUBRIC_YAML = ROOT / "config" / "rubric.yaml"
RUBRIC_MD = ROOT / "docs" / "specs" / "003-event-dynamic-v2" / "rubrica-jurado.md"
IDS = ["problema", "icp", "precio_canales", "adaptabilidad", "pitch", "competencia"]
JURORS = [f"JURR0{i}" for i in range(1, 6)]  # juror-r1 .. juror-r5


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: the extra teams and scores here would leak into other modules'
    team lists, and rubric rows can't be deleted (append-only)."""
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
            "insert into team (id, code, name) values ('team-a','AAA111','Equipo A'),"
            " ('team-r1','RRR001','Equipo R1'), ('team-r2','RRR002','Equipo R2'),"
            " ('team-r3','RRR003','Equipo R3'), ('team-r4','RRR004','Equipo R4'),"
            " ('team-r5','RRR005','Equipo R5')"
        )
        conn.execute(
            "insert into staff (id, role, code, name) values"
            " ('juror-1','juror','JURY01','Jurado Uno'),"
            " ('mentor-1','mentor','MENT01','Mentora Uno'),"
            " ('org-1','organizer','ORG001','Organizadora')"
        )
        for i in range(1, 6):  # five jurors (FR-04)
            conn.execute(
                "insert into staff (id, role, code, name) values (%s, 'juror', %s, %s)",
                (f"juror-r{i}", f"JURR0{i}", f"Jurado R{i}"),
            )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        client.post("/organizer/scores/reopen", headers=auth(client, "ORG001"))
        yield client
        client.post("/organizer/scores/reopen", headers=auth(client, "ORG001"))


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def score_sheet(c, code, team, scores, note="ok"):
    h = auth(c, code)
    for crit, s in scores.items():
        r = c.put(f"/jury/teams/{team}/scores/{crit}", headers=h, json={"score": s, "note": note})
        assert r.status_code == 200, r.text


def board_team(c, team):
    board = c.get("/organizer/scores", headers=auth(c, "ORG001")).json()
    return next(t for t in board["teams"] if t["id"] == team)


def count_rows(settings, team):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(
            "select count(*) from rubric_score where team_id = %s", (team,)
        ).fetchone()[0]


# ---- config ----


def test_003_fr02_rubric_yaml_has_exactly_the_six_criteria():
    rubric = load_rubric(RUBRIC_YAML)
    assert [c.id for c in rubric.criteria] == IDS
    assert rubric.tie_margin == 2
    assert rubric.weights == dict.fromkeys(IDS, 1)  # OQ-01: equal weights
    for crit in rubric.criteria:
        assert sorted(crit.anchors) == [1, 2, 3, 4, 5]
        assert all(crit.anchors.values()) and crit.title_es and crit.question_es
    by_id = {c.id: c for c in rubric.criteria}
    assert by_id["adaptabilidad"].evidence == ["decision", "case_resolution", "launch"]
    assert by_id["icp"].evidence == ["form", "survey", "submission:cp1"]
    assert by_id["pitch"].evidence == [] and by_id["competencia"].evidence == []


def test_003_fr02_rubric_yaml_matches_rubrica_jurado_md():
    if not RUBRIC_MD.exists():
        pytest.skip("rubrica-jurado.md lands with PR #5")
    text = RUBRIC_MD.read_text(encoding="utf-8")
    headings = re.findall(r"^### \d+\. (.+)$", text, flags=re.MULTILINE)
    assert headings == [c.title_es for c in load_rubric(RUBRIC_YAML).criteria]


def test_003_fr04_aggregate_is_pure_and_counts_only_complete_sheets():
    rubric = load_rubric(RUBRIC_YAML)
    rows = [("j1", "t1", k, 5) for k in IDS] + [("j2", "t1", k, 1) for k in IDS[:5]]
    out = aggregate(rubric, [("t1", "Uno"), ("t2", "Dos")], rows)
    t1, t2 = out["teams"]
    assert t1 == {
        "id": "t1",
        "name": "Uno",
        "total": 30.0,
        "by_criterion": dict.fromkeys(IDS, 5.0),
        "jurors_scored": 1,
    }
    assert t2["total"] is None and t2["jurors_scored"] == 0 and t2["by_criterion"] == {}
    assert out["ties"] == []


def test_003_fr04_unranked_teams_sort_in_natural_order():
    rubric = load_rubric(RUBRIC_YAML)
    teams = [(f"equipo-{n}", f"Equipo {n}") for n in (10, 4, 1, 2)]
    teams += [("zeta", "Zeta"), ("alfa", "Alfa"), ("t3", "Sin número")]
    rows = [("j1", "equipo-10", k, 3) for k in IDS]
    out = aggregate(rubric, teams, rows)
    assert [t["id"] for t in out["teams"]] == [
        "equipo-10",  # the only scored team goes first
        "equipo-1",
        "equipo-2",
        "t3",  # the number comes from the id, whatever its prefix
        "equipo-4",
        "alfa",  # no number anywhere: after the numbered ones, as text
        "zeta",
    ]


# ---- HTTP ----


def test_003_fr02_rubric_readable_by_juror_mentor_organizer(c):
    for code in ("JURY01", "MENT01", "ORG001"):
        r = c.get("/jury/rubric", headers=auth(c, code))
        assert r.status_code == 200
        body = r.json()
        assert [k["id"] for k in body["criteria"]] == IDS
        assert body["criteria"][0]["anchors"]["1"]
        assert body["weights"] == dict.fromkeys(IDS, 1)
        assert body["tie_margin"] == 2 and body["closed"] is False


def test_003_fr02_juror_scores_and_reads_own_latest(c):
    h = auth(c, "JURR01")
    r = c.put("/jury/teams/team-r3/scores/icp", headers=h, json={"score": 2, "note": "genérico"})
    assert r.status_code == 200
    assert r.json()["score"] == 2
    c.put("/jury/teams/team-r3/scores/icp", headers=h, json={"score": 4, "note": "con fuente"})
    mine = c.get("/jury/teams/team-r3/scores", headers=h).json()
    assert mine["icp"]["score"] == 4 and mine["icp"]["note"] == "con fuente" and mine["icp"]["at"]
    # another juror's sheet is separate
    assert "icp" not in c.get("/jury/teams/team-r3/scores", headers=auth(c, "JURR02")).json()


def test_003_fr04_changing_a_score_appends_and_update_is_rejected(c, settings):
    before = count_rows(settings, "team-r3")
    h = auth(c, "JURR03")
    for s in (1, 2, 3):
        c.put("/jury/teams/team-r3/scores/pitch", headers=h, json={"score": s, "note": None})
    assert count_rows(settings, "team-r3") == before + 3
    with (
        psycopg.connect(settings.database_url) as conn,
        pytest.raises(psycopg.errors.RaiseException, match="append-only"),
    ):
        conn.execute("update rubric_score set score = 5 where team_id = 'team-r3'")
    with (
        psycopg.connect(settings.database_url) as conn,
        pytest.raises(psycopg.errors.RaiseException, match="append-only"),
    ):
        conn.execute("delete from rubric_score where team_id = 'team-r3'")


def test_003_fr02_unknown_team_or_criterion_404_and_out_of_range_422(c):
    h = auth(c, "JURR01")
    body = {"score": 3, "note": ""}
    assert c.put("/jury/teams/nope/scores/icp", headers=h, json=body).status_code == 404
    assert c.put("/jury/teams/team-r3/scores/nope", headers=h, json=body).status_code == 404
    for s in (0, 6):
        r = c.put("/jury/teams/team-r3/scores/icp", headers=h, json={"score": s})
        assert r.status_code == 422
    assert c.get("/jury/teams/nope/scores", headers=h).status_code == 404


def test_003_fr02_closed_scoring_409_until_reopened(c):
    org = auth(c, "ORG001")
    assert c.post("/organizer/scores/close", headers=org).json() == {"closed": True}
    assert c.get("/jury/rubric", headers=org).json()["closed"] is True
    assert c.get("/organizer/scores", headers=org).json()["closed"] is True
    h = auth(c, "JURR01")
    r = c.put("/jury/teams/team-r3/scores/icp", headers=h, json={"score": 3})
    assert r.status_code == 409
    assert "cerr" in r.json()["detail_es"] and r.json()["detail"] == r.json()["detail_es"]
    assert c.post("/organizer/scores/reopen", headers=org).json() == {"closed": False}
    assert c.put("/jury/teams/team-r3/scores/icp", headers=h, json={"score": 3}).status_code == 200


def test_003_fr04_five_jurors_one_averaged_total_every_row_kept(c, settings):
    for i, code in enumerate(JURORS):  # totals 30, 24, 18, 12, 6
        score_sheet(c, code, "team-r1", dict.fromkeys(IDS, 5 - i))
    t = board_team(c, "team-r1")
    assert t["total"] == 18.0 and t["jurors_scored"] == 5 and t["name"] == "Equipo R1"
    assert t["by_criterion"] == dict.fromkeys(IDS, 3.0)
    assert count_rows(settings, "team-r1") == 30


def test_003_fr04_incomplete_sheet_excluded(c):
    score_sheet(c, "JURR01", "team-r2", dict.fromkeys(IDS, 5))
    score_sheet(c, "JURR02", "team-r2", dict.fromkeys(IDS[:5], 1))  # one criterion missing
    t = board_team(c, "team-r2")
    assert t["total"] == 30.0 and t["jurors_scored"] == 1
    score_sheet(c, "JURR02", "team-r2", {IDS[5]: 1})  # sheet now complete: 30 and 6
    t = board_team(c, "team-r2")
    assert t["total"] == 18.0 and t["jurors_scored"] == 2


def test_003_fr05_ties_within_margin_flagged(c):
    score_sheet(c, "JURR04", "team-r4", {**dict.fromkeys(IDS, 3), "pitch": 5})  # 20
    score_sheet(c, "JURR04", "team-r5", {**dict.fromkeys(IDS, 4), "pitch": 2})  # 22
    ties = c.get("/organizer/scores", headers=auth(c, "MENT01")).json()["ties"]
    assert ["team-r4", "team-r5", 2.0] in ties  # the margin is inclusive
    assert not any("team-a" in pair for pair in ties)  # unscored teams never tie
    score_sheet(c, "JURR04", "team-r5", {"pitch": 3})  # latest row counts: 23, diff 3
    ties = c.get("/organizer/scores", headers=auth(c, "ORG001")).json()["ties"]
    assert not any(p[:2] == ["team-r4", "team-r5"] for p in ties)


def test_003_fr02_role_guards(c):
    team = auth(c, "AAA111")
    mentor = auth(c, "MENT01")
    juror = auth(c, "JURR01")
    body = {"score": 3, "note": ""}
    for method, path, kw in (
        ("get", "/jury/rubric", {}),
        ("get", "/jury/teams/team-a/scores", {}),
        ("put", "/jury/teams/team-a/scores/icp", {"json": body}),
        ("get", "/organizer/scores", {}),
        ("post", "/organizer/scores/close", {}),
        ("post", "/organizer/scores/reopen", {}),
    ):
        assert getattr(c, method)(path, headers=team, **kw).status_code == 403, path
    assert c.put("/jury/teams/team-a/scores/icp", headers=mentor, json=body).status_code == 403
    assert c.get("/jury/teams/team-a/scores", headers=mentor).status_code == 403
    assert c.get("/organizer/scores", headers=mentor).status_code == 200
    assert c.get("/organizer/scores", headers=juror).status_code == 403
    for code in ("MENT01", "JURR01"):
        h = auth(c, code)
        assert c.post("/organizer/scores/close", headers=h).status_code == 403
        assert c.post("/organizer/scores/reopen", headers=h).status_code == 403
    org = auth(c, "ORG001")
    assert c.put("/jury/teams/team-a/scores/icp", headers=org, json=body).status_code == 403


def test_003_fr04_server_total_matches_shared_cases():
    """The juror sheet shows the same total the server stores (web/lib/score-scale.test.mjs reads
    the same file)."""
    cases = json.loads((ROOT / "config" / "rubric-total-cases.json").read_text())["cases"]
    for case in cases:
        rubric = Rubric(
            criteria=[Criterion(k, k, "", {}, [], weight=w) for k, w in case["weights"].items()]
        )
        rows = [("j1", "t1", k, s) for k, s in case["scores"].items()]
        out = aggregate(rubric, [("t1", "Equipo")], rows)
        assert out["teams"][0]["total"] == case["total"], case["name"]
