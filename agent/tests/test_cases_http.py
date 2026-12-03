"""Spec 002 through the HTTP API against real Postgres (design §6): cases, form versions, cash."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM

CASES = Path(__file__).parents[2] / "config" / "cases.yaml"
NIGHT = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)  # 20:30 in Buenos Aires
ZONES = [
    {"zone": "CABA", "reached": 1200, "buyers": 36, "conversion": 3.0},
    {"zone": "GBA Sur", "reached": 900, "buyers": 4, "conversion": 0.44},
]


@pytest.fixture(scope="module")
async def teams(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('s2-a','S2A001','Caso A'),"
            " ('s2-b','S2B001','Caso B'), ('s2-c','S2C001','Caso C') on conflict do nothing"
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


async def add_launch(pool, team, no, form_version=1, budget=2000):
    traction = {
        "reach": 2100,
        "buyers": 40,
        "conversion": 1.9,
        "cac": 50,
        "revenue_usd": 400,
        "by_zone": ZONES,
    }
    async with pool.connection() as conn:
        await conn.execute(
            "insert into launch (team_id, launch_no, form_version, budget_usd, traction)"
            " values (%s, %s, %s, %s, %s) on conflict do nothing",
            (team, no, form_version, budget, json.dumps(traction)),
        )


def test_002_br10_every_team_starts_with_the_same_cash(client):
    a = client.get("/cash", headers=auth(client, "S2A001")).json()
    b = client.get("/cash", headers=auth(client, "S2B001")).json()
    assert a["balance_usd"] == b["balance_usd"] == 10000
    assert a["entries"][0]["category"] == "initial"


async def test_002_fr02_fr06_fr08_zone_case_fires_and_resolution_versions_the_form(client, teams):
    h = auth(client, "S2A001")
    r = client.post(
        "/form",
        headers=h,
        json={"fields": {"name": "Pilates Ya", "price_usd": 12, "zones": ["CABA", "GBA Sur"]}},
    )
    assert r.status_code == 201 and r.json()["version"] == 1
    await add_launch(teams, "s2-a", 1)

    inbox = client.get("/cases", headers=h).json()
    zone = next(c for c in inbox if c["case_id"] == "zona-fria")
    assert zone["status"] == "open" and zone["required"]
    assert "GBA Sur" in zone["narrative"] and "0,44%" in zone["narrative"]  # FR-07: real data
    assert zone["sender"]["name_es"] and zone["exhibit"] == "zone_conversion"  # FR-33

    body = {
        "diagnosis": "En GBA Sur el ICP es mayor y el precio pesa más sobre el ingreso.",
        "options": [{"label": "Bajar precio en GBA Sur"}, {"label": "Concentrarse en CABA"}],
        "chosen": "Concentrarse en CABA",
        "rationale": "CABA convierte 7 veces más y no tenemos caja para probar las dos.",
        "evidence": [{"type": "launch", "id": "1"}],
        "form_changes": {"zones": ["CABA"]},
    }
    r = client.post(f"/cases/{zone['id']}/resolution", headers=h, json=body)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["form_version"] == 2 and out["late"] is False
    assert out["form"]["fields"]["zones"] == ["CABA"] and out["form"]["fields"]["price_usd"] == 12

    decisions = client.get("/decisions", headers=h).json()
    d = next(x for x in decisions if x["id"] == out["decision_id"])
    assert d["kind"] == "case" and {"type": "case", "id": zone["id"]} in d["evidence"]  # BR-03
    versions = client.get("/form", headers=h).json()["versions"]
    assert versions[1]["case_instance_id"] == zone["id"]  # BR-04


async def test_002_br02_reading_twice_fires_nothing_new(client, teams):
    h = auth(client, "S2A001")
    first = client.get("/cases", headers=h).json()
    second = client.get("/cases", headers=h).json()
    assert [c["id"] for c in first] == [c["id"] for c in second]


def test_002_fr26_expansion_costs_cash_and_refuses_overdraft(client):
    h = auth(client, "S2B001")
    client.post("/form", headers=h, json={"fields": {"zones": ["CABA"], "price_usd": 10}})
    r = client.post(
        "/form",
        headers=h,
        json={"fields": {"zones": ["CABA", "Córdoba"]}, "rationale": "Probamos Córdoba"},
    )
    assert r.status_code == 201
    cash = client.get("/cash", headers=h).json()
    assert cash["balance_usd"] == 9500 and cash["spend_by_category"] == {"expansion": 500}
    inbox = client.get("/cases", headers=h).json()
    assert any(c["case_id"] == "expansion-cordoba" for c in inbox)  # FR-12 zone case


async def test_002_fr26_first_zones_are_free_even_after_other_fields(client, teams):
    """FR-29 rev 3: the canvas saves one part at a time, so the name may be v1 and the zones v3.
    Picking where to start is free; only zones added after that cost expansion cash."""
    async with teams.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('s2-d','S2D001','Caso D')"
            " on conflict do nothing"
        )
    h = auth(client, "S2D001")
    client.post("/form", headers=h, json={"fields": {"name": "Mate Rápido"}})
    client.post("/form", headers=h, json={"fields": {"price_usd": 3}})
    client.post("/form", headers=h, json={"fields": {"zones": ["CABA"]}})
    assert client.get("/cash", headers=h).json()["balance_usd"] == 10000
    client.post("/form", headers=h, json={"fields": {"zones": ["CABA", "La Plata"]}})
    assert client.get("/cash", headers=h).json()["balance_usd"] == 9500


async def test_002_br10_overdraft_refused(client, teams):
    async with teams.connection() as conn:
        await conn.execute(
            "insert into cash_entry (team_id, amount_usd, category, reason)"
            " values ('s2-c', 10000, 'initial', 'init'), ('s2-c', -9800, 'launch', 'gasto')"
        )
    h = auth(client, "S2C001")
    client.post("/form", headers=h, json={"fields": {"zones": ["CABA"]}})
    r = client.post("/form", headers=h, json={"fields": {"zones": ["CABA", "Rosario"]}})
    assert r.status_code == 409 and "No te alcanza" in r.json()["detail"]
    assert client.get("/cash", headers=h).json()["balance_usd"] == 200
    assert client.get("/form", headers=h).json()["version"] == 1  # nothing half-written


def test_002_br09_teams_never_see_each_others_cases(client):
    a = {c["id"] for c in client.get("/cases", headers=auth(client, "S2A001")).json()}
    hb = auth(client, "S2B001")
    for cid in a:
        r = client.post(
            f"/cases/{cid}/resolution",
            headers=hb,
            json={
                "diagnosis": "x" * 20,
                "options": [{"label": "aa"}, {"label": "bb"}],
                "chosen": "aa",
                "rationale": "y" * 20,
            },
        )
        assert r.status_code == 404
    assert client.get("/jury/teams/s2-a/company", headers=hb).status_code == 403


def test_002_fr03_live_case_reaches_targeted_teams_only(client):
    hj = auth(client, "JURY01")
    r = client.post(
        "/organizer/cases",
        headers=hj,
        json={
            "title_es": "Se cayó Mercado Pago dos horas",
            "narrative_es": "Durante dos horas no pudiste cobrar. ¿Qué hacés con los pedidos?",
            "targets": ["s2-b"],
            "hours": 1,
        },
    )
    assert r.status_code == 201
    b = client.get("/cases", headers=auth(client, "S2B001")).json()
    live = [c for c in b if c["live"]]
    assert live and live[0]["minutes_left"] == 60
    a = client.get("/cases", headers=auth(client, "S2A001")).json()
    assert not [c for c in a if c["live"]]


def test_002_fr22_hypothesis_status_writes_a_decision(client):
    h = auth(client, "S2A001")
    hid = client.post(
        "/hypotheses", headers=h, json={"statement": "Pagan USD 12 por clase", "riskiest": True}
    ).json()["id"]
    r = client.post(
        f"/hypotheses/{hid}/status",
        headers=h,
        json={
            "status": "invalidated",
            "note": "En GBA Sur nadie compró a ese precio",
            "evidence": [{"type": "launch", "id": "1"}],
        },
    )
    assert r.status_code == 201
    hs = client.get("/hypotheses", headers=h).json()
    assert hs[0]["status"] == "invalidated"
    d = [
        x for x in client.get("/decisions", headers=h).json() if x["id"] == r.json()["decision_id"]
    ]
    assert d[0]["kind"] == "hypothesis_dropped"


def test_002_fr22_only_one_main_bet_and_it_can_move(client):
    h = auth(client, "S2B001")
    a = client.post("/hypotheses", headers=h, json={"statement": "Compran por WhatsApp"}).json()[
        "id"
    ]
    b = client.post("/hypotheses", headers=h, json={"statement": "Vuelven al mes"}).json()["id"]
    assert client.post("/hypotheses/bet", headers=h, json={"hypothesis_id": a}).status_code == 201
    assert client.post("/hypotheses/bet", headers=h, json={"hypothesis_id": b}).status_code == 201
    bets = {x["id"]: x["riskiest"] for x in client.get("/hypotheses", headers=h).json()}
    assert bets[b] and not bets[a]
    # another team's hypothesis can't be its bet (BR-09)
    other = auth(client, "S2C001")
    assert (
        client.post("/hypotheses/bet", headers=other, json={"hypothesis_id": b}).status_code == 404
    )


def test_002_fr18_workspace_and_deck(client):
    h = auth(client, "S2A001")
    assert (
        client.post(
            "/workspace", headers=h, json={"name": "Pilates Ya", "tagline": "Clases cerca"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/workspace/deck",
            headers={**h, "Content-Type": "application/pdf"},
            content=b"not a pdf",
        ).status_code
        == 415
    )
    r = client.post(
        "/workspace/deck",
        headers={**h, "Content-Type": "application/pdf"},
        content=b"%PDF-1.4 fake",
    )
    assert r.status_code == 201
    ws = client.get("/workspace", headers=h).json()
    assert ws["has_deck"] and ws["fields"]["name"] == "Pilates Ya"
    assert client.get("/jury/teams/s2-a/deck", headers=auth(client, "JURY01")).content.startswith(
        b"%PDF"
    )


def test_002_fr23_retro_latest_wins(client):
    h = auth(client, "S2A001")
    for change in ("primero", "segundo"):
        client.post(
            "/retros",
            headers=h,
            json={"launch_no": 1, "expected": "abc", "happened": "def", "change": change},
        )
    assert [r["change"] for r in client.get("/retros", headers=h).json()] == ["segundo"]


def test_002_fr04_expired_case_shows_as_expired(client):
    h = auth(client, "S2B001")
    client.app.state.clock = lambda: NIGHT + timedelta(hours=10)
    inbox = client.get("/cases", headers=h).json()
    assert all(c["status"] in ("expired", "resolved") or c["due_at"] is None for c in inbox)
