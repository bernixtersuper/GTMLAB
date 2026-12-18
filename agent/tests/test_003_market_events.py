"""Diario de la noche: broadcast market events (spec 003 FR-14, BR-11, design §2.6, §4
`/organizer/market/events`).

The fair comparison for "launch 3 converts lower than the same form would have before the event"
runs one timeline in two fresh databases that differ only in the diario: same teams, canvas,
budget, launch numbers and clock. The engine is deterministic (FR-17), so every difference in
the "news" database comes from the event.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.engine.events import MarketEvent, budget_factor_at, in_force, pct_change_es
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.test_003_launch_http import BUDGET, CANVAS, TEAMS, fresh_db

T0 = datetime(2026, 12, 19, 6, 30, tzinfo=UTC)  # 03:30 Buenos Aires


def ev(id: int, factor: float, minutes: int, withdraws: int | None = None) -> MarketEvent:
    return MarketEvent(
        id=id,
        kind="budget_shift",
        params={"factor": factor},
        headline_es=f"Noticia {id}",
        body_es="",
        published_by="org-1",
        published_at=T0 + timedelta(minutes=minutes),
        withdraws=withdraws,
    )


# ---- pure (engine/events.py) ----


def test_003_fr14_no_events_is_factor_one():
    assert budget_factor_at([], T0) == 1.0


def test_003_fr14_factor_is_product_of_events_published_at_or_before():
    events = [ev(1, 0.85, 0), ev(2, 0.9, 30)]
    assert budget_factor_at(events, T0 - timedelta(seconds=1)) == 1.0
    assert budget_factor_at(events, T0) == 0.85  # published_at <= at
    assert budget_factor_at(events, T0 + timedelta(minutes=29)) == 0.85
    assert budget_factor_at(events, T0 + timedelta(minutes=30)) == pytest.approx(0.85 * 0.9)


def test_003_fr14_withdrawal_cancels_the_event_from_its_own_time_on():
    # the withdrawal row carries the inverse factor for the log, but it is not multiplied
    events = [ev(1, 0.85, 0), ev(2, 1 / 0.85, 60, withdraws=1)]
    assert budget_factor_at(events, T0 + timedelta(minutes=59)) == 0.85
    assert budget_factor_at(events, T0 + timedelta(minutes=60)) == 1.0  # exactly, no residue
    assert in_force(events, T0 + timedelta(minutes=60)) == []


def test_003_fr14_withdrawal_leaves_other_events_in_force():
    events = [ev(1, 0.85, 0), ev(2, 1.1, 10), ev(3, 1 / 0.85, 20, withdraws=1)]
    assert budget_factor_at(events, T0 + timedelta(minutes=20)) == 1.1


def test_003_fr14_factor_is_independent_of_input_order():
    events = [ev(2, 0.9, 30), ev(1, 0.85, 0)]
    assert budget_factor_at(events, T0 + timedelta(hours=1)) == budget_factor_at(
        list(reversed(events)), T0 + timedelta(hours=1)
    )


def test_003_fr14_pct_change_copy():
    assert pct_change_es(0.85) == "bajó un 15 %"
    assert pct_change_es(1.125) == "subió un 12,5 %"
    assert pct_change_es(1.0) == "no cambió"


# ---- HTTP: one timeline, with and without the diario ----

STAFF = [
    ("org-1", "organizer", "ORG001", "Organizadora"),
    ("men-1", "mentor", "MEN001", "Mentora"),
    ("jur-1", "juror", "JUR001", "Jurado"),
]
LAUNCHER = (
    "LAA111"  # la-a: launch 1 (window 1) and 2 (window 2) before the diario, 3 (window 3) after
)
LATE = "LAB222"  # la-b: first launch after the diario was withdrawn
SURVEY = {
    "question_kind": "behaviour",
    "target": "lectura",
    "wording": "¿Ya pagás por libros o suscripciones de lectura?",
}
NEWS = {
    "kind": "budget_shift",
    "params": {"factor": 0.85},
    "headline_es": "Se achica el bolsillo: el consumo cae un 15 %",
    "body_es": "Una suba de tarifas recorta lo que la gente gasta en cosas que no son urgentes.",
}


def ba(day: int, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=UTC) + timedelta(hours=3)


@dataclass
class Run:
    settings: Settings
    launches: dict[int, dict[str, Any]] = field(default_factory=dict)  # la-a launch_no -> row
    late: dict[str, Any] = field(default_factory=dict)  # la-b launch 1
    survey: dict[str, Any] = field(default_factory=dict)
    before_publish: list[dict[str, Any]] = field(default_factory=list)  # la-a launches, as stored
    published: dict[str, Any] = field(default_factory=dict)
    withdrawn: dict[str, Any] = field(default_factory=dict)


@contextmanager
def staffed_db() -> Iterator[Settings]:
    with fresh_db() as s:
        with psycopg.connect(s.database_url, autocommit=True) as conn:
            for sid, role, code, name in STAFF[1:]:
                conn.execute(
                    "insert into staff (id, role, code, name) values (%s, %s, %s, %s)",
                    (sid, role, code, name),
                )
        yield s


def auth(c: TestClient, code: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def ready(c: TestClient, code: str) -> dict[str, str]:
    h = auth(c, code)
    assert c.post("/form", headers=h, json={"fields": CANVAS}).status_code == 201
    assert c.post("/vertical", headers=h, json={"vertical_id": "a"}).status_code == 201
    return h


def launch(c: TestClient, h: dict[str, str]) -> dict[str, Any]:
    r = c.post("/launches", headers=h, json=BUDGET)
    assert r.status_code == 201, r.text
    return r.json()


def stored(s: Settings, team: str) -> list[dict[str, Any]]:
    with psycopg.connect(s.database_url) as conn:
        cur = conn.execute(
            "select launch_no, traction, ran_at from launch where team_id = %s order by launch_no",
            (team,),
        )
        return [dict(zip(("launch_no", "traction", "ran_at"), r, strict=True)) for r in cur]


def timeline(s: Settings, *, diario: bool) -> Run:
    run = Run(s)
    with TestClient(create_app(s, backend=FakeLLM([]))) as c:
        clock = {"now": ba(18, "21:00")}
        c.app.state.clock = lambda: clock["now"]
        org = auth(c, "ORG001")
        h = ready(c, LAUNCHER)
        run.launches[1] = launch(c, h)  # window 1
        clock["now"] = ba(18, "23:00")
        run.launches[2] = launch(c, h)  # window 2: one launch per window (#62)
        run.before_publish = stored(s, "la-a")

        clock["now"] = ba(18, "23:30")
        if diario:
            r = c.post("/organizer/market/events", headers=org, json=NEWS)
            assert r.status_code == 201, r.text
            run.published = r.json()

        clock["now"] = ba(19, "02:00")
        run.launches[3] = launch(c, h)  # window 3
        r = c.post("/surveys", headers=h, json=SURVEY)
        assert r.status_code == 201, r.text
        run.survey = r.json()

        clock["now"] = ba(19, "02:15")
        if diario:
            r = c.post(f"/organizer/market/events/{run.published['id']}/withdraw", headers=org)
            assert r.status_code == 201, r.text
            run.withdrawn = r.json()

        clock["now"] = ba(19, "02:20")
        run.late = launch(c, ready(c, LATE))
    return run


@pytest.fixture(scope="module")
def calm() -> Iterator[Run]:
    with staffed_db() as s:
        yield timeline(s, diario=False)


@pytest.fixture(scope="module")
def news() -> Iterator[Run]:
    with staffed_db() as s:
        yield timeline(s, diario=True)


@pytest.fixture(scope="module")
def c(news: Run) -> Iterator[TestClient]:
    with TestClient(create_app(news.settings, backend=FakeLLM([]))) as cl:
        cl.app.state.clock = lambda: ba(19, "02:40")
        yield cl


def test_003_fr14_event_lowers_launch_3_conversion(calm, news):
    before, after = calm.launches[3]["traction"], news.launches[3]["traction"]
    assert after["inputs_hash"] != before["inputs_hash"]  # the factor is an input
    assert after["reach"] == before["reach"]  # the diario changes who buys, not who sees it
    assert after["buyers"] < before["buyers"]
    assert after["conversion"] < before["conversion"]


def test_003_fr14_launches_before_the_event_are_unchanged(calm, news):
    for n in (1, 2):
        assert news.launches[n]["traction"] == calm.launches[n]["traction"]
    # and publishing (then withdrawing) didn't rewrite what was stored
    after = stored(news.settings, "la-a")
    assert [r["traction"] for r in after[:2]] == [r["traction"] for r in news.before_publish]


def test_003_fr14_withdraw_restores_the_factor_for_later_launches(calm, news):
    assert news.late["traction"] == calm.late["traction"]  # byte for byte, same as no event
    assert stored(news.settings, "la-a")[2]["traction"] == news.launches[3]["traction"]


def test_003_fr14_encuestas_reflect_the_news(calm, news):
    assert news.survey["sample_size"] == calm.survey["sample_size"]
    assert news.survey["yes"] < calm.survey["yes"]


def test_003_fr14_publish_shape(news):
    p = news.published
    assert p["kind"] == "budget_shift"
    assert p["params"] == {"factor": 0.85}
    assert p["headline_es"] == NEWS["headline_es"]
    assert p["body_es"] == NEWS["body_es"]
    assert p["published_by"] == "org-1"
    assert datetime.fromisoformat(p["published_at"]) == ba(18, "23:30")
    assert p["withdraws"] is None
    assert p["case_id"].startswith("live-")


def test_003_fr14_every_team_gets_the_case(news, c):
    for _, code, _ in TEAMS:
        r = c.get("/cases", headers=auth(c, code))
        assert r.status_code == 200, r.text
        mine = {x["case_id"]: x for x in r.json()}
        case = mine[news.published["case_id"]]
        assert case["title"] == NEWS["headline_es"]
        assert case["live"] is True
        assert case["category"] == "mercado"
        assert case["required"] is False
        assert NEWS["body_es"] in case["narrative"]
        assert "bajó un 15 %" in case["narrative"]
        assert "próximos lanzamientos" in case["narrative"]
        assert news.withdrawn["case_id"] in mine  # the withdrawal is news too


def test_003_fr14_case_due_at_next_launch_close(news, c):
    assert c.get("/cases", headers=auth(c, "LAC333")).status_code == 200
    with psycopg.connect(news.settings.database_url) as conn:
        row = conn.execute(
            "select due_at from case_instance where team_id = 'la-c' and case_id = %s",
            (news.published["case_id"],),
        ).fetchone()
    assert row is not None
    # la-c first read the case at 02:40, after cierre-l2 (01:30): due at cierre-l3
    assert row[0] == datetime.fromisoformat("2026-12-19T04:30:00-03:00")


def test_003_br11_list_newest_first_with_who_and_when(news, c):
    for code in ("ORG001", "MEN001"):
        r = c.get("/organizer/market/events", headers=auth(c, code))
        assert r.status_code == 200, r.text
        ids = [e["id"] for e in r.json()]
        assert ids == sorted(ids, reverse=True)
    w, p = r.json()[:2]
    assert (p["id"], w["withdraws"]) == (news.published["id"], news.published["id"])
    assert w["params"] == {}  # a withdrawal carries no factor (#170)
    assert w["published_by"] == "org-1"
    assert datetime.fromisoformat(w["published_at"]) == ba(19, "02:15")
    assert p["withdrawn_by"] == w["id"]
    assert w["withdrawn_by"] is None


def test_003_br11_withdraw_twice_or_a_withdrawal_is_409(news, c):
    org = auth(c, "ORG001")
    again = c.post(f"/organizer/market/events/{news.published['id']}/withdraw", headers=org)
    assert again.status_code == 409
    assert "ya" in again.json()["detail"].lower()
    w = c.post(f"/organizer/market/events/{news.withdrawn['id']}/withdraw", headers=org)
    assert w.status_code == 409
    assert c.post("/organizer/market/events/99999/withdraw", headers=org).status_code == 404


def test_003_br11_events_are_append_only(news):
    with psycopg.connect(news.settings.database_url) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("delete from market_event")
        conn.rollback()
        with pytest.raises(psycopg.Error):
            conn.execute("update market_event set params = '{\"factor\": 1}'")


def test_003_fr14_role_guards(c):
    team, mentor, juror = auth(c, "LAC333"), auth(c, "MEN001"), auth(c, "JUR001")
    assert c.get("/organizer/market/events", headers=team).status_code == 403
    assert c.get("/organizer/market/events", headers=juror).status_code == 403
    for h in (team, mentor, juror):
        assert c.post("/organizer/market/events", headers=h, json=NEWS).status_code == 403
        assert c.post("/organizer/market/events/1/withdraw", headers=h).status_code == 403


def test_003_fr14_teams_cannot_read_the_table(news):
    with psycopg.connect(news.settings.database_url) as conn:
        conn.execute("set role gtmlab_app")
        conn.execute("select set_config('app.role', 'team', false)")
        conn.execute("select set_config('app.team_id', 'la-a', false)")
        assert conn.execute("select count(*) from market_event").fetchone() == (0,)


@pytest.mark.parametrize(
    "patch",
    [
        {"params": {"factor": 0.49}},
        {"params": {"factor": 1.51}},
        {"params": {}},
        {"params": {"factor": "mucho"}},
        {"kind": "rate_hike"},
        {"headline_es": ""},
    ],
)
def test_003_fr14_invalid_event_is_422(c, patch):
    r = c.post("/organizer/market/events", headers=auth(c, "ORG001"), json={**NEWS, **patch})
    assert r.status_code == 422, r.text


def test_170_fr14_budget_factor_in_force_follows_publish_and_withdraw(news):
    """Publish A (0.85) and B (0.90) -> 0.765; withdraw A -> 0.90; withdraw B -> 1.00."""
    with TestClient(create_app(news.settings, backend=FakeLLM([]))) as c:
        clock = {"now": ba(19, "03:00")}
        c.app.state.clock = lambda: clock["now"]
        org = auth(c, "ORG001")

        def factor() -> float:
            r = c.get("/organizer/market/budget-factor", headers=org)
            assert r.status_code == 200, r.text
            return r.json()["factor"]

        def publish(f: float, name: str) -> int:
            clock["now"] += timedelta(minutes=1)
            r = c.post(
                "/organizer/market/events",
                headers=org,
                json={**NEWS, "params": {"factor": f}, "headline_es": name},
            )
            assert r.status_code == 201, r.text
            return r.json()["id"]

        def withdraw(i: int) -> dict[str, Any]:
            clock["now"] += timedelta(minutes=1)
            r = c.post(f"/organizer/market/events/{i}/withdraw", headers=org)
            assert r.status_code == 201, r.text
            return r.json()

        assert factor() == 1.0  # the module's event was already withdrawn
        a, b = publish(0.85, "Noticia A"), publish(0.90, "Noticia B")
        assert factor() == pytest.approx(0.765)
        assert (
            c.get("/organizer/market/budget-factor", headers=auth(c, "MEN001")).status_code == 200
        )

        wa = withdraw(a)
        assert factor() == pytest.approx(0.90)
        assert "× 0,90" in _narrative_of(news, c, wa)
        wb = withdraw(b)
        assert factor() == 1.0
        assert "× 1,00" in _narrative_of(news, c, wb)

        rows = c.get("/organizer/market/events", headers=org).json()
        withdrawals = [e for e in rows if e["withdraws"] is not None]
        assert len(withdrawals) >= 3
        assert all(e["params"] == {} for e in withdrawals)


def _narrative_of(news: Run, c: TestClient, event: dict[str, Any]) -> str:
    cases = c.get("/cases", headers=auth(c, "LAA111")).json()
    return next(x["narrative"] for x in cases if x["case_id"] == event["case_id"])
