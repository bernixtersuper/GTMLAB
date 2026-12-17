"""Spec 003 NFR-04 (issue #106): pins the ordering the market engine must keep, so a config
change that makes good decisions stop paying off fails here. Pure engine: no database, no network.
Numbers are bands, not exact values: re-tuning config/market.yaml should not need a test edit
unless the intended ordering changes."""

import importlib.util
import statistics
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from gtmlab_agent.classify import canvas_input, classify_keywords, load_config
from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.__main__ import budget_from_yaml
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.launch import run_launch
from gtmlab_agent.engine.market import generate

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
SCRIPTS = ROOT / "agent" / "scripts"

_spec = importlib.util.spec_from_file_location("calibrate", SCRIPTS / "calibrate.py")
assert _spec and _spec.loader
calibrate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(calibrate)


@pytest.fixture(scope="module")
def rows():
    return calibrate.run_ideas(calibrate.DEFAULT_IDEAS, MARKET)


@pytest.fixture(scope="module")
def world():
    m = market_config.load(MARKET)
    ideas = yaml.safe_load(calibrate.DEFAULT_IDEAS.read_text(encoding="utf-8"))["ideas"]
    return {
        "market": m,
        "personas": generate(m),
        "classifier": load_config(MARKET),
        "affinity": load_affinity_config(MARKET),
        "channels": ch.load(MARKET, m),
        "ideas": {i["id"]: i for i in ideas},
    }


def launch(world, idea_id, *, budget=None, **form):
    idea = world["ideas"][idea_id]
    canvas = idea["canvas"]
    cf = classify_keywords(canvas_input(canvas, canvas["vertical"]), world["classifier"])
    cf = replace(cf, **form)
    return run_launch(
        world["personas"],
        cf,
        budget_from_yaml(budget or idea["budget"]),
        team_id="calibracion",
        launch_no=1,
        market_cfg=world["market"],
        affinity_cfg=world["affinity"],
        channel_cfg=world["channels"],
    ).traction


def tier_cacs(rows, tier):
    return [r.cac for r in rows if r.tier == tier and r.cac is not None]


def test_003_nfr04_calibration_script_passes(rows):
    errors = calibrate.check(rows, 5000.0)
    assert errors == []


def test_003_nfr04_tiers_are_ordered_by_cac(rows):
    good, mid = tier_cacs(rows, "good"), tier_cacs(rows, "mid")
    bad = [r.cac for r in rows if r.tier == "bad"]
    assert (
        statistics.median(good)
        < statistics.median(mid)
        < statistics.median([c if c is not None else float("inf") for c in bad])
    )
    # every good idea is cheaper to win customers with than every bad one
    assert max(good) < min(c for c in bad if c is not None)
    # a bad idea never beats a mid one: the table is good/mid on top, bad at the bottom
    assert max(mid) < min(c for c in bad if c is not None)


def test_003_nfr04_tiers_are_ordered_by_conversion(rows):
    def med(tier):
        return statistics.median(r.traction["conversion"] for r in rows if r.tier == tier)

    assert med("good") > med("mid") > med("bad")


def test_003_nfr04_conversion_has_no_extreme_outlier(rows):
    # propuesta: "pocos puntos porcentuales"; nothing sells to more than ~6 % of its reach
    assert max(r.traction["conversion"] for r in rows) < 6.5


def test_003_nfr04_price_is_monotonic_and_visible(world):
    buyers = [launch(world, "ingles-universitarios", price_usd=p)["buyers"] for p in (8, 20, 45)]
    assert buyers[0] > buyers[1] > buyers[2]
    assert buyers[0] >= 2.5 * buyers[2]  # an overpriced twin loses most of its buyers
    # but a price tier is not a cliff: a fair price keeps the idea alive
    assert buyers[1] >= buyers[0] / 2


def test_003_nfr04_wrong_interest_loses_buyers(world):
    right = launch(world, "ingles-universitarios")["buyers"]
    wrong = launch(world, "ingles-universitarios", interests=frozenset({"lectura"}))["buyers"]
    assert wrong <= right * 0.65


def test_003_nfr04_icp_age_that_misses_the_audience_costs_buyers(world):
    right = launch(world, "ingles-universitarios")["buyers"]
    wrong = launch(world, "ingles-universitarios", target_age_min=40, target_age_max=60)["buyers"]
    assert wrong <= right * 0.75


def test_003_nfr04_selling_in_a_single_zone_costs_buyers(world):
    right = launch(world, "ingles-universitarios")["buyers"]
    one = launch(world, "ingles-universitarios", zones=frozenset({"CABA"}))["buyers"]
    assert one < right


def test_003_nfr04_splitting_the_ad_budget_beats_one_channel(world):
    one = launch(world, "ingles-universitarios", budget={"instagram_usd": 1000})
    split = launch(world, "ingles-universitarios", budget={"instagram_usd": 500, "tiktok_usd": 500})
    assert split["buyers"] > one["buyers"]
    assert split["cac"] < one["cac"]


def test_003_nfr04_more_ad_money_has_diminishing_returns(world):
    def cac(usd):
        return launch(world, "ingles-universitarios", budget={"instagram_usd": usd})["cac"]

    assert cac(200) < cac(1000) < cac(5000)


def test_003_nfr04_events_convert_better_than_ads_but_not_absurdly(world):
    events = launch(world, "ingles-universitarios", budget={"events": ["evt-feria-gba-sur"]})
    ads = launch(world, "ingles-universitarios", budget={"instagram_usd": 1000})
    assert events["conversion"] > ads["conversion"]
    assert events["conversion"] < 10.0


def test_003_nfr02_calibration_is_deterministic(world):
    a = launch(world, "ingles-universitarios")
    b = launch(world, "ingles-universitarios")
    assert a == b
