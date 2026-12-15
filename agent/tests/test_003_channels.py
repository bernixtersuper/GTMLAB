"""Spec 003 design §2.4 and §4 `GET /channels` (FR-17): ads, fictitious influencers, university
events, deterministic reach."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.market import Persona, generate
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.llm.fake import FakeLLM

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
ALL_ZONES = frozenset(
    ["CABA", "GBA Norte", "GBA Sur", "GBA Oeste", "La Plata", "Córdoba", "Rosario", "Mendoza"]
)


@pytest.fixture(scope="module")
def market():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def cfg(market):
    return ch.load(MARKET, market)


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
        "innovation": "mid",
        "market": "b2c",
        "price_usd": 10.0,
        "pricing_model": "suscripción mensual",
        "zones": ALL_ZONES,
    }
    return ClassifiedForm(**(base | kw))


def run(personas, cf, budget, cfg, *, team_id="team-a", launch_no=1):
    return ch.reach(personas, cf, budget, team_id=team_id, launch_no=launch_no, cfg=cfg)


def by_id(result, cid):
    return next(c for c in result.channels if c.id == cid)


def p(pid, *, zone="CABA", age=22, interests=(), channels=("instagram",)) -> Persona:
    return Persona(
        pid, zone, age, "medio", 100.0, "early_majority", frozenset(interests), frozenset(channels)
    )


# ---- config ----


def test_003_fr17_config_ads_rates(cfg):
    ads = {a.id: a for a in cfg.ads}
    assert set(ads) == {"instagram", "tiktok"}
    assert (ads["instagram"].cpc_usd, ads["instagram"].ctr) == (0.40, 0.018)
    assert (ads["tiktok"].cpc_usd, ads["tiktok"].ctr) == (0.30, 0.015)
    assert ads["tiktok"].uses_channel == "tiktok"


def test_003_fr17_config_influencer_roster_is_valid(cfg, market):
    interests = {i.id for i in market.interests}
    zones = {z.id for z in market.zones}
    assert 12 <= len(cfg.influencers) <= 18
    for i in cfg.influencers:
        assert i.interest in interests
        assert i.tier in {"nano", "micro"}
        assert (1_000 <= i.followers < 10_000) if i.tier == "nano" else (10_000 <= i.followers)
        assert i.zones is None or set(i.zones) <= zones  # None = all zones


def test_003_fr17_influencer_cost_and_reach_formulas(cfg):
    assert cfg.cost_per_k_usd == 15
    assert cfg.reach_rate == {"nano": 0.018, "micro": 0.005}
    nano = next(i for i in cfg.influencers if i.id == "inf-ingles-sin-vueltas")
    micro = next(i for i in cfg.influencers if i.id == "inf-guita-clara")
    assert cfg.influencer_cost(nano) == pytest.approx(8_200 / 1000 * 15)
    assert cfg.influencer_reach(nano) == round(8_200 * 0.018)
    assert cfg.influencer_cost(micro) == pytest.approx(42_000 / 1000 * 15)
    assert cfg.influencer_reach(micro) == round(42_000 * 0.005)


def test_003_fr17_config_rejects_unknown_interest(market):
    doc = {
        "ads": [],
        "influencer_rates": {"cost_per_k_usd": 15, "reach_rate": {"nano": 0.018, "micro": 0.005}},
        "influencers": [
            {
                "id": "x",
                "name": "X",
                "interest": "nope",
                "followers": 2000,
                "tier": "nano",
                "zones": "all",
            }
        ],
        "events": [],
    }
    with pytest.raises(ch.ChannelConfigError):
        ch.parse(doc, market)


# ---- ads ----


def test_003_fr17_same_inputs_same_reached_ids(personas, cfg):
    budget = ch.Budget(instagram_usd=100, tiktok_usd=60)
    a = run(personas, form(), budget, cfg)
    b = run(list(personas), form(), budget, cfg)
    assert a == b
    assert by_id(a, "instagram").reached  # non-empty, so the equality means something


def test_003_fr17_different_launch_selects_differently(personas, cfg):
    budget = ch.Budget(instagram_usd=40)
    one = by_id(run(personas, form(), budget, cfg, launch_no=1), "instagram").reached
    two = by_id(run(personas, form(), budget, cfg, launch_no=2), "instagram").reached
    other_team = by_id(run(personas, form(), budget, cfg, team_id="team-b"), "instagram").reached
    assert len(one) == len(two) == cfg.ad_reach(cfg.ads[0], 40) > 0
    assert set(one) != set(two)
    assert set(one) != set(other_team)


def test_003_nfr04_config_funnel_scale(cfg):
    f = cfg.funnel
    assert f.people_per_persona == 40
    assert f.ad_frequency == 2.5
    assert (f.influencer_click_rate, f.event_engage_rate) == (0.06, 0.15)
    assert f.interest_click_weight == 3


def test_003_nfr04_ads_funnel_math(personas, cfg):
    """Budget → real clicks and impressions → reached personas (÷ frequency × K) → clickers."""
    r = run(personas, form(), ch.Budget(instagram_usd=1.2, tiktok_usd=300), cfg)
    ig, tt = by_id(r, "instagram"), by_id(r, "tiktok")
    k = cfg.funnel.people_per_persona * cfg.funnel.ad_frequency
    assert ig.impressions == round(3 / 0.018)  # 1.2 / 0.40 = 3 real clicks, no float surprise
    assert tt.impressions == round(1000 / 0.015)  # 300 / 0.30 = 1000 real clicks
    assert len(ig.reached) == round(3 / 0.018 / k) == 2
    assert len(tt.reached) == round(1000 / 0.015 / k) == 667
    assert tt.clicks == round(667 * 0.015 * cfg.funnel.ad_frequency) == 25
    assert set(tt.clicked) <= set(tt.reached)
    assert (ig.spend_usd, tt.spend_usd) == (1.2, 300)
    assert ig.kind == tt.kind == "ads"
    assert ig.label_es == "Anuncios en Instagram"


def test_003_fr17_ads_zero_budget_is_omitted(personas, cfg):
    r = run(personas, form(), ch.Budget(tiktok_usd=3), cfg)
    assert [c.id for c in r.channels] == ["tiktok"]


def test_003_fr17_ads_prefer_targeted_personas(personas, cfg):
    cf = form()
    r = run(personas, cf, ch.Budget(instagram_usd=40), cfg)
    index = {x.id: x for x in personas}
    for pid in by_id(r, "instagram").reached:
        x = index[pid]
        assert "instagram" in x.channels and x.zone in cf.zones
        assert "idiomas" in x.interests and 18 <= x.age <= 34


def test_003_fr17_ads_fill_with_untargeted_when_targeted_run_out(cfg):
    people = [
        p("p1", interests={"idiomas"}),
        p("p2"),  # no interest
        p("p3", age=60, interests={"idiomas"}),  # outside the target ages
        p("p4", interests={"idiomas"}, channels=("tiktok",)),  # doesn't use instagram
        p("p5", zone="Mendoza", interests={"idiomas"}),  # zone not served
    ]
    cf = form(zones=frozenset({"CABA"}))
    ig = by_id(run(people, cf, ch.Budget(instagram_usd=4), cfg), "instagram")
    assert cfg.ad_reach(cfg.ads[0], 4) > 3  # the budget could reach more than the pool
    assert ig.reached[0] == "p1"
    assert set(ig.reached) == {"p1", "p2", "p3"}


def test_003_fr17_zone_not_served_reaches_nobody(personas, cfg):
    cf = form(zones=frozenset())
    r = run(
        personas,
        cf,
        ch.Budget(instagram_usd=50, influencers=[ch.InfluencerBuy("inf-guita-clara")]),
        cfg,
    )
    assert all(c.reached == () for c in r.channels)
    assert r.reached == ()


def test_003_fr17_ads_only_reach_served_zones(personas, cfg):
    cf = form(zones=frozenset({"Rosario"}))
    r = run(personas, cf, ch.Budget(instagram_usd=20), cfg)
    index = {x.id: x for x in personas}
    assert {index[pid].zone for pid in by_id(r, "instagram").reached} == {"Rosario"}


def test_003_nfr04_ad_reach_capped_by_eligible_pool_and_warns(personas, cfg):
    cf = form(zones=frozenset({"Rosario"}))
    pool = {x.id for x in personas if x.zone == "Rosario" and "instagram" in x.channels}
    r = run(personas, cf, ch.Budget(instagram_usd=9_000), cfg)
    ig = by_id(r, "instagram")
    assert cfg.ad_reach(cfg.ads[0], 9_000) > len(pool)
    assert set(ig.reached) == pool  # capped: everyone in the pool, nobody outside it
    assert ig.clicks == round(len(pool) * 0.018 * cfg.funnel.ad_frequency)
    assert any("alcanzaba" in w for w in r.warnings)


def test_003_nfr04_clickers_are_reached_deterministic_and_lean_to_interest(personas, cfg):
    cf = form(zones=frozenset({"CABA", "GBA Norte"}))
    budget = ch.Budget(instagram_usd=3_000)  # more than the targeted pool: untargeted fill
    a, b = run(personas, cf, budget, cfg), run(personas, cf, budget, cfg)
    ig = by_id(a, "instagram")
    assert ig.clicked == by_id(b, "instagram").clicked and ig.clicks > 0
    assert set(ig.clicked) <= set(ig.reached)
    index = {x.id: x for x in personas}

    def share(ids):
        return sum(bool(index[i].interests & cf.interests) for i in ids) / len(ids)

    assert share(ig.reached) < 1  # the fill is there
    assert share(ig.clicked) > share(ig.reached)  # interest_click_weight
    assert a.clicked == tuple(a.first_click) and set(a.clicked) <= set(a.reached)


def test_003_nfr04_event_engagement_share(personas, cfg):
    c = by_id(
        run(personas, form(), ch.Budget(events=[ch.EventBuy("evt-feria-caba")]), cfg),
        "evt-feria-caba",
    )
    assert c.clicks == round(60 * cfg.funnel.event_engage_rate) == 9
    assert set(c.clicked) <= set(c.reached)


@pytest.mark.parametrize(
    "funnel",
    [
        {"people_per_persona": 0},
        {"ad_frequency": 0.5},
        {"influencer_click_rate": 1.5},
        {"interest_click_weight": 0.5},
        {"nope": 1},
    ],
)
def test_003_nfr04_config_rejects_bad_funnel(market, funnel):
    import yaml

    doc = yaml.safe_load(MARKET.read_text(encoding="utf-8"))["channel_buys"]
    with pytest.raises(ch.ChannelConfigError):
        ch.parse({**doc, "funnel": funnel}, market)


# ---- influencers ----


def test_003_fr17_influencer_reach_from_interest_and_zones(personas, cfg):
    cf = form(zones=frozenset({"CABA", "GBA Norte", "Córdoba", "Mendoza"}))
    buy = ch.InfluencerBuy("inf-codea-con-mica", shared_with="team-b")
    r = run(personas, cf, ch.Budget(influencers=[buy]), cfg)
    c = by_id(r, "inf-codea-con-mica")
    index = {x.id: x for x in personas}
    assert c.kind == "influencer" and c.shared_with == "team-b"
    assert c.spend_usd == pytest.approx(24_000 / 1000 * 15)
    assert len(c.reached) == round(24_000 * 0.005)
    assert c.clicks == round(len(c.reached) * cfg.funnel.influencer_click_rate)
    assert set(c.clicked) <= set(c.reached)
    for pid in c.reached:
        assert "programacion" in index[pid].interests
        assert index[pid].zone in {"CABA", "GBA Norte", "Córdoba"}  # her zones ∩ the team's


def test_003_fr17_influencer_reach_capped_by_audience(cfg):
    people = [
        p("p1", interests={"actividad_fisica"}),
        p("p2", interests={"actividad_fisica"}),
        p("p3"),
    ]
    r = run(people, form(), ch.Budget(influencers=[ch.InfluencerBuy("inf-fuerza-y-pasos")]), cfg)
    assert set(by_id(r, "inf-fuerza-y-pasos").reached) == {"p1", "p2"}


def test_003_fr17_influencer_outside_team_zones_warns(personas, cfg):
    cf = form(zones=frozenset({"CABA"}))
    r = run(personas, cf, ch.Budget(influencers=[ch.InfluencerBuy("inf-correr-en-rosario")]), cfg)
    assert by_id(r, "inf-correr-en-rosario").reached == ()
    assert r.warnings


def test_003_fr17_unknown_ids_raise(personas, cfg):
    with pytest.raises(ValueError):
        run(personas, form(), ch.Budget(influencers=[ch.InfluencerBuy("inf-nadie")]), cfg)
    with pytest.raises(ValueError):
        run(personas, form(), ch.Budget(events=[ch.EventBuy("evt-nada")]), cfg)
    with pytest.raises(ValueError):
        run(personas, form(), ch.Budget(instagram_usd=-1), cfg)


# ---- university events ----


def test_003_fr17_event_reaches_young_campus_goers_in_its_zone(personas, cfg):
    buy = ch.EventBuy("evt-feria-caba")
    r = run(personas, form(), ch.Budget(events=[buy]), cfg)
    c = by_id(r, "evt-feria-caba")
    index = {x.id: x for x in personas}
    assert c.kind == "event" and c.spend_usd == 350 and c.shared_with is None
    assert len(c.reached) == 60
    for pid in c.reached:
        x = index[pid]
        assert x.zone == "CABA" and 18 <= x.age <= 25 and "university_events" in x.channels


def test_003_fr17_event_in_unserved_zone_reaches_zero_and_warns(personas, cfg):
    cf = form(zones=frozenset({"Rosario"}))
    r = run(personas, cf, ch.Budget(events=[ch.EventBuy("evt-feria-caba")]), cfg)
    c = by_id(r, "evt-feria-caba")
    assert c.reached == () and c.spend_usd == 350
    assert any("CABA" in w for w in r.warnings)


# ---- union and first touch ----


def test_003_fr17_union_with_first_touch_attribution(cfg):
    people = [
        p("p1", age=20, interests={"idiomas"}, channels=("instagram", "university_events")),
        p("p2", age=20, interests={"idiomas"}, channels=("university_events",)),
    ]
    budget = ch.Budget(
        instagram_usd=0.4,
        influencers=[ch.InfluencerBuy("inf-ingles-sin-vueltas")],
        events=[ch.EventBuy("evt-feria-caba")],
    )
    r = run(people, form(), budget, cfg)
    assert by_id(r, "instagram").reached == ("p1",)
    assert set(by_id(r, "inf-ingles-sin-vueltas").reached) == {"p1", "p2"}
    assert set(by_id(r, "evt-feria-caba").reached) == {"p1", "p2"}
    assert r.reached == ("p1", "p2")
    assert r.first_touch["p1"] == "instagram"
    assert r.first_touch["p2"] == "inf-ingles-sin-vueltas"
    assert list(r.first_touch) == list(r.reached)


# ---- GET /channels ----


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


@pytest.fixture
def client(settings, pool):
    """Read-only endpoint: the session database and its seeded teams are enough."""
    with TestClient(create_app(settings, backend=FakeLLM([]))) as c:
        yield c


def test_003_fr17_get_channels_shape(client, cfg):
    r = client.get("/channels", headers=auth(client, "AAA111"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ads"][0] == {
        "id": "instagram",
        "label_es": "Anuncios en Instagram",
        "cpc_usd": 0.40,
        "ctr": 0.018,
    }
    inf = next(i for i in body["influencers"] if i["id"] == "inf-guita-clara")
    assert inf == {
        "id": "inf-guita-clara",
        "name": "Nico Barrenechea · guita clara",
        "interest": "educacion_financiera",
        "interest_label_es": "Educación financiera",
        "followers": 42000,
        "tier": "micro",
        "zones": None,
        "cost_usd": 630.0,
        "est_reach": 210,
    }
    assert len(body["influencers"]) == len(cfg.influencers)
    ev = next(e for e in body["events"] if e["id"] == "evt-feria-caba")
    assert ev == {
        "id": "evt-feria-caba",
        "label_es": "Feria de emprendedores universitaria en CABA",
        "zone": "CABA",
        "cost_usd": 350.0,
        "reach": 60,
    }


def test_003_fr17_get_channels_staff_ok_anonymous_refused(client):
    assert client.get("/channels", headers=auth(client, "MENT01")).status_code == 200
    assert client.get("/channels", headers=auth(client, "ORG001")).status_code == 200
    assert client.get("/channels").status_code in (401, 403)
