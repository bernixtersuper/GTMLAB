"""Influencer approach (spec 002 FR-14, BR-05, BR-06, NFR-03, design §10)."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import influencer_wording
from gtmlab_agent.app import create_app
from gtmlab_agent.engine import approach, channels
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.types import ClassifiedForm
from gtmlab_agent.llm.fake import FakeLLM, text_reply
from tests.test_003_launch_http import at, auth, ba, fresh_db, ready

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
INGLES = "inf-ingles-sin-vueltas"  # idiomas, every zone, 8,200 followers: USD 123 by formula
CODEA = "inf-codea-con-mica"  # programacion, CABA / GBA Norte / Córdoba, 24,000: USD 360
ROSARIO = "inf-correr-en-rosario"  # correr_aire_libre (vertical c), Rosario only: no fit for team a


@pytest.fixture(scope="module")
def acfg():
    return approach.load(MARKET)


@pytest.fixture(scope="module")
def ccfg():
    return channels.load(MARKET, market_config.load(MARKET))


def form(**kw) -> ClassifiedForm:
    base = dict(
        vertical="a",
        interests=frozenset({"idiomas"}),
        target_age_min=18,
        target_age_max=30,
        nse=frozenset(),
        innovation="mid",
        market="b2c",
        price_usd=12.0,
        pricing_model="suscripción mensual",
        zones=frozenset({"CABA"}),
    )
    return ClassifiedForm(**{**base, **kw})


def inf(ccfg, iid):
    return next(i for i in ccfg.influencers if i.id == iid)


# ---- pure ----


def test_002_fr14_price_is_the_formula_times_the_approach_factor(acfg, ccfg):
    for i in ccfg.influencers:
        list_usd = round(i.followers / 1000 * ccfg.cost_per_k_usd, 2)
        for a in acfg.approaches:
            assert approach.price(ccfg, i, a) == pytest.approx(list_usd * a.price_factor, abs=0.005)
            assert approach.price(ccfg, i, a) <= list_usd  # never above the published price


def test_002_fr14_every_reply_price_matches_the_formula(acfg, ccfg):
    """BR-06: whatever the fit, an accept or counter carries formula × the offered approach's factor."""
    pitches = [None, "tu comunidad lo prueba gratis", "urgente, ya mismo"]
    for i in ccfg.influencers:
        for interests in (frozenset({i.interest}), frozenset()):
            for zones in (frozenset({"CABA"}), frozenset({"Mendoza"}), frozenset()):
                cf = form(interests=interests, zones=zones)
                for a in acfg.approaches:
                    for p in pitches:
                        r = approach.decide(i, a.id, p, cf, ccfg, acfg)
                        if r.decision == "decline":
                            assert r.price_usd is None and r.price_factor is None
                            continue
                        offered = acfg.approach(r.approach)
                        assert r.price_factor == offered.price_factor
                        assert r.price_usd == approach.price(ccfg, i, offered)
                        if r.decision == "counter":
                            assert r.approach == acfg.counter_to != a.id


def test_002_fr14_same_inputs_same_reply(acfg, ccfg):
    cf = form(zones=frozenset({"CABA", "GBA Norte"}))
    one = approach.decide(inf(ccfg, INGLES), "ambassador", "tu audiencia", cf, ccfg, acfg)
    two = approach.decide(inf(ccfg, INGLES), "ambassador", "tu audiencia", cf, ccfg, acfg)
    assert one == two


def test_002_fr14_fit_rules_decide_accept_counter_decline(acfg, ccfg):
    """Rules v2 (18 Dec): vertical credit and lower bars. Interest 0.5, vertical 0.25, zone 0.25."""
    ing, codea = inf(ccfg, INGLES), inf(ccfg, CODEA)
    cf = form()
    va = frozenset(i.id for i in market_config.load(MARKET).verticals["a"])
    assert approach.decide(ing, "paid_post", None, cf, ccfg, acfg).decision == "accept"
    assert approach.decide(ing, "collab", None, cf, ccfg, acfg).decision == "accept"
    assert approach.decide(ing, "ambassador", None, cf, ccfg, acfg).decision == "accept"  # 0.75
    # a pushy pitch lowers the fit below the ambassador bar: counter with a paid post
    pushy = approach.decide(ing, "ambassador", "urgente, ya mismo", cf, ccfg, acfg)
    assert pushy.pitch_category == "pushy" and (pushy.decision, pushy.approach) == (
        "counter",
        "paid_post",
    )
    # same vertical, other interest: partial credit, so a collab is a counter and not a decline
    near = approach.decide(codea, "collab", None, cf, ccfg, acfg, vertical_interests=va)
    assert (near.topic, near.fit, near.decision) == ("vertical", 0.5, "counter")
    no_credit = approach.decide(codea, "collab", None, cf, ccfg, acfg)
    assert (no_credit.topic, no_credit.decision) == ("none", "decline")
    # no zones in common and no shared topic: nothing to build on
    away = form(zones=frozenset({"Mendoza"}))
    gone = approach.decide(codea, "discount_code", None, away, ccfg, acfg)
    assert (gone.decision, gone.reaches) == ("decline", False)
    # the upstream (LLM) reading of the pitch wins over keywords
    read = approach.decide(ing, "ambassador", "urgente", cf, ccfg, acfg, pitch_category="audience")
    assert read.pitch_category == "audience" and read.decision == "accept"


def test_002_fr14_a_decline_says_why(acfg, ccfg):
    codea = inf(ccfg, CODEA)
    away = form(zones=frozenset({"Mendoza"}))
    r = approach.decide(codea, "discount_code", "urgente", away, ccfg, acfg)
    text = approach.template_es(codea, r, acfg, "Aprender a programar")
    assert "aprender a programar" in text and "CABA, GBA Norte y Córdoba" in text
    assert "apurado" in text and "USD" not in text


def test_002_fr14_pitch_text_only_matters_through_its_category(acfg, ccfg):
    cf = form()
    a = approach.decide(
        inf(ccfg, INGLES), "ambassador", "Queremos que tu comunidad lo pruebe", cf, ccfg, acfg
    )
    b = approach.decide(inf(ccfg, INGLES), "ambassador", "tu comunidad, hola, chau", cf, ccfg, acfg)
    assert a.pitch_category == b.pitch_category == "audience"
    assert a == b


def test_002_fr14_pitch_classification_is_closed_and_ordered(acfg):
    c = lambda t: approach.classify_pitch(t, acfg)  # noqa: E731
    assert c(None) == c("") == c("   ") == "none"
    assert c("hola, ¿cómo va?") == "none"
    assert c("Es urgente, tu comunidad lo necesita") == "pushy"  # first category in config order
    assert c("Tu audiencia se ahorra plata") == "audience"
    assert c("Les damos acceso gratis") == "value"
    assert c("Probalo a tu manera") == "authentic"
    assert c("TU COMUNIDAD") == "audience"  # case and accents don't matter


def test_002_fr14_config_rejects_bad_sections():
    good = {
        "influencer_approach": {
            "weights": {"interest": 0.5, "zone": 0.25},
            "counter_to": "p",
            "approaches": [
                {
                    "id": "p",
                    "label_es": "P",
                    "price_factor": 1,
                    "accept_at": 0.3,
                    "counter_at": None,
                }
            ],
            "pitch_categories": [],
        }
    }
    approach.parse(good)
    bad = {"influencer_approach": {**good["influencer_approach"], "counter_to": "x"}}
    with pytest.raises(approach.ApproachConfigError):
        approach.parse(bad)
    over = {
        "influencer_approach": {
            **good["influencer_approach"],
            "approaches": [
                {
                    "id": "p",
                    "label_es": "P",
                    "price_factor": 1.5,
                    "accept_at": 0.3,
                    "counter_at": None,
                }
            ],
        }
    }
    with pytest.raises(approach.ApproachConfigError):
        approach.parse(over)
    with pytest.raises(approach.ApproachConfigError):
        approach.parse({})


def test_002_fr14_template_names_the_price_and_declines_without_one(acfg, ccfg):
    i, cf = inf(ccfg, INGLES), form()
    ok = approach.decide(i, "paid_post", None, cf, ccfg, acfg)
    text = approach.template_es(i, ok, acfg)
    assert "USD 123" in text and "Tincho Arregui" in text
    no = approach.decide(inf(ccfg, ROSARIO), "paid_post", None, cf, ccfg, acfg)
    assert no.decision == "decline"
    assert not any(ch.isdigit() for ch in approach.template_es(inf(ccfg, ROSARIO), no, acfg))
    assert approach.usd_es(1234.5) == "USD 1.234,50" and approach.usd_es(61.5) == "USD 61,50"


def test_002_fr14_wording_check_keeps_the_facts(acfg, ccfg):
    i, cf = inf(ccfg, INGLES), form()
    ok = approach.decide(i, "paid_post", None, cf, ccfg, acfg)  # USD 123
    assert influencer_wording.usable("Dale, va por USD 123.", ok)
    assert not influencer_wording.usable("Dale, va por USD 99.", ok)  # a different price
    assert not influencer_wording.usable("Dale, USD 123 y 3 posts.", ok)  # an extra number
    assert not influencer_wording.usable("Dale, va gratis.", ok)  # no price at all
    assert not influencer_wording.usable("Dale, USD 123 — trato.", ok)
    assert not influencer_wording.usable("x" * 401, ok)
    no = approach.decide(inf(ccfg, ROSARIO), "paid_post", None, cf, ccfg, acfg)
    assert influencer_wording.usable("Gracias, pero no.", no)
    assert not influencer_wording.usable("Gracias, pero te hago USD 50.", no)


# ---- HTTP ----


@pytest.fixture(scope="module")
def settings() -> Iterator:
    with fresh_db() as s:
        yield s


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as cl:
        cl.app.state.clock = lambda: ba(18, "21:00")
        yield cl


def go(c, h, influencer, approach_id, pitch=None):
    body = {"influencer_id": influencer, "approach": approach_id}
    if pitch is not None:
        body["pitch"] = pitch
    return c.post("/influencers/approaches", headers=h, json=body)


def sql(settings, query, *args):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(query, args).fetchall()


def test_002_fr14_http_options_prices_come_from_the_formula(c):
    h = ready(c, "LAA111")
    o = c.get("/influencers/approaches/options", headers=h).json()
    assert [a["id"] for a in o["approaches"]] == [
        "paid_post",
        "ambassador",
        "collab",
        "discount_code",
    ]
    prices = next(i for i in o["influencers"] if i["id"] == INGLES)["prices"]
    assert prices == {"paid_post": 123.0, "ambassador": 98.4, "collab": 61.5, "discount_code": 86.1}
    assert c.get("/influencers/approaches/options").status_code == 401


def test_002_fr14_http_same_inputs_same_reply_and_it_is_stored_once(c, settings):
    h = ready(c, "LAB222")
    first = go(c, h, INGLES, "collab", "Tu comunidad lo prueba gratis")
    assert first.status_code == 201, first.text
    body = first.json()
    assert (
        body["decision"] == "accept" and body["price_usd"] == 61.5 and body["price_factor"] == 0.5
    )
    assert "USD 61,50" in body["wording"] and body["pitch_category"] == "audience"
    again = go(c, h, INGLES, "collab", "tu comunidad, probá gratis")  # same category: same inputs
    assert again.status_code == 200
    assert again.json() == body | {"repeated": True}
    assert sql(settings, "select count(*) from influencer_approach where team_id = 'la-b'") == [
        (1,)
    ]
    assert [r["id"] for r in c.get("/influencers/approaches", headers=h).json()] == [body["id"]]


def test_002_fr14_http_counter_then_accept_makes_a_deal(c):
    h = ready(c, "LAC333")
    r = go(c, h, INGLES, "ambassador", "urgente, ya mismo")  # pushy: 0.6, a counter
    body = r.json()
    assert (body["decision"], body["offered_approach"], body["price_usd"]) == (
        "counter",
        "paid_post",
        123.0,
    )
    assert c.get("/influencers/deals", headers=h).json() == []  # a counter is not a deal yet
    ok = c.post(f"/influencers/approaches/{body['id']}/accept", headers=h)
    assert ok.status_code == 201, ok.text
    deal = ok.json()
    assert (
        deal["decision"] == "accept"
        and deal["price_usd"] == 123.0
        and deal["counter_of"] == body["id"]
    )
    assert c.post(f"/influencers/approaches/{body['id']}/accept", headers=h).status_code == 200
    assert [d["influencer_id"] for d in c.get("/influencers/deals", headers=h).json()] == [INGLES]
    # one deal per influencer at a time
    blocked = go(c, h, INGLES, "paid_post")
    assert blocked.status_code == 409 and "acuerdo" in blocked.json()["detail"]


def test_002_fr14_http_only_a_current_counter_can_be_accepted(c):
    h = ready(c, "LAD444")
    acc = go(c, h, INGLES, "paid_post").json()
    assert c.post(f"/influencers/approaches/{acc['id']}/accept", headers=h).status_code == 422
    assert c.post("/influencers/approaches/999999/accept", headers=h).status_code == 404
    other = ready(c, "LAE555")
    assert c.post(f"/influencers/approaches/{acc['id']}/accept", headers=other).status_code == 404


def test_002_fr14_http_decline_has_no_price_and_no_deal(c, settings):
    h = ready(c, "LAF666")
    r = go(c, h, ROSARIO, "paid_post")  # another vertical, and Rosario isn't this team's zone
    assert r.status_code == 201 and r.json()["decision"] == "decline"
    assert r.json()["price_usd"] is None and not any(ch.isdigit() for ch in r.json()["wording"])
    assert c.get("/influencers/deals", headers=h).json() == []
    # a different approach is a new try, with its own reply
    assert go(c, h, ROSARIO, "collab").json()["id"] != r.json()["id"]


def test_002_fr14_http_rejects_bad_input(c):
    h = ready(c, "LAG777")
    assert go(c, h, "inf-nadie", "collab").status_code == 422
    assert go(c, h, INGLES, "sponsor").status_code == 422
    r = go(c, h, INGLES, "collab", "x" * 501)
    assert r.status_code == 422
    assert go(c, h, INGLES, "collab", "x" * 500).status_code == 201
    assert c.post("/influencers/approaches", json={}).status_code == 401
    org = auth(c, "ORG001")
    assert go(c, org, INGLES, "collab").status_code == 403


def test_002_fr14_http_deal_prices_the_next_launch_then_is_used_up(c, settings):
    h = ready(c, "LAH888")
    deal = go(c, h, INGLES, "collab", "tu comunidad").json()
    assert deal["decision"] == "accept" and deal["price_usd"] == 61.5
    budget = {"instagram_usd": 100, "influencers": [{"id": INGLES}]}
    r = c.post("/launches", headers=h, json=budget)
    assert r.status_code == 201, r.text
    spend = sql(
        settings,
        "select amount_usd, category from cash_entry where team_id = 'la-h' and ref = 'launch:1'"
        " and category = 'influencer'",
    )
    assert [(float(a), cat) for a, cat in spend] == [(-61.5, "influencer")]
    assert c.get("/influencers/deals", headers=h).json() == []  # used up
    at(c, 18, "23:00")  # window 2
    try:
        r2 = c.post("/launches", headers=h, json=budget)
        assert r2.status_code == 201, r2.text
    finally:
        at(c, 18, "21:00")
    spend2 = sql(
        settings,
        "select amount_usd from cash_entry where team_id = 'la-h' and ref = 'launch:2'"
        " and category = 'influencer'",
    )
    assert [float(a) for (a,) in spend2] == [-123.0]  # back to the list price


def test_002_fr14_http_a_launch_without_the_influencer_keeps_the_deal(c, settings):
    h = ready(c, "LAI999")
    assert go(c, h, INGLES, "paid_post").status_code == 201
    r = c.post("/launches", headers=h, json={"instagram_usd": 50})
    assert r.status_code == 201, r.text
    assert [d["influencer_id"] for d in c.get("/influencers/deals", headers=h).json()] == [INGLES]


def test_002_fr14_http_team_isolation_and_append_only(c, settings):
    ha, hb = auth(c, "LAB222"), auth(c, "LAC333")
    assert {r["id"] for r in c.get("/influencers/approaches", headers=ha).json()}.isdisjoint(
        {r["id"] for r in c.get("/influencers/approaches", headers=hb).json()}
    )
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'la-b', true)")
            n = conn.execute("select count(*) from influencer_approach where team_id = 'la-c'")
            assert n.fetchone()[0] == 0
        with pytest.raises(psycopg.Error):
            conn.execute("update influencer_approach set wording = 'x'")
        with pytest.raises(psycopg.Error):
            conn.execute("delete from influencer_approach")


# ---- LLM wording (fake backend only) ----


def llm_client(settings, script):
    s = type(settings)(**{**settings.model_dump(), "influencer_llm": True})
    backend = FakeLLM(script)
    return TestClient(create_app(s, backend=backend)), backend


def test_002_fr14_llm_wording_is_used_only_when_it_keeps_the_facts(settings):
    good = "Dale, me copa. Lo hacemos por USD 123 y listo."
    bad_price = "Dale, lo hacemos por USD 10."
    with llm_client(settings, [text_reply(good), text_reply(bad_price)])[0] as cl:
        cl.app.state.clock = lambda: ba(18, "21:00")
        h = ready(cl, "LAJ101")
        r = go(cl, h, INGLES, "paid_post")
        assert r.json()["wording"] == good
        assert r.json()["wording_by"] == "llm"  # #164
        assert go(cl, h, INGLES, "paid_post").json()["wording_by"] == "llm"  # the repeat
        h2 = ready(cl, "LAM104")
        r2 = go(cl, h2, INGLES, "collab")  # the model lies about the price
        assert r2.json()["decision"] == "accept"
        assert r2.json()["wording_by"] == "template"
        assert "USD 61,50" in r2.json()["wording"] and bad_price not in r2.json()["wording"]
    assert sql(
        settings,
        "select wording_by from influencer_approach where team_id in ('la-j', 'la-m') order by id",
    ) == [
        ("llm",),
        ("template",),
    ]


def test_002_fr14_llm_failure_falls_back_to_the_template_and_repeats_do_not_call_it(settings):
    def boom(messages):
        raise RuntimeError("bedrock down")

    cl, backend = llm_client(settings, boom)
    with cl:
        cl.app.state.clock = lambda: ba(18, "21:00")
        h = ready(cl, "LAK102")
        r = go(cl, h, INGLES, "paid_post")
        assert r.status_code == 201 and "USD 123" in r.json()["wording"]
        calls = len(backend.calls)
        assert calls == 1
        assert go(cl, h, INGLES, "paid_post").status_code == 200
        assert len(backend.calls) == calls  # the stored reply is the cache


def test_002_fr14_no_model_call_on_the_default_fake_backend(settings):
    backend = FakeLLM([])  # an unexpected call raises AssertionError("script exhausted")
    with TestClient(create_app(settings, backend=backend)) as cl:
        cl.app.state.clock = lambda: ba(18, "21:00")
        h = ready(cl, "LAL103")
        assert go(cl, h, INGLES, "paid_post").status_code == 201
    assert backend.calls == []
