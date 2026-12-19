"""Encuestas con opciones y arquetipos (spec 003 FR-13, NFR-02, ADR-0001; issue #78). Pure."""

from pathlib import Path

import pytest

from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.market import Persona, generate
from gtmlab_agent.engine.poll import (
    Option,
    PollConfigError,
    PollError,
    archetype_cards,
    assign,
    load_poll_config,
    parse_poll_config,
    run_poll,
    survey_key,
    validate_poll,
)
from gtmlab_agent.engine.survey import AnswerCtx, load_survey_config
from gtmlab_agent.engine.types import ClassifiedForm

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"


@pytest.fixture(scope="module")
def mcfg():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def pcfg(mcfg):
    return load_poll_config(MARKET, mcfg)


@pytest.fixture(scope="module")
def personas(mcfg):
    return generate(mcfg)


@pytest.fixture(scope="module")
def actx(mcfg):
    form = ClassifiedForm(
        vertical="a",
        interests=frozenset({"idiomas"}),
        target_age_min=18,
        target_age_max=70,
        nse=frozenset(),
        innovation="mid",
        market="b2c",
        price_usd=12.0,
        pricing_model="suscripción mensual",
        zones=frozenset(z.id for z in mcfg.zones),
    )
    return AnswerCtx(
        survey=load_survey_config(MARKET),
        affinity=load_affinity_config(MARKET),
        age_bands=tuple(mcfg.age_bands),
        form=form,
        price_usd=12.0,
        attributes={},
    )


def _p(**kw) -> Persona:
    base = dict(
        id="p00001",
        zone="CABA",
        age=30,
        nse="medio",
        budget_usd=100.0,
        adopter="early_majority",
        interests=frozenset({"idiomas"}),
        channels=frozenset(),
    )
    return Persona(**(base | kw))  # type: ignore[arg-type]


PAST = Option("Ya pago clases de inglés", "past_behaviour", "idiomas", None)
HYP = Option("Lo compraría si existiera", "hypothetical_intent", "idiomas", None)


def run(personas, mcfg, pcfg, actx, options, mode="multiple", team="team-a", wording="Pregunta"):
    key = survey_key(wording, mode, [o.text for o in options])
    return run_poll(personas, team, key, mode, options, actx, pcfg, mcfg, "a")


# ---- config ----


def test_003_fr13_poll_config_has_closed_categories_and_4_to_6_archetypes_per_vertical(pcfg, mcfg):
    ids = {c.id for c in pcfg.categories}
    assert {
        "past_behaviour",
        "hypothetical_intent",
        "price_sensitivity",
        "channel_preference",
    } <= ids
    assert {c.id for c in pcfg.categories if c.hypothetical} == {"hypothetical_intent"}
    assert set(pcfg.archetypes) == set(mcfg.verticals)
    for rules in pcfg.archetypes.values():
        assert 4 <= len(rules) <= 6
        assert not rules[-1].has_conditions  # the catch-all


def test_003_fr13_poll_config_rejects_unknown_rule_kind_and_unknown_interest(mcfg):
    doc = {"survey_categories": [{"id": "x", "label_es": "X", "rule": {"kind": "magia"}}]}
    with pytest.raises(PollConfigError):
        parse_poll_config(doc, mcfg)
    bad = {
        "survey_categories": [],
        "archetypes": {
            "a": [
                {
                    "id": "z",
                    "label_es": "Z",
                    "description_es": "z",
                    "when": {"interests_any": ["surf"]},
                }
            ]
        },
    }
    with pytest.raises(PollConfigError):
        parse_poll_config(bad, mcfg)


def test_003_fr13_organizers_can_add_a_category_from_config_alone(mcfg):
    doc = {
        "survey_categories": [
            {
                "id": "switching",
                "label_es": "Cambiar",
                "hypothetical": False,
                "rule": {"kind": "adopter", "adopters": ["laggard"]},
                "keywords": ["cambiar"],
            }
        ],
        "archetypes": {
            v: [
                {
                    "id": f"g{k}",
                    "label_es": "G",
                    "description_es": "G.",
                    "when": {"age_max": 20 + k},
                }
                for k in range(3)
            ]
            + [{"id": "resto", "label_es": "Resto", "description_es": "Resto."}]
            for v in mcfg.verticals
        },
    }
    cfg = parse_poll_config(doc, mcfg)
    assert [c.id for c in cfg.categories] == ["switching"]


# ---- archetypes ----


def test_003_fr13_every_persona_has_exactly_one_archetype_and_sizes_add_up(personas, pcfg, mcfg):
    for vertical, rules in pcfg.archetypes.items():
        ids = {r.id for r in rules}
        counts = {i: 0 for i in ids}
        for p in personas:
            counts[assign(p, rules)] += 1
        assert sum(counts.values()) == len(personas)
        # every group is big enough to read in a 100-persona sample
        assert all(n / len(personas) >= 0.05 for n in counts.values()), (vertical, counts)


def test_003_fr13_archetype_cards_describe_each_group(personas, pcfg, mcfg):
    cards = archetype_cards(personas, "a", pcfg, mcfg)
    assert [c["id"] for c in cards] == [r.id for r in pcfg.archetypes["a"]]
    assert abs(sum(c["share_pct"] for c in cards) - 100) < 0.2
    first = cards[0]
    assert first["zone"] in {z.id for z in mcfg.zones}
    assert first["age_band"] in {b.id for b in mcfg.age_bands}
    assert first["nse"] in {n.id for n in mcfg.nse}
    assert 1 <= len(first["top_interests"]) <= 3
    assert all(i["id"] in {x.id for x in mcfg.verticals["a"]} for i in first["top_interests"])
    assert first["label_es"] and first["description_es"]
    assert cards == archetype_cards(list(reversed(personas)), "a", pcfg, mcfg)


# ---- validate and key ----


def test_003_fr13_survey_key_ignores_case_accents_and_spacing():
    a = survey_key("¿Qué hacés?", "single", ["Uso Excel", "Nada"])
    assert a == survey_key("que haces", "single", ["uso  excel", "NADA"])
    assert a != survey_key("¿Qué hacés?", "multiple", ["Uso Excel", "Nada"])
    assert a != survey_key("¿Qué hacés?", "single", ["Nada", "Uso Excel"])


def test_003_fr13_validate_poll_checks_mode_option_count_and_duplicates(pcfg, actx):
    scfg = actx.survey
    validate_poll("¿Cómo lo resolvés hoy?", "single", ["Con una app", "A mano"], scfg)
    for wording, mode, opts in (
        ("", "single", ["a", "b"]),
        ("¿?", "single", ["a", "b"]),
        ("Hola", "varias", ["a", "b"]),
        ("Hola", "single", ["solo una"]),
        ("Hola", "single", [f"opción {i}" for i in range(7)]),
        ("Hola", "single", ["Igual", "igual!"]),
        ("Hola", "single", ["ok", "  "]),
        ("Hola", "single", ["ok", "x" * 200]),
    ):
        with pytest.raises(PollError):
            validate_poll(wording, mode, opts, scfg)


# ---- answers ----


def test_003_fr13_past_behaviour_option_is_faithful_per_persona(personas, mcfg, pcfg, actx):
    r = run(personas, mcfg, pcfg, actx, [PAST])
    opt = r["options"][0]
    assert opt["category"] == "past_behaviour" and opt["hypothetical"] is False
    from gtmlab_agent.engine.poll import sample

    key = survey_key("Pregunta", "multiple", [PAST.text])
    drawn = sample(personas, "team-a", key, 100)
    expected = sum("idiomas" in p.interests and 12.0 <= 0.30 * p.budget_usd for p in drawn)
    assert opt["yes"] == expected


def test_003_fr13_hypothetical_option_comes_back_inflated(personas, mcfg, pcfg, actx):
    """Mom Test: the same sample says yes more to 'lo compraría' than to 'ya pago'."""
    for team in ("team-a", "team-b", "team-c"):
        r = run(personas, mcfg, pcfg, actx, [PAST, HYP], team=team)
        past, hyp = r["options"]
        assert hyp["hypothetical"] is True
        assert hyp["pct"] > past["pct"] > 0, team


def test_003_fr13_inflation_adds_yes_on_top_of_the_affinity_rule(personas, mcfg, pcfg, actx):
    from dataclasses import replace

    none = replace(actx, survey=replace(actx.survey, hypothetical_inflation=0.0))
    base = run(personas, mcfg, pcfg, none, [HYP])["options"][0]["yes"]
    inflated = run(personas, mcfg, pcfg, actx, [HYP])["options"][0]["yes"]
    assert inflated > base


def test_003_fr13_multiple_answer_options_are_independent(personas, mcfg, pcfg, actx):
    r = run(personas, mcfg, pcfg, actx, [PAST, HYP], mode="multiple")
    assert r["answer_mode"] == "multiple" and r["none"] is None
    assert max(o["pct"] for o in r["options"]) <= 100
    assert sum(o["yes"] for o in r["options"]) >= max(o["yes"] for o in r["options"])


def test_003_fr13_single_answer_adds_up_to_100_with_a_none_bucket(personas, mcfg, pcfg, actx):
    r = run(personas, mcfg, pcfg, actx, [PAST, HYP], mode="single")
    assert r["answer_mode"] == "single"
    total = sum(o["yes"] for o in r["options"]) + r["none"]["yes"]
    assert total == r["sample_size"] == 100
    assert r["none"]["yes"] > 0
    for dim in ("by_archetype", "by_zone", "by_age", "by_nse"):
        per_segment: dict[str, int] = {}
        for o in [*r["options"], r["none"]]:
            for b in o[dim]:
                per_segment[b["id"]] = per_segment.get(b["id"], 0) + b["yes"]
        sizes = {b["id"]: b["n"] for b in r["options"][0][dim]}
        assert per_segment == sizes, dim


def test_003_fr13_result_percentages_per_option_and_archetype_with_all_breakdowns(
    personas, mcfg, pcfg, actx
):
    r = run(personas, mcfg, pcfg, actx, [PAST, HYP])
    assert [a["id"] for a in r["archetypes"]] == [x.id for x in pcfg.archetypes["a"]]
    assert sum(a["n"] for a in r["archetypes"]) == 100
    for o in r["options"]:
        assert o["pct"] == round(100 * o["yes"] / 100, 1)
        assert [b["id"] for b in o["by_archetype"]] == [a["id"] for a in r["archetypes"]]
        assert [b["id"] for b in o["by_zone"]] == [z.id for z in mcfg.zones]
        assert [b["id"] for b in o["by_age"]] == [b.id for b in mcfg.age_bands]
        assert [b["id"] for b in o["by_nse"]] == [n.id for n in mcfg.nse]
        for dim in ("by_archetype", "by_zone", "by_age", "by_nse"):
            assert sum(b["n"] for b in o[dim]) == 100
            assert sum(b["yes"] for b in o[dim]) == o["yes"]
            for b in o[dim]:
                assert b["pct"] == (round(100 * b["yes"] / b["n"], 1) if b["n"] else 0.0)


def test_003_nfr02_same_team_and_survey_give_the_same_result_byte_for_byte(
    personas, mcfg, pcfg, actx
):
    import json

    a = run(personas, mcfg, pcfg, actx, [PAST, HYP], mode="single")
    b = run(list(reversed(personas)), mcfg, pcfg, actx, [PAST, HYP], mode="single")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    other_team = run(personas, mcfg, pcfg, actx, [PAST, HYP], mode="single", team="team-b")
    assert other_team != a


def test_003_fr13_rules_for_price_channel_adopter_and_no_interest(mcfg, pcfg, actx):
    stretch = Option("Me interesa pero es caro", "price_sensitivity", None, None)
    chan = Option("Me entero por Instagram", "channel_preference", None, "instagram")
    sw = Option("Ya tengo algo y no quiero cambiar", "switching_cost", None, None)
    nope = Option("No lo necesito", "no_need", None, None)
    persona = _p(budget_usd=20.0, channels=frozenset({"instagram"}), adopter="laggard")
    other = _p(id="p2", budget_usd=500.0, interests=frozenset(), adopter="innovator")
    from gtmlab_agent.engine.poll import says_yes

    cats = {c.id: c for c in pcfg.categories}
    verts = frozenset(i.id for i in mcfg.verticals["a"])
    for opt, p, want in (
        (stretch, persona, True),  # 12 > 30% of 20
        (stretch, other, False),
        (chan, persona, True),
        (chan, other, False),
        (sw, persona, True),
        (sw, other, False),
        (nope, persona, False),
        (nope, other, True),
    ):
        assert says_yes(cats[opt.category], opt, p, actx, verts) is want, (opt.text, p.id)


def test_003_fr13_run_poll_refuses_an_option_with_an_unknown_category(personas, mcfg, pcfg, actx):
    with pytest.raises(PollError):
        run(personas, mcfg, pcfg, actx, [Option("x", "inventada", None, None), PAST])


# ---- options the engine can't tell apart ----

LUNCH = [
    "Llevo comida que cociné en casa",
    "Pido delivery (Rappi, PedidosYa)",
    "Compro algo rápido cerca del trabajo",
    "Compro viandas saludables",
    "Como lo que haya entre reuniones o salteo el almuerzo",
]


def test_003_fr13_options_with_the_same_category_interest_and_channel_differ(
    personas, mcfg, pcfg, actx
):
    """Five past-behaviour options with no interest used to come back identical (same bar)."""
    opts = [Option(t, "past_behaviour") for t in LUNCH]
    for mode, distinct in (("multiple", 4), ("single", 2)):
        r = run(personas, mcfg, pcfg, actx, opts, mode=mode)
        pcts = [o["pct"] for o in r["options"]]
        assert len(set(pcts)) >= distinct, (mode, pcts)
        assert all(p > 0 for p in pcts), (mode, pcts)


def test_003_fr13_twin_options_only_drop_yes_answers(personas, mcfg, pcfg, actx, monkeypatch):
    """A twin option never says yes where its rule says no: it keeps a subset of the base yes."""
    from gtmlab_agent.engine import poll

    opts = [Option(t, "past_behaviour") for t in LUNCH]
    thinned = run(personas, mcfg, pcfg, actx, opts)["options"]
    rates = poll.twin_keep_rates(opts, "a")
    assert all(r is not None and poll.TWIN_KEEP_MIN <= r < poll.TWIN_KEEP_MAX for r in rates)
    monkeypatch.setattr(poll, "TWIN_KEEP_MIN", 1.0)
    monkeypatch.setattr(poll, "TWIN_KEEP_MAX", 1.0)
    base = run(personas, mcfg, pcfg, actx, opts)["options"]
    assert len({o["yes"] for o in base}) == 1  # without thinning: the identical bars
    for t, b in zip(thinned, base, strict=True):
        assert 0 < t["yes"] <= b["yes"]
        for dim in ("by_archetype", "by_zone", "by_age", "by_nse"):
            for tb, bb in zip(t[dim], b[dim], strict=True):
                assert tb["yes"] <= bb["yes"]


def test_003_fr13_options_that_do_not_collide_are_untouched(personas, mcfg, pcfg, actx):
    from gtmlab_agent.engine.poll import twin_keep_rates

    assert twin_keep_rates([PAST, HYP, Option("Nada", "no_need")], "a") == [None, None, None]
    same_cat_other_interest = [PAST, Option("Leo libros", "past_behaviour", "lectura")]
    assert twin_keep_rates(same_cat_other_interest, "a") == [None, None]


# ---- engine 3: "no lo necesita" and channels the market doesn't model ----


def test_003_fr13_no_need_is_the_complement_of_the_interest_it_denies(personas, mcfg, pcfg, actx):
    """'No invierto' used to need no interest at all in the vertical (~1% in la plata): 0%."""
    yes = Option("Ya pago clases de inglés", "past_behaviour", "idiomas")
    no = Option("No me interesa aprender inglés", "no_need", "idiomas")
    r = run(
        personas,
        mcfg,
        pcfg,
        actx,
        [Option("Me interesa el inglés", "current_interest", "idiomas"), no],
    )
    interest, none = r["options"]
    assert interest["yes"] + none["yes"] == 100
    assert none["pct"] > 20
    unanchored = run(personas, mcfg, pcfg, actx, [yes, Option("No lo necesito", "no_need")])
    assert unanchored["options"][1]["pct"] > 20  # the product's interests (idiomas) decide


def test_003_fr13_a_channel_the_market_does_not_model_is_not_zero(personas, mcfg, pcfg, actx):
    x = Option("Si la veo recomendada en X por alguien que sigo", "channel_preference")
    ig = Option("Por Instagram", "channel_preference", None, "instagram")
    r = run(personas, mcfg, pcfg, actx, [x, ig])
    any_channel, instagram = r["options"]
    assert any_channel["pct"] > 0 and instagram["pct"] > 0


def test_003_fr13_affected_by_fix_flags_old_results_the_fix_changes(pcfg):
    from gtmlab_agent.engine.poll import ENGINE_VERSION, affected_by_fix

    old: dict = {"version": 2}
    twins = [Option("A", "past_behaviour"), Option("B", "past_behaviour")]
    assert affected_by_fix(old, twins, pcfg)
    assert affected_by_fix({"twin_rates": [0.5, 0.6]}, [PAST, Option("No", "no_need")], pcfg)
    assert affected_by_fix(old, [PAST, Option("Por X", "channel_preference")], pcfg)
    assert not affected_by_fix(old, [PAST, HYP], pcfg)
    assert not affected_by_fix(
        old, [PAST, Option("IG", "channel_preference", None, "instagram")], pcfg
    )
    current = {"engine": ENGINE_VERSION, "twin_rates": [None, None]}
    assert not affected_by_fix(current, [PAST, Option("No", "no_need")], pcfg)
