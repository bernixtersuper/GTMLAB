"""Jury agent tools for 003 data (spec 003 FR-03, BR-03; 001 FR-13, FR-14; ticket T-24).

The jury Q&A reads rubric evidence, engine launches, encuestas and posts of one team; the brief's
deterministic pull carries launches and encuestas so it can cite them.
"""

import json
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import prompts
from gtmlab_agent.app import create_app
from gtmlab_agent.jury.qa import TOOLS, tool_schemas
from gtmlab_agent.llm.fake import FakeLLM, text_reply, tool_reply
from gtmlab_agent.rubric import load_rubric
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

RUBRIC_YAML = Path(__file__).parents[2] / "config" / "rubric.yaml"
T0 = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
TEAM, OTHER = "jt-a", "jt-b"
IDS: dict[str, str] = {}


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def traction(buyers: int, conversion: float, cac: float, pmf: int) -> dict:
    """The engine's traction sheet shape (engine/launch.py)."""
    return {
        "reach": 2000,
        "clicks": 300,
        "buyers": buyers,
        "conversion": conversion,
        "cac": cac,
        "cac_defined": True,
        "revenue_usd": buyers * 15,
        "ltv_usd": 45,
        "ltv_cac": round(45 / cac, 2),
        "pmf_pct": pmf,
        "spend_usd": 2000,
        "by_zone": [{"zone": "caba", "reach": 2000, "buyers": buyers}],
        "by_channel": [
            {"id": "ig-ads", "label_es": "Instagram Ads", "spend_usd": 2000, "buyers": buyers}
        ],
        "reasons": [{"code": "price", "label_es": "El precio le parece alto", "count": 120}],
        "referrals": {"buyers": 2, "referred": 5},
        "engine_version": "003-launch-1",
        "inputs_hash": "abc",
    }


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: the seeded teams would leak into other modules' team lists."""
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
        "insert into team (id, code, name) values (%s, 'JTA001', 'Equipo Jurado A'),"
        " (%s, 'JTB001', 'Equipo Jurado B')",
        (TEAM, OTHER),
    )
    conn.execute(
        "insert into staff (id, role, code, name) values"
        " ('juror-1','juror','JURY01','Jurado Uno'),"
        " ('org-1','organizer','ORG001','Organizadora')"
    )
    for team, label in ((TEAM, "propio"), (OTHER, "ajeno")):
        launch(conn, team, 1, at(10), traction(61, 3.05, 32.79, 40))
        IDS[f"survey-{team}"] = str(
            conn.execute(
                "insert into survey (team_id, launch_window, question_kind, target, wording,"
                " question_key, result, gap, created_at)"
                " values (%s, 1, 'hypothetical', 'idiomas', %s, %s, %s, false, %s) returning id",
                (
                    team,
                    f"¿Pagarías por clases de inglés? ({label})",
                    f"pagarias ingles {label}",
                    json.dumps({"sample_size": 30, "yes": 12, "share": 0.4, "by_zone": []}),
                    at(5),
                ),
            ).fetchone()[0]
        )
        IDS[f"post-{team}"] = conn.execute(
            "insert into post (team_id, kind, url, caption) values (%s, 'reel', %s, %s)"
            " returning id::text",
            (team, f"https://example.com/{team}", f"Nuestro reel ({label})"),
        ).fetchone()[0]
    launch(conn, TEAM, 2, at(60), traction(90, 4.5, 22.0, 55))
    IDS["pivot"] = conn.execute(
        "insert into decision (team_id, created_at, kind, summary, rationale, evidence, author,"
        " source) values (%s, %s, 'pivot', 'Pasamos de IG a TikTok', 'El CAC de IG fue alto',"
        " %s, 'team', 'manual_form') returning id::text",
        (TEAM, at(30), json.dumps([{"type": "launch", "id": "1"}])),
    ).fetchone()[0]
    conn.execute(
        "insert into decision (team_id, created_at, kind, summary, rationale, evidence, author,"
        " source) values (%s, %s, 'pivot', 'Pivot ajeno a B2B', 'Otro equipo', '[]', 'team',"
        " 'manual_form')",
        (OTHER, at(30)),
    )


def launch(conn, team, no, ran_at, sheet):
    budget = {"ads": [{"id": "ig-ads", "usd": 2000}], "influencers": [], "events": []}
    conn.execute(
        "insert into launch (team_id, launch_no, form_version, budget_usd, ran_at, traction,"
        " budget) values (%s, %s, 1, 2000, %s, %s, %s)",
        (team, no, ran_at, json.dumps(sheet), json.dumps(budget)),
    )


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
def make(settings):
    clients = []

    def _make(script):
        fake = FakeLLM(script)
        c = TestClient(create_app(settings, backend=fake))
        c.__enter__()
        c.post("/organizer/agent", headers=auth(c, "ORG001"), json={"enabled": True})
        clients.append(c)
        return c, fake

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def ask(c, team, question, code="JURY01"):
    events, current = [], {}
    url = f"/jury/teams/{team}/ask"
    with c.stream("POST", url, headers=auth(c, code), json={"question": question}) as r:
        assert r.status_code == 200, r.read()
        for line in r.iter_lines():
            if line.startswith("event: "):
                current["event"] = line[7:]
            elif line.startswith("data: "):
                current["data"] = json.loads(line[6:])
            elif line == "" and current:
                events.append(current)
                current = {}
    return events


def tool_output(fake, call: int = 1, block: int = 0):
    """The JSON a tool returned, as the model saw it on call `call`."""
    return json.loads(fake.calls[call]["messages"][-1]["content"][block]["content"])


def answer(events) -> str:
    return "".join(e["data"] for e in events if e["event"] == "token")


# ---- get_surveys ----


def cite_surveys(messages):
    """A well-behaved fake: asks for the encuestas, then cites every survey key it got."""
    last = messages[-1]["content"]
    results = [b for b in last if b.get("type") == "tool_result"]
    if not results:
        return tool_reply("get_surveys", {}, id="t-surveys")
    keys = re.findall(r'"cite": "(s:\d+)"', results[0]["content"])
    return text_reply("12 de 30 dijeron que pagarían " + " ".join(f"[{k}]" for k in keys) + ".")


def test_003_fr03_surveys_question_calls_get_surveys_and_cites_survey_ids(make):
    c, fake = make(cite_surveys)
    events = ask(c, TEAM, "¿Qué dicen sus encuestas?")
    starts = [e["data"]["name"] for e in events if e["event"] == "tool_start"]
    assert starts == ["get_surveys"]
    rows = tool_output(fake)
    assert [r["cite"] for r in rows] == [f"s:{IDS[f'survey-{TEAM}']}"]
    assert rows[0]["wording"] == "¿Pagarías por clases de inglés? (propio)"
    assert rows[0]["yes"] == 12 and rows[0]["sample_size"] == 30 and rows[0]["share"] == 0.4
    assert f"[s:{IDS[f'survey-{TEAM}']}]" in answer(events)
    assert f"s:{IDS[f'survey-{OTHER}']}" not in answer(events)


# ---- get_rubric_evidence ----


def test_003_fr03_rubric_evidence_adaptabilidad_returns_the_pivot_with_refs(make):
    c, fake = make(
        [tool_reply("get_rubric_evidence", {"criterion": "adaptabilidad"}), text_reply("ok")]
    )
    ask(c, TEAM, "¿Cómo les fue en adaptabilidad?")
    out = tool_output(fake)
    assert out["criterion"] == "adaptabilidad"
    items = out["items"]
    assert [(i["type"], i["cite"]) for i in items] == [
        ("launch", "l:1"),
        ("decision", f"d:{IDS['pivot']}"),
        ("launch", "l:2"),
    ]
    pivot = items[1]
    assert "Pasamos de IG a TikTok" in pivot["title_es"]
    assert [(r["type"], r["id"], r["cite"]) for r in pivot["refs"]] == [("launch", "1", "l:1")]
    assert "Pivot ajeno" not in json.dumps(out, ensure_ascii=False)


def test_003_fr03_rubric_evidence_criterion_enum_comes_from_the_rubric(make):
    rubric = load_rubric(RUBRIC_YAML)
    schema = next(s for s in tool_schemas(rubric) if s["name"] == "get_rubric_evidence")
    assert schema["input_schema"]["properties"]["criterion"]["enum"] == [
        c.id for c in rubric.criteria
    ]
    assert schema["input_schema"]["required"] == ["criterion"]
    c, fake = make([tool_reply("get_rubric_evidence", {"criterion": "carisma"}), text_reply("ok")])
    ask(c, TEAM, "¿y el carisma?")
    sent = next(t for t in fake.calls[0]["tools"] if t["name"] == "get_rubric_evidence")
    assert sent == schema
    assert "no está en la rúbrica" in tool_output(fake).lower()


def test_003_fr03_pitch_only_criterion_says_it_is_judged_live(make):
    c, fake = make([tool_reply("get_rubric_evidence", {"criterion": "pitch"}), text_reply("ok")])
    ask(c, TEAM, "¿qué evidencia hay del pitch?")
    out = tool_output(fake)
    assert out["items"] == [] and "pitch" in out["nota"].lower()


# ---- get_traction ----


def test_003_fr14_traction_reads_engine_launches_with_budget(make):
    c, fake = make([tool_reply("get_traction", {}), text_reply("ok")])
    ask(c, TEAM, "¿cómo les fue en los lanzamientos?")
    rows = tool_output(fake)
    assert [r["cite"] for r in rows] == ["l:1", "l:2"]
    first = rows[0]
    for key in ("conversion", "cac", "pmf_pct", "ltv_cac", "by_channel", "reasons", "buyers"):
        assert key in first, key
    assert first["pmf_pct"] == 40 and first["ltv_cac"] == round(45 / 32.79, 2)
    assert first["by_channel"][0]["label_es"] == "Instagram Ads"
    assert first["reasons"][0]["code"] == "price"
    assert first["budget_usd"] == 2000.0 and first["budget"]["ads"][0]["id"] == "ig-ads"
    assert "inputs_hash" not in first


def test_003_fr14_traction_one_launch_by_number(make):
    c, fake = make(
        [
            tool_reply("get_traction", {"launch_no": 2}, id="t1"),
            tool_reply("get_traction", {"launch_no": 3}, id="t2"),
            text_reply("ok"),
        ]
    )
    ask(c, TEAM, "¿y el lanzamiento 2?")
    assert [r["launch_no"] for r in tool_output(fake, 1)] == [2]
    assert "no hay registro" in tool_output(fake, 2).lower()


# ---- get_posts ----


def test_003_fr14_posts_are_marked_as_colour_not_score(make):
    c, fake = make([tool_reply("get_posts", {}), text_reply("ok")])
    ask(c, TEAM, "¿qué publicaron?")
    out = tool_output(fake)
    assert "no puntaje" in out["nota"].lower()
    assert [p["cite"] for p in out["posts"]] == [f"p:{IDS[f'post-{TEAM}']}"]
    assert out["posts"][0]["caption"] == "Nuestro reel (propio)"
    assert set(out["posts"][0]["reactions"]) >= {"me-encanta"}


# ---- team scoping ----


def test_003_fr14_new_tools_cannot_read_another_team(make):
    calls = [
        tool_reply("get_surveys", {}, id="t1"),
        tool_reply("get_posts", {}, id="t2"),
        tool_reply("get_traction", {}, id="t3"),
        tool_reply("get_rubric_evidence", {"criterion": "adaptabilidad"}, id="t4"),
        tool_reply("get_rubric_evidence", {"criterion": "icp"}, id="t5"),
    ]
    c, fake = make([*calls, text_reply("ok")])
    ask(c, OTHER, "contame todo")
    seen = json.dumps([tool_output(fake, i) for i in range(1, 6)], ensure_ascii=False)
    assert "(ajeno)" in seen  # the selected team's rows are there
    assert "(propio)" not in seen and IDS["pivot"] not in seen and "l:2" not in seen
    assert IDS[f"survey-{TEAM}"] not in re.findall(r"s:(\d+)", seen)


def test_003_fr14_tool_list_keeps_the_cached_prefix_order():
    assert list(TOOLS) == [
        "get_timeline",
        "get_decision",
        "get_submission",
        "get_traction",
        "get_achievements",
        "get_rubric_evidence",
        "get_surveys",
        "get_posts",
    ]


# ---- brief pull ----


def cite_launch_and_survey(messages):
    text = messages[0]["content"][0]["text"]
    survey = re.search(r'"cite": "(s:\d+)"', text)
    assert survey
    return text_reply(
        "## Tracción\nEl lanzamiento 1 convirtió 3,05% con PMF 40% [l:1]. "
        f"En la encuesta 12 de 30 dijeron que pagarían [{survey.group(1)}]."
    )


def test_003_fr13_brief_pull_contains_launch_and_survey_entries(make):
    c, fake = make(cite_launch_and_survey)
    r = c.get(f"/jury/teams/{TEAM}/brief", headers=auth(c, "JURY01"))
    assert r.status_code == 200, r.text
    pull = fake.calls[0]["messages"][0]["content"][0]["text"]
    data = json.loads(pull.split("<timeline_data>\n", 1)[1].rsplit("\n</timeline_data>", 1)[0])
    launches = [row for row in data if row["kind"] == "launch"]
    assert [row["cite"] for row in launches] == ["l:1", "l:2"]
    assert launches[0]["conversion"] == 3.05 and launches[0]["cac"] == 32.79
    assert launches[0]["pmf_pct"] == 40 and launches[0]["budget_usd"] == 2000
    surveys = [row for row in data if row["kind"] == "survey"]
    assert [row["cite"] for row in surveys] == [f"s:{IDS[f'survey-{TEAM}']}"]
    assert surveys[0]["wording"] == "¿Pagarías por clases de inglés? (propio)"
    assert surveys[0]["yes"] == 12 and surveys[0]["sample_size"] == 30
    assert "(ajeno)" not in pull
    assert [row["at"] for row in data] == sorted(row["at"] for row in data)
    assert set(r.json()["citations"]) == {"l:1", f"s:{IDS[f'survey-{TEAM}']}"}


def test_003_fr13_brief_rejects_an_unknown_launch_key(make):
    c, fake = make(lambda m: text_reply("## Tracción\nConvirtió 3% [l:9]."))
    r = c.get(f"/jury/teams/{OTHER}/brief", headers=auth(c, "JURY01"))
    assert r.status_code == 502 and len(fake.calls) == 2


# ---- prompts ----


def test_003_br03_jury_qa_prompt_has_the_no_score_rule():
    version, text = prompts.load("jury_qa")
    assert version == "jury-qa-v4"
    for tool in ("get_rubric_evidence", "get_surveys", "get_posts", "get_traction"):
        assert tool in text
    assert "Nunca des un puntaje, una nota ni un ranking" in text
    assert "color, no puntaje" in text
    for key in ("[l:", "[s:", "[p:"):
        assert key in text


def test_003_br03_brief_prompt_cites_launches_and_surveys_without_scoring():
    version, text = prompts.load("brief")
    assert version == "brief-v4"
    assert "[l:" in text and "[s:" in text
    assert "[case:" in text and "[form:v" in text
    assert "Nunca des un puntaje, una nota ni un ranking" in text
