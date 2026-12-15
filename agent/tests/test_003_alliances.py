"""Alliances (spec 003 FR-16, BR-12, OQ-09; design §2.4, §4 `/organizer/alliances`,
`GET /alliance`): staff register an alliance between two teams, one per team for the night; an
allied team can share an influencer or event buy with its ally and pays half of it."""

import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import achievements as ach
from gtmlab_agent.achievements import Snapshot
from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN
from tests.test_003_launch_http import BUDGET, CANVAS, ba

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
INFLUENCER = "inf-ingles-sin-vueltas"  # list price USD 123 (test_003_launch_http)

TEAMS = [
    ("al-a", "ALA111", "Alianza A"),
    ("al-b", "ALB222", "Alianza B"),
    ("al-c", "ALC333", "Solitario C"),
    ("al-d", "ALD444", "Disuelto D"),
    ("al-e", "ALE555", "Disuelto E"),
    ("al-f", "ALF666", "Roles F"),
    ("al-g", "ALG777", "Roles G"),
    ("al-h", "ALH888", "Carrera H"),
    ("al-i", "ALI999", "Carrera I"),
    ("al-j", "ALJ000", "Carrera J"),
]
NOT_ALLY_ES = "Ese equipo no es tu aliado."
NO_ALLY_ES = "Todavía no tenés una alianza registrada."


@contextmanager
def fresh_db() -> Iterator[Settings]:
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
                " ('org-1','organizer','ORG001','Organizadora'),"
                " ('mentor-1','mentor','MENT01','Mentora'),"
                " ('juror-1','juror','JURY01','Jurado')"
            )
        yield s
    finally:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    with fresh_db() as s:
        yield s


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as cl:
        cl.app.state.clock = lambda: ba(18, "21:00")  # inside launch window 1
        yield cl


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def ready(c, code) -> dict[str, str]:
    h = auth(c, code)
    assert c.post("/form", headers=h, json={"fields": CANVAS}).status_code == 201
    assert c.post("/vertical", headers=h, json={"vertical_id": "a"}).status_code == 201
    return h


def ally(c, a, b):
    return c.post(
        "/organizer/alliances", headers=auth(c, "ORG001"), json={"team_a": a, "team_b": b}
    )


def shared(with_team: str, *, event: bool = False) -> dict:
    if event:
        return {**BUDGET, "events": [{"id": "evt-feria-caba", "shared_with": with_team}]}
    return {**BUDGET, "influencers": [{"id": INFLUENCER, "shared_with": with_team}]}


def rows(settings, sql, *args):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute(sql, args).fetchall()


def node(tree, aid):
    return next(n for n in tree["nodes"] if n["id"] == aid)


# ---- register (organizer) ----


def test_003_fr16_organizer_registers_an_alliance(c):
    r = ally(c, "al-b", "al-a")  # any order; stored as team_a < team_b
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == {"id", "teams", "created_at", "active"}
    assert body["teams"] == [
        {"id": "al-a", "name": "Alianza A"},
        {"id": "al-b", "name": "Alianza B"},
    ]
    assert body["active"] is True
    listed = c.get("/organizer/alliances", headers=auth(c, "MENT01"))
    assert listed.status_code == 200
    assert body in listed.json()


def test_003_fr16_same_team_or_unknown_team(c):
    r = ally(c, "al-c", "al-c")
    assert r.status_code == 409 and "mismo equipo" in r.json()["detail"]
    r = ally(c, "al-c", "al-zz")
    assert r.status_code == 404 and "equipo" in r.json()["detail"]


def test_003_oq09_one_alliance_per_team(c, settings):
    for a, b in (("al-a", "al-c"), ("al-c", "al-b"), ("al-a", "al-b")):
        r = ally(c, a, b)
        assert r.status_code == 409, (a, b)
        assert "ya tiene una alianza" in r.json()["detail"]
    assert rows(settings, "select count(*) from alliance")[0][0] == 1


def test_003_oq09_concurrent_registrations_make_one_alliance(c, settings):
    pairs = [("al-h", "al-i"), ("al-i", "al-j"), ("al-h", "al-j")] * 2
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda p: ally(c, *p).status_code, pairs))
    assert sorted(codes) == [201] + [409] * 5
    got = rows(
        settings,
        "select count(*) from alliance where team_a in ('al-h','al-i','al-j')",
    )
    assert got[0][0] == 1


def test_003_fr16_roles(c):
    org_only = [
        ("post", "/organizer/alliances", {"team_a": "al-f", "team_b": "al-g"}),
        ("post", "/organizer/alliances/1/dissolve", {"reason": "error"}),
    ]
    for code in ("MENT01", "JURY01", "ALF666"):
        h = auth(c, code)
        for method, url, body in org_only:
            assert getattr(c, method)(url, headers=h, json=body).status_code == 403, (code, url)
    for code in ("JURY01", "ALF666"):
        assert c.get("/organizer/alliances", headers=auth(c, code)).status_code == 403
    for code in ("ORG001", "MENT01", "JURY01"):
        assert c.get("/alliance", headers=auth(c, code)).status_code == 403


# ---- team view and isolation ----


def test_003_fr16_team_sees_only_its_own_alliance(c, settings):
    assert c.get("/alliance", headers=auth(c, "ALA111")).json() == {
        "ally": {"id": "al-b", "name": "Alianza B"}
    }
    assert c.get("/alliance", headers=auth(c, "ALB222")).json() == {
        "ally": {"id": "al-a", "name": "Alianza A"}
    }
    assert c.get("/alliance", headers=auth(c, "ALC333")).json() == {"ally": None}
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("set local role gtmlab_app")
            conn.execute("select set_config('app.role', 'team', true)")
            conn.execute("select set_config('app.team_id', 'al-c', true)")
            n = conn.execute("select count(*) from alliance").fetchone()
            assert n is not None and n[0] == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(
                    "insert into alliance (team_a, team_b, created_by)"
                    " values ('al-c', 'al-f', 'org-1')"
                )


def test_003_fr16_append_only(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.Error, match="append-only"):
            conn.execute("delete from alliance")
        with pytest.raises(psycopg.Error, match="append-only"):
            conn.execute("update alliance set team_a = team_a")
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "insert into alliance (team_a, team_b, created_by) values ('al-g', 'al-f', 'org-1')"
            )


# ---- shared buys in a launch ----


def test_003_fr16_allied_teams_sharing_an_influencer_each_pay_half(c, settings):
    a, b = ready(c, "ALA111"), ready(c, "ALB222")
    ra = c.post("/launches", headers=a, json=shared("al-b"))
    rb = c.post("/launches", headers=b, json=shared("al-a"))
    assert ra.status_code == 201, ra.text
    assert rb.status_code == 201, rb.text
    for team, other, r in (("al-a", "Alianza B", ra), ("al-b", "Alianza A", rb)):
        got = rows(
            settings,
            "select category, amount_usd, reason from cash_entry"
            " where team_id = %s and ref = 'launch:1' and amount_usd < 0 order by amount_usd",
            team,
        )
        spend = sorted((cat, float(amt)) for cat, amt, _ in got)
        assert spend == [("influencer", -61.5), ("launch", -350.0), ("launch", -300.0)]
        (inf_reason,) = [reason for cat, _, reason in got if cat == "influencer"]
        assert f"compartido con {other}" in inf_reason
        assert all("compartido" not in reason for cat, _, reason in got if cat == "launch")
        body = r.json()
        assert body["budget_usd"] == 711.5
        assert body["budget"]["influencers"] == [
            {"id": INFLUENCER, "shared_with": "al-b" if team == "al-a" else "al-a"}
        ]
        # reach is the engine's, for this team's own product
        (inf,) = [ch for ch in body["traction"]["by_channel"] if ch["spend_usd"] == 61.5]
        assert inf["reached"] > 0


def test_003_fr16_allied_traction_reports_what_the_team_paid(c):
    """#45: the traction sheet and CAC use the paid half, not the list price."""
    launches = c.get("/launches", headers=auth(c, "ALA111")).json()
    t = next(x for x in launches if x["launch_no"] == 1)["traction"]
    assert t["spend_usd"] == 711.5
    assert sorted(ch["spend_usd"] for ch in t["by_channel"] if ch["spend_usd"]) == [
        61.5,
        300.0,
        350.0,
    ]
    assert t["cac"] == (round(711.5 / t["buyers"], 2) if t["buyers"] else 0.0)


def test_003_fr16_sharing_an_event_also_halves_it(c, settings):
    c.app.state.clock = lambda: ba(19, "00:30")  # window 2: al-a already launched in window 1
    r = c.post("/launches", headers=auth(c, "ALA111"), json=shared("al-b", event=True))
    assert r.status_code == 201, r.text
    got = rows(
        settings,
        "select amount_usd, reason from cash_entry where team_id = 'al-a' and ref = 'launch:2'"
        " and reason like %s",
        "%compartido con Alianza B%",
    )
    assert [float(x[0]) for x in got] == [-175.0]


def test_003_fr16_share_with_a_non_ally_is_409(c, settings):
    c.app.state.clock = lambda: ba(19, "03:00")  # window 3: al-a hasn't launched in it
    r = c.post("/launches", headers=auth(c, "ALA111"), json=shared("al-c"))
    assert r.status_code == 409 and r.json()["detail"] == NOT_ALLY_ES
    r = c.post("/launches", headers=auth(c, "ALA111"), json=shared("al-a"))  # itself
    assert r.status_code == 409 and r.json()["detail"] == NOT_ALLY_ES
    lone = ready(c, "ALC333")
    r = c.post("/launches", headers=lone, json=shared("al-a"))
    assert r.status_code == 409 and r.json()["detail"] == NO_ALLY_ES
    assert rows(settings, "select 1 from launch where team_id = 'al-c'") == []
    assert rows(settings, "select count(*) from launch where team_id = 'al-a'")[0][0] == 2


def test_003_fr16_ads_cant_be_shared(c):
    h = auth(c, "ALA111")
    for ad in ("instagram", "tiktok"):
        body = {**BUDGET, "influencers": [{"id": ad, "shared_with": "al-b"}]}
        r = c.post("/launches", headers=h, json=body)
        assert r.status_code == 422, ad
        assert "no se pueden compartir" in r.json()["detail"]


# ---- dissolution ----


def test_003_fr16_dissolve_then_shares_are_refused(c, settings):
    created = ally(c, "al-d", "al-e")
    assert created.status_code == 201
    aid = created.json()["id"]
    org = auth(c, "ORG001")
    assert c.post(f"/organizer/alliances/{aid}/dissolve", headers=org, json={}).status_code == 422
    r = c.post(
        f"/organizer/alliances/{aid}/dissolve",
        headers=org,
        json={"reason": "La cargamos por error"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == aid and r.json()["active"] is False
    again = c.post(f"/organizer/alliances/{aid}/dissolve", headers=org, json={"reason": "x"})
    assert again.status_code == 409
    ghost = c.post("/organizer/alliances/999999/dissolve", headers=org, json={"reason": "x"})
    assert ghost.status_code == 404

    d = ready(c, "ALD444")
    assert c.get("/alliance", headers=d).json() == {"ally": None}
    r = c.post("/launches", headers=d, json=shared("al-e"))
    assert r.status_code == 409 and r.json()["detail"] == NO_ALLY_ES
    listed = {x["id"]: x for x in c.get("/organizer/alliances", headers=org).json()}
    assert listed[aid]["active"] is False
    (reason,) = rows(
        settings, "select reason from alliance_dissolution where alliance_id = %s", aid
    )
    assert reason[0] == "La cargamos por error"
    # the mistake is undone, so the teams can register their real alliance
    assert ally(c, "al-d", "al-f").status_code == 201


# ---- achievement mkt-alliance (003 FR-20) ----


def test_003_fr16_alliance_rule_is_pure():
    cfg = ach.parse_config(
        {
            "branches": [{"id": "x", "title_es": "X", "icon": "a"}],
            "achievements": [
                {
                    "id": "al",
                    "branch": "x",
                    "title_es": "A",
                    "how_es": "…",
                    "rule": {"kind": "alliance"},
                }
            ],
        }
    )
    assert node(ach.evaluate(cfg, Snapshot()), "al")["state"] == "available"
    assert node(ach.evaluate(cfg, Snapshot(alliance=True)), "al")["state"] == "unlocked"
    with pytest.raises(ach.ConfigError):
        ach.parse_config(
            {
                "branches": [{"id": "x", "title_es": "X", "icon": "a"}],
                "achievements": [
                    {
                        "id": "al",
                        "branch": "x",
                        "title_es": "A",
                        "how_es": "…",
                        "rule": {"kind": "alliance", "min": 1},
                    }
                ],
            }
        )


def test_003_fr16_alliance_achievement_unlocks_for_both_teams(c):
    for code in ("ALA111", "ALB222"):
        n = node(c.get("/achievements", headers=auth(c, code)).json(), "mkt-alliance")
        assert n["kind"] == "auto" and n["state"] == "unlocked", code
    lone = node(c.get("/achievements", headers=auth(c, "ALC333")).json(), "mkt-alliance")
    assert lone["state"] == "available"
    dissolved = node(c.get("/achievements", headers=auth(c, "ALE555")).json(), "mkt-alliance")
    assert dissolved["state"] == "available"  # its only alliance was dissolved
    award = c.post(
        "/organizer/teams/al-c/achievements/mkt-alliance/award", headers=auth(c, "ORG001"), json={}
    )
    assert award.status_code == 400  # automatic now: staff can't award it by hand
