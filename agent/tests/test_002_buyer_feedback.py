"""Spec 002 FR-25: buyer feedback after a launch. Same launch, same feedback; every complaint maps
to an engine reason code; the optional LLM wording is off unless the backend is real."""

import asyncio
import json
import re
from pathlib import Path

import pytest
import yaml

from gtmlab_agent import feedback_wording as fw
from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine import feedback as fb
from gtmlab_agent.engine import launch as ln
from gtmlab_agent.engine.affinity import parse_affinity_config
from gtmlab_agent.engine.market import generate
from gtmlab_agent.engine.types import ClassifiedForm

MARKET = Path(__file__).parents[2] / "config" / "market.yaml"
BANNED = re.compile(r"[·\u2013\u2014]|--")


@pytest.fixture(scope="module")
def run():
    market = market_config.load(MARKET)
    personas = generate(market)
    aff = parse_affinity_config(yaml.safe_load(MARKET.read_text(encoding="utf-8")))
    chan = ch.load(MARKET, market)

    def _run(price=8.0, budget=None, pricing_model="suscripción mensual", **kw):
        cf = ClassifiedForm(
            vertical="a",
            interests=frozenset({"idiomas"}),
            target_age_min=18,
            target_age_max=34,
            nse=frozenset(),
            innovation="high",
            market="b2c",
            price_usd=price,
            pricing_model=pricing_model,
            zones=frozenset({"CABA", "GBA Norte", "GBA Sur", "GBA Oeste"}),
            input_hash="canvas-1",
        )
        b = budget or ch.Budget(
            instagram_usd=400,
            tiktok_usd=150,
            influencers=(ch.InfluencerBuy("inf-ingles-sin-vueltas"),),
            events=(ch.EventBuy("evt-feria-caba"),),
        )
        args = {"team_id": "t-alfa", "launch_no": 1, **kw}
        return ln.run_launch(
            personas, cf, b, market_cfg=market, affinity_cfg=aff, channel_cfg=chan, **args
        ).traction

    return _run


def test_002_fr25_same_launch_same_feedback(run):
    a, b = run()["feedback"], run()["feedback"]
    assert json.dumps(a) == json.dumps(b)
    assert json.dumps(run(launch_no=2)["feedback"]) != json.dumps(a)


def test_002_fr25_three_to_six_items_each_with_an_engine_code(run):
    for price in (8.0, 60.0, 400.0):
        t = run(price=price)
        items = t["feedback"]
        assert fb.MIN_ITEMS <= len(items) <= fb.MAX_ITEMS
        engine_codes = {r["code"] for r in t["reasons"]}
        for i in items:
            assert i["code"] in engine_codes | {fb.BOUGHT}
            assert (i["kind"] == "buyer") == (i["code"] == fb.BOUGHT)
            assert i["text_es"] and not BANNED.search(i["text_es"])


def test_002_fr25_buyers_appear_only_if_someone_bought(run):
    t = run()
    assert t["buyers"] > 0
    assert any(i["kind"] == "buyer" for i in t["feedback"])
    nobody = run(budget=ch.Budget())
    assert nobody["buyers"] == 0
    assert all(i["kind"] == "non_buyer" for i in nobody["feedback"])
    assert {i["code"] for i in nobody["feedback"]} == {"not_reached"}


def test_002_fr25_templates_have_no_banned_characters():
    for code, options in fb.TEMPLATES.items():
        for text in options:
            assert not BANNED.search(text), (code, text)


class _Worder:
    def __init__(self, texts=None, fail=False):
        self.calls = 0
        self.texts = texts
        self.fail = fail

    async def word(self, items):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return self.texts or [f"palabra {n}" for n, _ in enumerate(items)]


ITEMS = [
    {"code": "bought", "kind": "buyer", "zone": "CABA", "age": 30, "text_es": "a"},
    {"code": "no_click", "kind": "non_buyer", "zone": "CABA", "age": 31, "text_es": "b"},
    {"code": "not_reached", "kind": "non_buyer", "zone": "GBA Sur", "age": 25, "text_es": "c"},
]


def test_002_fr25_wording_hook_is_off_on_the_fake_backend():
    w = _Worder()
    out = asyncio.run(fw.reword(ITEMS, backend="fake", worder=w, cache={}))
    assert out == ITEMS and w.calls == 0
    assert asyncio.run(fw.reword(ITEMS, backend="bedrock", worder=None, cache={})) == ITEMS


def test_002_fr25_wording_is_cached_by_input_hash_and_keeps_codes():
    w, cache = _Worder(), {}
    a = asyncio.run(fw.reword(ITEMS, backend="bedrock", worder=w, cache=cache))
    b = asyncio.run(fw.reword(ITEMS, backend="bedrock", worder=w, cache=cache))
    assert a == b and w.calls == 1
    assert [i["code"] for i in a] == [i["code"] for i in ITEMS]
    assert a[0]["text_es"] == "palabra 0"


def test_002_fr25_wording_falls_back_to_templates_on_failure_or_bad_output():
    for w in (_Worder(fail=True), _Worder(texts=["x", "y"]), _Worder(texts=["a", "b", "c — d"])):
        assert asyncio.run(fw.reword(ITEMS, backend="bedrock", worder=w, cache={})) == ITEMS


def test_002_fr25_price_is_worded_from_the_pricing_model():
    assert fb.price_phrase(12, "por clase") == "USD 12 por clase"
    assert fb.price_phrase(12, "Suscripción mensual") == "USD 12 por mes"
    assert fb.price_phrase(12, "venta") == "USD 12 por compra"
    assert fb.price_phrase(12, "") == "USD 12"
    assert fb.price_phrase(12, "a convenir con cada cliente") == "USD 12"


def test_002_fr25_non_monthly_model_never_says_per_month(run):
    items = run(price=12.0, pricing_model="clase")["feedback"]
    assert json.dumps(items) == json.dumps(run(price=12.0, pricing_model="clase")["feedback"])
    texts = " ".join(i["text_es"] for i in items)
    assert "al mes" not in texts and "USD 12 por mes" not in texts
    free = run(price=12.0, pricing_model="a convenir")["feedback"]
    assert all("USD 12 por mes" not in i["text_es"] and "al mes" not in i["text_es"] for i in free)
    assert any("USD 12 por clase" in i["text_es"] for i in items) or not any(
        "USD" in i["text_es"] for i in items
    )
