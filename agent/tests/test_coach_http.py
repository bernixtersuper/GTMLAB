"""Coach chat over HTTP + SSE (design §4, §9 seam 3, FR-01, NFR-05, NFR-07, NFR-01)."""

import json

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM, text_reply


@pytest.fixture
async def client(settings, checkpoints_loaded):
    pool = checkpoints_loaded
    async with pool.connection() as conn:
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
        await conn.execute("delete from audit_event where kind = 'chat_message'")
    fake = FakeLLM(lambda msgs: text_reply("Hola equipo, ¿qué evidencia tienen?"))
    s = settings.model_copy(update={"chat_rate_per_min": 3})
    with TestClient(create_app(s, backend=fake)) as c:
        yield c


def token(client, code):
    return {
        "Authorization": "Bearer " + client.post("/auth/login", json={"code": code}).json()["token"]
    }


def sse(client, headers, body):
    events, current = [], {}
    with client.stream("POST", "/coach/chat", headers=headers, json=body) as r:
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


def test_fr01_chat_streams_tokens_then_done(client):
    events = sse(client, token(client, "AAA111"), {"message": "hola"})
    text = "".join(e["data"] for e in events if e["event"] == "token")
    assert text == "Hola equipo, ¿qué evidencia tienen?"
    assert events[-1]["event"] == "done"


def test_nfr05_threads_are_per_team(client):
    a, b = token(client, "AAA111"), token(client, "BBB222")
    sse(client, a, {"message": "secreto del equipo A"})
    hist_b = client.get("/coach/thread", headers=b).json()
    assert "secreto" not in json.dumps(hist_b)
    hist_a = client.get("/coach/thread", headers=a).json()
    assert any("secreto del equipo A" in m["text"] for m in hist_a["messages"])
    assert hist_a["messages"][0]["role"] == "team"


def test_fr10_staff_cannot_use_team_chat(client):
    r = client.post("/coach/chat", headers=token(client, "JURY01"), json={"message": "hola"})
    assert r.status_code == 403


def test_nfr07_per_team_rate_limit(client):
    h = token(client, "BBB222")
    for _ in range(3):
        sse(client, h, {"message": "x"})
    r = client.post("/coach/chat", headers=h, json={"message": "x"})
    assert r.status_code == 429
    assert "esperá" in r.json()["detail"].lower()


def test_nfr01_kill_switch_returns_503_with_form_hint(client):
    h = token(client, "AAA111")
    client.post("/organizer/agent", headers=token(client, "ORG001"), json={"enabled": False})
    r = client.post("/coach/chat", headers=h, json={"message": "hola"})
    assert r.status_code == 503
    assert "formulario" in r.json()["detail"].lower()
    assert client.get("/health").status_code == 200  # platform keeps running


def test_nfr05_only_organizers_toggle_kill_switch(client):
    r = client.post("/organizer/agent", headers=token(client, "JURY01"), json={"enabled": False})
    assert r.status_code == 403


def test_fr05_confirm_card_survives_reload_and_resumes(settings, checkpoints_loaded):
    from gtmlab_agent.llm.fake import tool_reply

    draft = {
        "kind": "price",
        "summary": "Subimos a USD 8",
        "rationale": "Encuesta: 60% paga 8",
        "author": "team",
    }
    fake = FakeLLM([tool_reply("log_decision", draft, id="tc-http"), text_reply("Registrado.")])
    with TestClient(create_app(settings, backend=fake)) as c:
        c.post("/organizer/agent", headers=token(c, "ORG001"), json={"enabled": True})
        h = token(c, "AAA111")
        events = sse(c, h, {"message": "subimos el precio"})
        assert any(e["event"] == "interrupt" for e in events)
        pending = c.get("/coach/thread", headers=h).json()["pending"]
        assert pending[0]["value"]["draft"]["summary"] == "Subimos a USD 8"
        events = sse(c, h, {"resume": {"action": "confirm"}})
        assert "".join(e["data"] for e in events if e["event"] == "token") == "Registrado."
        assert c.get("/coach/thread", headers=h).json()["pending"] == []
        assert any(
            d["summary"] == "Subimos a USD 8" and d["source"] == "chat"
            for d in c.get("/decisions", headers=h).json()
        )
