"""Appended attributes and the consultor's market query (spec 003 FR-11, FR-12, BR-09,
design §2.2, §4 Staff)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.attributes import (
    Attribute,
    AttributeInputError,
    active_at,
    has_attr,
    prevalence_for,
    validate_by_segment,
)
from gtmlab_agent.engine.market import Persona, generate, hash01
from gtmlab_agent.engine.query import Query, QueryError, run_query, validate_query
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"

CEGUERA = Attribute("ceguera", "Ceguera", 0.015, source="OMS, estimate")


@pytest.fixture(scope="module")
def cfg():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def personas(cfg):
    return generate(cfg)


def _p(**kw) -> Persona:
    base = dict(
        id="p00001",
        zone="Mendoza",
        age=30,
        nse="medio",
        budget_usd=100.0,
        adopter="early_majority",
        interests=frozenset(),
        channels=frozenset(),
    )
    return Persona(**(base | kw))  # type: ignore[arg-type]


# ---- pure: attributes ----


def test_003_fr12_has_attr_stable_across_calls(cfg, personas):
    first = [has_attr(p, CEGUERA, cfg.age_bands) for p in personas]
    again = [has_attr(p, CEGUERA, cfg.age_bands) for p in personas]
    assert first == again
    p = personas[0]
    assert has_attr(p, CEGUERA, cfg.age_bands) == (hash01(p.id, "attr", "ceguera") < 0.015)


def test_003_fr12_ceguera_prevalence_counts_about_150_of_10000(cfg, personas):
    n = sum(has_attr(p, CEGUERA, cfg.age_bands) for p in personas)
    assert 110 <= n <= 190


def test_003_fr12_prevalence_override_precedence_zone_over_age_over_nse(cfg):
    attr = Attribute(
        "x",
        "X",
        0.01,
        by_segment={
            "zone": {"Mendoza": 0.4},
            "age_band": {"25-34": 0.3},
            "nse": {"medio": 0.2},
        },
    )
    bands = cfg.age_bands
    assert prevalence_for(_p(), attr, bands) == 0.4
    assert prevalence_for(_p(zone="CABA"), attr, bands) == 0.3
    assert prevalence_for(_p(zone="CABA", age=50), attr, bands) == 0.2
    assert prevalence_for(_p(zone="CABA", age=50, nse="alto"), attr, bands) == 0.01


def test_003_br09_active_at_filters_by_added_at():
    t0 = datetime(2026, 12, 18, 23, tzinfo=UTC)
    old = Attribute("a", "A", 0.1, added_at=t0 - timedelta(minutes=1))
    now = Attribute("b", "B", 0.1, added_at=t0)
    new = Attribute("c", "C", 0.1, added_at=t0 + timedelta(seconds=1))
    assert [a.key for a in active_at([old, now, new], t0)] == ["a", "b"]


def test_003_fr12_by_segment_rejects_unknown_ids(cfg):
    assert validate_by_segment({"zone": {"Mendoza": 0.1}}, cfg) == {"zone": {"Mendoza": 0.1}}
    for bad in (
        {"zone": {"Atlantis": 0.1}},
        {"age_band": {"0-17": 0.1}},
        {"nse": {"medio": 1.5}},
        {"province": {"Mendoza": 0.1}},
    ):
        with pytest.raises(AttributeInputError):
            validate_by_segment(bad, cfg)


# ---- pure: query ----


def test_003_fr11_query_without_filters_counts_everyone(cfg, personas):
    out = run_query(personas, Query(), [], cfg)
    assert out["count"] == out["total"] == 10_000
    assert list(out["by_zone"]) == [z.id for z in cfg.zones]
    assert list(out["by_age"]) == [b.id for b in cfg.age_bands]
    assert list(out["by_nse"]) == [n.id for n in cfg.nse]
    assert sum(out["by_age"].values()) == 10_000


def test_003_fr11_query_combines_zone_age_and_attribute(cfg, personas):
    q = Query(zone="Córdoba", age_min=18, age_max=30, attributes=("ceguera",))
    out = run_query(personas, q, [CEGUERA], cfg)
    expected = [
        p
        for p in personas
        if p.zone == "Córdoba" and 18 <= p.age <= 30 and has_attr(p, CEGUERA, cfg.age_bands)
    ]
    assert out["count"] == len(expected)
    assert out["by_zone"]["Córdoba"] == out["count"]
    assert sum(v for k, v in out["by_zone"].items() if k != "Córdoba") == 0
    assert out["by_age"]["35-44"] == 0


def test_003_fr11_query_interests_any_of_and_nse(cfg, personas):
    q = Query(nse=("alto", "medio-alto"), interests=("cripto", "inversiones"))
    out = run_query(personas, q, [], cfg)
    expected = sum(
        1
        for p in personas
        if p.nse in {"alto", "medio-alto"} and p.interests & {"cripto", "inversiones"}
    )
    assert out["count"] == expected > 0


def test_003_fr11_validate_query_rejects_unknown_ids(cfg):
    for q in (
        Query(zone="Atlantis"),
        Query(nse=("ultra",)),
        Query(interests=("surf",)),
        Query(attributes=("ceguera",)),
        Query(age_min=40, age_max=30),
    ):
        with pytest.raises(QueryError):
            validate_query(q, cfg, [])
    validate_query(Query(attributes=("ceguera",)), cfg, [CEGUERA])


# ---- HTTP ----


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: attributes are append-only, so rows added here can't be cleaned up."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
        market_path=str(MARKET),
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):  # boot migrates and loads the market
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute("insert into team (id, code, name) values ('team-a','AAA111','Equipo A')")
        conn.execute(
            "insert into staff (id, role, code, name) values"
            " ('juror-1','juror','JURY01','Jurado Uno'),"
            " ('mentor-1','mentor','MENT01','Mentora Uno'),"
            " ('org-1','organizer','ORG001','Organizadora')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


@pytest.fixture(scope="module")
def org(c):
    return auth(c, "ORG001")


@pytest.fixture(scope="module")
def with_ceguera(c, org):
    r = c.post(
        "/organizer/market/attributes",
        headers=org,
        json={"key": "ceguera", "label_es": "Ceguera", "prevalence": 0.015, "source": "OMS"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def test_003_fr12_http_add_ceguera_then_query_counts_about_150_stable(c, org, with_ceguera):
    assert with_ceguera["key"] == "ceguera" and with_ceguera["added_by"] == "org-1"
    first = c.post("/organizer/market/query", headers=org, json={"attributes": ["ceguera"]})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["total"] == 10_000
    assert 110 <= body["count"] <= 190
    again = c.post("/organizer/market/query", headers=org, json={"attributes": ["ceguera"]})
    assert again.json() == body


def test_003_fr12_http_by_segment_override_raises_count_in_zone(c, org, with_ceguera):
    r = c.post(
        "/organizer/market/attributes",
        headers=org,
        json={
            "key": "ceguera_mza",
            "label_es": "Ceguera (con dato de Mendoza)",
            "prevalence": 0.015,
            "by_segment": {"zone": {"Mendoza": 0.10}},
            "source": "Relevamiento provincial",
        },
    )
    assert r.status_code == 201, r.text
    base = c.post(
        "/organizer/market/query",
        headers=org,
        json={"zone": "Mendoza", "attributes": ["ceguera"]},
    ).json()
    over = c.post(
        "/organizer/market/query",
        headers=org,
        json={"zone": "Mendoza", "attributes": ["ceguera_mza"]},
    ).json()
    assert over["count"] > 3 * max(base["count"], 1)
    elsewhere = c.post(
        "/organizer/market/query",
        headers=org,
        json={"zone": "CABA", "attributes": ["ceguera_mza"]},
    ).json()
    caba = c.post("/organizer/market/query", headers=org, json={"zone": "CABA"}).json()
    assert elsewhere["count"] < 0.04 * caba["count"]  # outside Mendoza the 1.5% still applies
    mendoza = c.post("/organizer/market/query", headers=org, json={"zone": "Mendoza"}).json()
    assert 0.06 * mendoza["count"] < over["count"] < 0.14 * mendoza["count"]


def test_003_fr11_http_query_combines_filters(c, org, with_ceguera):
    r = c.post(
        "/organizer/market/query",
        headers=org,
        json={"zone": "Córdoba", "age_min": 18, "age_max": 30, "attributes": ["ceguera"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["by_zone"]["Córdoba"] == body["count"]
    assert body["by_age"]["45-54"] == 0
    whole = c.post(
        "/organizer/market/query", headers=org, json={"zone": "Córdoba", "age_min": 18}
    ).json()
    assert body["count"] < whole["count"]


def test_003_fr11_http_unknown_attribute_or_segment_is_422(c, org):
    for q in ({"attributes": ["telepatia"]}, {"zone": "Atlantis"}, {"interests": ["surf"]}):
        r = c.post("/organizer/market/query", headers=org, json=q)
        assert r.status_code == 422, q


def test_003_fr12_http_duplicate_key_is_409(c, org, with_ceguera):
    r = c.post(
        "/organizer/market/attributes",
        headers=org,
        json={"key": "ceguera", "label_es": "Otra", "prevalence": 0.02, "source": "x"},
    )
    assert r.status_code == 409
    assert "Ya existe" in r.json()["detail"]


def test_003_fr12_http_rejects_bad_prevalence_key_and_segment(c, org):
    base = {"key": "ok_key", "label_es": "Algo", "prevalence": 0.1, "source": "x"}
    for patch in (
        {"prevalence": 1.5},
        {"prevalence": -0.1},
        {"key": "Con Espacios"},
        {"by_segment": {"zone": {"Atlantis": 0.1}}},
        {"by_segment": {"age_band": {"25-34": 2}}},
    ):
        r = c.post("/organizer/market/attributes", headers=org, json=base | patch)
        assert r.status_code == 422, patch
    keys = [a["key"] for a in c.get("/organizer/market/attributes", headers=org).json()]
    assert "ok_key" not in keys


def test_003_fr11_http_mentor_can_query_and_list_but_not_add(c, with_ceguera):
    h = auth(c, "MENT01")
    assert c.post("/organizer/market/query", headers=h, json={}).status_code == 200
    listed = c.get("/organizer/market/attributes", headers=h)
    assert listed.status_code == 200
    assert "ceguera" in [a["key"] for a in listed.json()]
    assert c.get("/organizer/market/gaps", headers=h).json() == []
    r = c.post(
        "/organizer/market/attributes",
        headers=h,
        json={"key": "mentor_attr", "label_es": "X", "prevalence": 0.1, "source": "x"},
    )
    assert r.status_code == 403


def test_003_fr11_http_team_and_juror_get_403_everywhere(c):
    for code in ("AAA111", "JURY01"):
        h = auth(c, code)
        assert c.post("/organizer/market/query", headers=h, json={}).status_code == 403
        assert c.get("/organizer/market/attributes", headers=h).status_code == 403
        assert c.get("/organizer/market/gaps", headers=h).status_code == 403
        r = c.post(
            "/organizer/market/attributes",
            headers=h,
            json={"key": "team_attr", "label_es": "X", "prevalence": 0.1, "source": "x"},
        )
        assert r.status_code == 403


def test_003_fr12_http_gaps_empty_for_organizer(c, org):
    r = c.get("/organizer/market/gaps", headers=org)
    assert r.status_code == 200 and r.json() == []


def test_003_br09_market_attribute_is_append_only_and_hidden_from_teams(settings, with_ceguera):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute("update market_attribute set prevalence = 0.5 where key = 'ceguera'")
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute("delete from market_attribute where key = 'ceguera'")
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'team-a', true)")
            assert conn.execute("select count(*) from market_attribute").fetchone()[0] == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(
                    "insert into market_attribute (key, label_es, prevalence, source, added_by)"
                    " values ('hack', 'X', 0.1, 'x', 'org-1')"
                )


def test_003_fr11_http_personas_cached_on_app_state(c, org):
    c.post("/organizer/market/query", headers=org, json={})
    cached = c.app.state.personas
    c.post("/organizer/market/query", headers=org, json={})
    assert c.app.state.personas is cached and len(cached) == 10_000


def test_003_fr11_http_catalog_lists_query_options_from_config(c, org, cfg):
    for h in (org, auth(c, "MENT01")):
        r = c.get("/organizer/market/catalog", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert [z["id"] for z in body["zones"]] == [z.id for z in cfg.zones]
        assert body["age_bands"][0] == {"id": "18-24", "min": 18, "max": 24}
        assert {"id": "medio-alto", "label_es": "Medio alto"} in body["nse"]
        assert [i["id"] for i in body["interests"]] == [i.id for i in cfg.interests]
        assert {"id": "idiomas", "label_es": "Aprender idiomas", "vertical": "a"} in body[
            "interests"
        ]


def test_003_fr11_http_catalog_forbidden_for_team_and_juror(c):
    for code in ("AAA111", "JURY01"):
        assert c.get("/organizer/market/catalog", headers=auth(c, code)).status_code == 403
