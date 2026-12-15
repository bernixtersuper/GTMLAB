"""Spec 004 jury chat and coach removal (FR-10, FR-11; design §4)."""

import json
import uuid
from importlib import resources

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.jury.qa import TOOLS
from gtmlab_agent.llm.fake import FakeLLM, dev_fake, text_reply, tool_reply
from gtmlab_agent.routers.jury_llm import fold_thread


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
def make(settings, checkpoints_loaded):
    clients = []

    def _make(script=None):
        fake = FakeLLM(script) if script is not None else None
        c = TestClient(create_app(settings, backend=fake))  # None: settings' dev fake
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


# ---- FR-10 ----


def test_004_fr10_coach_removed(make):
    c, _ = make([])
    h = auth(c, "AAA111")
    assert c.post("/coach/chat", headers=h, json={"message": "hola"}).status_code == 404
    assert c.get("/coach/thread", headers=h).status_code == 404
    assert not hasattr(c.app.state, "coach_graph")
    prompts = {f.name for f in resources.files("gtmlab_agent.prompts").iterdir()}
    assert "coach.md" not in prompts
    with pytest.raises(ModuleNotFoundError):
        __import__("gtmlab_agent.coach")


# ---- FR-11 ----


def test_004_fr11_thread_roundtrip(make):
    c, _ = make(
        [
            tool_reply("get_timeline", {}, id="t-th-1"),
            text_reply("Pivotearon porque el CAC era alto [d:x]."),
        ]
    )
    marker = uuid.uuid4().hex[:6]
    ask(c, "JURY01", "team-c", f"¿por qué pivotearon? {marker}")
    msgs = c.get("/jury/teams/team-c/thread", headers=auth(c, "JURY01")).json()["messages"]
    assert msgs[-2:] == [
        {"role": "user", "text": f"¿por qué pivotearon? {marker}", "tools": []},
        {
            "role": "assistant",
            "text": "Pivotearon porque el CAC era alto [d:x].",
            "tools": ["get_timeline"],
        },
    ]
    # per juror: the organizer's thread for the same team doesn't have it
    org = c.get("/jury/teams/team-c/thread", headers=auth(c, "ORG001")).json()["messages"]
    assert marker not in json.dumps(org)
    # with the agent paused the history still loads (no LLM call)
    c.post("/organizer/agent", headers=auth(c, "ORG001"), json={"enabled": False})
    try:
        again = c.get("/jury/teams/team-c/thread", headers=auth(c, "JURY01")).json()["messages"]
        assert again[-2:] == msgs[-2:]
    finally:
        c.post("/organizer/agent", headers=auth(c, "ORG001"), json={"enabled": True})


def test_004_fr11_thread_guards(make):
    c, _ = make([])
    for code in ("AAA111", "MENT01"):
        assert c.get("/jury/teams/team-a/thread", headers=auth(c, code)).status_code == 403
    assert c.get("/jury/teams/team-zz/thread", headers=auth(c, "JURY01")).status_code == 404
    fresh = c.get("/jury/teams/team-b/thread", headers=auth(c, "ORG001"))
    assert fresh.status_code == 200 and isinstance(fresh.json()["messages"], list)


def test_004_fr11_fold_thread_merges_tool_turns():
    msgs = [
        {"role": "user", "content": [{"type": "text", "text": "¿Qué hicieron?"}]},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Miro."},
                {"type": "tool_use", "id": "1", "name": "get_timeline", "input": {}},
            ],
        },
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1", "content": "[]"}]},
        {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "2", "name": "get_achievements", "input": {}}],
        },
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "2", "content": "{}"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "No hay registro de eso."}]},
    ]
    assert fold_thread(msgs) == [
        {"role": "user", "text": "¿Qué hicieron?", "tools": []},
        {
            "role": "assistant",
            "text": "Miro.\n\nNo hay registro de eso.",
            "tools": ["get_timeline", "get_achievements"],
        },
    ]


def test_004_fr11_get_achievements_tool_keeps_its_place_and_is_team_scoped(make):
    # appended after the 001 tools; spec 003 tools (T-24) come after it
    assert list(TOOLS)[:5] == [
        "get_timeline",
        "get_decision",
        "get_submission",
        "get_traction",
        "get_achievements",
    ]
    c, _ = make([])
    org = auth(c, "ORG001")
    c.post("/organizer/teams/team-c/achievements/pitch-surprise-slide/award", headers=org)
    c2, fake = make([tool_reply("get_achievements", {}, id="t-ach"), text_reply("ok")])
    ask(c2, "JURY01", "team-c", "¿en qué se especializaron?")
    result = json.loads(fake.calls[1]["messages"][-1]["content"][0]["content"])
    assert result["nota"] == "Reconocimiento, no puntaje."
    states = {n["id"]: n["state"] for n in result["nodes"]}
    assert states["pitch-surprise-slide"] == "unlocked"


def test_004_fr11_dev_fake_answers_jury_in_spanish_with_a_tool(make):
    c, _ = make()  # settings.llm_backend == "fake" -> FakeLLM(dev_fake)
    decision = {"kind": "pivot", "summary": "Pivot a eventos", "rationale": "CAC alto"}
    assert c.post("/decisions", headers=auth(c, "BBB222"), json=decision).status_code == 201
    events = ask(c, "JURY01", "team-b", "¿qué decidieron?")
    assert [e["data"]["name"] for e in events if e["event"] == "tool_start"] == ["get_timeline"]
    text = "".join(e["data"] for e in events if e["event"] == "token")
    assert text.startswith("Estoy en modo de prueba") and "línea de tiempo" in text
    assert events[-1]["event"] == "done"


def test_004_dev_fake_without_tools_keeps_plain_reply():
    reply = dev_fake([{"role": "user", "content": [{"type": "text", "text": "hola"}]}])
    assert reply["stop_reason"] == "end_turn" and "modo de prueba" in reply["content"][0]["text"]
