"""#183: a throttled Bedrock call is retried with backoff, and a missing case assessment recovers.

Seam: gateway + fake backend (FakeThrottle is the 429 Bedrock answers at its quota, #182) + real
Postgres. Sleeps are recorded instead of waited.
"""

import asyncio
import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.cases import assessor
from gtmlab_agent.llm.fake import FakeLLM, FakeThrottle, text_reply
from gtmlab_agent.llm.gateway import (
    BACKGROUND,
    INTERACTIVE,
    ROLES,
    WAITING,
    AgentDisabled,
    Gateway,
    RetryPolicy,
    is_throttle,
)
from gtmlab_agent.llm.types import LLMResult
from tests.test_002_case_assessment import GOOD
from tests.test_002_case_rulings import CASES, NIGHT, auth, resolved_case

USER = [{"role": "user", "content": "hola"}]


@pytest.fixture
async def fresh(pool):
    async with pool.connection() as conn:
        await conn.execute("delete from llm_call")
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
    return pool


def gw(pool, backend):
    slept: list[float] = []

    async def sleep(s: float) -> None:
        slept.append(s)

    return Gateway(pool, backend, spend_cap_usd=Decimal("20"), sleep=sleep), slept


async def rows(pool, role):
    async with pool.connection() as conn:
        r = await (
            await conn.execute(
                "select count(*) n, coalesce(sum(usd), 0) usd from llm_call where role = %s",
                (role,),
            )
        ).fetchone()
    return r["n"], r["usd"]


def test_183_background_roles_wait_out_the_quota_and_streams_retry_once():
    assert ROLES["assessor"].retry == BACKGROUND
    assert ROLES["jury_qa"].retry == INTERACTIVE and ROLES["market_chat"].retry == INTERACTIVE
    for role in ("brief", "classifier", "case_wording", "influencer", "survey_options"):
        assert ROLES[role].retry == WAITING, role
    # a background call sleeps 50-100 s in all: more than Bedrock's one-minute quota window
    lo = sum(BACKGROUND.delay(n, rand=lambda: 0.0) for n in range(BACKGROUND.retries))
    hi = sum(BACKGROUND.delay(n, rand=lambda: 1.0) for n in range(BACKGROUND.retries))
    assert 45 <= lo and hi <= 100
    # a person waiting behind a request sleeps at most ~6 s; a stream at most 1 s
    assert sum(WAITING.delay(n, rand=lambda: 1.0) for n in range(WAITING.retries)) <= 6
    assert sum(INTERACTIVE.delay(n, rand=lambda: 1.0) for n in range(INTERACTIVE.retries)) <= 1


def test_183_backoff_grows_exponentially_with_jitter_and_a_cap():
    p = RetryPolicy(retries=5, base_s=4.0, cap_s=40.0)
    assert [p.delay(n, rand=lambda: 1.0) for n in range(5)] == [4, 8, 16, 32, 40]
    assert [p.delay(n, rand=lambda: 0.0) for n in range(5)] == [2, 4, 8, 16, 20]


def test_183_throttling_is_recognised_by_status_or_stream_error_frame():
    class Status(Exception):
        def __init__(self, code, body=None):
            self.status_code, self.body = code, body

    assert is_throttle(FakeThrottle())
    assert is_throttle(Status(503)) and is_throttle(Status(529))
    # Bedrock's stream error frame arrives with the stream's status, 200
    frame = {"type": "error", "error": {"type": "throttlingException", "message": "Too many"}}
    assert is_throttle(Status(200, frame))
    assert not is_throttle(Status(400)) and not is_throttle(ValueError("x"))


async def test_183_throttled_assessor_call_is_retried_and_logged_once(fresh):
    fake = FakeLLM([FakeThrottle(), FakeThrottle(), text_reply("ok", input_tokens=1000)])
    g, slept = gw(fresh, fake)
    out = await g.complete(role="assessor", ctx=None, system="s", messages=USER)
    assert out.text == "ok" and len(fake.calls) == 3 and len(slept) == 2
    assert 2 <= slept[0] <= 4 and 4 <= slept[1] <= 8  # exponential, jittered
    n, usd = await rows(fresh, "assessor")
    assert n == 1 and usd == out.usd  # one llm_call row per answered call, spend counted once


async def test_183_background_retries_are_bounded(fresh):
    fake = FakeLLM([FakeThrottle()] * (BACKGROUND.retries + 2))
    g, slept = gw(fresh, fake)
    with pytest.raises(FakeThrottle):
        await g.complete(role="assessor", ctx=None, system="s", messages=USER)
    assert len(fake.calls) == BACKGROUND.retries + 1 and len(slept) == BACKGROUND.retries
    assert (await rows(fresh, "assessor"))[0] == 0


async def test_183_interactive_stream_gets_one_short_retry(fresh):
    fake = FakeLLM([FakeThrottle(), FakeThrottle(), text_reply("tarde")])
    g, slept = gw(fresh, fake)
    seen: list[str] = []
    with pytest.raises(FakeThrottle):
        await g.complete(role="jury_qa", ctx=None, system="s", messages=USER, on_delta=seen.append)
    assert len(fake.calls) == 2 and len(slept) == 1 and slept[0] <= 1.0 and seen == []


async def test_183_no_retry_once_a_token_reached_the_user(fresh):
    class MidStream:
        calls = 0

        async def create(self, *, on_delta, **kw) -> LLMResult:
            self.calls += 1
            on_delta("Hola ")
            raise FakeThrottle()

    backend = MidStream()
    g, slept = gw(fresh, backend)
    seen: list[str] = []
    with pytest.raises(FakeThrottle):
        await g.complete(role="jury_qa", ctx=None, system="s", messages=USER, on_delta=seen.append)
    assert backend.calls == 1 and slept == [] and seen == ["Hola "]


async def test_183_other_errors_are_not_retried(fresh):
    fake = FakeLLM([ValueError("bad request"), text_reply("x")])
    g, slept = gw(fresh, fake)
    with pytest.raises(ValueError):
        await g.complete(role="assessor", ctx=None, system="s", messages=USER)
    assert len(fake.calls) == 1 and slept == []


async def test_183_kill_switch_during_backoff_stops_the_retries(fresh):
    fake = FakeLLM([FakeThrottle(), text_reply("x")])
    g, _ = gw(fresh, fake)

    async def organizer_pauses(_: float) -> None:
        await g.set_agent_enabled(False, by="org-1")

    g.sleep = organizer_pauses
    with pytest.raises(AgentDisabled):
        await g.complete(role="assessor", ctx=None, system="s", messages=USER)
    assert len(fake.calls) == 1
    assert (await rows(fresh, "assessor"))[0] == 0


# ---- missing case assessments recover (FR-09) ----


@pytest.fixture(scope="module")
async def teams(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('zz-cuota','ZZC001','Zona cuota')"
            " on conflict do nothing"
        )
    return pool


@pytest.fixture
def quota(settings, teams, tmp_path, monkeypatch):
    """The app with a backend that answers 429 while `state['out']` is true."""
    monkeypatch.setattr(assessor, "BACKFILL_COOLDOWN_S", 0.0)
    state = {"out": True, "calls": 0}

    def script(messages):
        state["calls"] += 1
        return FakeThrottle() if state["out"] else text_reply(json.dumps(GOOD))

    s = settings.model_copy(
        update={"cases_path": str(CASES), "upload_dir": str(tmp_path / "uploads")}
    )
    c = TestClient(create_app(s, backend=FakeLLM(script)))
    c.__enter__()
    c.app.state.clock = lambda: NIGHT

    async def no_wait(_: float) -> None:
        return None

    c.app.state.gateway.sleep = no_wait
    c.post("/organizer/agent", headers=auth(c, "ORG001"), json={"enabled": True})
    yield c, state
    c.__exit__(None, None, None)


async def test_183_missing_case_assessment_is_assessed_again_when_a_juror_reads_it(quota, teams):
    c, state = quota
    _, res = await resolved_case(c, teams, "zz-cuota", "ZZC001")
    url = f"/jury/case-resolutions/{res['id']}/assessment"
    # the quota stayed exhausted through every retry: no assessment, nothing billed
    assert state["calls"] == BACKGROUND.retries + 1
    async with teams.connection() as conn:
        n = await (
            await conn.execute(
                "select count(*) n from case_assessment where resolution_id = %s", (res["id"],)
            )
        ).fetchone()
    assert n["n"] == 0

    state["out"], state["calls"] = False, 0
    jury = auth(c, "JURY01")
    first = c.get(url, headers=jury).json()
    assert first == {"available": False, "note": assessor_note()}
    got = first
    for _ in range(50):  # the backfill runs in the background
        got = c.get(url, headers=jury).json()
        if got and got.get("strengths"):
            break
        await asyncio.sleep(0.05)
    assert got["strengths"] == GOOD["strengths"]
    assert state["calls"] == 1  # concurrent reads started one assessment, not one each
    assert c.get(url, headers=jury).json()["strengths"] == GOOD["strengths"]
    assert state["calls"] == 1  # found: nothing more to do


def assessor_note() -> str:
    from gtmlab_agent.routers.company import CASE_ASSESSMENT_PENDING

    return CASE_ASSESSMENT_PENDING


def test_183_unknown_resolution_starts_nothing(quota):
    c, state = quota
    state["out"] = False
    bogus = "00000000-0000-0000-0000-000000000000"
    r = c.get(f"/jury/case-resolutions/{bogus}/assessment", headers=auth(c, "JURY01"))
    assert r.status_code == 200 and r.json() is None and state["calls"] == 0


async def test_183_backfill_starts_one_assessment_per_resolution(pool):
    fake = FakeLLM([])
    g = Gateway(pool, fake, spend_cap_usd=Decimal("20"))
    rid = "11111111-1111-1111-1111-111111111111"  # no such row: the model is never called
    assert assessor.backfill(pool, g, rid) is True
    assert assessor.backfill(pool, g, rid) is True  # already running: no second task
    assert assessor.assessing(rid) and len(assessor._tasks) == 1
    await asyncio.gather(*assessor._tasks)
    assert not assessor.assessing(rid) and fake.calls == []
    assert assessor.backfill(pool, g, rid) is False  # tried just now: cooldown


async def test_183_sweep_assesses_resolutions_left_without_one(quota, teams):
    c, state = quota
    _, res = await resolved_case(c, teams, "zz-cuota", "ZZC001")  # throttled to the end
    state["out"], state["calls"] = False, 0
    pool, g = c.app.state.pool, c.app.state.gateway
    started = await assessor.sweep_once(pool, g, batch=50)
    assert started >= 1
    await asyncio.gather(*assessor._tasks)
    async with pool.connection() as conn:
        n = await (
            await conn.execute(
                "select count(*) n from case_assessment where resolution_id = %s", (res["id"],)
            )
        ).fetchone()
    assert n["n"] == 1
    # paused agent: the sweep starts nothing
    await g.set_agent_enabled(False, by="org-1")
    assert await assessor.sweep_once(pool, g) == 0


async def test_183_sweep_assesses_checkpoint_submissions_left_without_one(pool, checkpoints_loaded):
    from tests.test_assessor import GOOD as SUBMISSION_GOOD
    from tests.test_assessor import submit

    async with pool.connection() as conn:
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
    sub = await submit(pool)  # its background assessment never ran (restart, quota)

    def script(messages):
        prompt = messages[0]["content"][0]["text"]
        return text_reply(json.dumps(SUBMISSION_GOOD if "Checkpoint:" in prompt else GOOD))

    g = Gateway(pool, FakeLLM(script), spend_cap_usd=Decimal(1000))
    await assessor.sweep_once(pool, g, batch=100)
    await asyncio.gather(*assessor._tasks)
    async with pool.connection() as conn:
        n = await (
            await conn.execute(
                "select count(*) n from assessment where submission_id = %s", (sub["id"],)
            )
        ).fetchone()
    assert n["n"] == 1
    await assessor.assess_submission_once(pool, g, sub["id"])  # already assessed: no second row
    async with pool.connection() as conn:
        n = await (
            await conn.execute(
                "select count(*) n from assessment where submission_id = %s", (sub["id"],)
            )
        ).fetchone()
    assert n["n"] == 1


async def test_183_an_assessment_that_always_fails_is_tried_three_times_then_skipped(
    quota, teams, monkeypatch
):
    c, state = quota
    _, res = await resolved_case(c, teams, "zz-cuota", "ZZC001")
    rid = res["id"]
    # count from a clean slate for this resolution, then fail every call for good (not a 429)
    assessor._attempts.pop(rid, None)
    backend = FakeLLM(lambda m: ValueError("invalid request"))
    g = Gateway(c.app.state.pool, backend, spend_cap_usd=Decimal(1000))
    pool = c.app.state.pool
    tried: list[str] = []
    real = assessor.assess_resolution

    async def counted(pool, gateway, resolution_id):
        tried.append(resolution_id)
        return await real(pool, gateway, resolution_id)

    monkeypatch.setattr(assessor, "assess_resolution", counted)
    assert await assessor.assess_once(pool, g, rid) is None  # the submit-time try
    for _ in range(5):
        assessor._last_try.pop(rid, None)  # no cooldown: only the cap stops it
        if assessor.backfill(pool, g, rid):
            await asyncio.gather(*assessor._tasks)
        await assessor.sweep_once(pool, g, batch=100)
        await asyncio.gather(*assessor._tasks)
    # one backend call per try (a non-throttle error is not retried): exactly 3 for this one
    assert tried.count(rid) == 3
    assert sum(1 for k in backend.calls if "Caso:" in str(k["messages"])) == len(tried)
    # the sweep never offers it again, and the juror read answers the plain "no suggestion"
    async with assessor.scoped_tx(pool, assessor.SYSTEM_CTX) as conn:
        rows = await (await conn.execute(assessor.UNASSESSED, ([rid], []))).fetchall()
    assert rid not in {r["id"] for r in rows}
    c.app.state.gateway = g
    assert (
        c.get(f"/jury/case-resolutions/{rid}/assessment", headers=auth(c, "JURY01")).json() is None
    )
