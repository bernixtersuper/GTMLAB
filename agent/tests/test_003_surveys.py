"""Encuestas al mercado (spec 003 FR-13, OQ-08, BR-09, design §2.7, §4 `/surveys`)."""

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.attributes import Attribute
from gtmlab_agent.engine.market import Persona, generate, hash01
from gtmlab_agent.engine.survey import (
    AnswerCtx,
    SurveyConfig,
    SurveyError,
    answer,
    load_survey_config,
    normalize,
    run_survey,
    sample,
    validate,
)
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
CEGUERA = Attribute(
    "ceguera", "Ceguera", 0.015, source="OMS", added_at=datetime(2026, 1, 1, tzinfo=UTC)
)


@pytest.fixture(scope="module")
def cfg():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def personas(cfg):
    return generate(cfg)


@pytest.fixture(scope="module")
def actx(cfg):
    form = ClassifiedForm(
        vertical="a",
        interests=frozenset({"idiomas"}),
        target_age_min=18,
        target_age_max=70,
        nse=frozenset(),
        innovation="mid",
        market="b2c",
        price_usd=12.0,
        pricing_model="suscripción mensual",
        zones=frozenset(z.id for z in cfg.zones),
    )
    return AnswerCtx(
        survey=load_survey_config(MARKET),
        affinity=load_affinity_config(MARKET),
        age_bands=tuple(cfg.age_bands),
        form=form,
        price_usd=12.0,
        attributes={"ceguera": CEGUERA},
    )


def _p(**kw) -> Persona:
    base = dict(
        id="p00001",
        zone="CABA",
        age=30,
        nse="medio",
        budget_usd=100.0,
        adopter="early_majority",
        interests=frozenset({"idiomas"}),
        channels=frozenset(),
    )
    return Persona(**(base | kw))  # type: ignore[arg-type]


# ---- pure: config, normalize, sample ----


def test_003_fr13_config_matches_oq08_defaults():
    s = load_survey_config(MARKET)
    assert s == SurveyConfig(
        sample_size=100,
        cap_per_window=3,
        cost_usd=0.0,
        hypothetical_threshold=50.0,
        behaviour_budget_share=0.30,
    )
    assert s.hypothetical_threshold < load_affinity_config(MARKET).buy_threshold


def test_003_fr13_normalize_drops_case_accents_punctuation_and_spaces():
    assert normalize("¿Te INTERESA   aprender inglés?") == "te interesa aprender ingles"
    assert normalize("  ¿Pagaste, en el último mes... por clases?!  ") == (
        "pagaste en el ultimo mes por clases"
    )
    assert normalize("¿Cuánto pagás? ¡Ñandú!") == "cuanto pagas nandu"


def test_003_fr13_sample_is_deterministic_whole_market_ranked_by_hash(personas):
    first = sample(personas, "team-a", "te interesa aprender ingles", 100)
    again = sample(list(reversed(personas)), "team-a", "te interesa aprender ingles", 100)
    assert [p.id for p in first] == [p.id for p in again]
    assert len({p.id for p in first}) == 100
    key = lambda p: hash01("team-a", "survey", "te interesa aprender ingles", p.id)  # noqa: E731
    assert [p.id for p in first] == [p.id for p in sorted(personas, key=key)[:100]]
    other_team = sample(personas, "team-b", "te interesa aprender ingles", 100)
    other_question = sample(personas, "team-a", "otra pregunta", 100)
    assert {p.id for p in other_team} != {p.id for p in first}
    assert {p.id for p in other_question} != {p.id for p in first}


def test_003_fr13_sample_is_not_icp_filtered(personas):
    drawn = sample(personas, "team-a", "te interesa aprender ingles", 100)
    assert any("idiomas" not in p.interests for p in drawn)
    assert any("idiomas" in p.interests for p in drawn)
    assert len({p.zone for p in drawn}) >= 5 and len({p.nse for p in drawn}) >= 4


# ---- pure: answers ----


def test_003_fr13_interest_answer_is_membership(actx):
    assert answer("interest", "idiomas", _p(), actx)
    assert not answer("interest", "programacion", _p(), actx)


def test_003_fr13_behaviour_needs_interest_and_price_fit(actx):
    assert answer("behaviour", "idiomas", _p(budget_usd=100.0), actx)  # 12 <= 30
    assert answer("behaviour", "idiomas", _p(budget_usd=40.0), actx)  # 12 <= 12
    assert not answer("behaviour", "idiomas", _p(budget_usd=30.0), actx)  # 12 > 9
    assert not answer("behaviour", "idiomas", _p(interests=frozenset()), actx)


def test_003_fr13_hypothetical_says_yes_below_the_purchase_bar(actx):
    # price heavy for this budget: affinity under the purchase bar (70) but above 50
    heavy = _p(budget_usd=25.0)
    assert not answer("behaviour", "idiomas", heavy, actx)
    assert answer("hypothetical", None, heavy, actx)
    assert answer("hypothetical", "idiomas", heavy, actx)
    assert not answer("hypothetical", None, _p(interests=frozenset()), actx)
    # a target swaps the product's interests: "¿comprarías algo de programación a USD 12?"
    assert not answer("hypothetical", "programacion", heavy, actx)


def test_003_fr13_hypothetical_share_beats_behaviour_on_the_same_sample(personas, actx):
    drawn = sample(personas, "team-a", "lo comprarias", 100)
    hyp = sum(answer("hypothetical", "idiomas", p, actx) for p in drawn)
    beh = sum(answer("behaviour", "idiomas", p, actx) for p in drawn)
    assert hyp > beh > 0
    whole_hyp = sum(answer("hypothetical", "idiomas", p, actx) for p in personas)
    whole_beh = sum(answer("behaviour", "idiomas", p, actx) for p in personas)
    assert whole_hyp > 1.2 * whole_beh


def test_003_fr13_attribute_answer_uses_has_attr(personas, actx, cfg):
    from gtmlab_agent.engine.attributes import has_attr

    for p in personas[:200]:
        assert answer("attribute", "ceguera", p, actx) == has_attr(p, CEGUERA, cfg.age_bands)


def test_003_fr13_run_survey_result_shape_and_breakdowns(personas, actx, cfg):
    r = run_survey(personas, "team-a", "interest", "idiomas", "te interesa", actx, cfg)
    assert r["sample_size"] == 100 and r["gap"] is False
    assert 0 < r["yes"] < 100
    assert r["share"] == round(r["yes"] / 100, 4)
    assert [b["id"] for b in r["by_zone"]] == [z.id for z in cfg.zones]
    assert [b["id"] for b in r["by_age"]] == [b.id for b in cfg.age_bands]
    assert [b["id"] for b in r["by_nse"]] == [n.id for n in cfg.nse]
    for dim in ("by_zone", "by_age", "by_nse"):
        assert sum(b["n"] for b in r[dim]) == 100
        assert sum(b["yes"] for b in r[dim]) == r["yes"]
    assert r == run_survey(personas, "team-a", "interest", "idiomas", "te interesa", actx, cfg)


def test_003_fr13_unknown_attribute_is_a_gap_with_zero_yes(personas, actx, cfg):
    r = run_survey(personas, "team-a", "attribute", "telepatia", "sos telepata", actx, cfg)
    assert r["gap"] is True and r["yes"] == 0 and r["sample_size"] == 100
    known = run_survey(personas, "team-a", "attribute", "ceguera", "tenes ceguera", actx, cfg)
    assert known["gap"] is False


def test_003_fr13_validate_rejects_unknown_kind_interest_and_missing_target(cfg):
    validate("interest", "idiomas", cfg)
    validate("hypothetical", None, cfg)
    validate("attribute", "lo_que_sea", cfg)  # unknown attributes are gaps, not errors
    for kind, target in (
        ("opinion", "idiomas"),
        ("interest", "surf"),
        ("behaviour", "surf"),
        ("hypothetical", "surf"),
        ("interest", None),
        ("behaviour", ""),
        ("attribute", None),
    ):
        with pytest.raises(SurveyError):
            validate(kind, target, cfg)


# ---- HTTP ----


def ba(day: int, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=UTC) + timedelta(hours=3)  # -03:00 → UTC


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: surveys are append-only and the market is loaded."""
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
        conn.execute(
            "insert into team (id, code, name) values ('team-a','AAA111','Equipo A'),"
            " ('team-b','BBB222','Equipo B'), ('team-c','CCC333','Equipo C'),"
            " ('team-d','DDD444','Equipo D')"
        )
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


def ask(c, h, kind, target, wording):
    return c.post(
        "/surveys", headers=h, json={"question_kind": kind, "target": target, "wording": wording}
    )


def backdate_attribute(settings, key):
    """`added_at` is the database's real now(); the tests run on a fixed event clock, so put the
    attribute before it (otherwise the test breaks once real time passes the test clock)."""
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("set local session_replication_role = replica")  # skip the append-only trigger
        conn.execute(
            "update market_attribute set added_at = %s where key = %s",
            (ba(18, "20:00"), key),
        )


def survey_rows(settings, team):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute("select count(*) from survey where team_id = %s", (team,)).fetchone()[0]


def test_003_fr13_http_same_question_same_answer_without_consuming_cap(c, settings, team_a):
    first = ask(c, team_a, "interest", "idiomas", "¿Te interesa aprender inglés?")
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["sample_size"] == 100 and 0 < body["yes"] < 100 and body["gap"] is False
    assert body["launch_window"] == 1 and body["question_kind"] == "interest"
    again = ask(c, team_a, "interest", "idiomas", "¿Te interesa aprender inglés?")
    assert again.status_code == 200
    assert again.json() == body | {"repeated": True}
    same_norm = ask(c, team_a, "interest", "idiomas", "te  interesa APRENDER ingles")
    assert same_norm.status_code == 200 and same_norm.json()["id"] == body["id"]
    assert same_norm.json()["yes"] == body["yes"]
    assert survey_rows(settings, "team-a") == 1


def test_003_fr13_http_hypothetical_share_beats_behaviour(c, team_a):
    wording = "Sobre clases de inglés"
    beh = ask(c, team_a, "behaviour", "idiomas", wording)
    hyp = ask(c, team_a, "hypothetical", "idiomas", wording)
    assert beh.status_code == hyp.status_code == 201, (beh.text, hyp.text)
    assert hyp.json()["share"] > beh.json()["share"]
    c.app.state.clock = lambda: ba(18, "23:00")  # the cap is used up in window 1
    try:
        plain = ask(c, team_a, "hypothetical", None, "¿Comprarías Hablá Ya a USD 12 por mes?")
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")
    assert plain.status_code == 201, plain.text
    assert plain.json()["yes"] > 0  # the team's own form classifies to idiomas


def test_003_fr13_http_rejects_unknown_kind_and_interest(c, team_a):
    for kind, target in (("opinion", "idiomas"), ("interest", "surf"), ("behaviour", None)):
        r = ask(c, team_a, kind, target, "¿Una pregunta cualquiera?")
        assert r.status_code == 422, (kind, target)
        assert isinstance(r.json()["detail"], str)
    assert ask(c, team_a, "interest", "idiomas", " ¿? ").status_code == 422


def test_003_fr13_http_cap_per_window_then_409_and_next_window_opens(c, settings):
    h = auth(c, "CCC333")
    for i in range(3):
        r = ask(c, h, "interest", "lectura", f"Pregunta número {i}")
        assert r.status_code == 201, r.text
    r = ask(c, h, "interest", "lectura", "Pregunta número 3")
    assert r.status_code == 409
    assert "encuestas" in r.json()["detail"] and "lanzamiento" in r.json()["detail"]
    assert ask(c, h, "interest", "lectura", "Pregunta número 0").status_code == 200  # repeat
    c.app.state.clock = lambda: ba(18, "23:00")  # after cierre-l1: window 2
    try:
        r = ask(c, h, "interest", "lectura", "Pregunta número 3")
        assert r.status_code == 201 and r.json()["launch_window"] == 2
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")
    assert survey_rows(settings, "team-c") == 4


def test_003_fr13_http_attribute_appended_works_unknown_is_a_gap(c, settings):
    org = auth(c, "ORG001")
    r = c.post(
        "/organizer/market/attributes",
        headers=org,
        json={"key": "ceguera", "label_es": "Ceguera", "prevalence": 0.3, "source": "test"},
    )
    assert r.status_code == 201, r.text
    backdate_attribute(settings, "ceguera")
    h = auth(c, "DDD444")
    known = ask(c, h, "attribute", "ceguera", "¿Tenés alguna discapacidad visual?")
    assert known.status_code == 201, known.text
    assert known.json()["gap"] is False and 10 < known.json()["yes"] < 50
    gap = ask(c, h, "attribute", "zurdera", "¿Sos zurdo?")
    assert gap.status_code == 201, gap.text
    assert gap.json()["gap"] is True and gap.json()["yes"] == 0
    assert ask(c, h, "attribute", "zurdera", "¿Sos zurdo?").json()["id"] == gap.json()["id"]
    gaps = c.get("/organizer/market/gaps", headers=org)
    assert gaps.status_code == 200
    mine = [g for g in gaps.json() if g["team_id"] == "team-d"]
    assert len(mine) == 1 and mine[0]["question"] == "¿Sos zurdo?"
    assert set(mine[0]) >= {"team_id", "question", "asked_at"}
    assert c.get("/organizer/market/gaps", headers=auth(c, "MENT01")).status_code == 200
    # a gap doesn't use up the window: two more real surveys still fit
    for i in range(2):
        assert ask(c, h, "interest", "lectura", f"Lectura {i}").status_code == 201
    assert ask(c, h, "interest", "lectura", "Lectura 2").status_code == 409


def test_003_fr13_http_gap_is_answered_once_the_attribute_is_appended(c, settings):
    h = auth(c, "DDD444")
    org = auth(c, "ORG001")
    c.app.state.clock = lambda: ba(19, "02:00")  # window 3, fresh cap
    try:
        before = ask(c, h, "attribute", "celiaquia", "¿Sos celíaco?")
        assert before.json()["gap"] is True
        r = c.post(
            "/organizer/market/attributes",
            headers=org,
            json={"key": "celiaquia", "label_es": "Celiaquía", "prevalence": 0.2, "source": "x"},
        )
        assert r.status_code == 201
        backdate_attribute(settings, "celiaquia")
        after = ask(c, h, "attribute", "celiaquia", "¿Sos celíaco?")
        assert after.status_code == 201 and after.json()["gap"] is False
        assert after.json()["yes"] > 0 and after.json()["id"] != before.json()["id"]
        gaps = c.get("/organizer/market/gaps", headers=org).json()
        celiaquia = [g for g in gaps if g["target"] == "celiaquia"]
        assert len(celiaquia) == 1 and celiaquia[0]["filled"] is True
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")


def test_003_fr13_http_history_newest_first_and_team_isolation(c, settings, team_a):
    mine = c.get("/surveys", headers=team_a)
    assert mine.status_code == 200
    rows = mine.json()
    assert rows and all(r["team_id"] == "team-a" for r in rows)
    assert [r["id"] for r in rows] == sorted((r["id"] for r in rows), reverse=True)
    other = c.get("/surveys", headers=auth(c, "BBB222")).json()
    assert all(r["team_id"] == "team-b" for r in other)
    assert not {r["id"] for r in other} & {r["id"] for r in rows}
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'team-b', true)")
            assert (
                conn.execute("select count(*) from survey where team_id = 'team-a'").fetchone()[0]
                == 0
            )
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(
                    "insert into survey (team_id, launch_window, question_kind, wording,"
                    " question_key, result) values ('team-a', 1, 'interest', 'x', 'x', '{}')"
                )


def test_003_fr13_survey_is_append_only(settings, team_a, c):
    ask(c, team_a, "interest", "idiomas", "¿Te interesa aprender inglés?")
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute("update survey set gap = true")
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute("delete from survey")


def test_003_fr13_http_jury_route_roles(c, team_a):
    ask(c, team_a, "interest", "idiomas", "¿Te interesa aprender inglés?")
    for code in ("JURY01", "MENT01", "ORG001"):
        r = c.get("/jury/teams/team-a/surveys", headers=auth(c, code))
        assert r.status_code == 200, code
        assert r.json() and all(s["team_id"] == "team-a" for s in r.json())
    assert c.get("/jury/teams/team-a/surveys", headers=team_a).status_code == 403
    assert c.get("/jury/teams/nope/surveys", headers=auth(c, "JURY01")).status_code == 404
    for code in ("AAA111", "JURY01"):
        assert c.get("/organizer/market/gaps", headers=auth(c, code)).status_code == 403


def test_003_fr13_http_icp_evidence_lists_surveys(c, team_a):
    ask(c, team_a, "interest", "idiomas", "¿Te interesa aprender inglés?")
    r = c.get("/jury/teams/team-a/evidence", params={"criterion": "icp"}, headers=auth(c, "JURY01"))
    assert r.status_code == 200, r.text
    surveys = [i for i in r.json() if i["type"] == "survey"]
    assert surveys
    s = next(i for i in surveys if "inglés" in i["title_es"])
    assert s["title_es"].startswith("Encuesta: ")
    assert "de 100" in s["summary_es"]
    assert s["link"] == f"/jurado?team=team-a&tab=timeline#survey-{s['id']}"
    adapt = c.get(
        "/jury/teams/team-a/evidence",
        params={"criterion": "adaptabilidad"},
        headers=auth(c, "JURY01"),
    ).json()
    assert not [i for i in adapt if i["type"] == "survey"]  # only where rubric.yaml lists it


def test_003_fr13_http_cost_is_charged_to_cash_when_configured(c):
    h = auth(c, "BBB222")
    c.app.state.survey_cfg = replace(load_survey_config(MARKET), cost_usd=25.0)
    try:
        r = ask(c, h, "interest", "idiomas", "¿Estudiás algún idioma?")
        assert r.status_code == 201, r.text
        again = ask(c, h, "interest", "idiomas", "¿Estudiás algún idioma?")
        assert again.status_code == 200
    finally:
        c.app.state.survey_cfg = load_survey_config(MARKET)
    cash = c.get("/cash", headers=h).json()
    spent = [e for e in cash["entries"] if e["category"] == "interviews"]
    assert len(spent) == 1 and spent[0]["amount_usd"] == -25.0
    assert spent[0]["ref"] == f"survey:{r.json()['id']}"
    free = ask(c, h, "interest", "idiomas", "¿Otra pregunta gratis?")
    assert free.status_code == 201
    entries = c.get("/cash", headers=h).json()["entries"]
    assert len([e for e in entries if e["category"] == "interviews"]) == 1


def test_003_fr13_http_options_list_interests_and_cap_used_in_the_window(c, team_a, cfg):
    c.app.state.clock = lambda: ba(19, "05:00")  # after the last close: a window of its own
    try:
        before = c.get("/surveys/options", headers=team_a)
        assert before.status_code == 200, before.text
        body = before.json()
        assert body["kinds"] == ["interest", "behaviour", "hypothetical", "attribute"]
        assert {i["id"] for i in body["interests"]} == {i.id for i in cfg.interests}
        assert all(set(i) == {"id", "label_es", "vertical"} for i in body["interests"])
        assert body["sample_size"] == 100 and body["cap_per_window"] == 3
        assert body["used"] == 0 and body["launch_window"] == len(cfg_closes(c)) + 1
        q = "¿Leíste un libro este mes?"
        assert ask(c, team_a, "interest", "lectura", q).status_code == 201
        assert ask(c, team_a, "interest", "lectura", q).status_code == 200
        assert ask(c, team_a, "attribute", "zurdera", "¿Sos zurdo o zurda?").json()["gap"] is True
        after = c.get("/surveys/options", headers=team_a).json()
        assert after["used"] == 1  # repeats and gaps don't use up the window
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")
    assert c.get("/surveys/options", headers=auth(c, "JURY01")).status_code == 403


def cfg_closes(c) -> list[str]:
    items = c.get("/schedule", headers=auth(c, "AAA111")).json()["items"]
    return [i["id"] for i in items if i["kind"] == "launch_close"]
