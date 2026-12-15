"""Spec 003 design §2.3 (FR-17, NFR-02; roadmap C1/C3): the affinity function."""

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.affinity import (
    BUY_THRESHOLD,
    REFERRAL_THRESHOLD,
    AffinityConfig,
    AffinityConfigError,
    affinity,
    buys,
    count_reasons,
    load_affinity_config,
    parse_affinity_config,
    reachable,
    refers,
)
from gtmlab_agent.engine.market import Persona, generate
from gtmlab_agent.engine.types import ClassifiedForm

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"


@pytest.fixture(scope="module")
def acfg() -> AffinityConfig:
    return load_affinity_config(MARKET)


def _persona(**kw: object) -> Persona:
    base: dict[str, object] = {
        "id": "p00001",
        "zone": "CABA",
        "age": 25,
        "nse": "medio",
        "budget_usd": 150.0,
        "adopter": "early_adopter",
        "interests": frozenset({"idiomas"}),
        "channels": frozenset({"instagram"}),
    }
    base.update(kw)
    return Persona(**base)  # type: ignore[arg-type]


def _cf(**kw: object) -> ClassifiedForm:
    base: dict[str, object] = {
        "vertical": "a",
        "interests": frozenset({"idiomas", "cursos_online"}),
        "target_age_min": 18,
        "target_age_max": 35,
        "nse": frozenset(),
        "innovation": "high",
        "market": "b2c",
        "price_usd": 10.0,
        "pricing_model": "suscripción mensual",
        "zones": frozenset({"CABA", "GBA Norte"}),
    }
    base.update(kw)
    return ClassifiedForm(**base)  # type: ignore[arg-type]


def _codes(a) -> set[str]:  # type: ignore[no-untyped-def]
    return {r.code for r in a.reasons}


# ---- thresholds (roadmap C3) ----


def test_003_fr17_thresholds_default_70_and_90(acfg):
    assert BUY_THRESHOLD == 70
    assert REFERRAL_THRESHOLD == 90
    assert acfg.buy_threshold == 70
    assert acfg.referral_threshold == 90


@pytest.mark.parametrize(
    ("score", "expected"), [(69, False), (69.99, False), (70, True), (89, True)]
)
def test_003_fr17_buys_edge_cases(score, expected):
    assert buys(score) is expected


@pytest.mark.parametrize(
    ("score", "expected"), [(70, False), (89, False), (89.99, False), (90, True)]
)
def test_003_fr17_refers_edge_cases(score, expected):
    assert refers(score) is expected


def test_003_fr17_thresholds_follow_config():
    cfg = parse_affinity_config({"affinity": {"buy_threshold": 60, "referral_threshold": 80}})
    assert buys(65, cfg) and not buys(59, cfg)
    assert refers(80, cfg) and not refers(79, cfg)


# ---- calibration ----


def test_003_fr17_ideal_persona_scores_85_to_95(acfg):
    a = affinity(_persona(), _cf(), cfg=acfg)
    assert 85 <= a.score <= 95
    assert a.reasons == ()
    assert buys(a.score)


def test_003_fr17_interest_match_but_expensive_scores_55_to_70(acfg):
    a = affinity(_persona(budget_usd=40.0), _cf(price_usd=25.0), cfg=acfg)
    assert 55 <= a.score <= 70
    assert "price_vs_income" in _codes(a)


def test_003_fr17_no_interest_match_scores_below_50(acfg):
    best_otherwise = _persona(interests=frozenset({"lectura"}), adopter="innovator")
    a = affinity(best_otherwise, _cf(price_usd=0.0), cfg=acfg)
    assert a.score < 50
    assert "low_affinity" in _codes(a)
    low = next(r for r in a.reasons if r.code == "low_affinity")
    assert low.label_es == "No le interesa lo que ofrecés"


# ---- each component moves the score the right way ----


def test_003_fr17_interest_two_matches_beat_one(acfg):
    one = affinity(_persona(adopter="late_majority"), _cf(), cfg=acfg)
    two = affinity(
        _persona(adopter="late_majority", interests=frozenset({"idiomas", "cursos_online"})),
        _cf(),
        cfg=acfg,
    )
    none = affinity(_persona(adopter="late_majority", interests=frozenset()), _cf(), cfg=acfg)
    assert none.score < one.score < two.score


def test_003_fr17_age_outside_range_penalised_by_distance(acfg):
    inside = affinity(_persona(age=30), _cf(), cfg=acfg)
    near = affinity(_persona(age=37), _cf(), cfg=acfg)
    far = affinity(_persona(age=60), _cf(), cfg=acfg)
    below = affinity(_persona(age=18), _cf(target_age_min=20), cfg=acfg)
    assert inside.score > near.score > far.score
    assert below.score < inside.score
    assert "age_mismatch" not in _codes(inside)
    for a in (near, far, below):
        assert "age_mismatch" in _codes(a)
    # soft: one year out is a small step, not a cliff
    assert inside.score - near.score < 15


def test_003_fr17_age_bounds_are_inclusive(acfg):
    for age in (18, 35):
        assert "age_mismatch" not in _codes(affinity(_persona(age=age), _cf(), cfg=acfg))


def test_003_fr17_higher_price_lowers_score(acfg):
    scores = [
        affinity(_persona(budget_usd=100.0), _cf(price_usd=p), cfg=acfg).score
        for p in (0, 10, 30, 60, 100, 300)
    ]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] > scores[-1]


def test_003_fr17_free_product_never_penalised_for_price(acfg):
    for budget in (0.0, 5.0, 800.0):
        a = affinity(_persona(budget_usd=budget), _cf(price_usd=0.0), cfg=acfg)
        assert "price_vs_income" not in _codes(a)
    assert (
        affinity(_persona(budget_usd=0.0), _cf(price_usd=0.0), cfg=acfg).score
        == affinity(_persona(budget_usd=800.0), _cf(price_usd=0.0), cfg=acfg).score
    )


def test_003_fr17_zero_budget_with_price_is_worst_price(acfg):
    a = affinity(_persona(budget_usd=0.0), _cf(price_usd=5.0), cfg=acfg)
    b = affinity(_persona(budget_usd=1.0), _cf(price_usd=5000.0), cfg=acfg)
    assert a.score == b.score
    assert "price_vs_income" in _codes(a)


def test_003_fr17_budget_factor_lowers_score_for_price_sensitive_persona(acfg):
    p, cf = _persona(budget_usd=50.0), _cf(price_usd=15.0)
    normal = affinity(p, cf, cfg=acfg)
    shifted = affinity(p, cf, budget_factor=0.85, cfg=acfg)
    assert shifted.score < normal.score
    # a rich persona is not moved by the same shift
    rich = _persona(budget_usd=800.0)
    assert (
        affinity(rich, cf, budget_factor=0.85, cfg=acfg).score == affinity(rich, cf, cfg=acfg).score
    )


def test_003_fr17_high_innovation_favours_early_adopters(acfg):
    order = ["innovator", "early_adopter", "early_majority", "late_majority", "laggard"]
    scores = [affinity(_persona(adopter=a), _cf(), cfg=acfg).score for a in order]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] > scores[-1]
    assert "late_adopter" in _codes(affinity(_persona(adopter="laggard"), _cf(), cfg=acfg))
    assert "late_adopter" not in _codes(affinity(_persona(adopter="innovator"), _cf(), cfg=acfg))
    late = next(r for r in affinity(_persona(adopter="laggard"), _cf(), cfg=acfg).reasons)
    assert late.label_es == "Prefiere esperar a que otros lo prueben"


def test_003_fr17_low_innovation_is_neutral_on_adopter(acfg):
    cf = _cf(innovation="low")
    scores = {
        a: affinity(_persona(adopter=a), cf, cfg=acfg).score
        for a in ("innovator", "early_adopter", "early_majority", "late_majority", "laggard")
    }
    assert len(set(scores.values())) == 1
    assert "late_adopter" not in _codes(affinity(_persona(adopter="laggard"), cf, cfg=acfg))


def test_003_fr17_nse_targeting_small_penalty(acfg):
    untargeted = affinity(_persona(), _cf(), cfg=acfg)
    hit = affinity(_persona(), _cf(nse=frozenset({"medio", "medio-alto"})), cfg=acfg)
    miss = affinity(_persona(), _cf(nse=frozenset({"alto"})), cfg=acfg)
    assert hit.score == untargeted.score
    assert 0 < untargeted.score - miss.score <= 10


def test_003_fr17_reason_labels_in_spanish(acfg):
    a = affinity(
        _persona(age=65, budget_usd=20.0, adopter="laggard", interests=frozenset()),
        _cf(price_usd=40.0),
        cfg=acfg,
    )
    labels = {r.code: r.label_es for r in a.reasons}
    assert labels == {
        "low_affinity": "No le interesa lo que ofrecés",
        "price_vs_income": "El precio pesa sobre su presupuesto",
        "age_mismatch": "No está en la edad a la que apuntás",
        "late_adopter": "Prefiere esperar a que otros lo prueben",
    }
    # stable order: the order components are evaluated in
    assert [r.code for r in a.reasons] == [
        "low_affinity",
        "age_mismatch",
        "price_vs_income",
        "late_adopter",
    ]


# ---- clamp, zone, determinism ----


def test_003_fr17_score_clamped_0_100(acfg):
    hot = parse_affinity_config({"affinity": {"base": 90}})
    cold = parse_affinity_config({"affinity": {"base": -200}})
    assert affinity(_persona(adopter="innovator"), _cf(price_usd=0.0), cfg=hot).score == 100
    assert affinity(_persona(interests=frozenset()), _cf(), cfg=cold).score == 0


def test_003_fr17_zone_not_in_score_but_reachable_helper(acfg):
    cf = _cf(zones=frozenset({"CABA"}))
    here, there = _persona(zone="CABA"), _persona(zone="Mendoza")
    assert reachable(here, cf)
    assert not reachable(there, cf)
    assert affinity(here, cf, cfg=acfg) == affinity(there, cf, cfg=acfg)


def test_003_nfr02_affinity_deterministic(acfg):
    p, cf = _persona(budget_usd=33.3, age=40, adopter="late_majority"), _cf(price_usd=12.5)
    first = affinity(p, cf, budget_factor=0.85, cfg=acfg)
    for _ in range(5):
        assert affinity(p, cf, budget_factor=0.85, cfg=load_affinity_config(MARKET)) == first


# ---- config ----


def test_003_fr17_missing_section_uses_defaults(acfg):
    assert parse_affinity_config({}) == AffinityConfig()
    assert parse_affinity_config({"affinity": {}}) == AffinityConfig()


def test_003_fr17_market_yaml_affinity_section_present_and_valid(acfg):
    assert acfg == parse_affinity_config(yaml.safe_load(MARKET.read_text(encoding="utf-8")))
    assert acfg == AffinityConfig()  # shipped section equals the code defaults
    assert acfg.price_curve[0][0] == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"price_curve": [[0.5, 0], [0.1, -5]]},
        {"price_curve": [[0.1, 0]]},
        {"price_curve": []},
        {"buy_threshold": 95, "referral_threshold": 90},
        {"innovation": {"wild": {"innovator": 3}}},
        {"unknown_key": 1},
    ],
)
def test_003_fr17_invalid_config_rejected(bad):
    with pytest.raises(AffinityConfigError):
        parse_affinity_config({"affinity": bad})


def test_003_fr17_free_price_curve_start_must_not_penalise():
    with pytest.raises(AffinityConfigError):
        parse_affinity_config({"affinity": {"price_curve": [[0, -1], [1, -10]]}})


# ---- distribution over the generated market ----


def test_003_fr17_distribution_over_generated_market(acfg):
    personas = generate(market_config.load(MARKET))
    cf = _cf(
        interests=frozenset({"idiomas", "cursos_online"}),
        target_age_min=18,
        target_age_max=40,
        innovation="mid",
        price_usd=15.0,
        zones=frozenset(p.zone for p in personas),
    )
    scores = [affinity(p, cf, cfg=acfg).score for p in personas]
    assert all(0 <= s <= 100 for s in scores)
    buyers = sum(buys(s) for s in scores) / len(scores)
    referrers = sum(refers(s) for s in scores) / len(scores)
    assert 0.05 < buyers < 0.6, buyers
    assert 0 < referrers < buyers
    # a launch with a modest shift in budgets sells to fewer people, never more
    shifted = sum(buys(affinity(p, cf, budget_factor=0.85, cfg=acfg).score) for p in personas)
    assert shifted / len(scores) <= buyers
    # no-interest personas never buy
    no_match = [
        s for p, s in zip(personas, scores, strict=True) if not (p.interests & cf.interests)
    ]
    assert no_match and max(no_match) < 50


def test_003_fr17_reasons_counted(acfg):
    results = [
        affinity(_persona(interests=frozenset()), _cf(), cfg=acfg),
        affinity(_persona(interests=frozenset(), adopter="laggard"), _cf(), cfg=acfg),
        affinity(_persona(), _cf(), cfg=acfg),
        affinity(replace(_persona(), budget_usd=10.0), _cf(price_usd=20.0), cfg=acfg),
    ]
    assert count_reasons(results) == {"low_affinity": 2, "late_adopter": 1, "price_vs_income": 1}
    assert list(count_reasons(results)) == ["low_affinity", "late_adopter", "price_vs_income"]


def test_003_nfr04_b2b_canvas_scores_below_the_buy_threshold(acfg):
    b2c = affinity(_persona(adopter="innovator"), _cf(), cfg=acfg)
    b2b = affinity(_persona(adopter="innovator"), _cf(market="b2b"), cfg=acfg)
    assert acfg.b2b == -45
    assert buys(b2c.score) and not buys(b2b.score)
    assert "low_affinity" in _codes(b2b)
    unclear = affinity(_persona(adopter="innovator"), _cf(market="unclear"), cfg=acfg)
    assert unclear.score == b2c.score  # only a clear B2B call is penalised
