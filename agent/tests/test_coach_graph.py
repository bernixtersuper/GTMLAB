"""Coach graph with a scripted fake model (design §4, §9 seam 2)."""

from datetime import UTC, datetime

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from gtmlab_agent.coach.graph import CoachDeps, build_coach_graph, run_turn
from gtmlab_agent.coach.tools import TOOLS
from gtmlab_agent.context import Ctx
from gtmlab_agent.llm.fake import FakeLLM, text_reply, tool_reply
from gtmlab_agent.llm.gateway import Gateway

TEAM = Ctx(role="team", team_id="team-a", actor_id="team-a")
TEAM_C = Ctx(role="team", team_id="team-c", actor_id="team-c")
EVENT_START = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)  # 20:00 in Buenos Aires


@pytest.fixture
async def deps_for(pool, checkpoints_loaded):
    async with pool.connection() as conn:
        await conn.execute("update app_flag set value = 'true' where key = 'agent_enabled'")

    def make(script, now=EVENT_START, ctx=TEAM):
        fake = FakeLLM(script)
        gw = Gateway(pool, fake, spend_cap_usd=__import__("decimal").Decimal("1000"))
        return CoachDeps(ctx=ctx, pool=pool, gateway=gw, now=lambda: now), fake

    return make


async def collect(graph, deps, message, thread="team:team-a"):
    events = [e async for e in run_turn(graph, deps, thread_id=thread, message=message)]
    return events


async def test_fr01_reply_streams_and_thread_persists(deps_for):
    graph = build_coach_graph(InMemorySaver())
    deps, _ = deps_for([text_reply("¿Qué evidencia tenés?"), text_reply("Bien, seguí.")])
    events = await collect(graph, deps, "hola")
    assert "".join(e["data"] for e in events if e["event"] == "token") == "¿Qué evidencia tenés?"
    assert events[-1]["event"] == "done"
    await collect(graph, deps, "tengo una encuesta")
    state = await graph.aget_state({"configurable": {"thread_id": "team:team-a"}})
    assert [m["role"] for m in state.values["messages"]] == ["user", "assistant"] * 2


async def test_fr06_list_checkpoints_tool_returns_defs_and_team_status(deps_for):
    graph = build_coach_graph(InMemorySaver())
    deps, fake = deps_for(
        [tool_reply("list_checkpoints", {}), text_reply("Tenés el CP1 a las 22:30.")]
    )
    events = await collect(graph, deps, "¿qué tengo que entregar?", thread="team:t2")
    assert [e["event"] for e in events if e["event"].startswith("tool")] == [
        "tool_start",
        "tool_end",
    ]
    tool_result = fake.calls[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "toolu_1"
    assert "cp1" in tool_result["content"] and "pendiente" in tool_result["content"]


async def test_fr03_no_launch_tool_is_registered():
    assert not any(
        "launch" in t.schema["name"] and "run" in t.schema["name"] for t in TOOLS.values()
    )


async def test_fr01_context_block_is_outside_cached_prefix(deps_for):
    graph = build_coach_graph(InMemorySaver())
    deps, fake = deps_for([text_reply("ok")])
    await collect(graph, deps, "hola", thread="team:t3")
    system = fake.calls[0]["system"]
    assert "cache_control" in system[0] and "cache_control" not in system[-1]
    assert "Checkpoint 1" in system[-1]["text"]  # dynamic team context


async def test_fr08_reminder_injected_within_30_minutes_of_deadline(deps_for):
    t_minus_20 = datetime(2026, 12, 19, 1, 10, tzinfo=UTC)  # 22:10 ART, CP1 due 22:30
    graph = build_coach_graph(InMemorySaver())
    # team-c never submits anything in the suite, so CP1 is still pending regardless of test order
    deps, fake = deps_for([text_reply("ok")], now=t_minus_20, ctx=TEAM_C)
    await collect(graph, deps, "hola", thread="team:t-remind")
    dynamic = fake.calls[0]["system"][-1]["text"]
    assert "RECORDATORIO" in dynamic and "Checkpoint 1" in dynamic and "20 min" in dynamic


async def test_fr08_no_reminder_when_far_from_deadline_or_already_submitted(deps_for):
    graph = build_coach_graph(InMemorySaver())
    deps, fake = deps_for([text_reply("ok")])  # 20:00 ART: 150 min to CP1
    await collect(graph, deps, "hola", thread="team:t-noremind")
    assert "RECORDATORIO" not in fake.calls[0]["system"][-1]["text"]
