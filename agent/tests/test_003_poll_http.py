"""Encuestas con opciones: HTTP seam (spec 003 FR-13, NFR-02, OQ-08; issue #78)."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import evidence
from gtmlab_agent.app import create_app
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import make_pool, scoped_tx
from gtmlab_agent.engine import poll
from gtmlab_agent.jury import qa
from gtmlab_agent.llm.fake import FakeLLM, text_reply
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"

OPTIONS = ["Ya pago clases de inglés", "Lo compraría si existiera", "No lo necesito"]
CLASSIFIED = [
    {"category": "past_behaviour", "interest": "idiomas", "channel": ""},
    {"category": "hypothetical_intent", "interest": "idiomas", "channel": ""},
    {"category": "no_need", "interest": "", "channel": ""},
]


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
        survey_llm=True,  # the fake backend classifies options too
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('team-a','AAA111','Equipo A'),"
            " ('team-b','BBB222','Equipo B'), ('team-c','CCC333','Equipo C'),"
            " ('team-d','DDD444','Equipo D'), ('team-e','EEE555','Equipo E'),"
            " ('team-f','FFF666','Equipo F')"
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


def script(fake: FakeLLM, *replies) -> None:
    """The replies the fake model gives next, whatever an earlier test left unused."""
    fake._script[:] = list(replies)


def classified(items=CLASSIFIED):
    return text_reply(json.dumps({"options": items}), input_tokens=700, output_tokens=60)


@pytest.fixture(scope="module")
def fake() -> FakeLLM:
    return FakeLLM([])


@pytest.fixture(scope="module")
def c(settings, fake):
    with TestClient(create_app(settings, backend=fake)) as client:
        client.app.state.clock = lambda: ba(18, "21:00")  # launch window 1
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def team(c, code, vertical="a"):
    h = auth(c, code)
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
    if vertical:
        assert c.post("/vertical", headers=h, json={"vertical_id": vertical}).status_code in (
            200,
            201,
        )
    return h


@pytest.fixture(scope="module")
def team_a(c):
    return team(c, "AAA111")


def poll_body(options=OPTIONS, mode="multiple", wording="¿Qué te pasa con el inglés?"):
    return {"wording": wording, "answer_mode": mode, "options": options}


def ask(c, h, **kw):
    return c.post("/surveys", headers=h, json=poll_body(**kw))


def count(settings, team_id):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(
            "select count(*) from survey where team_id = %s", (team_id,)
        ).fetchone()[0]


# ---- builder ----


def test_003_fr13_options_endpoint_lists_modes_limits_and_categories(c, team_a):
    r = c.get("/surveys/options", headers=team_a)
    assert r.status_code == 200
    o = r.json()
    assert o["answer_modes"] == ["single", "multiple"]
    assert (o["options_min"], o["options_max"]) == (2, 6)
    ids = {x["id"] for x in o["categories"]}
    assert {"past_behaviour", "hypothetical_intent", "price_sensitivity"} <= ids
    assert o["vertical"] == "a" and o["cap_per_window"] == 3 and o["sample_size"] == 100


def test_003_fr13_archetype_cards_for_the_teams_vertical(c, team_a):
    r = c.get("/surveys/archetypes", headers=team_a)
    assert r.status_code == 200
    body = r.json()
    assert body["vertical"] == "a" and 4 <= len(body["archetypes"]) <= 6
    card = body["archetypes"][0]
    assert set(card) >= {
        "id",
        "label_es",
        "description_es",
        "share_pct",
        "zone",
        "age_band",
        "nse",
        "top_interests",
    }
    assert abs(sum(a["share_pct"] for a in body["archetypes"]) - 100) < 0.2
    staff = c.get("/surveys/archetypes?vertical=b", headers=auth(c, "JURY01"))
    assert staff.status_code == 200 and staff.json()["vertical"] == "b"
    assert c.get("/surveys/archetypes?vertical=zzz", headers=auth(c, "JURY01")).status_code == 422


# ---- running a survey ----


def test_003_fr13_http_poll_classified_by_llm_returns_percentages_per_option_and_archetype(
    c, fake, settings, team_a
):
    script(fake, classified())
    r = ask(c, team_a)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["question_kind"] == "poll" and body["legacy"] is False
    assert body["answer_mode"] == "multiple" and body["sample_size"] == 100
    assert body["classified_by"] == "llm" and body["vertical"] == "a"
    assert [o["category"] for o in body["options"]] == [
        "past_behaviour",
        "hypothetical_intent",
        "no_need",
    ]
    assert [o["text"] for o in body["options"]] == OPTIONS
    first = body["options"][0]
    assert 0 < first["pct"] < 100 and len(first["by_archetype"]) >= 4
    assert {"by_zone", "by_age", "by_nse"} <= set(first)
    assert body["launch_window"] == 1 and body["repeated"] is False
    assert count(settings, "team-a") == 1


def test_003_fr13_http_hypothetical_option_beats_past_behaviour(c, team_a):
    r = ask(c, team_a)  # repeated: stored result
    assert r.status_code == 200
    past, hyp, _ = r.json()["options"]
    assert hyp["hypothetical"] is True and past["hypothetical"] is False
    assert hyp["pct"] > past["pct"] > 0


def test_003_nfr02_http_same_survey_same_result_without_using_the_cap(c, settings, team_a):
    first = ask(c, team_a)
    assert first.status_code == 200 and first.json()["repeated"] is True
    twin = ask(
        c,
        team_a,
        options=["ya pago clases de ingles!", "LO COMPRARÍA si existiera", "no lo necesito"],
        wording="¿que te pasa con el INGLES",
    )
    assert twin.status_code == 200
    assert twin.json()["id"] == first.json()["id"]
    assert count(settings, "team-a") == 1


def test_003_fr13_http_single_answer_adds_up_to_100(c, fake, team_a):
    script(fake)  # the same options are already classified: the cache answers
    r = ask(c, team_a, mode="single", wording="¿Cuál es tu caso?")
    assert r.status_code == 201, r.text
    body = r.json()
    total = sum(o["yes"] for o in body["options"]) + body["none"]["yes"]
    assert total == 100


def test_003_fr13_http_a_survey_from_another_team_samples_other_people(c, fake):
    h = team(c, "BBB222")
    script(fake)  # cached: another team asking the same options doesn't call the model again
    r = ask(c, h)
    assert r.status_code == 201
    mine = c.get("/surveys", headers=h).json()
    assert [s["team_id"] for s in mine] == ["team-b"]
    other = c.get("/surveys", headers=auth(c, "AAA111")).json()
    assert {s["team_id"] for s in other} == {"team-a"}


def test_003_fr13_http_keywords_classify_when_the_llm_fails(c, fake):
    h = team(c, "CCC333")
    script(fake, text_reply("no es json"))
    r = ask(c, h, options=["Ya uso una app", "Lo usaría", "Me parece caro"], wording="Otra")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["classified_by"] == "keywords"
    assert [o["category"] for o in body["options"]] == [
        "past_behaviour",
        "hypothetical_intent",
        "price_sensitivity",
    ]


def test_003_fr13_http_rejects_bad_surveys_with_a_message(c, team_a):
    for body in (
        poll_body(options=["una sola"]),
        poll_body(options=[f"opción {i}" for i in range(7)]),
        poll_body(options=["igual", "Igual"]),
        poll_body(mode="varias"),
        poll_body(wording=" ¿? "),
        poll_body(options=["ok", "   "]),
    ):
        r = c.post("/surveys", headers=team_a, json=body)
        assert r.status_code == 422, body
        assert isinstance(r.json()["detail"], str)


def test_003_fr13_http_needs_a_vertical(c):
    h = team(c, "DDD444", vertical=None)
    r = ask(c, h)
    assert r.status_code == 422 and "vertical" in r.json()["detail"]


def test_003_fr13_http_cap_per_window_is_kept(c, fake):
    h = team(c, "EEE555", vertical="b")
    blank = [{"category": x["category"], "interest": "", "channel": ""} for x in CLASSIFIED]
    script(fake, classified(blank))
    for i in range(3):
        assert ask(c, h, wording=f"Pregunta {i}").status_code == 201
    r = ask(c, h, wording="Pregunta 3")
    assert r.status_code == 409 and "tope" in r.json()["detail"]
    assert ask(c, h, wording="Pregunta 1").status_code == 200  # a repeat is free
    c.app.state.clock = lambda: ba(18, "23:00")  # window 2
    try:
        r = ask(c, h, wording="Pregunta 3")
        assert r.status_code == 201 and r.json()["launch_window"] == 2
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")


# ---- legacy and jury ----


def test_003_fr13_legacy_surveys_still_render_and_are_marked(c, team_a):
    r = c.post(
        "/surveys",
        headers=team_a,
        json={"question_kind": "interest", "target": "idiomas", "wording": "¿Te interesa?"},
    )
    assert r.status_code in (201, 409), r.text
    rows = c.get("/surveys", headers=team_a).json()
    legacy = [s for s in rows if s["question_kind"] != "poll"]
    polls = [s for s in rows if s["question_kind"] == "poll"]
    assert polls and all(s["legacy"] is False for s in polls)
    for s in legacy:
        assert s["legacy"] is True and {"yes", "share", "by_zone"} <= set(s)


def test_003_fr13_jury_sees_the_new_results(c, team_a, settings):
    r = c.get("/jury/teams/team-a/surveys", headers=auth(c, "JURY01"))
    assert r.status_code == 200
    polls = [s for s in r.json() if s["question_kind"] == "poll"]
    assert polls and polls[0]["options"][0]["by_archetype"]
    assert c.get("/jury/teams/team-a/surveys", headers=team_a).status_code == 403


async def test_003_fr13_evidence_and_qa_tool_carry_a_digest_of_the_poll(settings):
    pool = make_pool(settings.database_url)
    await pool.open()
    try:
        juror = Ctx(role="juror", team_id=None, actor_id="juror-1")
        async with scoped_tx(pool, juror) as conn:
            items = await evidence.surveys(conn, "team-a", None, set())
            rows = await qa.team_surveys(conn, "team-a")
    finally:
        await pool.close()
    poll_item = next(i for _, i in items if i["summary_es"].startswith("Encuesta de opciones"))
    assert (
        "Lo compraría si existiera" in poll_item["summary_es"]
        and "hipotética" in poll_item["summary_es"]
    )
    row = next(r for r in rows if r["question_kind"] == "poll")
    assert row["cite"].startswith("s:") and "by_zone" not in json.dumps(row)
    assert row["options"][0]["best_archetype"]["label_es"]


def test_003_fr13_digest_names_the_archetype_that_answered_best():
    result = {
        "answer_mode": "multiple",
        "sample_size": 100,
        "archetypes": [
            {"id": "x", "label_es": "Equis", "n": 40},
            {"id": "y", "label_es": "Ye", "n": 3},
        ],
        "options": [
            {
                "text": "Sí",
                "category": "past_behaviour",
                "hypothetical": False,
                "pct": 30.0,
                "by_archetype": [
                    {"id": "x", "n": 40, "yes": 12, "pct": 30.0},
                    {"id": "y", "n": 3, "yes": 3, "pct": 100.0},  # too few to call
                ],
            }
        ],
        "none": None,
    }
    d = poll.digest(result)
    assert d["options"][0]["best_archetype"] == {"id": "x", "label_es": "Equis", "pct": 30.0}


def test_003_fr13_http_a_twin_survey_stored_before_the_fix_is_answered_again_for_free(
    c, fake, monkeypatch
):
    """Options with the same category, interest and channel came back identical before the
    fix. Asking such a stored survey again answers it again in its window, off the cap."""
    h = team(c, "FFF666", vertical="b")
    twins = ["Llevo comida de casa", "Pido delivery", "Compro viandas"]
    same = [{"category": "past_behaviour", "interest": "", "channel": ""}] * 3
    script(fake, classified(same))
    from gtmlab_agent.routers import surveys

    def before_the_fix(*a, **kw):
        out = poll.run_poll(*a, **kw)
        out.pop("twin_rates")
        out.pop("engine")
        return out

    monkeypatch.setattr(surveys, "run_poll", before_the_fix)
    old = ask(c, h, options=twins, wording="¿Qué almorzás?")
    assert old.status_code == 201, old.text
    assert "twin_rates" not in old.json()
    monkeypatch.undo()
    for i in range(2):  # fill the window's cap
        script(fake, classified(CLASSIFIED))
        assert ask(c, h, wording=f"Otra {i}").status_code == 201
    again = ask(c, h, options=twins, wording="¿Qué almorzás?")
    assert again.status_code == 201, again.text
    body = again.json()
    assert body["repeated"] is False and body["id"] != old.json()["id"]
    assert body["launch_window"] == old.json()["launch_window"]
    assert all(r is not None for r in body["twin_rates"])
    third = ask(c, h, options=twins, wording="¿Qué almorzás?")  # now a plain repeat
    assert third.status_code == 200 and third.json()["id"] == body["id"]
    assert ask(c, h, wording="Otra más").status_code == 409  # the cap still holds
    assert c.get("/surveys/options", headers=h).json()["used"] == 3  # the redo isn't a 4th
    flags = {x["id"]: x["recalculable"] for x in c.get("/surveys", headers=h).json()}
    assert flags[old.json()["id"]] is True and flags[body["id"]] is False
