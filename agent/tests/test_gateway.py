"""LLM gateway (design §7, NFR-07, NFR-01, ADR-0007). Seam: gateway + fake backend + real Postgres."""

from decimal import Decimal

import pytest

from gtmlab_agent.context import Ctx
from gtmlab_agent.llm.fake import FakeLLM, text_reply
from gtmlab_agent.llm.gateway import AgentDisabled, Gateway, PromptTooLarge

TEAM = Ctx(role="team", team_id="team-a", actor_id="team-a")
USER = [{"role": "user", "content": "hola"}]


@pytest.fixture
async def fresh(pool):
    async with pool.connection() as conn:
        await conn.execute("delete from llm_call")
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")
    return pool


def gw(pool, fake, cap=Decimal("20")):
    return Gateway(pool, fake, spend_cap_usd=cap)


async def total_usd(pool):
    async with pool.connection() as conn:
        return (
            await (await conn.execute("select coalesce(sum(usd),0) s from llm_call")).fetchone()
        )["s"]


async def test_nfr07_every_call_logged_with_usd(fresh):
    fake = FakeLLM([text_reply("¡Hola!", input_tokens=1000, output_tokens=200, cache_read=10_000)])
    await gw(fresh, fake).complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)
    # Haiku 5.5 global profile: 0.10 in, 0.50 out, 0.01 cache read per MTok (ADR-0009)
    assert await total_usd(fresh) == Decimal("0.000300")


async def test_nfr07_role_picks_model_and_effort(fresh):
    fake = FakeLLM([text_reply("a"), text_reply("b")])
    g = gw(fresh, fake)
    await g.complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)
    await g.complete(role="assessor", ctx=None, system="s", messages=USER)
    assert [(c["model"], c["effort"]) for c in fake.calls] == [
        ("global.anthropic.claude-haiku-5-5", "low"),
        ("global.anthropic.claude-sonnet-5-5", "medium"),
    ]


async def test_nfr07_kill_switch_trips_at_cap(fresh):
    g = gw(
        fresh,
        FakeLLM([text_reply("x", input_tokens=1_000_000, output_tokens=0)] * 3),
        cap=Decimal("0.20"),
    )
    await g.complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)  # 0.10
    await g.complete(
        role="jury_qa", ctx=TEAM, system="s", messages=USER
    )  # 0.20 >= cap: trips after
    with pytest.raises(AgentDisabled):
        await g.complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)
    assert await g.agent_enabled() is False


async def test_nfr01_switch_off_means_no_backend_call(fresh):
    fake = FakeLLM([text_reply("x")])
    g = gw(fresh, fake)
    await g.set_agent_enabled(False, by="org-1")
    with pytest.raises(AgentDisabled):
        await g.complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)
    assert fake.calls == []


async def test_refusal_becomes_fixed_spanish_message(fresh):
    fake = FakeLLM(
        [
            {
                "content": [],
                "stop_reason": "refusal",
                "usage": {"input_tokens": 10, "output_tokens": 0},
            }
        ]
    )
    out = await gw(fresh, fake).complete(role="jury_qa", ctx=TEAM, system="s", messages=USER)
    assert out.stop_reason == "refusal"
    assert "no puedo ayudarte con eso" in out.text.lower()


async def test_nfr07_oversized_prompt_rejected_before_call(fresh):
    fake = FakeLLM([text_reply("x")])
    huge = [{"role": "user", "content": "palabra " * 400_000}]
    with pytest.raises(PromptTooLarge):
        await gw(fresh, fake).complete(role="jury_qa", ctx=TEAM, system="s", messages=huge)
    assert fake.calls == []


async def test_streaming_deltas_reach_callback(fresh):
    seen: list[str] = []
    fake = FakeLLM([text_reply("Hola equipo")])
    out = await gw(fresh, fake).complete(
        role="jury_qa", ctx=TEAM, system="s", messages=USER, on_delta=seen.append
    )
    assert "".join(seen) == out.text == "Hola equipo"


async def test_llm_call_role_check_accepts_every_gateway_role(pool):
    """Each migration that rewrites `llm_call_role_check` must keep earlier roles: after all
    migrations, every role in ROLES is a valid `llm_call.role`."""
    from gtmlab_agent.llm.gateway import ROLES

    async with pool.connection() as conn:
        for role in ROLES:
            async with conn.transaction(force_rollback=True):
                await conn.execute(
                    "insert into llm_call (role, model, input_tokens, output_tokens, usd)"
                    " values (%s, 'm', 0, 0, 0)",
                    (role,),
                )
