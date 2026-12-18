"""#162: runtime spend cap override, 95% warning, and every LLM path with the agent off.

The gateway tests use the session database and the fake backend. The degradation tests boot the
real app with every LLM switch on, turn the agent off through the organizer endpoint, and call each
LLM-backed route: 200, the deterministic fallback, no 5xx (ADR-0007, ADR-0011).
"""

import json
import re
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM, text_reply
from gtmlab_agent.llm.gateway import ORGANIZERS_ONLY, AgentDisabled, Gateway
from tests.test_002_case_rulings import CASES, NIGHT, resolved_case
from tests.test_003_launch_http import at, fresh_db, ready
from tests.test_003_launch_http import auth as launch_auth

USER = [{"role": "user", "content": "hola"}]
PAUSED = "La IA está pausada por la organización; el juego sigue"


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
async def clean(pool):
    async with pool.connection() as conn:
        await conn.execute("delete from llm_call")
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
        await conn.execute("delete from app_flag where key = 'spend_warned_95'")
    return pool


def gw(pool, cap="10", **kw):
    return Gateway(pool, FakeLLM(lambda m: text_reply("x")), spend_cap_usd=Decimal(cap), **kw)


async def set_spent(pool, usd):
    async with pool.connection() as conn:
        await conn.execute("delete from llm_call")
        await conn.execute(
            "insert into llm_call (role, model, input_tokens, cache_read_tokens,"
            " cache_write_tokens, output_tokens, usd) values ('eval', 'm', 0, 0, 0, 0, %s)",
            (usd,),
        )


@pytest.fixture
def client(settings, checkpoints_loaded, clean):
    s = settings.model_copy(update={"spend_cap_usd": Decimal("150")})
    with TestClient(create_app(s, backend=FakeLLM(lambda m: text_reply("x")))) as c:
        yield c


# ---- the override ----


async def test_162_boot_seeds_the_cap_from_env_and_keeps_the_organizers_value(client, clean):
    async with clean.connection() as conn:
        row = await (
            await conn.execute("select value from app_flag where key = 'spend_cap_usd'")
        ).fetchone()
    assert row and Decimal(row["value"]) == Decimal("150")
    r = client.post(
        "/organizer/agent/cap",
        headers=auth(client, "ORG001"),
        json={"cap_usd": 200, "reason": "más margen"},
    )
    assert r.status_code == 200
    await client.app.state.gateway.seed_cap()  # a later boot does not undo it
    assert (
        Decimal(client.get("/organizer/agent", headers=auth(client, "ORG001")).json()["cap_usd"])
        == 200
    )


async def test_162_raising_the_cap_lets_the_organizer_turn_the_agent_on_and_it_stays_on(clean):
    g = gw(clean, cap="10", cap_cache_s=0)
    await set_spent(clean, "10")
    await g.complete(role="classifier", ctx=None, system="s", messages=USER)  # crosses the cap
    assert await g.agent_enabled() is False
    await g.raise_cap(Decimal("60"), by="org-1", reason="semifinal")
    await g.set_agent_enabled(True, by="org-1")
    for _ in range(3):
        await g.complete(role="classifier", ctx=None, system="s", messages=USER)
    assert await g.agent_enabled() is True
    assert await g.cap_usd() == Decimal("60")


def test_162_http_raise_then_enable_flow(client, clean):
    org = auth(client, "ORG001")
    client.post("/organizer/agent", headers=org, json={"enabled": True})
    import asyncio

    asyncio.run(set_spent(psycopg_pool(client), "150"))
    client.post("/organizer/agent", headers=org, json={"enabled": False})
    r = client.post("/organizer/agent", headers=org, json={"enabled": True})
    assert r.status_code == 409 and "Subí el tope" in r.json()["detail"]  # it would trip again
    r = client.post(
        "/organizer/agent/cap", headers=org, json={"cap_usd": 250, "reason": "la final se estira"}
    )
    body = r.json()
    assert r.status_code == 200 and body["cap_usd"] == "250" and body["over_cap"] is False
    assert body["enabled"] is False  # raising the cap does not turn the agent on by itself
    assert client.post("/organizer/agent", headers=org, json={"enabled": True}).status_code == 200
    assert client.get("/organizer/agent", headers=org).json()["enabled"] is True


def psycopg_pool(client):
    return client.app.state.pool


def test_162_ceiling_is_enforced_and_the_cap_only_goes_up(client):
    org = auth(client, "ORG001")
    url = "/organizer/agent/cap"
    r = client.post(url, headers=org, json={"cap_usd": 401, "reason": "demasiado"})
    assert r.status_code == 422 and "400" in r.json()["detail"]
    assert client.get("/organizer/agent", headers=org).json()["cap_usd"] == "150"
    for low in (150, 100):
        r = client.post(url, headers=org, json={"cap_usd": low, "reason": "no sube"})
        assert r.status_code == 422
    assert client.post(url, headers=org, json={"cap_usd": 200}).status_code == 422  # reason needed
    assert client.post(url, headers=org, json={"cap_usd": 200, "reason": " "}).status_code == 422
    assert client.post(url, headers=org, json={"cap_usd": 400, "reason": "tope"}).status_code == 200
    assert client.get("/organizer/agent", headers=org).json()["max_cap_usd"] == "400"


def test_162_ceiling_comes_from_settings(settings, checkpoints_loaded, clean):
    s = settings.model_copy(update={"spend_cap_max_usd": Decimal("180")})
    with TestClient(create_app(s, backend=FakeLLM([]))) as c:
        org = auth(c, "ORG001")
        assert (
            c.post(
                "/organizer/agent/cap", headers=org, json={"cap_usd": 181, "reason": "x y z"}
            ).status_code
            == 422
        )
        assert (
            c.post(
                "/organizer/agent/cap", headers=org, json={"cap_usd": 180, "reason": "x y z"}
            ).status_code
            == 200
        )


def test_162_only_the_organizer_can_raise_it(client):
    for code in ("AAA111", "JURY01", "MENT01"):
        r = client.post(
            "/organizer/agent/cap",
            headers=auth(client, code),
            json={"cap_usd": 200, "reason": "yo"},
        )
        assert r.status_code == 403, code
    assert (
        client.post("/organizer/agent/cap", json={"cap_usd": 200, "reason": "yo"}).status_code
        == 401
    )
    assert client.get("/organizer/agent", headers=auth(client, "ORG001")).json()["cap_usd"] == "150"


async def test_162_raising_the_cap_writes_an_audit_row_with_the_reason(client, clean):
    r = client.post(
        "/organizer/agent/cap",
        headers=auth(client, "ORG001"),
        json={"cap_usd": 200, "reason": "la final se estira"},
    )
    assert r.status_code == 200
    async with clean.connection() as conn:
        row = await (
            await conn.execute(
                "select actor_role, actor_id, input from audit_event"
                " where kind = 'spend_cap_raised' order by id desc limit 1"
            )
        ).fetchone()
    assert row and (row["actor_role"], row["actor_id"]) == ("organizer", "org-1")
    assert row["input"] == {"from": "150", "to": "200", "reason": "la final se estira"}


async def test_162_the_gateway_reads_the_new_cap_within_the_cache_window(clean):
    g = gw(clean, cap="10", cap_cache_s=0.2)
    assert await g.cap_usd() == 10
    async with clean.connection() as conn:
        await conn.execute(
            "insert into app_flag (key, value) values ('spend_cap_usd', '\"30\"')"
            " on conflict (key) do update set value = excluded.value"
        )
    assert await g.cap_usd() == 10  # cached
    import asyncio

    await asyncio.sleep(0.25)
    assert await g.cap_usd() == 30


# ---- warnings ----


async def test_162_status_flags_80_95_and_over(clean):
    g = gw(clean, cap="100", cap_cache_s=0)
    seen = []
    for spent in ("79", "80", "95", "100"):
        await set_spent(clean, spent)
        s = await g.spend_status()
        seen.append((s["warning"], s["critical"], s["over_cap"]))
    assert seen == [
        (False, False, False),
        (True, False, False),
        (True, True, False),
        (True, True, True),
    ]


async def spend_messages(pool):
    async with pool.connection() as conn:
        return await (
            await conn.execute(
                "select id::text, body, level, targets, sent_by_role from staff_message"
                " where sent_by = 'spend_cap' order by created_at"
            )
        ).fetchall()


async def test_162_crossing_95_sends_one_staff_message_to_organizers_only(settings, clean, client):
    g = gw(clean, cap="100", cap_cache_s=0)
    await g.seed_cap()  # a cap of 100 in app_flag (the app boot seeded 150)
    async with clean.connection() as conn:
        await conn.execute("update app_flag set value = '\"100\"' where key = 'spend_cap_usd'")
    before = len(await spend_messages(clean))
    await set_spent(clean, "90")
    await g.complete(role="classifier", ctx=None, system="s", messages=USER)  # 90 + 3 -> 93: no
    assert len(await spend_messages(clean)) == before
    await set_spent(clean, "96")
    for _ in range(3):  # three calls over 95%: still one message
        await g.complete(role="classifier", ctx=None, system="s", messages=USER)
    rows = (await spend_messages(clean))[before:]
    assert len(rows) == 1 and rows[0]["targets"] == ORGANIZERS_ONLY and rows[0]["level"] == "urgent"
    assert "9" in rows[0]["body"] and "Subí el tope" in rows[0]["body"]
    new_id = rows[0]["id"]
    mine = {}
    for code in ("ORG001", "MENT01", "JURY01", "AAA111"):
        got = client.get("/messages", headers=auth(client, code)).json()
        mine[code] = [m for m in got if m["id"] == new_id]
    assert len(mine["ORG001"]) == 1
    assert mine["MENT01"] == [] and mine["JURY01"] == [] and mine["AAA111"] == []
    # a new cap re-arms the warning
    await g.raise_cap(Decimal("110"), by="org-1", reason="otra vez")
    await set_spent(clean, "106")
    await g.complete(role="classifier", ctx=None, system="s", messages=USER)
    assert len(await spend_messages(clean)) == before + 2


# ---- every LLM path with the agent off ----


@pytest.fixture(scope="module")
def night():
    """A database of its own with the market loaded, every LLM switch on, the agent paused."""
    with fresh_db() as s:
        with psycopg.connect(s.database_url, autocommit=True) as conn:
            conn.execute(
                "insert into staff (id, role, code, name) values"
                " ('jury-1','juror','JURY01','Jurado'), ('ment-1','mentor','MENT01','Mentora')"
            )
        s = s.model_copy(
            update={
                "classifier_llm": True,
                "survey_llm": True,
                "influencer_llm": True,
                "case_wording_llm": True,
            }
        )

        def boom(messages):
            raise AssertionError("the model must not be called with the agent off")

        with TestClient(create_app(s, backend=FakeLLM(boom))) as c:
            at(c, 18, "21:00")
            org = launch_auth(c, "ORG001")
            assert (
                c.post("/organizer/agent", headers=org, json={"enabled": False}).status_code == 200
            )
            yield c


def test_162_path_classifier_falls_back_to_keywords(night):
    h = ready(night, "LAA111")
    assert h
    r = night.get(
        "/organizer/teams/la-a/classification?vertical=a", headers=launch_auth(night, "ORG001")
    )
    assert r.status_code == 200, r.text
    assert r.json()["method"] == "keywords" and r.json()["interests"]


def test_162_path_survey_options_fall_back_to_keywords(night):
    h = ready(night, "LAB222")
    body = {
        "wording": "¿Qué te pasa con el inglés?",
        "answer_mode": "multiple",
        "options": ["Es muy caro", "No tengo tiempo", "Me aburre"],
    }
    r = night.post("/surveys", headers=h, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["question_kind"] == "poll"


def test_162_path_influencer_reply_uses_the_template(night):
    h = ready(night, "LAJ101")
    r = night.post(
        "/influencers/approaches",
        headers=h,
        json={"influencer_id": "inf-ingles-sin-vueltas", "approach": "paid_post"},
    )
    assert r.status_code in (200, 201), r.text
    assert r.json()["wording"] and "USD" in r.json()["wording"]
    with psycopg.connect(night.app.state.settings.database_url) as conn:
        by = conn.execute("select wording_by from influencer_approach").fetchall()
    assert by and {b[0] for b in by} == {"template"}


def test_162_path_jury_brief_is_a_200_with_the_note(night):
    r = night.get("/jury/teams/la-a/brief", headers=launch_auth(night, "JURY01"))
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["available"] is False and PAUSED in b["note"] and b["body_md"] == ""
    # the timeline, which needs no model, still answers
    assert (
        night.get("/jury/teams/la-a/timeline", headers=launch_auth(night, "JURY01")).status_code
        == 200
    )


def _events(r):
    return re.findall(r"^event: (\w+)", r.text, flags=re.M)


def test_162_path_jury_qa_streams_the_note_instead_of_failing(night):
    r = night.post(
        "/jury/teams/la-a/ask",
        headers=launch_auth(night, "JURY01"),
        json={"question": "¿qué hicieron?"},
    )
    assert r.status_code == 200 and _events(r) == ["error", "done"]
    data = json.loads(re.search(r"^data: (\{.*\})$", r.text, flags=re.M).group(1))
    assert data["code"] == "agent_disabled" and PAUSED in data["message"]


def test_162_path_market_chat_streams_the_note_and_the_query_still_works(night):
    org = launch_auth(night, "ORG001")
    r = night.post("/organizer/market/chat", headers=org, json={"question": "¿cuántos hay?"})
    assert r.status_code == 200 and _events(r) == ["error", "done"]
    assert PAUSED in r.text.replace("\\u00e1", "á").replace("\\u00f3", "ó")
    assert night.post("/organizer/market/query", headers=org, json={}).status_code == 200


def test_162_gateway_refuses_with_agent_disabled_so_every_path_must_catch_it(night):
    # the contract the fallbacks rely on: the gateway raises AgentDisabled before any model call
    import asyncio

    async def go():
        with pytest.raises(AgentDisabled):
            await night.app.state.gateway.complete(
                role="classifier", ctx=None, system="s", messages=USER
            )

    asyncio.run(go())


@pytest.fixture
def cases_client(settings, checkpoints_loaded, clean, tmp_path):
    s = settings.model_copy(
        update={
            "cases_path": str(CASES),
            "upload_dir": str(tmp_path / "uploads"),
            "case_wording_llm": True,
        }
    )
    with TestClient(create_app(s, backend=FakeLLM(lambda m: text_reply("{}")))) as c:
        c.app.state.clock = lambda: NIGHT
        yield c


async def test_162_path_case_wording_and_case_assessor_with_the_agent_off(cases_client, clean):
    c = cases_client
    org = auth(c, "ORG001")
    async with clean.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('cg-a','G16201','Cap A')"
            " on conflict do nothing"
        )
    c.post("/organizer/agent", headers=org, json={"enabled": False})
    h, res = await resolved_case(c, clean, "cg-a", "G16201")
    # case wording: the deterministic narrative, 200
    r = c.get("/cases", headers=h)
    assert r.status_code == 200 and r.json() and all(i["narrative"] for i in r.json())
    # case assessor: jury only, "no disponible, decidí con la evidencia"
    for code in ("JURY01", "ORG001"):
        r = c.get(f"/jury/case-resolutions/{res['id']}/assessment", headers=auth(c, code))
        assert r.status_code == 200
        assert r.json()["available"] is False and "decidí con la evidencia" in r.json()["note"]
    assert c.get(f"/jury/case-resolutions/{res['id']}/assessment", headers=h).status_code == 403
    c.post("/organizer/agent", headers=org, json={"enabled": True})


async def test_162_path_assessor_is_skipped_and_the_submission_still_lands(
    settings, checkpoints_loaded, clean
):
    from tests.test_submissions import BEFORE_CP1, CP1

    s = settings.model_copy(update={})
    with TestClient(create_app(s, backend=FakeLLM(lambda m: text_reply("{}")))) as c:
        c.app.state.clock = lambda: BEFORE_CP1
        org = auth(c, "ORG001")
        c.post("/organizer/agent", headers=org, json={"enabled": False})
        r = c.post("/submissions", headers=auth(c, "BBB222"), json=CP1)
        assert r.status_code in (200, 201), r.text
        got = c.get("/jury/teams/team-b/submissions", headers=auth(c, "JURY01"))
        assert got.status_code == 200
        assert all(x["assessment"] is None for x in got.json())
        c.post("/organizer/agent", headers=org, json={"enabled": True})
