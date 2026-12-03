"""Spec 002 §3.2–3.3: case triggers are a pure function of team data (BR-02, FR-02, FR-04, FR-24)."""

from datetime import UTC, datetime, timedelta

from gtmlab_agent.cases.triggers import CaseDef, Snapshot, evaluate, plan_wave

NOW = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)


def d(id: str, trigger: dict, required: bool = False, ord: int = 0) -> CaseDef:
    return CaseDef(id=id, version=1, required=required, trigger=trigger, ord=ord, source="library")


def launch(no: int, by_zone: list[dict], conversion: float = 2.0, **kw) -> dict:
    return {"launch_no": no, "traction": {"conversion": conversion, "by_zone": by_zone, **kw}}


ZONES = [
    {"zone": "CABA", "reached": 1000, "buyers": 30, "conversion": 3.0},
    {"zone": "GBA Sur", "reached": 800, "buyers": 4, "conversion": 0.5},
]


def snap(**kw) -> Snapshot:
    base = {
        "form": {"zones": ["CABA"], "price_usd": 10},
        "forms": [],
        "launches": [],
        "resolutions": {},
        "cash_usd": 10000.0,
    }
    return Snapshot(**{**base, **kw})


def test_002_fr02_zone_gap_fires_with_the_values_that_met_it():
    defs = [
        d(
            "zona-fria",
            {"type": "zone_conversion_gap", "min_overall_pct": 1.0, "max_zone_ratio": 0.5},
        )
    ]
    fired = evaluate(defs, snap(launches=[launch(1, ZONES)]), NOW)
    assert [f.case_id for f in fired] == ["zona-fria"]
    v = fired[0].values
    assert v["zone_low"] == "GBA Sur" and v["zone_high"] == "CABA"
    assert v["zone_low_conv"] == 0.5 and v["zone_high_conv"] == 3.0


def test_002_fr02_zone_gap_silent_without_a_gap():
    even = [{**z, "conversion": 2.0} for z in ZONES]
    defs = [
        d(
            "zona-fria",
            {"type": "zone_conversion_gap", "min_overall_pct": 1.0, "max_zone_ratio": 0.5},
        )
    ]
    assert evaluate(defs, snap(launches=[launch(1, even)]), NOW) == []


def test_002_br02_same_data_same_cases():
    defs = [d("a", {"type": "after_launch", "n": 1}), d("b", {"type": "fee_share", "min_pct": 4})]
    s = snap(
        launches=[launch(1, ZONES)], form={"zones": ["CABA"], "price_usd": 10, "card_fee_pct": 6}
    )
    assert evaluate(defs, s, NOW) == evaluate(defs, s, NOW)


def test_002_fr02_fee_share():
    defs = [d("comision", {"type": "fee_share", "min_pct": 4})]
    assert evaluate(defs, snap(form={"price_usd": 10, "card_fee_pct": 3}), NOW) == []
    fired = evaluate(defs, snap(form={"price_usd": 10, "card_fee_pct": 6}), NOW)
    assert fired[0].values == {"fee_pct": 6, "price_usd": 10, "fee_usd": 0.6}


def test_002_fr02_zone_added_compares_with_first_form():
    defs = [d("cordoba", {"type": "zone_added", "zone": "Córdoba"})]
    first = {"zones": ["CABA"]}
    assert evaluate(defs, snap(forms=[first], form={"zones": ["CABA"]}), NOW) == []
    fired = evaluate(defs, snap(forms=[first], form={"zones": ["CABA", "Córdoba"]}), NOW)
    assert fired[0].values == {"zone": "Córdoba"}


def test_002_fr02_time_trigger():
    defs = [d("inversor", {"type": "at", "at": "2026-12-19T04:30:00-03:00"})]
    assert evaluate(defs, snap(), NOW) == []
    later = datetime(2026, 12, 19, 7, 31, tzinfo=UTC)
    assert [f.case_id for f in evaluate(defs, snap(), later)] == ["inversor"]


def test_002_fr24_chained_case_needs_the_resolution_and_a_later_launch():
    defs = [
        d(
            "margen",
            {
                "type": "resolution_chosen",
                "case": "zona-fria",
                "option": "bajar precio",
                "after_launch": True,
            },
        )
    ]
    res = {"zona-fria": {"chosen": "Bajar precio", "after_launch_no": 1}}
    assert evaluate(defs, snap(resolutions=res, launches=[launch(1, ZONES)]), NOW) == []
    fired = evaluate(
        defs, snap(resolutions=res, launches=[launch(1, ZONES), launch(2, ZONES)]), NOW
    )
    assert [f.case_id for f in fired] == ["margen"]
    other = {"zona-fria": {"chosen": "Cambiar canal", "after_launch_no": 1}}
    assert (
        evaluate(defs, snap(resolutions=other, launches=[launch(1, ZONES), launch(2, ZONES)]), NOW)
        == []
    )


def test_002_fr26_cash_below():
    defs = [d("caja", {"type": "cash_below", "usd": 3000})]
    assert evaluate(defs, snap(cash_usd=5000.0), NOW) == []
    assert evaluate(defs, snap(cash_usd=2500.0), NOW)[0].values == {"cash_usd": 2500.0}


def test_002_fr02_all_combines():
    defs = [
        d(
            "x",
            {
                "type": "all",
                "of": [{"type": "after_launch", "n": 1}, {"type": "fee_share", "min_pct": 4}],
            },
        )
    ]
    s = snap(launches=[launch(1, ZONES)], form={"price_usd": 10, "card_fee_pct": 6})
    assert evaluate(defs, s, NOW)[0].values["fee_pct"] == 6
    assert evaluate(defs, snap(form={"price_usd": 10, "card_fee_pct": 6}), NOW) == []


def test_002_fr04_wave_shows_one_required_and_two_optional():
    fired = [
        d("r1", {}, True, 0),
        d("r2", {}, True, 1),
        d("o1", {}, False, 2),
        d("o2", {}, False, 3),
        d("o3", {}, False, 4),
    ]
    shown, queued = plan_wave(fired, open_count=0)
    assert [c.id for c in shown] == ["r1", "o1", "o2"]
    assert [c.id for c in queued] == ["r2", "o3"]


def test_002_fr04_never_more_than_three_open():
    fired = [d("r1", {}, True), d("o1", {}, False, 1)]
    shown, queued = plan_wave(fired, open_count=2)
    assert [c.id for c in shown] == ["r1"] and [c.id for c in queued] == ["o1"]


def test_002_fr03_live_cases_skip_the_cap():
    live = CaseDef(id="live-1", version=1, required=True, trigger={}, ord=0, source="live")
    shown, queued = plan_wave([live], open_count=3)
    assert [c.id for c in shown] == ["live-1"] and queued == []


def test_002_fr04_due_next_launch_close():
    from gtmlab_agent.cases.triggers import due_at

    closes = [datetime(2026, 12, 19, 1, 30, tzinfo=UTC), datetime(2026, 12, 19, 7, 30, tzinfo=UTC)]
    assert due_at("next_launch_close", NOW, closes) == closes[0]
    assert due_at({"hours": 2}, NOW, closes) == NOW + timedelta(hours=2)
    assert due_at("next_launch_close", closes[1] + timedelta(minutes=1), closes) is None
