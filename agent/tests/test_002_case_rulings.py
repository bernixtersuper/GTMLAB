"""Spec 002 FR-10 and FR-20: juror rulings on case resolutions, over the HTTP API."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg.errors
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM

CASES = Path(__file__).parents[2] / "config" / "cases.yaml"
NIGHT = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
AFTER = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)  # 09:00 in Buenos Aires, past the 08:00 end


@pytest.fixture(scope="module")
async def teams(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('rl-a','RLA001','Fallo A'),"
            " ('rl-b','RLB001','Fallo B') on conflict do nothing"
        )
    return pool


@pytest.fixture
def client(settings, teams, tmp_path):
    s = settings.model_copy(
        update={"cases_path": str(CASES), "upload_dir": str(tmp_path / "uploads")}
    )
    c = TestClient(create_app(s, backend=FakeLLM([])))
    c.__enter__()
    c.app.state.clock = lambda: NIGHT
    yield c
    c.__exit__(None, None, None)


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


async def resolved_case(client, pool, team, code) -> tuple[str, dict]:
    traction = {
        "reach": 2100,
        "buyers": 40,
        "conversion": 1.9,
        "cac": 50,
        "revenue_usd": 400,
        "by_zone": [
            {"zone": "CABA", "reached": 1200, "buyers": 36, "conversion": 3.0},
            {"zone": "GBA Sur", "reached": 900, "buyers": 4, "conversion": 0.44},
        ],
    }
    h = auth(client, code)
    client.post("/form", headers=h, json={"fields": {"name": "Ya", "zones": ["CABA", "GBA Sur"]}})
    async with pool.connection() as conn:
        await conn.execute(
            "insert into launch (team_id, launch_no, form_version, budget_usd, traction)"
            " values (%s, 1, 1, 2000, %s) on conflict do nothing",
            (team, json.dumps(traction)),
        )
    case = next(c for c in client.get("/cases", headers=h).json() if c["case_id"] == "zona-fria")
    body = {
        "diagnosis": "En GBA Sur el precio pesa más sobre el ingreso de la zona.",
        "options": [{"label": "Bajar precio en GBA Sur"}, {"label": "Concentrarse en CABA"}],
        "chosen": "Concentrarse en CABA",
        "rationale": "CABA convierte 7 veces más y no tenemos caja para las dos.",
        "evidence": [{"type": "launch", "id": "1"}],
        "form_changes": {"zones": ["CABA"]},
    }
    assert client.post(f"/cases/{case['id']}/resolution", headers=h, json=body).status_code == 201
    inbox = client.get("/cases", headers=h).json()
    return h, next(c for c in inbox if c["id"] == case["id"])["resolution"]


async def test_002_fr10_juror_rules_and_ruling_keeps_juror_and_timestamp(client, teams):
    _, res = await resolved_case(client, teams, "rl-a", "RLA001")
    jh = auth(client, "JURY01")
    r = client.post(
        f"/jury/case-resolutions/{res['id']}/ruling",
        headers=jh,
        json={"verdict": "needs_work", "comment": "Falta evidencia de GBA Sur."},
    )
    assert r.status_code == 201, r.text
    assert r.json()["juror_id"] == "juror-1" and r.json()["created_at"]
    r = client.post(
        f"/jury/case-resolutions/{res['id']}/ruling", headers=jh, json={"verdict": "approved"}
    )
    assert r.status_code == 201
    got = client.get("/jury/teams/rl-a/case-rulings", headers=jh).json()[res["id"]]
    assert [x["verdict"] for x in got] == ["needs_work", "approved"]  # append-only history
    company = client.get("/jury/teams/rl-a/company", headers=jh).json()
    zona = next(c for c in company["cases"] if c["case_id"] == "zona-fria")
    assert zona["resolution"]["rulings"][-1]["juror_id"] == "juror-1"


async def test_002_fr10_organizer_can_rule_mentor_and_team_cannot(client, teams):
    h, res = await resolved_case(client, teams, "rl-a", "RLA001")
    url = f"/jury/case-resolutions/{res['id']}/ruling"
    body = {"verdict": "rejected", "comment": "No cierra."}
    assert client.post(url, headers=auth(client, "ORG001"), json=body).status_code == 201
    assert client.post(url, headers=auth(client, "MENT01"), json=body).status_code == 403
    assert client.post(url, headers=h, json=body).status_code == 403
    assert client.post(url, json=body).status_code == 401
    assert (
        client.post(url, headers=auth(client, "JURY01"), json={"verdict": "meh"}).status_code == 422
    )
    missing = "/jury/case-resolutions/00000000-0000-0000-0000-000000000000/ruling"
    assert client.post(missing, headers=auth(client, "JURY01"), json=body).status_code == 404
    assert client.get("/jury/teams/rl-a/case-rulings", headers=h).status_code == 403


async def test_002_fr10_teams_see_rulings_only_after_the_event(client, teams):
    h, res = await resolved_case(client, teams, "rl-a", "RLA001")
    client.post(
        f"/jury/case-resolutions/{res['id']}/ruling",
        headers=auth(client, "JURY01"),
        json={"verdict": "approved", "comment": "Buena lectura."},
    )
    during = client.get("/cases", headers=h).json()
    assert all("rulings" not in (c["resolution"] or {}) for c in during)
    assert "Buena lectura" not in json.dumps(during)

    client.app.state.clock = lambda: AFTER + timedelta(minutes=1)
    after = client.get("/cases", headers=h).json()
    zona = next(c for c in after if c["case_id"] == "zona-fria")
    ruling = zona["resolution"]["rulings"][-1]
    assert ruling["verdict"] == "approved" and ruling["comment"] == "Buena lectura."
    assert "juror_id" not in ruling


async def test_002_fr10_a_team_never_sees_another_teams_rulings(client, teams):
    _, res = await resolved_case(client, teams, "rl-a", "RLA001")
    client.post(
        f"/jury/case-resolutions/{res['id']}/ruling",
        headers=auth(client, "JURY01"),
        json={"verdict": "approved"},
    )
    client.app.state.clock = lambda: AFTER
    other = client.get("/cases", headers=auth(client, "RLB001")).json()
    assert "rulings" not in json.dumps(other)


async def test_002_fr10_rulings_cannot_be_changed_or_deleted(client, teams):
    _, res = await resolved_case(client, teams, "rl-a", "RLA001")
    client.post(
        f"/jury/case-resolutions/{res['id']}/ruling",
        headers=auth(client, "JURY01"),
        json={"verdict": "approved"},
    )
    async with teams.connection() as conn:
        with pytest.raises(psycopg.errors.Error):
            await conn.execute("update case_ruling set verdict = 'rejected'")
    async with teams.connection() as conn:
        with pytest.raises(psycopg.errors.Error):
            await conn.execute("delete from case_ruling")


async def test_002_fr16_fr20_jury_reads_decision_log_and_team_gets_403(client, teams):
    h, _ = await resolved_case(client, teams, "rl-a", "RLA001")
    got = client.get("/jury/teams/rl-a/decisions", headers=auth(client, "JURY01"))
    assert got.status_code == 200
    assert any(d["kind"] == "case" for d in got.json())
    assert client.get("/jury/teams/rl-a/decisions", headers=h).status_code == 403
    assert client.get("/jury/teams/rl-a/decisions").status_code == 401
