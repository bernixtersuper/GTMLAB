"""Entrevistas a perfiles (spec 002 FR-13, OQ-07; spec 003 design §2.7, §9)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.interview import (
    InterviewConfigError,
    InterviewError,
    Question,
    ask,
    check_askable,
    icp_profile,
    load_interview_config,
    match,
    parse_interview_config,
    profile_key,
    resolve_profile,
    sample,
)
from gtmlab_agent.engine.market import generate
from gtmlab_agent.engine.survey import AnswerCtx, load_survey_config
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"


@pytest.fixture(scope="module")
def cfg():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def personas(cfg):
    return generate(cfg)


@pytest.fixture(scope="module")
def icfg():
    return load_interview_config(MARKET)


@pytest.fixture(scope="module")
def form(cfg):
    return ClassifiedForm(
        vertical="a",
        interests=frozenset({"idiomas"}),
        target_age_min=18,
        target_age_max=45,
        nse=frozenset(),
        innovation="mid",
        market="b2c",
        price_usd=12.0,
        pricing_model="suscripción mensual",
        zones=frozenset({"CABA"}),
    )


@pytest.fixture(scope="module")
def actx(cfg, form):
    return AnswerCtx(
        survey=load_survey_config(MARKET),
        affinity=load_affinity_config(MARKET),
        age_bands=tuple(cfg.age_bands),
        form=form,
        price_usd=12.0,
        attributes={},
    )


def q(icfg, qid) -> Question:
    return next(x for x in icfg.questions if x.id == qid)


# ---- pure ----


def test_003_fr13_interview_config_matches_oq07_defaults(icfg):
    assert icfg.cap_per_window == 30
    assert {x.kind for x in icfg.questions} == {"behaviour", "interest", "hypothetical"}
    assert len({x.id for x in icfg.questions}) == len(icfg.questions)
    with pytest.raises(InterviewConfigError):
        parse_interview_config({"interviews": {"cap": 1}})
    with pytest.raises(InterviewConfigError):
        parse_interview_config(
            {"interviews": {"questions": [{"id": "a", "kind": "attribute", "text_es": "x"}]}}
        )


def test_003_fr13_interview_profile_filters_and_icp(personas, cfg, form):
    p = resolve_profile(cfg, zone="CABA", age_min=20, age_max=30, interest="idiomas")
    got = match(personas, p)
    assert got and all(
        x.zone == "CABA" and 20 <= x.age <= 30 and "idiomas" in x.interests for x in got
    )
    icp = icp_profile(form)
    assert icp.icp and icp.zones == ("CABA",) and (icp.age_min, icp.age_max) == (18, 45)
    assert all(x.zone == "CABA" and 18 <= x.age <= 45 for x in match(personas, icp))
    for bad in (
        {"zone": "Atlantida"},
        {"nse": "x"},
        {"interest": "surf"},
        {"age_min": 9, "age_max": 3},
    ):
        with pytest.raises(InterviewError):
            resolve_profile(cfg, **bad)


def test_003_fr13_interview_sample_is_deterministic_and_team_specific(personas, cfg):
    prof = resolve_profile(cfg, zone="CABA")
    key = profile_key(prof)
    pool = match(personas, prof)
    a = sample(pool, "team-a", key, 10)
    assert a == sample(list(reversed(pool)), "team-a", key, 10)
    assert len(a) == 10
    assert [p.id for p in a] != [p.id for p in sample(pool, "team-b", key, 10)]


def test_003_fr13_interview_same_team_profile_question_same_answer(personas, cfg, icfg, actx):
    prof = resolve_profile(cfg, zone="CABA", interest="idiomas")
    one = ask(personas, "team-a", prof, q(icfg, "hyp_buy"), actx, 10)
    two = ask(
        reversed(list(personas)) and list(reversed(personas)),
        "team-a",
        prof,
        q(icfg, "hyp_buy"),
        actx,
        10,
    )
    assert one == two and one["sample_size"] == 10


def test_003_fr13_interview_hypothetical_comes_back_inflated(personas, cfg, icfg, actx):
    prof = resolve_profile(cfg, zone="CABA", age_min=18, age_max=45)
    past = ask(personas, "team-a", prof, q(icfg, "past_paid"), actx, 200)
    hyp = ask(personas, "team-a", prof, q(icfg, "hyp_buy"), actx, 200)
    assert hyp["yes"] > past["yes"]


# ---- HTTP ----


def ba(day: int, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=UTC) + timedelta(hours=3)


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
        market_path=str(MARKET),
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('team-a','AAA111','Equipo A'),"
            " ('team-b','BBB222','Equipo B'), ('team-c','CCC333','Equipo C'),"
            " ('team-d','DDD444','Equipo D')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        client.app.state.clock = lambda: ba(18, "21:00")  # launch window 1
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture(scope="module")
def team_a(c):
    h = auth(c, "AAA111")
    r = c.post(
        "/form",
        headers=h,
        json={
            "fields": {
                "name": "Hablá Ya",
                "problem": "Aprender inglés es caro y aburrido",
                "value_prop": "Clases de conversación en inglés por app",
                "icp": "Jóvenes que quieren mejorar su inglés",
                "price_usd": 12,
                "pricing_model": "suscripción mensual",
                "zones": ["CABA"],
            }
        },
    )
    assert r.status_code == 201, r.text
    return h


def post(c, h, profile, qid):
    return c.post("/interviews", headers=h, json={"profile": profile, "question_id": qid})


def rows(settings, team):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(
            "select count(*) from interview where team_id = %s", (team,)
        ).fetchone()[0]


def test_003_fr13_http_options_lists_menu_cap_and_icp(c, team_a):
    r = c.get("/interviews/options", headers=team_a)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["cap_per_window"] == 30 and o["used"] == 0 and o["launch_window"] == 1
    assert {x["kind"] for x in o["questions"]} == {"behaviour", "interest", "hypothetical"}
    assert any("USD 12" in x["text_es"] for x in o["questions"])
    assert o["icp"]["icp"] is True and "CABA" in o["icp"]["zones"]


def test_003_fr13_http_same_profile_and_question_same_answer_without_using_cap(c, settings, team_a):
    prof = {"zone": "CABA", "interest": "idiomas"}
    first = post(c, team_a, prof, "hyp_buy")
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["sample_size"] == 10 and len(body["answers"]) == 10
    again = post(c, team_a, prof, "hyp_buy")
    assert again.status_code == 200
    assert again.json() == body | {"repeated": True}
    assert rows(settings, "team-a") == 1
    assert c.get("/interviews/options", headers=team_a).json()["used"] == 1


def test_003_fr13_http_hypothetical_share_beats_past_behaviour(c, team_a):
    prof = {"icp": True}
    past = post(c, team_a, prof, "past_paid")
    hyp = post(c, team_a, prof, "hyp_buy")
    assert past.status_code == hyp.status_code == 201, (past.text, hyp.text)
    assert past.json()["profile"]["icp"] is True
    assert hyp.json()["yes"] > past.json()["yes"]


def test_003_fr13_http_rejects_unknown_question_and_empty_profile(c, team_a):
    r = post(c, team_a, {"zone": "CABA"}, "opinion")
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert post(c, team_a, {"zone": "Atlantida"}, "hyp_buy").status_code == 422
    r = post(c, team_a, {"age_min": 110, "age_max": 120}, "hyp_buy")
    assert r.status_code == 422 and "perfil" in r.json()["detail"]


def test_003_fr13_http_cap_per_window_then_409_and_next_window_opens(c, settings):
    h = auth(c, "CCC333")
    c.app.state.interview_cfg = parse_interview_config(
        {
            "interviews": {
                "cap_per_window": 2,
                "profile_size": 5,
                "questions": [{"id": "x", "kind": "hypothetical", "text_es": "¿Te interesa?"}],
            }
        }
    )
    try:
        for z in ("CABA", "Rosario"):
            assert post(c, h, {"zone": z}, "x").status_code == 201
        r = post(c, h, {"zone": "Mendoza"}, "x")
        assert r.status_code == 409, r.text
        assert "entrevistas" in r.json()["detail"] and "lanzamiento" in r.json()["detail"]
        assert post(c, h, {"zone": "CABA"}, "x").status_code == 200  # repeat is free
        c.app.state.clock = lambda: ba(18, "23:00")  # after cierre-l1: window 2
        r = post(c, h, {"zone": "Mendoza"}, "x")
        assert r.status_code == 201 and r.json()["launch_window"] == 2
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")
        del c.app.state.interview_cfg
    assert rows(settings, "team-c") == 3


def test_003_fr13_http_history_newest_first_and_team_isolation(c, settings, team_a):
    mine = c.get("/interviews", headers=team_a).json()
    assert mine and all(r["team_id"] == "team-a" for r in mine)
    assert [r["id"] for r in mine] == sorted((r["id"] for r in mine), reverse=True)
    hb = auth(c, "BBB222")
    assert c.get("/interviews", headers=hb).json() == []
    other = post(c, hb, {"zone": "CABA", "interest": "idiomas"}, "hyp_buy")
    assert other.status_code == 201
    assert other.json()["id"] not in {r["id"] for r in mine}
    assert other.json()["team_id"] == "team-b"
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'team-b', true)")
            n = conn.execute("select count(*) from interview where team_id = 'team-a'")
            assert n.fetchone()[0] == 0
    assert c.get("/interviews").status_code == 401


def test_003_fr13_http_interviews_are_append_only(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("update interview set wording = 'x'")
        with pytest.raises(psycopg.Error):
            conn.execute("delete from interview")


def test_003_fr13_interview_past_question_needs_an_interest(cfg, form, icfg):
    bare = resolve_profile(cfg, zone="CABA")
    no_interests = ClassifiedForm(**{**form.__dict__, "interests": frozenset()})
    with pytest.raises(InterviewError, match="interés"):
        check_askable(bare, q(icfg, "past_paid"), no_interests)
    with pytest.raises(InterviewError):
        check_askable(bare, q(icfg, "past_interest"), None)
    check_askable(bare, q(icfg, "hyp_buy"), no_interests)  # about the product, not an interest
    check_askable(resolve_profile(cfg, interest="idiomas"), q(icfg, "past_paid"), no_interests)
    check_askable(bare, q(icfg, "past_paid"), form)


def test_003_fr13_http_past_question_without_any_interest_is_422_not_all_no(c, settings):
    h = auth(c, "DDD444")  # no canvas: the product has no interests
    r = post(c, h, {"zone": "CABA"}, "past_paid")
    assert r.status_code == 422, r.text
    assert "interés" in r.json()["detail"]
    assert rows(settings, "team-d") == 0
    ok = post(c, h, {"zone": "CABA", "interest": "idiomas"}, "past_paid")
    assert ok.status_code == 201, ok.text
