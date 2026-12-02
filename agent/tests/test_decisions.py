"""Decision log: confirm card (FR-04, FR-05, BR-03) and manual form fallback (FR-19)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from gtmlab_agent.app import create_app
from gtmlab_agent.coach.graph import CoachDeps, build_coach_graph, run_turn
from gtmlab_agent.context import Ctx
from gtmlab_agent.decisions import DecisionDraft, insert_decision
from gtmlab_agent.llm.fake import FakeLLM, text_reply, tool_reply
from gtmlab_agent.llm.gateway import Gateway

from .test_coach_graph import EVENT_START

TEAM = Ctx(role="team", team_id="team-a", actor_id="team-a")
DRAFT = {
    "kind": "channel",
    "summary": "Pasamos de Instagram a eventos universitarios",
    "alternatives": ["Seguir con Instagram", "Influencers"],
    "rationale": "El CAC en Instagram fue USD 14 y en eventos USD 4",
    "evidence": [{"type": "launch", "id": "1"}],
    "author": "team",
}


@pytest.fixture
async def setup(pool, checkpoints_loaded):
    async with pool.connection() as conn:
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
    graph = build_coach_graph(InMemorySaver())

    def deps(script):
        gw = Gateway(pool, FakeLLM(script), spend_cap_usd=Decimal("1000"))
        return CoachDeps(ctx=TEAM, pool=pool, gateway=gw, now=lambda: EVENT_START)

    return graph, deps, pool


async def decisions_in_thread(pool, thread):
    async with pool.connection() as conn:
        return await (
            await conn.execute(
                "select * from decision where thread_id = %s order by created_at", (thread,)
            )
        ).fetchall()


async def turn(graph, deps, thread, **kw):
    return [e async for e in run_turn(graph, deps, thread_id=thread, **kw)]


async def test_fr05_decision_not_saved_without_confirmation(setup):
    graph, deps, pool = setup
    d = deps([tool_reply("log_decision", DRAFT, id="tc-1"), text_reply("Listo, quedó registrada.")])
    events = await turn(graph, d, "t-confirm", message="cambiamos a eventos porque el CAC...")
    card = next(e for e in events if e["event"] == "interrupt")
    assert card["data"]["value"]["type"] == "confirm_decision"
    assert card["data"]["value"]["draft"]["summary"] == DRAFT["summary"]
    assert await decisions_in_thread(pool, "t-confirm") == []

    await turn(graph, d, "t-confirm", resume={"action": "confirm"})
    [row] = await decisions_in_thread(pool, "t-confirm")
    assert (row["team_id"], row["author"], row["source"], row["tool_call_id"]) == (
        "team-a",
        "team",
        "chat",
        "tc-1",
    )
    assert row["alternatives"] == DRAFT["alternatives"]


async def test_fr05_team_edit_is_what_gets_saved(setup):
    graph, deps, pool = setup
    d = deps(
        [tool_reply("log_decision", DRAFT, id="tc-2"), text_reply("Guardado con tu corrección.")]
    )
    await turn(graph, d, "t-edit", message="...")
    edited = {**DRAFT, "rationale": "El CAC en eventos fue USD 3, no 4"}
    await turn(graph, d, "t-edit", resume={"action": "edit", "draft": edited})
    [row] = await decisions_in_thread(pool, "t-edit")
    assert row["rationale"] == "El CAC en eventos fue USD 3, no 4"


async def test_fr05_discard_saves_nothing_and_tells_the_model(setup):
    graph, deps, pool = setup
    fake_script = [tool_reply("log_decision", DRAFT, id="tc-3"), text_reply("Ok, no lo guardo.")]
    d = deps(fake_script)
    await turn(graph, d, "t-discard", message="...")
    await turn(graph, d, "t-discard", resume={"action": "discard"})
    assert await decisions_in_thread(pool, "t-discard") == []
    calls = d.gateway._backend.calls
    assert "descart" in calls[-1]["messages"][-1]["content"][0]["content"]


async def test_br03_agent_authored_suggestion_keeps_agent_author(setup):
    graph, deps, pool = setup
    d = deps(
        [tool_reply("log_decision", {**DRAFT, "author": "agent"}, id="tc-4"), text_reply("ok")]
    )
    await turn(graph, d, "t-agent", message="...")
    await turn(graph, d, "t-agent", resume={"action": "confirm"})
    [row] = await decisions_in_thread(pool, "t-agent")
    assert row["author"] == "agent"


async def test_fr05_insert_is_idempotent_on_resume_retry(pool):
    draft = DecisionDraft.model_validate(DRAFT)
    a = await insert_decision(
        pool, TEAM, draft, source="chat", thread_id="t-idem", tool_call_id="tc-9"
    )
    b = await insert_decision(
        pool, TEAM, draft, source="chat", thread_id="t-idem", tool_call_id="tc-9"
    )
    assert a == b
    assert len(await decisions_in_thread(pool, "t-idem")) == 1


# --- HTTP: manual form (FR-19) and correction by supersede (FR-05, BR-09) ---


@pytest.fixture
def client(settings, checkpoints_loaded):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as c:
        yield c


def auth(client, code):
    return {
        "Authorization": "Bearer " + client.post("/auth/login", json={"code": code}).json()["token"]
    }


def test_fr19_manual_decision_with_agent_disabled(client):
    client.post("/organizer/agent", headers=auth(client, "ORG001"), json={"enabled": False})
    try:
        r = client.post("/decisions", headers=auth(client, "AAA111"), json=DRAFT)
        assert r.status_code == 201
        assert r.json()["source"] == "manual_form" and r.json()["author"] == "team"
    finally:
        client.post("/organizer/agent", headers=auth(client, "ORG001"), json={"enabled": True})


def test_nfr05_body_team_id_is_ignored(client):
    r = client.post(
        "/decisions", headers=auth(client, "AAA111"), json={**DRAFT, "team_id": "team-b"}
    )
    assert r.json()["team_id"] == "team-a"


def test_fr05_correction_supersedes_and_keeps_the_original(client):
    h = auth(client, "AAA111")
    first = client.post("/decisions", headers=h, json=DRAFT).json()
    fixed = client.post(
        "/decisions", headers=h, json={**DRAFT, "summary": "Corregido", "supersedes": first["id"]}
    ).json()
    ids = [d["id"] for d in client.get("/decisions", headers=h).json()]
    assert first["id"] in ids and fixed["id"] in ids
    assert fixed["supersedes"] == first["id"]


def test_br06_cannot_supersede_another_teams_decision(client):
    other = client.post("/decisions", headers=auth(client, "BBB222"), json=DRAFT).json()
    r = client.post(
        "/decisions", headers=auth(client, "AAA111"), json={**DRAFT, "supersedes": other["id"]}
    )
    assert r.status_code == 404


def test_fr04_manual_form_cannot_claim_agent_authorship(client):
    r = client.post("/decisions", headers=auth(client, "AAA111"), json={**DRAFT, "author": "agent"})
    assert r.json()["author"] == "team"
