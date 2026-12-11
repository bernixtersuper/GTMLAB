"""Spec 003 design §2.5, §2.9 (FR-17, NFR-02, NFR-03, NFR-05): purchase, one referral round and
the traction sheet, plus the plan B CLI. Pure engine: no database."""

import json
import time
from dataclasses import replace
from pathlib import Path

import pytest

from gtmlab_agent.engine import __main__ as cli
from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine import launch as ln
from gtmlab_agent.engine.affinity import affinity, parse_affinity_config, refers
from gtmlab_agent.engine.market import generate
from gtmlab_agent.engine.types import ClassifiedForm

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
EXAMPLES = ROOT / "agent" / "scripts" / "examples"

LAUNCH_1_KEYS = {
    "reach",
    "clicks",
    "buyers",
    "conversion",
    "cac",
    "revenue_usd",
    "ltv_usd",
    "pmf_pct",
    "by_zone",
    "by_channel",
    "reasons",
}


@pytest.fixture(scope="module")
def market():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def channel_cfg(market):
    return ch.load(MARKET, market)


@pytest.fixture(scope="module")
def affinity_cfg():
    import yaml

    return parse_affinity_config(yaml.safe_load(MARKET.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def personas(market):
    return generate(market)


def form(**kw) -> ClassifiedForm:
    base = {
        "vertical": "a",
        "interests": frozenset({"idiomas"}),
        "target_age_min": 18,
        "target_age_max": 34,
        "nse": frozenset(),
        "innovation": "high",
        "market": "b2c",
        "price_usd": 8.0,
        "pricing_model": "suscripción mensual",
        "zones": frozenset({"CABA", "GBA Norte", "GBA Sur", "GBA Oeste"}),
        "input_hash": "canvas-1",
    }
    base.update(kw)
    return ClassifiedForm(**base)


BUDGET = ch.Budget(
    instagram_usd=400,
    tiktok_usd=150,
    influencers=(ch.InfluencerBuy("inf-ingles-sin-vueltas"),),
    events=(ch.EventBuy("evt-feria-caba"),),
)


@pytest.fixture(scope="module")
def run(personas, market, affinity_cfg, channel_cfg):
    def _run(cf=None, budget=BUDGET, **kw):
        args = {"team_id": "t-alfa", "launch_no": 1}
        args.update(kw)
        return ln.run_launch(
            personas,
            cf or form(),
            budget,
            market_cfg=market,
            affinity_cfg=affinity_cfg,
            channel_cfg=channel_cfg,
            **args,
        )

    return _run


def test_003_fr17_same_inputs_same_traction_and_hash(run):
    a, b = run(), run()
    assert json.dumps(a.traction, sort_keys=True) == json.dumps(b.traction, sort_keys=True)
    assert a.traction["inputs_hash"] == b.traction["inputs_hash"]
    assert a.spend == b.spend
    assert run(launch_no=2).traction["inputs_hash"] != a.traction["inputs_hash"]
    assert run(budget_factor=0.85).traction["inputs_hash"] != a.traction["inputs_hash"]
    assert run(team_id="t-beta").traction["inputs_hash"] != a.traction["inputs_hash"]


def test_003_fr17_traction_shape_is_a_superset_of_the_web_launch(run):
    t = run().traction
    assert LAUNCH_1_KEYS <= set(t)
    assert {"ltv_cac", "referrals", "engine_version", "inputs_hash", "cac_defined"} <= set(t)
    assert set(t["referrals"]) == {"buyers", "referred"}
    for z in t["by_zone"]:
        assert set(z) == {"zone", "reached", "buyers", "conversion"}
    for c in t["by_channel"]:
        assert set(c) == {"channel", "spend_usd", "reached", "buyers", "cac"}
        assert all(isinstance(c[k], int | float) for k in ("spend_usd", "reached", "buyers", "cac"))
    for r in t["reasons"]:
        assert set(r) == {"code", "label_es", "count"}
    assert isinstance(t["pmf_pct"], int)
    for k in ("reach", "clicks", "buyers", "conversion", "cac", "revenue_usd", "ltv_usd"):
        assert isinstance(t[k], int | float), k
    json.dumps(t)  # serialisable as is


def test_003_fr17_buyers_conversion_and_money(run, channel_cfg):
    r = run()
    t = r.traction
    assert 0 < t["buyers"] <= t["reach"]
    assert t["conversion"] == round(t["buyers"] / t["reach"] * 100, 2)
    spend = sum(amount for _, amount, _ in r.spend)
    assert spend == pytest.approx(400 + 150 + 123 + 350)  # 8200 / 1000 × 15 = 123
    assert t["cac"] == round(spend / t["buyers"], 2)
    assert t["cac_defined"] is True
    assert t["revenue_usd"] == r.revenue_usd == round(t["buyers"] * 8.0, 2)
    assert t["ltv_usd"] == 96.0
    assert t["ltv_cac"] == round(96.0 / t["cac"], 2)
    assert t["clicks"] == 1000 + 500  # floor(400 / 0.40) + floor(150 / 0.30)
    # buyers and reach add up across zones and channels
    assert sum(z["buyers"] for z in t["by_zone"]) == t["buyers"]
    assert sum(z["reached"] for z in t["by_zone"]) == t["reach"]
    assert sum(c["buyers"] for c in t["by_channel"]) == t["buyers"]
    assert all(z["reached"] > 0 for z in t["by_zone"])


def test_003_fr17_spend_categories_match_the_cash_ledger(run):
    spend = run().spend
    assert spend == [
        ("launch", 400.0, "instagram"),
        ("launch", 150.0, "tiktok"),
        ("influencer", 123.0, "inf-ingles-sin-vueltas"),
        ("launch", 350.0, "evt-feria-caba"),
    ]
    assert {c for c, _, _ in spend} <= {"launch", "influencer"}


def test_003_fr17_referral_buyers_go_to_boca_a_boca(run, personas, affinity_cfg):
    r = run()
    t = r.traction
    assert t["referrals"]["referred"] > 0
    wom = [c for c in t["by_channel"] if c["channel"] == ln.WORD_OF_MOUTH_LABEL]
    assert len(wom) == 1
    assert wom[0]["spend_usd"] == 0
    assert wom[0]["buyers"] == t["referrals"]["buyers"]
    assert wom[0]["reached"] == t["referrals"]["referred"]
    # every referrer refers at most 2, each referred is unique and was not reached by a channel
    by_id = {p.id: p for p in personas}
    paid = set(r.reach.reached)
    referred = [pid for pids in r.referrals.values() for pid in pids]
    assert len(referred) == len(set(referred))
    assert not paid & set(referred)
    cf = form()
    for referrer, pids in r.referrals.items():
        assert 1 <= len(pids) <= 2
        ref = by_id[referrer]
        assert refers(affinity(ref, cf, cfg=affinity_cfg).score, affinity_cfg)
        for pid in pids:
            p = by_id[pid]
            assert p.zone == ref.zone and p.interests & ref.interests


def test_003_fr17_market_event_factor_lowers_buyers_for_a_price_sensitive_product(run):
    cf = form(price_usd=25.0)
    full, shifted = run(cf), run(cf, budget_factor=0.85)
    assert shifted.traction["buyers"] < full.traction["buyers"]
    assert shifted.traction["reach"] <= full.traction["reach"]


def test_003_fr17_zero_budget_reaches_nobody_without_errors(run):
    t = run(budget=ch.Budget()).traction
    assert t["reach"] == t["buyers"] == t["clicks"] == 0
    assert t["conversion"] == 0 and t["cac"] == 0 and t["revenue_usd"] == 0
    assert t["cac_defined"] is False and t["ltv_cac"] is None
    assert t["pmf_pct"] == 0
    assert t["by_zone"] == [] and t["by_channel"] == []
    assert t["referrals"] == {"buyers": 0, "referred": 0}
    # nobody heard about it: the ICP shows up as not reached
    assert t["reasons"][0]["code"] == "not_reached"
    assert t["reasons"][0]["label_es"] == "No se enteró por ningún canal"


def test_003_fr17_not_reached_counts_icp_no_channel_reached(run, personas):
    r = run()
    cf = form()
    reached = set(r.reach.reached) | {p for ps in r.referrals.values() for p in ps}
    icp = [
        p
        for p in personas
        if p.zone in cf.zones
        and p.interests & cf.interests
        and cf.target_age_min <= p.age <= cf.target_age_max
    ]
    expected = sum(p.id not in reached for p in icp)
    counts = {x["code"]: x["count"] for x in r.traction["reasons"]}
    assert counts["not_reached"] == expected > 0
    counts_list = [x["count"] for x in r.traction["reasons"]]
    assert counts_list == sorted(counts_list, reverse=True)


def test_003_fr17_reasons_count_reached_non_buyers(run, personas, affinity_cfg):
    r = run()
    cf = form()
    by_id = {p.id: p for p in personas}
    reached = list(r.reach.reached) + [p for ps in r.referrals.values() for p in ps]
    expected: dict[str, int] = {}
    for pid in reached:
        a = affinity(by_id[pid], cf, cfg=affinity_cfg)
        if a.score < affinity_cfg.buy_threshold:
            for reason in a.reasons:
                expected[reason.code] = expected.get(reason.code, 0) + 1
    got = {x["code"]: x["count"] for x in r.traction["reasons"] if x["code"] != "not_reached"}
    assert got == expected


def test_003_fr17_pmf_is_share_of_buyers_from_85(run, personas, affinity_cfg):
    r = run()
    cf = form()
    by_id = {p.id: p for p in personas}
    scores = [affinity(by_id[pid], cf, cfg=affinity_cfg).score for pid in r.buyer_ids]
    assert len(scores) == r.traction["buyers"]
    assert r.traction["pmf_pct"] == round(100 * sum(s >= 85 for s in scores) / len(scores))


def test_003_fr17_zone_outside_canvas_never_buys(run, personas):
    r = run(form(zones=frozenset({"CABA"})))
    assert {z["zone"] for z in r.traction["by_zone"]} == {"CABA"}
    by_id = {p.id: p for p in personas}
    assert all(by_id[pid].zone == "CABA" for pid in r.buyer_ids)


def test_003_nfr03_one_launch_over_10k_personas_is_fast(run):
    big = replace(
        BUDGET,
        instagram_usd=2000,
        tiktok_usd=1500,
        influencers=(
            ch.InfluencerBuy("inf-ingles-sin-vueltas"),
            ch.InfluencerBuy("inf-codea-con-mica"),
        ),
    )
    t0 = time.perf_counter()
    run(form(interests=frozenset({"idiomas", "cursos_online", "lectura"})), big)
    assert time.perf_counter() - t0 < 5.0


def test_003_nfr05_cli_runs_the_example_files_without_db(capsys):
    args = ["run", str(EXAMPLES / "canvas.yaml"), "--budget", str(EXAMPLES / "budget.yaml")]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "Hoja de tracción" in out
    assert "Compradores" in out
    assert cli.main([*args, "--json", "--team-id", "t-x", "--launch-no", "2"]) == 0
    t = json.loads(capsys.readouterr().out)
    assert LAUNCH_1_KEYS <= set(t)
    assert t["reach"] > 0
    assert cli.main([*args, "--json", "--team-id", "t-x", "--launch-no", "2"]) == 0
    assert json.loads(capsys.readouterr().out) == t
