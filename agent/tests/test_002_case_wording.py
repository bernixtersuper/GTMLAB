"""Spec 002 FR-07: optional LLM wording pass over case narratives. Fake LLM only."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.cases import wording
from gtmlab_agent.evals import graders
from gtmlab_agent.llm.fake import FakeLLM, text_reply

CASES = Path(__file__).parents[2] / "config" / "cases.yaml"
NIGHT = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
ORIGINAL = (
    "En el lanzamiento 2, CABA convirtió al 3% y GBA Sur al 0,44%. "
    "Necesitás entender qué cambia entre las dos zonas."
)
KEEP = ["CABA", "GBA Sur"]
GOOD = (
    "Mirá: en el lanzamiento 2, CABA convirtió al 3% y GBA Sur apenas al 0,44%. "
    "Te toca entender qué cambia entre las dos zonas."
)


@pytest.fixture(autouse=True)
def _reset_failed() -> Iterator[None]:
    wording._FAILED.clear()
    yield
    wording._FAILED.clear()


def test_check_accepts_a_faithful_rewrite():
    assert wording.check(ORIGINAL, GOOD, KEEP) == GOOD


@pytest.mark.parametrize(
    "bad",
    [
        GOOD.replace("0,44%", "0,5%"),  # changed number
        GOOD.replace(" 2,", ","),  # dropped number
        GOOD + " Son 12 días.",  # added number
        GOOD.replace("GBA Sur", "el sur"),  # lost name
        GOOD + " {zone_low}",  # placeholder
        GOOD * 3,  # far too long
        "  ",
    ],
)
def test_check_rejects_unfaithful_rewrites(bad):
    with pytest.raises(wording.WordingError):
        wording.check(ORIGINAL, bad, KEEP)


async def test_reword_caches_by_input_hash_and_calls_the_model_once(pool, settings):
    from gtmlab_agent.llm.gateway import Gateway

    fake = FakeLLM([text_reply(GOOD)])
    gw = Gateway(pool, fake, spend_cap_usd=settings.spend_cap_usd)
    text = ORIGINAL + " Uno."
    first = await wording.reword(pool, gw, text, KEEP)
    second = await wording.reword(pool, gw, text, KEEP)
    assert first[1] == second[1] == "llm"
    assert first[0] == second[0]
    assert len(fake.calls) == 1
    assert fake.calls[0]["model"] == wording.ROLES["case_wording"].model


async def test_reword_falls_back_when_numbers_change_and_does_not_cache(pool, settings):
    from gtmlab_agent.llm.gateway import Gateway

    fake = FakeLLM([text_reply(GOOD.replace("0,44%", "4%"))])
    gw = Gateway(pool, fake, spend_cap_usd=settings.spend_cap_usd)
    text = ORIGINAL + " Dos."
    assert await wording.reword(pool, gw, text, KEEP) == (text, "template")
    # the failure is remembered in-process: no second paid call on the next poll
    assert await wording.reword(pool, gw, text, KEEP) == (text, "template")
    assert len(fake.calls) == 1
    async with pool.connection() as conn:
        row = await (
            await conn.execute(
                "select count(*) as n from case_wording where input_hash = %s",
                (wording.input_hash(text),),
            )
        ).fetchone()
    assert row["n"] == 0


async def test_reword_falls_back_when_the_backend_raises(pool, settings):
    from gtmlab_agent.llm.gateway import Gateway

    def boom(messages: list[Any]) -> Any:
        raise RuntimeError("bedrock down")

    gw = Gateway(pool, FakeLLM(boom), spend_cap_usd=settings.spend_cap_usd)
    text = ORIGINAL + " Tres."
    assert await wording.reword(pool, gw, text, KEEP) == (text, "template")


async def test_reword_cache_only_never_calls_the_model(pool, settings):
    from gtmlab_agent.llm.gateway import Gateway

    fake = FakeLLM([text_reply(GOOD)])
    gw = Gateway(pool, fake, spend_cap_usd=settings.spend_cap_usd)
    text = ORIGINAL + " Cuatro."
    assert await wording.reword(pool, gw, text, KEEP, cache_only=True) == (text, "template")
    assert fake.calls == []


async def test_reword_respects_the_kill_switch(pool, settings):
    from gtmlab_agent.llm.gateway import Gateway

    fake = FakeLLM([text_reply(GOOD)])
    gw = Gateway(pool, fake, spend_cap_usd=settings.spend_cap_usd)
    await gw.set_agent_enabled(False, by="test")
    try:
        text = ORIGINAL + " Cinco."
        assert await wording.reword(pool, gw, text, KEEP) == (text, "template")
        assert fake.calls == []
        assert wording.input_hash(text) not in wording._FAILED
    finally:
        await gw.set_agent_enabled(True, by="test")


def test_grader_flags_changed_numbers_and_tu_forms():
    case = {"narrative": ORIGINAL, "keep": KEEP}
    assert graders.wording_expect(GOOD, case) == []
    assert graders.wording_expect(GOOD.replace("0,44", "0,45"), case)
    assert graders.wording_expect(GOOD + " Tú puedes.", case)
    assert graders.wording_expect(GOOD + " Sí — claro.", case)


ZONES = [
    {"zone": "CABA", "reached": 1200, "buyers": 36, "conversion": 3.0},
    {"zone": "GBA Sur", "reached": 900, "buyers": 4, "conversion": 0.44},
]


@pytest.fixture(scope="module")
async def team(pool):
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('cw-a','W2A001','Wording A')"
            " on conflict do nothing"
        )
    return pool


def make_client(settings, tmp_path, backend, *, on):
    s = settings.model_copy(
        update={
            "cases_path": str(CASES),
            "upload_dir": str(tmp_path / "uploads"),
            "case_wording_llm": on,
        }
    )
    c = TestClient(create_app(s, backend=backend))
    c.__enter__()
    c.app.state.clock = lambda: NIGHT
    return c


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


async def fire_zone_case(c, pool):
    h = auth(c, "W2A001")
    c.post(
        "/form",
        headers=h,
        json={"fields": {"name": "Pilates Ya", "price_usd": 12, "zones": ["CABA", "GBA Sur"]}},
    )
    traction = {
        "reach": 2100,
        "buyers": 40,
        "conversion": 1.9,
        "cac": 50,
        "revenue_usd": 400,
        "by_zone": ZONES,
    }
    async with pool.connection() as conn:
        await conn.execute(
            "insert into launch (team_id, launch_no, form_version, budget_usd, traction)"
            " values ('cw-a', 1, 1, 2000, %s) on conflict do nothing",
            (json.dumps(traction),),
        )
    return h


def zone_case(c, h):
    return next(x for x in c.get("/cases", headers=h).json() if x["case_id"] == "zona-fria")


async def test_off_by_default_the_model_is_never_called(settings, team, tmp_path):
    fake = FakeLLM([])
    assert settings.case_wording_llm is False
    c = make_client(settings, tmp_path, fake, on=False)
    try:
        h = await fire_zone_case(c, team)
        case = zone_case(c, h)
        assert case["narrative_source"] == "template"
        assert fake.calls == []
    finally:
        c.__exit__(None, None, None)


def narrative_of(messages: list[Any]) -> str:
    text = messages[-1]["content"][0]["text"]
    return text.removeprefix("<narrative>\n").removesuffix("\n</narrative>")


async def deterministic(settings, team, tmp_path) -> dict[str, str]:
    c = make_client(settings, tmp_path, FakeLLM([]), on=False)
    try:
        h = await fire_zone_case(c, team)
        return {x["case_id"]: x["narrative"] for x in c.get("/cases", headers=h).json()}
    finally:
        c.__exit__(None, None, None)


async def test_on_keeps_numbers_verbatim_caches_and_staff_see_the_same_text(
    settings, team, tmp_path
):
    det = (await deterministic(settings, team, tmp_path))["zona-fria"]
    fake = FakeLLM(lambda m: text_reply("Che, mirá lo que pasó. " + narrative_of(m)))
    c = make_client(settings, tmp_path, fake, on=True)
    try:
        h = auth(c, "W2A001")
        first = zone_case(c, h)
        calls = len(fake.calls)
        assert calls >= 1
        second = zone_case(c, h)
        assert len(fake.calls) == calls  # cached by input hash
        assert first["narrative_source"] == "llm"
        assert first["narrative"] == second["narrative"] == "Che, mirá lo que pasó. " + det
        assert wording.numbers(first["narrative"]) == wording.numbers(det)
        # outcomes come from the engine, not the model
        assert first["trigger_values"]["zone_low"] == "GBA Sur"
        jury = c.get("/jury/teams/cw-a/company", headers=auth(c, "JURY01")).json()
        j = next(x for x in jury["cases"] if x["case_id"] == "zona-fria")
        assert j["narrative"] == first["narrative"] and j["narrative_source"] == "llm"
        assert len(fake.calls) == calls  # staff reads never call the model
    finally:
        c.__exit__(None, None, None)


async def test_on_but_model_changes_a_number_shows_the_deterministic_text(
    settings, team, tmp_path, monkeypatch
):
    real_hash = wording.input_hash  # fresh cache keys: the previous test cached these narratives
    monkeypatch.setattr(wording, "input_hash", lambda t: "bad-" + real_hash(t))
    det = await deterministic(settings, team, tmp_path)
    wording._FAILED.clear()
    # every case gets a different text for 0,44 and an invented number: all must be rejected
    fake = FakeLLM(lambda m: text_reply(narrative_of(m).replace("0,44", "0,5") + " Son 99."))
    c = make_client(settings, tmp_path, fake, on=True)
    try:
        h = auth(c, "W2A001")
        got = {x["case_id"]: x for x in c.get("/cases", headers=h).json()}
        assert fake.calls
        assert all(x["narrative_source"] == "template" for x in got.values())
        assert {k: v["narrative"] for k, v in got.items()} == det
    finally:
        c.__exit__(None, None, None)
