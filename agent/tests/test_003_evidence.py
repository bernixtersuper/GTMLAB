"""Rubric evidence per criterion (spec 003 FR-03, BR-04, design §4 `/evidence`, §5)."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.evidence import SOURCES
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.rubric import load_rubric
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

RUBRIC_YAML = Path(__file__).parents[2] / "config" / "rubric.yaml"
T0 = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
TEAM = "ev-a"


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: the seeded team would leak into other modules' team lists, and
    the rows here are append-only."""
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
        seed(conn)
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def seed(conn: psycopg.Connection) -> None:
    conn.execute(
        "insert into team (id, code, name) values (%s, 'EVA001', 'Equipo Evidencia'),"
        " ('ev-empty', 'EVE001', 'Equipo Vacío')",
        (TEAM,),
    )
    conn.execute(
        "insert into staff (id, role, code, name) values"
        " ('juror-1','juror','JURY01','Jurado Uno'),"
        " ('mentor-1','mentor','MENT01','Mentora Uno'),"
        " ('org-1','organizer','ORG001','Organizadora')"
    )
    # form v1 (5'), v2 changes price and channels (40')
    form(conn, 1, at(5), {"icp": "Estudiantes de CABA", "price_usd": 10, "channels": ["ig"]})
    form(conn, 2, at(40), {"icp": "Estudiantes de CABA", "price_usd": 15, "channels": ["tiktok"]})
    # cash: initial (0'), launch 1 charge (10')
    cash(conn, at(0), 10000, "initial", "Caja inicial, igual para todos los equipos")
    cash(conn, at(10), -2000, "launch", "Lanzamiento 1", "launch:1")
    # launches 1 (10') and 2 (60')
    launch(conn, 1, at(10), 3.2, 61, 30)
    launch(conn, 2, at(60), 4.5, 90, 22)
    # cp1 submission (20'), cp2 submission (70'); boot loaded config/checkpoints.yaml
    for cp, minutes in (("cp1", 20), ("cp2", 70)):
        conn.execute(
            "insert into submission (team_id, checkpoint_id, checkpoint_version, submitted_at,"
            " late, deliverables, source) select %s, %s, max(version), %s, false, %s,"
            " 'manual_form' from checkpoint_def where id = %s",
            (TEAM, cp, at(minutes), json.dumps({"icp": f"Entrega {cp}"}), cp),
        )
    # decisions: an `other` (not adaptability), a superseded price change, a pivot citing launch 1
    decision(conn, "other", at(15), "Elegimos nombre", [])
    old = decision(conn, "price", at(25), "Precio a 12", [])
    decision(conn, "price", at(26), "Precio a 15", [{"type": "launch", "id": "1"}], supersedes=old)
    decision(conn, "pivot", at(30), "Pasamos de IG a TikTok", [{"type": "launch", "id": "1"}])
    # a case resolved at 50' (its `case` decision is the same choice: shown once, as the case)
    conn.execute(
        "insert into case_def (id, version, source, title_es, category, required, due, trigger,"
        " narrative_es) values ('churn', 1, 'library', 'Se te van los clientes', 'retention',"
        " true, '\"next_launch_close\"', '{}', 'Narrativa')"
    )
    inst = conn.execute(
        "insert into case_instance (team_id, case_id, case_version, fired_at, shown_at)"
        " values (%s, 'churn', 1, %s, %s) returning id::text",
        (TEAM, at(45), at(45)),
    ).fetchone()[0]
    evidence = [{"type": "case", "id": inst}, {"type": "launch", "id": "1"}]
    dec = decision(conn, "case", at(50), "Se te van los clientes: bajar precio", evidence)
    conn.execute(
        "insert into case_resolution (instance_id, team_id, created_at, diagnosis, evidence,"
        " options, chosen, rationale, late, decision_id, source)"
        " values (%s, %s, %s, 'Se van por precio', %s, %s, 'Bajar precio',"
        " 'La conversión del lanzamiento 1 fue baja', false, %s, 'manual_form')",
        (
            inst,
            TEAM,
            at(50),
            json.dumps(evidence),
            json.dumps([{"label": "Bajar precio"}, {"label": "Seguir igual"}]),
            dec,
        ),
    )


def form(conn, version, created_at, fields):
    conn.execute(
        "insert into form_version (team_id, version, created_at, fields, created_by)"
        " values (%s, %s, %s, %s, 'team')",
        (TEAM, version, created_at, json.dumps(fields)),
    )


def cash(conn, when, amount, category, reason, ref=None):
    conn.execute(
        "insert into cash_entry (team_id, at, amount_usd, category, reason, ref)"
        " values (%s, %s, %s, %s, %s, %s)",
        (TEAM, when, amount, category, reason, ref),
    )


def launch(conn, no, ran_at, conversion, buyers, cac):
    traction = {"reach": 2000, "buyers": buyers, "conversion": conversion, "cac": cac}
    conn.execute(
        "insert into launch (team_id, launch_no, form_version, budget_usd, ran_at, traction)"
        " values (%s, %s, 1, 2000, %s, %s)",
        (TEAM, no, ran_at, json.dumps(traction)),
    )


def decision(conn, kind, created_at, summary, evidence, supersedes=None) -> str:
    row = conn.execute(
        "insert into decision (team_id, created_at, kind, summary, rationale, evidence, author,"
        " source, supersedes) values (%s, %s, %s, %s, 'Porque sí', %s, 'team', 'manual_form', %s)"
        " returning id::text",
        (TEAM, created_at, kind, summary, json.dumps(evidence), supersedes),
    ).fetchone()
    return row[0]


@pytest.fixture
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def evidence(c, criterion, code="JURY01", team=TEAM):
    r = c.get(
        f"/jury/teams/{team}/evidence", params={"criterion": criterion}, headers=auth(c, code)
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_003_fr03_every_rubric_source_is_known():
    for crit in load_rubric(RUBRIC_YAML).criteria:
        for source in crit.evidence:
            assert source.split(":", 1)[0] in SOURCES, source


def test_003_fr03_adaptabilidad_shows_changes_with_the_launch_and_case_behind_them(c):
    items = evidence(c, "adaptabilidad")
    assert [(i["type"], i["id"]) for i in items if i["type"] == "launch"] == [
        ("launch", "1"),
        ("launch", "2"),
    ]
    kinds = [i["type"] for i in items]
    assert kinds == ["launch", "decision", "decision", "case_resolution", "launch"]  # chronological
    ats = [i["at"] for i in items]
    assert ats == sorted(ats)

    price, pivot, case = items[1], items[2], items[3]
    assert "Precio a 15" in price["title_es"]  # the superseded "Precio a 12" is gone
    assert "Pasamos de IG a TikTok" in pivot["title_es"]
    assert pivot["refs"] == [
        {
            "type": "launch",
            "id": "1",
            "title_es": "Lanzamiento 1",
            "link": f"/jurado?team={TEAM}&tab=timeline#launch-1",
        }
    ]
    assert pivot["link"] == f"/jurado?team={TEAM}&tab=timeline#decision-{pivot['id']}"
    assert case["title_es"] == "Caso: Se te van los clientes"
    assert "Bajar precio" in case["summary_es"]
    assert "La conversión del lanzamiento 1 fue baja" in case["summary_es"]
    assert {r["type"] for r in case["refs"]} == {"launch"}  # the case itself isn't a ref to itself
    assert all(
        set(i) == {"type", "id", "at", "title_es", "summary_es", "link", "refs"} for i in items
    )
    texts = " ".join(i["title_es"] + i["summary_es"] for i in items)
    assert "Elegimos nombre" not in texts  # `other` isn't a change of strategy


def test_003_fr03_precio_canales_shows_launches_cash_and_form(c):
    items = evidence(c, "precio_canales", code="MENT01")
    assert sorted({i["type"] for i in items}) == ["cash", "form", "launch"]
    l1 = next(i for i in items if i["type"] == "launch" and i["id"] == "1")
    assert "3,2%" in l1["summary_es"] and "61 compradores" in l1["summary_es"]
    assert "CAC USD 30" in l1["summary_es"]
    spend = next(i for i in items if i["type"] == "cash" and "Lanzamiento 1" in i["summary_es"])
    assert "-USD 2.000" in spend["summary_es"]
    assert spend["link"].startswith(f"/jurado?team={TEAM}&tab=cash#cash-")
    v2 = next(i for i in items if i["type"] == "form" and i["id"] == "2")
    assert "Precio (USD): 10 → 15" in v2["summary_es"]
    assert "Canales: ig → tiktok" in v2["summary_es"]
    assert "ICP" not in v2["summary_es"]  # unchanged fields stay out


def test_003_fr03_icp_shows_form_versions_and_only_the_cp1_submission(c):
    items = evidence(c, "icp", code="ORG001")
    subs = [i for i in items if i["type"] == "submission"]
    assert len(subs) == 1 and subs[0]["title_es"].startswith("Checkpoint 1")
    assert "ICP: a quién le vendés, con detalle: Entrega cp1" in subs[0]["summary_es"]
    assert [i["id"] for i in items if i["type"] == "form"] == ["1", "2"]
    assert "Primera versión" in items[0]["summary_es"]  # no surveys in this fixture


def test_003_fr03_pitch_only_criteria_have_no_evidence(c):
    assert evidence(c, "pitch") == []
    assert evidence(c, "competencia") == []


def test_003_fr03_team_without_data_gets_an_empty_list(c):
    assert evidence(c, "adaptabilidad", team="ev-empty") == []


def test_003_fr03_teams_cant_read_evidence(c):
    r = c.get(
        f"/jury/teams/{TEAM}/evidence",
        params={"criterion": "adaptabilidad"},
        headers=auth(c, "EVA001"),
    )
    assert r.status_code == 403


def test_003_fr03_unknown_criterion_or_team_is_404(c):
    h = auth(c, "JURY01")
    r = c.get(f"/jury/teams/{TEAM}/evidence", params={"criterion": "carisma"}, headers=h)
    assert r.status_code == 404 and "criterio" in r.json()["detail"]
    r = c.get("/jury/teams/nadie/evidence", params={"criterion": "icp"}, headers=h)
    assert r.status_code == 404 and "equipo" in r.json()["detail"]
    r = c.get(f"/jury/teams/{TEAM}/evidence", headers=h)
    assert r.status_code == 422  # criterion is required
