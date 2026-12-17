"""Jury Q&A over one team's logged data (FR-14; design §5.3)."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm import pricing
from gtmlab_agent.llm.fake import FakeLLM, text_reply, tool_reply

DECISION = {
    "kind": "pivot",
    "summary": "Pivot a eventos",
    "rationale": "CAC alto",
    "author": "team",
}


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
def make(settings, checkpoints_loaded):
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


def ask(c, code, team, question):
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


def test_fr14_answer_uses_tools_and_streams(make):
    c, fake = make([tool_reply("get_timeline", {}), text_reply("Pivotearon por el CAC [d:x].")])
    events = ask(c, "JURY01", "team-b", "¿por qué pivotearon?")
    tool_events = [e["event"] for e in events if e["event"].startswith("tool")]
    assert tool_events == ["tool_start", "tool_end"]
    text = "".join(e["data"] for e in events if e["event"] == "token")
    assert text == "Pivotearon por el CAC [d:x]."
    assert events[-1]["event"] == "done"
    assert fake.calls[0]["model"] == pricing.SMART


def test_fr14_tools_cannot_read_another_teams_rows(make):
    c, _ = make([])
    other = c.post("/decisions", headers=auth(c, "AAA111"), json=DECISION).json()
    own = c.post("/decisions", headers=auth(c, "BBB222"), json=DECISION).json()
    c2, fake = make(
        [
            tool_reply("get_decision", {"id": other["id"]}, id="t1"),
            tool_reply("get_decision", {"id": own["id"]}, id="t2"),
            text_reply("ok"),
        ]
    )
    ask(c2, "JURY01", "team-b", "¿qué decidieron?")
    first = fake.calls[1]["messages"][-1]["content"][0]["content"]
    second = fake.calls[2]["messages"][-1]["content"][0]["content"]
    assert "no hay registro" in first.lower() and "Pivot a eventos" not in first
    assert "Pivot a eventos" in second


def test_fr14_traction_tool_says_when_there_are_no_launches(make):
    c, fake = make([tool_reply("get_traction", {}), text_reply("No hay registro de eso.")])
    ask(c, "JURY01", "team-b", "¿cuál fue su CAC?")
    result = fake.calls[1]["messages"][-1]["content"][0]["content"]
    assert "sin lanzamientos registrados" in result.lower()


def test_fr14_thread_persists_per_juror_and_team(make):
    marker = uuid.uuid4().hex[:8]
    c, fake = make(lambda m: text_reply("No hay registro de eso."))
    ask(c, "JURY01", "team-a", f"pregunta {marker}")
    n1 = len(fake.calls[-1]["messages"])
    ask(c, "JURY01", "team-a", "otra")
    assert len(fake.calls[-1]["messages"]) == n1 + 2
    ask(c, "ORG001", "team-a", "pregunta del organizador")
    assert marker not in json.dumps(fake.calls[-1]["messages"])
    ask(c, "JURY01", "team-b", "y este equipo")
    assert marker not in json.dumps(fake.calls[-1]["messages"])


def test_fr14_team_and_mentor_cannot_ask(make):
    c, _ = make([])
    for code in ("AAA111", "MENT01"):
        r = c.post("/jury/teams/team-a/ask", headers=auth(c, code), json={"question": "x"})
        assert r.status_code == 403


def test_nfr01_kill_switch_streams_the_pause_note(make):
    c, fake = make([])
    org = auth(c, "ORG001")
    c.post("/organizer/agent", headers=org, json={"enabled": False})
    try:
        r = c.post("/jury/teams/team-a/ask", headers=auth(c, "JURY01"), json={"question": "x"})
        assert r.status_code == 200 and fake.calls == []
        assert "agent_disabled" in r.text and "pausada por la organizaci" in r.text
    finally:
        c.post("/organizer/agent", headers=org, json={"enabled": True})


def test_nfr01_organizer_status_reports_cap_and_default_is_150(make, settings):
    from decimal import Decimal

    assert settings.spend_cap_usd == Decimal("150")
    c, _ = make([])
    r = c.get("/organizer/agent", headers=auth(c, "ORG001"))
    body = r.json()
    assert r.status_code == 200 and body["enabled"] is True
    assert body["cap_usd"] == "150" and isinstance(body["warning"], bool)
    assert "spent_usd" in body


def test_fr14_unknown_team_404(make):
    c, _ = make([])
    r = c.post("/jury/teams/team-zz/ask", headers=auth(c, "JURY01"), json={"question": "x"})
    assert r.status_code == 404
