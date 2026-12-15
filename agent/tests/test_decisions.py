"""Decision log: manual form (FR-19), idempotent insert and supersede (FR-05, BR-09)."""

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.context import Ctx
from gtmlab_agent.decisions import DecisionDraft, insert_decision
from gtmlab_agent.llm.fake import FakeLLM

TEAM = Ctx(role="team", team_id="team-a", actor_id="team-a")
DRAFT = {
    "kind": "channel",
    "summary": "Pasamos de Instagram a eventos universitarios",
    "alternatives": ["Seguir con Instagram", "Influencers"],
    "rationale": "El CAC en Instagram fue USD 14 y en eventos USD 4",
    "evidence": [{"type": "launch", "id": "1"}],
    "author": "team",
}


async def decisions_in_thread(pool, thread):
    async with pool.connection() as conn:
        return await (
            await conn.execute(
                "select * from decision where thread_id = %s order by created_at", (thread,)
            )
        ).fetchall()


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
