"""Staff market chat: natural-language questions answered through `query_market` (spec 003 FR-11,
BR-09, design §4 `/organizer/market/chat`)."""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import prompts
from gtmlab_agent.app import create_app
from gtmlab_agent.engine.attributes import Attribute
from gtmlab_agent.engine.query import Query, run_query
from gtmlab_agent.llm import pricing
from gtmlab_agent.llm.fake import FakeLLM, text_reply, tool_reply
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
CORDOBA = {"zone": "Córdoba", "age_min": 18, "age_max": 30, "attributes": ["ceguera"]}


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
            " ('org-1','organizer','ORG001','Organizadora'),"
            " ('org-2','organizer','ORG002','Organizador Dos')"
        )
        conn.execute(
            "insert into market_attribute (key, label_es, prevalence, source, added_by)"
            " values ('ceguera', 'Ceguera', 0.015, 'OMS', 'org-1')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def make(settings):
    clients = []

    def _make(script, s=settings):
        fake = FakeLLM(script)
        c = TestClient(create_app(s, backend=fake))
        c.__enter__()
        clients.append(c)
        return c, fake

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def chat(c, code, question):
    events, current = [], {}
    url = "/organizer/market/chat"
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


def tool_result(fake, call=1):
    return fake.calls[call]["messages"][-1]["content"][0]


def test_003_fr11_chat_calls_query_market_and_streams_answer(make):
    answer = "Hay pocas personas así [consulta: Córdoba, 18–30, ceguera]."
    c, fake = make([tool_reply("query_market", CORDOBA), text_reply(answer)])
    events = chat(c, "ORG001", "¿Cuántas personas ciegas hay en Córdoba de 18 a 30?")
    tools = [(e["event"], e["data"].get("name")) for e in events if e["event"].startswith("tool")]
    assert tools == [("tool_start", "query_market"), ("tool_end", "query_market")]
    assert next(e for e in events if e["event"] == "tool_end")["data"]["ok"] is True
    assert "".join(e["data"] for e in events if e["event"] == "token") == answer
    assert events[-1]["event"] == "done"
    assert fake.calls[0]["model"] == pricing.FAST
    assert [t["name"] for t in fake.calls[0]["tools"]] == ["query_market"]


def test_003_fr11_tool_result_carries_run_query_count_and_the_query(make):
    c, fake = make([tool_reply("query_market", CORDOBA), text_reply("ok")])
    chat(c, "ORG001", "¿Cuántas personas ciegas hay en Córdoba de 18 a 30?")
    block = tool_result(fake)
    assert not block.get("is_error")
    out = json.loads(block["content"])
    ceguera = Attribute("ceguera", "Ceguera", 0.015, source="OMS")
    q = Query(zone="Córdoba", age_min=18, age_max=30, attributes=("ceguera",))
    expected = run_query(c.app.state.personas, q, [ceguera], c.app.state.market_cfg)
    assert out["count"] == expected["count"] and out["total"] == 10_000
    assert out["by_zone"] == expected["by_zone"]
    assert out["query"] == {
        "zone": "Córdoba",
        "age_min": 18,
        "age_max": 30,
        "nse": [],
        "interests": [],
        "attributes": ["ceguera"],
    }
    assert out["attribute_labels"] == {"ceguera": "Ceguera"}


def test_003_fr11_tool_schema_enums_come_from_config_and_attributes(make):
    c, fake = make([text_reply("ok")])
    chat(c, "MENT01", "hola")
    props = fake.calls[0]["tools"][0]["input_schema"]["properties"]
    cfg = c.app.state.market_cfg
    assert props["zone"]["enum"] == [z.id for z in cfg.zones]
    assert props["nse"]["items"]["enum"] == [n.id for n in cfg.nse]
    assert props["interests"]["items"]["enum"] == [i.id for i in cfg.interests]
    assert props["attributes"]["items"]["enum"] == ["ceguera"]
    assert "ceguera" in props["attributes"]["description"]


@pytest.mark.parametrize(
    "args, needle",
    [
        ({"attributes": ["telepatia"]}, "telepatia"),
        ({"zone": "Atlantis"}, "Atlantis"),
        ({"age_min": "veinte"}, "age_min"),
        ({"age_min": 40, "age_max": 30}, "edad mínima"),
    ],
)
def test_003_fr11_bad_tool_input_returns_error_the_model_can_relay(make, args, needle):
    relay = "Eso no está en el mercado todavía; se puede agregar como atributo."
    c, fake = make([tool_reply("query_market", args), text_reply(relay)])
    events = chat(c, "ORG001", "¿Cuántas personas telépatas hay?")
    block = tool_result(fake)
    assert block["is_error"] is True
    assert needle in block["content"]
    assert next(e for e in events if e["event"] == "tool_end")["data"]["ok"] is False
    assert "".join(e["data"] for e in events if e["event"] == "token") == relay
    assert events[-1]["event"] == "done"


def test_003_fr11_unknown_attribute_error_points_to_the_data_gap_rule(make):
    c, fake = make([tool_reply("query_market", {"attributes": ["telepatia"]}), text_reply("ok")])
    chat(c, "ORG001", "¿Cuántas personas telépatas hay?")
    assert "atributo nuevo" in tool_result(fake)["content"]


def test_003_fr11_team_and_juror_get_403(make):
    c, fake = make([])
    for code in ("AAA111", "JURY01"):
        r = c.post("/organizer/market/chat", headers=auth(c, code), json={"question": "x"})
        assert r.status_code == 403
    assert fake.calls == []


def test_003_fr11_kill_switch_pauses_chat_like_jury_qa(make):
    c, fake = make([])
    org = auth(c, "ORG001")
    c.post("/organizer/agent", headers=org, json={"enabled": False})
    try:
        r = c.post("/organizer/market/chat", headers=org, json={"question": "x"})
        assert r.status_code == 200 and "agent_disabled" in r.text and "pausada" in r.text
        assert fake.calls == []
        assert c.post("/organizer/market/query", headers=org, json={}).status_code == 200
    finally:
        c.post("/organizer/agent", headers=org, json={"enabled": True})


def test_003_fr11_route_not_mounted_when_agent_disabled_at_boot(make, settings):
    c, _ = make([], s=settings.model_copy(update={"agent_enabled": False}))
    r = c.post("/organizer/market/chat", headers=auth(c, "ORG001"), json={"question": "x"})
    assert r.status_code == 404


def test_003_fr11_thread_is_per_staff_member(make):
    marker = uuid.uuid4().hex[:8]
    c, fake = make(lambda m: text_reply("Necesito consultar el mercado."))
    chat(c, "ORG001", f"pregunta {marker}")
    n1 = len(fake.calls[-1]["messages"])
    chat(c, "ORG001", "otra")
    assert len(fake.calls[-1]["messages"]) == n1 + 2
    chat(c, "ORG002", "pregunta de otra persona")
    assert marker not in json.dumps(fake.calls[-1]["messages"])


def test_003_fr11_calls_logged_as_market_chat_and_tool_audited(make, settings):
    c, _ = make([tool_reply("query_market", {"zone": "Mendoza"}), text_reply("ok")])
    chat(c, "MENT01", "¿cuántas personas hay en Mendoza?")
    with psycopg.connect(settings.database_url) as conn:
        roles = conn.execute("select distinct role from llm_call").fetchall()
        audit = conn.execute(
            "select actor_role, actor_id, team_id, tool, input from audit_event"
            " where tool = 'query_market' order by id desc limit 1"
        ).fetchone()
    assert ("market_chat",) in roles
    assert audit == ("mentor", "mentor-1", None, "query_market", {"zone": "Mendoza"})


def test_003_fr11_prompt_has_version_and_core_rules():
    version, text = prompts.load("market_chat")
    assert version.startswith("market-chat-v")
    low = text.lower()
    for rule in ("query_market", "nunca inventes", "atributo", "filtros"):
        assert rule in low
