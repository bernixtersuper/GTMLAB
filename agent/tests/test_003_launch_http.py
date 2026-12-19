"""Launch API (spec 003 FR-17, NFR-03, design §2.5, §2.8, §4 Team): `GET /launches/window`,
`POST /launches`, cash charge and revenue, and the 004 vertical wired into feed, classifier and
encuestas."""

import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.launches import window
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"

TEAMS = [
    ("la-a", "LAA111", "Lanza A"),
    ("la-b", "LAB222", "Lanza B"),
    ("la-c", "LAC333", "Lanza C (sin vertical)"),
    ("la-d", "LAD444", "Lanza D (sin caja)"),
    ("la-e", "LAE555", "Lanza E (llega tarde)"),
    ("la-f", "LAF666", "Lanza F (alianza)"),
    ("la-g", "LAG777", "Lanza G (concurrencia)"),
    ("la-det", "LADET1", "Lanza determinista"),
    ("la-h", "LAH888", "Lanza H (cripto)"),
    ("la-i", "LAI999", "Lanza I (sin canvas)"),
    ("la-j", "LAJ101", "Lanza J (misma ventana)"),
    ("la-k", "LAK102", "Lanza K (se salta la ventana 1)"),
    ("la-l", "LAL103", "Lanza L (solo ventana 3)"),
    ("la-m", "LAM104", "Lanza M (tras cierre-l3)"),
    ("la-n", "LAN105", "Lanza N (cronograma movido)"),
    ("la-o", "LAO106", "Lanza O (acumula ventanas)"),
    ("la-p", "LAP107", "Lanza P (chance extra)"),
    ("la-q", "LAQ108", "Lanza Q (chance extra tras cierre)"),
]

CANVAS = {
    "name": "Hablá Ya",
    "problem": "Aprender inglés es caro y aburrido",
    "value_prop": "Clases de conversación en inglés por app",
    "icp": "Jóvenes de 18 a 30 que quieren mejorar su inglés para trabajar",
    "price_usd": 12,
    "pricing_model": "suscripción mensual",
    "zones": ["CABA", "GBA Norte"],
}
CRIPTO = {
    **{k: v for k, v in CANVAS.items() if k not in ("problem", "value_prop", "icp")},
    "problem": "Comprar cripto es confuso",
    "value_prop": "Una app para comprar bitcoin y stablecoins fácil",
    "icp": "Jóvenes que quieren ahorrar en cripto",
}
VERTICAL_A = {"idiomas", "programacion", "ingreso_universitario", "apoyo_escolar"}
BUDGET = {
    "instagram_usd": 300,
    "tiktok_usd": 0,
    "influencers": [{"id": "inf-ingles-sin-vueltas"}],
    "events": [{"id": "evt-feria-caba"}],
}
TRACTION_KEYS = {
    "reach",
    "clicks",
    "buyers",
    "conversion",
    "cac",
    "revenue_usd",
    "ltv_usd",
    "ltv_cac",
    "pmf_pct",
    "by_zone",
    "by_channel",
    "reasons",
    "engine_version",
    "inputs_hash",
}


def ba(day: int, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=UTC) + timedelta(hours=3)  # -03:00 → UTC


@contextmanager
def fresh_db() -> Iterator[Settings]:
    """A database of its own, migrated, with the market loaded and the test teams inserted."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
        market_path=str(MARKET),
    )
    try:
        with TestClient(create_app(s, backend=FakeLLM([]))):  # boot migrates, loads the market
            pass
        with psycopg.connect(s.database_url, autocommit=True) as conn:
            for tid, code, tname in TEAMS:
                conn.execute(
                    "insert into team (id, code, name) values (%s, %s, %s)", (tid, code, tname)
                )
            conn.execute(
                "insert into staff (id, role, code, name) values"
                " ('org-1','organizer','ORG001','Organizadora')"
            )
        yield s
    finally:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@contextmanager
def client(s: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(s, backend=FakeLLM([]))) as c:
        c.app.state.clock = lambda: ba(18, "21:00")  # inside launch window 1
        yield c


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    with fresh_db() as s:
        yield s


@pytest.fixture(scope="module")
def c(settings):
    with client(settings) as cl:
        yield cl


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def ready(c, code, *, vertical: str | None = "a", form: dict | None = CANVAS) -> dict[str, str]:
    """A team with a canvas and a vertical, as it would be after the Lab."""
    h = auth(c, code)
    if form:
        r = c.post("/form", headers=h, json={"fields": form})
        assert r.status_code == 201, r.text
    if vertical:
        r = c.post("/vertical", headers=h, json={"vertical_id": vertical})
        assert r.status_code == 201, r.text
    return h


def launch(c, h, budget=BUDGET):
    return c.post("/launches", headers=h, json=budget)


def at(c, day: int, hhmm: str) -> None:
    c.app.state.clock = lambda: ba(day, hhmm)


def rows(settings, sql, *args):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(sql, args).fetchall()


# ---- window (pure) ----


CLOSES = [ba(18, "22:30"), ba(19, "01:30"), ba(19, "04:30")]


def test_003_fr17_window_rules():
    w = window(CLOSES, [], ba(18, "22:29"))
    assert (w.window_no, w.next_launch_no, w.can_launch, w.refusal()) == (1, 1, True, None)
    assert w.closes_at == CLOSES[0]
    assert window(CLOSES, [], ba(18, "22:30")).window_no == 2  # the close instant belongs to 2
    # launched in window 1: refused until window 2 opens, and says when
    again = window(CLOSES, [1], ba(18, "22:00"))
    assert not again.can_launch and again.launched_in_window and again.next_opens_at == CLOSES[0]
    assert again.refusal() == "Ya lanzaste en esta ventana. La próxima ventana abre a las 22:30."
    # a missed window 1 costs only window 1
    late = window(CLOSES, [], ba(19, "00:00"))
    assert (late.window_no, late.next_launch_no, late.can_launch) == (2, 1, True)
    assert window(CLOSES, [1], ba(19, "00:00")).can_launch
    assert not window(CLOSES, [1, 2], ba(19, "00:00")).can_launch  # window 2 already used
    last = window(CLOSES, [1, 2], ba(19, "03:00"))
    assert (last.next_launch_no, last.can_launch) == (3, True)
    in_last = window(CLOSES[:2], [1, 2], ba(19, "01:00"))  # a schedule with two closes
    assert in_last.next_opens_at is None
    assert in_last.refusal() == "Ya lanzaste en esta ventana. No quedan más ventanas."
    # stacked: window n allows n launches in total, so missed windows carry over
    assert window(CLOSES, [2], ba(19, "00:00")).can_launch  # missed 1, one done in 2
    assert not window(CLOSES, [2, 2], ba(19, "00:00")).can_launch  # 2 done by window 2
    assert window(CLOSES, [3], ba(19, "03:00")).can_launch
    assert window(CLOSES, [3, 3], ba(19, "03:00")).next_launch_no == 3
    early = window(CLOSES, [1], ba(18, "21:00"))  # window 1 still allows only one
    assert not early.can_launch and early.launched_in_window
    over = window(CLOSES, [1], ba(19, "05:00"))
    assert (over.window_no, over.open, over.closes_at) == (None, False, None)
    assert over.refusal() == "La última ventana de lanzamiento cerró a las 04:30."
    done = window(CLOSES, [1, 2, 3], ba(18, "21:00"))
    assert (done.next_launch_no, done.can_launch) == (None, False)
    assert done.refusal() == "Ya hiciste los 3 lanzamientos."
    missing = window([], [], ba(18, "21:00"))
    assert not missing.open and "cronograma" in (missing.refusal() or "")


# ---- window (HTTP) ----


def test_003_fr17_window_before_any_launch(c):
    h = ready(c, "LAB222")
    r = c.get("/launches/window", headers=h)
    assert r.status_code == 200, r.text
    w = r.json()
    assert w == {
        "next_launch_no": 1,
        "window_no": 1,
        "can_launch": True,
        "launched_in_window": False,
        "next_opens_at": datetime.fromisoformat(
            "2026-12-18T22:30:00-03:00"
        ).isoformat(),  # window 2
        "closes_at": datetime.fromisoformat("2026-12-18T22:30:00-03:00").isoformat(),
        "open": True,
        "cash_usd": 10000.0,
        "launches_done": 0,
        "max_launches": 3,
        "windows": 3,
        "extra_launches": 0,
        "available": 1,
    }


# ---- three launches, then 409 ----


def test_003_fr17_three_launches_then_the_fourth_is_refused(c, settings):
    h = ready(c, "LAA111")
    t0 = time.perf_counter()
    first = launch(c, h)
    assert first.status_code == 201, first.text
    assert time.perf_counter() - t0 < 5  # NFR-03: one launch over 10,000 personas
    body = first.json()
    assert body["launch_no"] == 1 and body["form_version"] == 1
    assert TRACTION_KEYS <= set(body["traction"])
    assert body["traction"]["buyers"] > 0 and body["traction"]["revenue_usd"] > 0
    assert body["budget"] == {
        "instagram_usd": 300.0,
        "tiktok_usd": 0.0,
        "influencers": [{"id": "inf-ingles-sin-vueltas", "shared_with": None}],
        "events": [{"id": "evt-feria-caba", "shared_with": None}],
    }
    assert body["budget_usd"] == body["traction"]["spend_usd"] == 773.0
    assert isinstance(body["warnings"], list)

    w = c.get("/launches/window", headers=h).json()
    assert w["next_launch_no"] == 2 and w["launches_done"] == 1 and w["open"] is True
    assert w["window_no"] == 1 and w["launched_in_window"] is True and w["can_launch"] is False
    assert w["closes_at"] == datetime.fromisoformat("2026-12-18T22:30:00-03:00").isoformat()
    assert w["next_opens_at"] == w["closes_at"]

    at(c, 19, "00:30")  # window 2
    assert launch(c, h).json()["launch_no"] == 2
    at(c, 19, "03:00")  # window 3
    try:
        assert launch(c, h).json()["launch_no"] == 3
        fourth = launch(c, h)
        assert fourth.status_code == 409
        assert fourth.json()["detail"] == "Ya hiciste los 3 lanzamientos."
        w = c.get("/launches/window", headers=h).json()
        assert w["open"] is True and w["can_launch"] is False and w["next_launch_no"] is None
        assert w["launches_done"] == 3
    finally:
        at(c, 18, "21:00")
    got = rows(
        settings, "select launch_no, window_no from launch where team_id = 'la-a' order by 1"
    )
    assert [tuple(r) for r in got] == [(1, 1), (2, 2), (3, 3)]


def test_003_fr17_ledger_shows_spend_lines_and_revenue(c, settings):
    h = auth(c, "LAA111")  # launched in the test above
    cash = c.get("/cash", headers=h).json()
    l1 = [e for e in cash["entries"] if e["ref"] == "launch:1"]
    spend = sorted((e["category"], e["amount_usd"]) for e in l1 if e["amount_usd"] < 0)
    assert spend == [("influencer", -123.0), ("launch", -350.0), ("launch", -300.0)]
    (revenue,) = [e for e in l1 if e["category"] == "revenue"]
    launches = c.get("/launches", headers=h).json()
    assert revenue["amount_usd"] == launches[0]["traction"]["revenue_usd"] > 0
    assert all("lanzamiento 1" in e["reason"].lower() for e in l1)
    total = 10000 + sum(lt["traction"]["revenue_usd"] - lt["budget_usd"] for lt in launches)
    assert cash["balance_usd"] == pytest.approx(total)
    # one launch is all its spend lines, not each line on its own
    assert cash["avg_launch_spend_usd"] == pytest.approx(773.0)


def test_003_fr17_get_launches_returns_the_engine_launch(c, settings):
    h = auth(c, "LAA111")
    r = c.get("/launches", headers=h)
    assert r.status_code == 200
    got = r.json()
    assert [x["launch_no"] for x in got] == [1, 2, 3]
    for x in got:
        assert set(x) >= {"launch_no", "form_version", "budget_usd", "ran_at", "traction", "budget"}
        assert TRACTION_KEYS <= set(x["traction"])
    (row,) = rows(
        settings,
        "select budget, classification_hash, engine_version from launch"
        " where team_id = 'la-a' and launch_no = 1",
    )
    assert row[0]["instagram_usd"] == 300.0
    assert len(row[1]) == 64 and row[2] == got[0]["traction"]["engine_version"]


# ---- refusals ----


def test_003_fr17_second_launch_in_the_same_window_is_409(c, settings):
    h = ready(c, "LAJ101", vertical="a")
    assert launch(c, h).status_code == 201
    r = launch(c, h)
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya lanzaste en esta ventana. La próxima ventana abre a las 22:30."
    at(c, 18, "22:29")  # still window 1
    try:
        assert launch(c, h).status_code == 409
        w = c.get("/launches/window", headers=h).json()
        assert w["launched_in_window"] and not w["can_launch"] and w["window_no"] == 1
    finally:
        at(c, 18, "21:00")
    assert len(rows(settings, "select 1 from launch where team_id = 'la-j'")) == 1


def test_003_fr17_next_window_accepts_the_second_launch(c, settings):
    h = auth(c, "LAJ101")  # one launch, in window 1, from the test above
    at(c, 19, "00:30")
    try:
        w = c.get("/launches/window", headers=h).json()
        assert (w["window_no"], w["can_launch"], w["launched_in_window"]) == (2, True, False)
        r = launch(c, h)
        assert r.status_code == 201 and r.json()["launch_no"] == 2
        assert launch(c, h).status_code == 409  # window 2 is used
    finally:
        at(c, 18, "21:00")
    got = rows(
        settings, "select launch_no, window_no from launch where team_id = 'la-j' order by 1"
    )
    assert [tuple(r) for r in got] == [(1, 1), (2, 2)]


def test_003_fr17_a_team_that_missed_windows_launches_in_the_later_ones(c, settings):
    h = ready(c, "LAK102", form=CANVAS)  # no launches yet
    at(c, 18, "22:35")  # window 1 closed without a launch
    try:
        w = c.get("/launches/window", headers=h).json()
        assert (w["window_no"], w["next_launch_no"], w["can_launch"]) == (2, 1, True)
        assert w["launches_done"] == 0
        r = launch(c, h)
        assert r.status_code == 201 and r.json()["launch_no"] == 1  # numbers stay sequential
        at(c, 19, "03:00")
        r = launch(c, h)
        assert r.status_code == 201 and r.json()["launch_no"] == 2
        assert c.get("/launches/window", headers=h).json()["launches_done"] == 2
    finally:
        at(c, 18, "21:00")
    got = rows(
        settings, "select launch_no, window_no from launch where team_id = 'la-k' order by 1"
    )
    assert [tuple(r) for r in got] == [(1, 2), (2, 3)]


def test_003_fr17_missed_windows_stack_into_later_ones(c, settings):
    """A team that skipped windows 1 and 2 launches three times in window 3, never a 4th."""
    h = ready(c, "LAO106", form=CANVAS)
    at(c, 18, "23:00")  # window 2, nothing done: two launches available
    try:
        assert launch(c, h).json()["launch_no"] == 1
        w = c.get("/launches/window", headers=h).json()
        assert (w["window_no"], w["can_launch"], w["launched_in_window"]) == (2, True, False)
        assert launch(c, h).json()["launch_no"] == 2
        r = launch(c, h)
        assert r.status_code == 409
        assert (
            r.json()["detail"]
            == "Ya lanzaste en esta ventana. La próxima ventana abre a las 01:30."
        )
        at(c, 19, "03:00")  # window 3
        assert launch(c, h).json()["launch_no"] == 3
        r = launch(c, h)
        assert r.status_code == 409 and r.json()["detail"] == "Ya hiciste los 3 lanzamientos."
    finally:
        at(c, 18, "21:00")
    got = rows(
        settings, "select launch_no, window_no from launch where team_id = 'la-o' order by 1"
    )
    assert [tuple(r) for r in got] == [(1, 2), (2, 2), (3, 3)]


def test_003_fr17_window_3_alone_is_accepted(c, settings):
    h = ready(c, "LAL103")
    at(c, 19, "01:35")
    try:
        assert launch(c, h).json()["launch_no"] == 1
    finally:
        at(c, 18, "21:00")
    assert rows(settings, "select window_no from launch where team_id = 'la-l'") == [(3,)]


def test_003_fr17_nothing_after_cierre_l3(c, settings):
    h = ready(c, "LAM104", form=CANVAS)
    at(c, 19, "04:30")  # the close instant is already outside
    try:
        w = c.get("/launches/window", headers=h).json()
        assert w["open"] is False and w["can_launch"] is False and w["closes_at"] is None
        assert w["window_no"] is None and w["next_launch_no"] == 1
        r = launch(c, h)
        assert r.status_code == 409
        assert r.json()["detail"] == "La última ventana de lanzamiento cerró a las 04:30."
    finally:
        at(c, 18, "21:00")
    assert rows(settings, "select 1 from launch where team_id = 'la-m'") == []


def test_003_fr17_window_is_kept_when_staff_move_the_schedule(c, settings):
    """A launch stays in the window it ran in even if cierre-l1 moves past it afterwards."""
    org = auth(c, "ORG001")
    keys = ("id", "kind", "title_es", "starts_at", "ends_at", "checkpoint_id", "launch_no")
    items = [
        {k: i[k] for k in keys if i.get(k) is not None}
        for i in c.get("/schedule", headers=org).json()["items"]
    ]
    h = ready(c, "LAN105", form=CANVAS)
    at(c, 18, "23:00")  # window 2 under the saved schedule
    assert launch(c, h).status_code == 201
    late = datetime.fromisoformat("2026-12-19T00:00:00-03:00").isoformat()
    moved = [{**i, "starts_at": late} if i["id"] == "cierre-l1" else i for i in items]
    assert c.post("/organizer/schedule", headers=org, json={"items": moved}).status_code in (
        200,
        201,
    )
    try:
        assert rows(settings, "select window_no from launch where team_id = 'la-n'") == [(2,)]
        w = c.get("/launches/window", headers=h).json()
        # now a new window 1, which allows one launch in total: the one already done
        assert w["launched_in_window"] is True and w["window_no"] == 1
        assert w["can_launch"] is False
    finally:
        at(c, 18, "21:00")
        r = c.post("/organizer/schedule", headers=org, json={"items": items})
        assert r.status_code in (200, 201), r.text


def test_003_fr17_saved_schedule_moves_the_window(c, settings):
    """The window follows the organizer's saved schedule, not only config/schedule.yaml."""
    org = auth(c, "ORG001")
    keys = ("id", "kind", "title_es", "starts_at", "ends_at", "checkpoint_id", "launch_no")
    items = [
        {k: i[k] for k in keys if i.get(k) is not None}
        for i in c.get("/schedule", headers=org).json()["items"]
    ]
    late = datetime.fromisoformat("2026-12-18T23:30:00-03:00").isoformat()
    moved = [{**i, "starts_at": late} if i["id"] == "cierre-l1" else i for i in items]
    r = c.post("/organizer/schedule", headers=org, json={"items": moved})
    assert r.status_code in (200, 201), r.text
    h = auth(c, "LAE555")
    c.app.state.clock = lambda: ba(18, "23:00")
    try:
        w = c.get("/launches/window", headers=h).json()
        assert w["open"] is True and w["closes_at"] == late
    finally:
        c.app.state.clock = lambda: ba(18, "21:00")
        r = c.post("/organizer/schedule", headers=org, json={"items": items})
        assert r.status_code in (200, 201), r.text


def test_003_fr17_no_vertical_is_409(c, settings):
    h = ready(c, "LAC333", vertical=None)
    r = launch(c, h)
    assert r.status_code == 409
    assert "vertical" in r.json()["detail"]
    assert rows(settings, "select 1 from launch where team_id = 'la-c'") == []


def test_003_fr17_no_form_is_409(c, settings):
    r = launch(c, ready(c, "LAI999", form=None))
    assert r.status_code == 409
    assert "canvas" in r.json()["detail"]
    assert rows(settings, "select 1 from launch where team_id = 'la-i'") == []


def test_003_fr17_insufficient_cash_is_409_and_nothing_is_written(c, settings):
    h = ready(c, "LAD444")
    c.get("/cash", headers=h)  # opens the ledger
    before = rows(settings, "select id from cash_entry where team_id = 'la-d' order by id")
    r = launch(c, h, {**BUDGET, "instagram_usd": 9800})  # 9800 + 123 + 350 > 10000
    assert r.status_code == 409
    assert "caja" in r.json()["detail"]
    after = rows(settings, "select id from cash_entry where team_id = 'la-d' order by id")
    assert after == before
    assert rows(settings, "select 1 from launch where team_id = 'la-d'") == []
    assert c.get("/launches/window", headers=h).json()["next_launch_no"] == 1


def test_003_fr17_shared_buy_without_alliance_is_409(c, settings):
    h = ready(c, "LAF666")
    shared = {**BUDGET, "influencers": [{"id": "inf-ingles-sin-vueltas", "shared_with": "la-b"}]}
    r = launch(c, h, shared)
    assert r.status_code == 409
    assert r.json()["detail"] == "Todavía no tenés una alianza registrada."
    shared = {**BUDGET, "events": [{"id": "evt-feria-caba", "shared_with": "la-b"}]}
    assert launch(c, h, shared).status_code == 409
    assert rows(settings, "select 1 from launch where team_id = 'la-f'") == []


def test_003_fr17_bad_budget_is_422(c):
    h = auth(c, "LAF666")
    assert launch(c, h, {**BUDGET, "instagram_usd": -1}).status_code == 422
    unknown = {**BUDGET, "influencers": [{"id": "inf-no-existe"}]}
    r = launch(c, h, unknown)
    assert r.status_code == 422 and "inf-no-existe" in r.json()["detail"]
    twice = {**BUDGET, "events": [{"id": "evt-feria-caba"}, {"id": "evt-feria-caba"}]}
    assert launch(c, h, twice).status_code == 422
    nothing = {"instagram_usd": 0, "tiktok_usd": 0, "influencers": [], "events": []}
    r = launch(c, h, nothing)
    assert r.status_code == 422 and "presupuesto" in r.json()["detail"]


def test_003_fr17_staff_cannot_launch(c):
    org = auth(c, "ORG001")
    assert c.post("/launches", headers=org, json=BUDGET).status_code == 403
    assert c.get("/launches/window", headers=org).status_code == 403


# ---- concurrency, isolation, determinism ----


def test_003_fr17_concurrent_posts_make_one_launch(c, settings):
    h = ready(c, "LAG777")
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: launch(c, h), range(4)))
    assert codes == [201, 409, 409, 409]  # window 1 allows one launch, however many POSTs race
    got = rows(settings, "select launch_no from launch where team_id = 'la-g' order by launch_no")
    assert [r[0] for r in got] == [1]
    revenue = rows(
        settings,
        "select ref from cash_entry where team_id = 'la-g' and category = 'revenue' order by ref",
    )
    assert [r[0] for r in revenue] == [f"launch:{n}" for n in range(1, len(got) + 1)]


def test_003_fr17_team_isolation(c, settings):
    a = c.get("/launches", headers=auth(c, "LAA111")).json()
    b = c.get("/launches", headers=auth(c, "LAB222")).json()
    assert len(a) == 3 and b == []
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'la-b', true)")
            n = conn.execute("select count(*) from launch where team_id = 'la-a'").fetchone()
            assert n is not None and n[0] == 0


def test_003_fr17_same_inputs_on_a_fresh_database_same_traction(c):
    first = launch(c, ready(c, "LADET1"))
    assert first.status_code == 201, first.text
    with fresh_db() as s, client(s) as c2:
        again = launch(c2, ready(c2, "LADET1"))
        assert again.status_code == 201, again.text
    assert again.json()["traction"] == first.json()["traction"]
    assert again.json()["budget"] == first.json()["budget"]


# ---- 004 vertical wiring ----


def test_003_fr17_feed_shows_the_team_vertical(c):
    h = auth(c, "LAA111")  # picked vertical a
    r = c.post("/posts", headers=h, json={"kind": "post", "url": "https://x.example/1"})
    assert r.status_code == 201, r.text
    assert r.json()["team"]["vertical"] == "a"
    other = auth(c, "LAB222")
    feed = c.get("/feed", headers=other).json()
    mine = [p for p in feed if p["team"]["id"] == "la-a"]
    assert mine and all(p["team"]["vertical"] == "a" for p in mine)
    jury = c.get("/jury/teams/la-a/posts", headers=auth(c, "ORG001")).json()
    assert jury and jury[0]["team"]["vertical"] == "a"


def test_003_fr17_staff_classification_defaults_to_the_team_vertical(c):
    org = auth(c, "ORG001")
    ready(c, "LAH888", form=CRIPTO)  # a cripto canvas in vertical a (aprender)
    r = c.get("/organizer/teams/la-h/classification", headers=org)
    assert r.status_code == 200, r.text
    assert r.json()["vertical"] == "a" and r.json()["interests"] == []
    override = c.get("/organizer/teams/la-h/classification?vertical=b", headers=org)
    assert override.status_code == 200, override.text
    assert override.json()["vertical"] == "b" and "cripto" in override.json()["interests"]
    a = c.get("/organizer/teams/la-a/classification", headers=org).json()
    assert a["vertical"] == "a" and set(a["interests"]) <= VERTICAL_A and a["interests"]


def test_003_fr17_survey_hypothetical_uses_the_team_vertical(c):
    body = {"question_kind": "hypothetical", "target": None, "wording": "¿Lo comprarías?"}
    english = c.post("/surveys", headers=auth(c, "LAB222"), json=body)  # vertical a, inglés
    assert english.status_code == 201, english.text
    assert english.json()["yes"] > 0
    # cripto isn't an interest of vertical a: the product reads as nothing the market wants
    cripto = c.post("/surveys", headers=auth(c, "LAH888"), json=body)
    assert cripto.status_code == 201, cripto.text
    assert cripto.json()["yes"] == 0


# ---- extra launches granted by an organizer (038) ----


def test_003_fr17_granted_launches_add_to_the_window_and_the_total():
    w = window(CLOSES, [1], ba(18, "22:00"), extra=1)  # lost launch 1 to a bug: one more now
    assert (w.can_launch, w.available, w.next_launch_no, w.max_launches) == (True, 1, 2, 4)
    w = window(CLOSES, [1, 1], ba(18, "22:00"), extra=1)
    assert not w.can_launch and w.available == 0
    full = window(CLOSES, [1, 2, 3], ba(19, "03:00"), extra=1)  # a 4th in window 3
    assert (full.can_launch, full.next_launch_no, full.available) == (True, 4, 1)
    done = window(CLOSES, [1, 2, 3, 3], ba(19, "03:00"), extra=1)
    assert done.next_launch_no is None and done.refusal() == "Ya hiciste los 4 lanzamientos."
    late = window(CLOSES, [1], ba(19, "05:00"), extra=2)  # never after the last close
    assert not late.can_launch and late.available == 0


SMALL = {"instagram_usd": 100, "tiktok_usd": 0, "influencers": [], "events": []}


def test_003_fr17_organizer_grants_a_launch_and_the_team_uses_it(c, settings):
    h = ready(c, "LAP107")
    assert launch(c, h, SMALL).status_code == 201
    assert launch(c, h, SMALL).status_code == 409  # window 1 used
    org = auth(c, "ORG001")
    assert (
        c.post("/organizer/teams/la-p/launch-grants", headers=h, json={"reason": "bug"}).status_code
        == 403
    )
    bad = c.post("/organizer/teams/la-p/launch-grants", headers=org, json={"reason": ""})
    assert bad.status_code == 422
    assert (
        c.post(
            "/organizer/teams/nadie/launch-grants", headers=org, json={"reason": "bug de vertical"}
        ).status_code
        == 404
    )
    g = c.post(
        "/organizer/teams/la-p/launch-grants",
        headers=org,
        json={"reason": "Perdió el lanzamiento 1 por la vertical mal tomada"},
    )
    assert g.status_code == 201, g.text
    assert g.json()["extra"] == 1 and g.json()["extra_launches"] == 1
    assert g.json()["granted_by"] == "org-1"
    w = c.get("/launches/window", headers=h).json()
    assert (w["can_launch"], w["available"], w["max_launches"], w["windows"]) == (True, 1, 4, 3)
    assert w["extra_launches"] == 1
    assert launch(c, h, SMALL).json()["launch_no"] == 2
    assert launch(c, h, SMALL).status_code == 409  # the grant is used up in this window
    at(c, 19, "03:00")
    try:
        assert launch(c, h, SMALL).json()["launch_no"] == 3
        assert launch(c, h, SMALL).json()["launch_no"] == 4  # the 4th exists thanks to the grant
        assert launch(c, h, SMALL).json()["detail"] == "Ya hiciste los 4 lanzamientos."
    finally:
        at(c, 18, "21:00")
    listed = c.get("/organizer/teams/la-p/launch-grants", headers=org).json()
    assert [x["reason"] for x in listed] == ["Perdió el lanzamiento 1 por la vertical mal tomada"]
    panel = {t["id"]: t for t in c.get("/organizer/teams", headers=org).json()}
    assert (panel["la-p"]["extra_launches"], panel["la-p"]["launches_done"]) == (1, 4)
    with pytest.raises(psycopg.errors.RaiseException):  # append-only
        with psycopg.connect(settings.database_url) as conn:
            conn.execute("delete from launch_grant")


def test_003_fr17_a_grant_never_opens_a_launch_after_the_last_close(c):
    h = ready(c, "LAQ108")
    org = auth(c, "ORG001")
    c.post("/organizer/teams/la-q/launch-grants", headers=org, json={"reason": "bug", "extra": 2})
    at(c, 19, "05:00")
    try:
        r = launch(c, h, SMALL)
        assert r.status_code == 409 and "cerró" in r.json()["detail"]
    finally:
        at(c, 18, "21:00")
