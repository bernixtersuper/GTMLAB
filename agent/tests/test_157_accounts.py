"""Organizer-managed accounts and hardened login (#157, part of #102 and #43)."""

import asyncio
import contextlib
import re
import time
import uuid
from collections.abc import Iterator

import httpx
import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import codes
from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.login_limit import LoginLimiter
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

IDS = ["problema", "icp", "precio_canales", "adaptabilidad", "pitch", "competencia"]
PEPPER = "test-secret-test-secret-test-secret-0"


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret=PEPPER,
        llm_backend="fake",
        login_fail_per_min_ip=1000,
        login_fail_per_min_global=1000,
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('t-1','TEAM01','Equipo 1'),"
            " ('t-2','TEAM02','Equipo 2')"
        )
        conn.execute(
            "insert into staff (id, role, code, name) values"
            " ('j-old','juror','JURY01','Jurado viejo'),"
            " ('m-1','mentor','MENT01','Mentora'),"
            " ('org-1','organizer','ORG001','Organizadora')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


def login(c, code):
    return c.post("/auth/login", json={"code": code})


def auth(c, code):
    r = login(c, code)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def rows(settings, sql, *args):
    with psycopg.connect(settings.database_url, row_factory=psycopg.rows.dict_row) as conn:
        return conn.execute(sql, args).fetchall()


def create(c, name="Jurada Nueva", role="juror"):
    r = c.post("/organizer/staff", headers=auth(c, "ORG001"), json={"role": role, "name": name})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_returns_code_once_and_new_juror_can_log_in(c):
    made = create(c)
    assert re.fullmatch(f"[{codes.ALPHABET}]{{8}}", made["code"])
    assert made["role"] == "juror" and made["created_by"] == "org-1"
    r = login(c, made["code"].lower())
    assert r.status_code == 200 and r.json()["role"] == "juror"
    listed = c.get("/organizer/staff", headers=auth(c, "ORG001")).json()
    assert made["id"] in {s["id"] for s in listed}
    assert "org-1" not in {s["id"] for s in listed}  # organizers are not listed
    assert all("code" not in s and "code_hash" not in s for s in listed)
    assert made["code"] not in str(listed)


def test_organizers_cannot_be_created_or_managed_through_the_api(c):
    h = auth(c, "ORG001")
    r = c.post("/organizer/staff", headers=h, json={"role": "organizer", "name": "Otro"})
    assert r.status_code == 422
    for path in ("rotate-code", "disable", "enable"):
        assert c.post(f"/organizer/staff/org-1/{path}", headers=h).status_code == 404


def test_only_organizers_reach_account_endpoints(c):
    paths = [
        ("get", "/organizer/staff"),
        ("post", "/organizer/staff"),
        ("post", "/organizer/staff/j-old/rotate-code"),
        ("post", "/organizer/staff/j-old/disable"),
        ("get", "/organizer/teams/accounts"),
        ("post", "/organizer/teams/t-1/rotate-code"),
        ("post", "/organizer/teams/t-1/disable"),
        ("post", "/organizer/teams/rotate-all"),
        ("get", "/organizer/security"),
    ]
    for code in ("JURY01", "MENT01", "TEAM01"):
        h = auth(c, code)
        for method, path in paths:
            kw = (
                {"json": {"role": "juror", "name": "x"}}
                if method == "post" and path == "/organizer/staff"
                else {}
            )
            assert getattr(c, method)(path, headers=h, **kw).status_code == 403, (code, path)
    assert c.get("/organizer/staff").status_code == 401


def test_codes_are_unique_and_hashed_at_rest(c, settings):
    made = [create(c, f"Jurado {i}", "mentor")["code"] for i in range(25)]
    assert len(set(made)) == 25
    login(c, "TEAM01")  # a login hashes seeded plain codes
    assert rows(settings, "select count(*) as n from staff where code is not null")[0]["n"] == 0
    assert rows(settings, "select count(*) as n from team where code is not null")[0]["n"] == 0
    stored = {r["code_hash"] for r in rows(settings, "select code_hash from staff")}
    assert codes.hash_code(PEPPER, made[0]) in stored and made[0] not in stored


def test_audit_rows_carry_the_organizer_and_never_the_code(c, settings):
    made = create(c, "Auditada")
    h = auth(c, "ORG001")
    c.post(f"/organizer/staff/{made['id']}/rotate-code", headers=h)
    c.post(f"/organizer/staff/{made['id']}/disable", headers=h)
    ev = rows(settings, "select * from audit_event where kind like 'staff_%%' order by id")
    mine = [e for e in ev if e["input"].get("staff_id") == made["id"]]
    assert [e["kind"] for e in mine] == ["staff_create", "staff_rotate_code", "staff_disable"]
    assert {e["actor_id"] for e in mine} == {"org-1"} and {e["actor_role"] for e in mine} == {
        "organizer"
    }
    assert made["code"] not in str(ev)


def test_rotate_replaces_the_code_and_revokes_sessions(c):
    made = create(c, "Rota")
    old_h = auth(c, made["code"])
    assert c.get("/me", headers=old_h).status_code == 200
    r = c.post(f"/organizer/staff/{made['id']}/rotate-code", headers=auth(c, "ORG001"))
    new = r.json()["code"]
    assert new != made["code"] and "code_hash" not in r.json()
    assert login(c, made["code"]).status_code == 401
    assert c.get("/me", headers=old_h).status_code == 401
    assert login(c, new).status_code == 200


def test_disabled_code_cannot_log_in_and_sessions_die(c):
    made = create(c, "Baja")
    h = auth(c, made["code"])
    org = auth(c, "ORG001")
    assert c.post(f"/organizer/staff/{made['id']}/disable", headers=org).status_code == 200
    r = login(c, made["code"])
    assert r.status_code == 403 and "desactivada" in r.json()["detail"]
    assert c.get("/me", headers=h).status_code == 401
    listed = {s["id"]: s for s in c.get("/organizer/staff", headers=org).json()}
    assert listed[made["id"]]["status"] == "disabled"
    c.post(f"/organizer/staff/{made['id']}/enable", headers=org)
    assert login(c, made["code"]).status_code == 200


def test_staff_row_level_security(settings):
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("set role gtmlab_app")
        conn.execute("select set_config('app.role', 'juror', false)")
        assert conn.execute("select count(*) from staff").fetchone()[0] == 0
        conn.execute("select set_config('app.role', 'organizer', false)")
        assert conn.execute("select count(*) from staff").fetchone()[0] > 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select code_hash from staff")


def test_new_juror_scores_count_and_average_over_jurors_who_scored(c, settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("insert into team (id, code, name) values ('s-a','SA0001','A'),"
                     " ('s-b','SB0001','B') on conflict do nothing")  # fmt: skip
    org = auth(c, "ORG001")
    old = auth(c, "JURY01")
    new_juror = create(c, "Llegó a las 23")
    new = auth(c, new_juror["code"])

    def sheet(h, team, n, only=None):
        for crit in only or IDS:
            r = c.put(f"/jury/teams/{team}/scores/{crit}", headers=h, json={"score": n})
            assert r.status_code == 200, r.text

    sheet(old, "s-a", 2)
    sheet(old, "s-b", 2)
    sheet(new, "s-a", 4)  # the new juror reviews only s-a
    sheet(new, "s-b", 5, only=IDS[:2])  # and starts a sheet on s-b that stays incomplete
    board = {t["id"]: t for t in c.get("/organizer/scores", headers=org).json()["teams"]}
    assert board["s-a"]["jurors_scored"] == 2
    assert board["s-b"]["jurors_scored"] == 1
    a, b = board["s-a"]["total"], board["s-b"]["total"]
    assert b is not None and a == pytest.approx(b * 1.5)  # mean(2,4) = 3 vs 2


def test_team_accounts_list_rotate_rename_and_rotate_all(c, settings):
    org = auth(c, "ORG001")
    lst = c.get("/organizer/teams/accounts", headers=org).json()
    assert {"t-1", "t-2"} <= {t["id"] for t in lst}
    assert all("code" not in t and "code_hash" not in t and len(t["code_hint"]) == 2 for t in lst)
    old_h = auth(c, "TEAM01")
    r = c.post("/organizer/teams/t-1/rename", headers=org, json={"name": "Los Nuevos"})
    assert r.json()["name"] == "Los Nuevos"
    r = c.post("/organizer/teams/t-1/rotate-code", headers=org)
    assert login(c, "TEAM01").status_code == 401
    assert c.get("/me", headers=old_h).status_code == 401
    assert login(c, r.json()["code"]).json()["team_id"] == "t-1"
    r = c.post("/organizer/teams/t-2/disable", headers=org)
    assert r.json()["status"] == "disabled" and login(c, "TEAM02").status_code == 403
    c.post("/organizer/teams/t-2/enable", headers=org)
    bulk = c.post("/organizer/teams/rotate-all", headers=org).json()["teams"]
    got = {t["id"]: t["code"] for t in bulk}
    assert {"t-1", "t-2"} <= set(got) and len(set(got.values())) == len(got)
    assert login(c, "TEAM02").status_code == 401
    assert login(c, got["t-2"]).json()["team_id"] == "t-2"
    kinds = [e["kind"] for e in rows(settings, "select kind from audit_event")]
    assert {"team_rotate_code", "team_rename", "team_disable", "team_enable"} <= set(kinds)
    assert not any(
        got["t-1"] in str(e["input"]) for e in rows(settings, "select input from audit_event")
    )
    assert len(c.get("/organizer/teams/accounts", headers=org).json()) == len(got)


def test_failed_logins_are_audited_without_the_code_and_counted(c, settings):
    org = auth(c, "ORG001")
    before = c.get("/organizer/security", headers=org).json()["failed_logins_1h"]
    login(c, "NOPE1234")
    after = c.get("/organizer/security", headers=org).json()
    assert after["failed_logins_1h"] == before + 1
    ev = rows(settings, "select * from audit_event where kind = 'login_failed' order by id desc")
    assert "NOPE1234" not in str(ev[0]) and ev[0]["actor_role"] == "anonymous"


def test_login_rate_limit_returns_429(settings):
    s = settings.model_copy(update={"login_fail_per_min_ip": 3, "login_fail_per_min_global": 100})
    with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
        for _ in range(3):
            assert login(c2, "WRONG123").status_code == 401
        r = login(c2, "WRONG123")
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
        assert login(c2, "JURY01").status_code == 429  # even a right code waits


def test_unknown_and_wrong_codes_answer_the_same(c):
    a, b = login(c, "ZZZZ2222"), login(c, "AB")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_dev_codes_refused_in_production(settings):
    s = settings.model_copy(update={"env": "production"})
    with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
        assert login(c2, "ORG001").status_code == 401
        assert login(c2, "JUR001").status_code == 401


def test_organizer_code_is_long_hashed_and_wrong_guesses_are_limited(settings):
    code = codes.generate_organizer_code()
    assert re.fullmatch(f"([{codes.ALPHABET}]{{4}}-){{4}}[{codes.ALPHABET}]{{4}}", code)
    s = settings.model_copy(update={"organizer_fail_per_window": 2})
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into staff (id, role, code_hash, code_hint, name) values"
            " ('o-long','organizer',%s,%s,'Admin') on conflict do nothing",
            (codes.hash_code(PEPPER, code), codes.hint(code)),
        )
    with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
        r = login(c2, code.lower())  # grouped, any case
        assert r.status_code == 200 and r.json()["role"] == "organizer"
        claims = jwt.decode(r.json()["token"], PEPPER, algorithms=["HS256"])
        assert 11 * 3600 < claims["exp"] - time.time() <= 12 * 3600  # shorter than the 14 h default
        wrong = codes.generate_organizer_code()
        assert login(c2, wrong).status_code == 401
        assert login(c2, wrong).status_code == 401
        r = login(c2, wrong)
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
        # the right code is never locked out, not even from the IP that is being limited
        assert login(c2, code).status_code == 200
    assert rows(settings, "select 1 from audit_event where kind = 'login_failed_organizer'")


def test_limiter_blocks_per_ip_and_backoff_grows_while_blocked():
    lim = LoginLimiter(2)
    assert lim.record("ip", 0) == 0 and lim.record("ip", 1) == 0
    first = lim.record("ip", 2)  # third attempt in the window
    assert first > 0
    later = lim.record("ip", 3)  # an attempt while blocked pushes the unblock time out
    assert later >= first
    assert lim.record("other", 3) == 0  # other IPs are untouched
    assert lim.record("ip", 400) == 0  # window and block expired
    lim.forgive("ip")
    assert lim.record("ip", 401) == 0


def test_event_reset_wipes_accounts_and_the_reseed_logs_in(settings):
    """#156 reset truncates team, staff and the failed-login audit rows; a reseed with plain codes
    (what seed.sh inserts) is hashed by the first login."""
    from gtmlab_agent.reset import reset_event_data

    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = settings.model_copy(update={"database_url": f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}"})
    try:
        with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
            with psycopg.connect(s.database_url, autocommit=True) as conn:
                conn.execute("insert into team (id, code, name) values ('t-1','TEAM01','Uno')")
                conn.execute("insert into staff (id, role, code, name) values"
                             " ('org-1','organizer','ORG001','Org')")  # fmt: skip
            assert login(c2, "NOPE9999").status_code == 401
            assert login(c2, "TEAM01").status_code == 200
            with psycopg.connect(s.database_url) as conn:
                reset_event_data(conn)
                for table in ("team", "staff", "audit_event"):
                    assert conn.execute(f"select count(*) from {table}").fetchone()[0] == 0
            assert login(c2, "TEAM01").status_code == 401
            with psycopg.connect(s.database_url, autocommit=True) as conn:
                conn.execute("insert into team (id, code, name) values ('t-1','NEWC0DE2','Uno')")
            assert login(c2, "NEWC0DE2").status_code == 200
    finally:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


# ---- review fixes (client ip, global flood, races, streams, hints, go-live) ----


@contextlib.asynccontextmanager
async def aclient(s, peer="10.0.0.1"):
    """In-process async client; `peer` is the socket address the app sees."""
    app = create_app(s, backend=FakeLLM([]))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=(peer, 5000))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac, app


def prod(settings, **extra):
    return settings.model_copy(update={"env": "production", **extra})


def test_ip_is_the_viewer_cloudfront_wrote_not_the_edge_or_the_spoof(settings):
    s = prod(settings, login_fail_per_min_ip=2)
    cf = "130.176.1.1"  # the ALB's peer: always a CloudFront address

    def attempt(c2, viewer, spoof="1.1.1.1"):
        h = {"x-forwarded-for": f"{spoof}, {viewer}, {cf}"}
        return c2.post("/auth/login", json={"code": "WRONG123"}, headers=h).status_code

    with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
        assert [attempt(c2, "200.0.0.7") for _ in range(2)] == [401, 401]
        assert attempt(c2, "200.0.0.7") == 429  # same viewer is counted
        assert attempt(c2, "200.0.0.7", spoof="9.9.9.9") == 429  # a spoofed prefix does not help
        assert attempt(c2, "200.0.0.8") == 401  # another viewer behind the same edge is not blocked
    ev = rows(settings, "select input from audit_event where kind = 'login_failed' order by id")
    assert {"200.0.0.7", "200.0.0.8"} <= {e["input"]["ip"] for e in ev}
    assert cf not in {e["input"]["ip"] for e in ev}


def test_forwarded_for_is_ignored_outside_production(settings):
    s = settings.model_copy(update={"login_fail_per_min_ip": 2})  # env local
    with TestClient(create_app(s, backend=FakeLLM([]))) as c2:
        codes_ = []
        for i in range(3):  # a client cannot dodge the limit by rotating its own header
            h = {"x-forwarded-for": f"8.8.8.{i}, 9.9.9.9"}
            codes_.append(c2.post("/auth/login", json={"code": "WRONG123"}, headers=h).status_code)
        assert codes_ == [401, 401, 429]


async def test_a_flood_from_other_ips_never_blocks_a_correct_code(settings):
    s = settings.model_copy(update={"login_fail_per_min_global": 5})
    code = codes.generate_organizer_code()
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into staff (id, role, code_hash, code_hint, name) values"
            " ('o-flood','organizer',%s,%s,'Admin') on conflict do nothing",
            (codes.hash_code(PEPPER, code), codes.hint(code)),
        )
    async with aclient(s, "10.1.0.1") as (ac, app):
        for i in range(30):  # regular and organizer-shaped failures from 30 other IPs
            wrong = codes.generate_organizer_code() if i % 2 else "WRONG123"
            app_peer = httpx.ASGITransport(app=app, client=(f"10.9.0.{i}", 1))
            async with httpx.AsyncClient(transport=app_peer, base_url="http://test") as other:
                assert (await other.post("/auth/login", json={"code": wrong})).status_code == 401
        r = await ac.post("/auth/login", json={"code": "TEAM02"})  # a fresh IP, a correct code
        assert r.status_code in (200, 401) and r.status_code != 429
        r = await ac.post("/auth/login", json={"code": code})
        assert r.status_code == 200 and r.json()["role"] == "organizer"
        org = {"Authorization": "Bearer " + r.json()["token"]}
        sec = (await ac.get("/organizer/security", headers=org)).json()
        assert sec["flood_alert"] is True and sec["failed_logins_1m"] >= 30


async def test_concurrent_failures_cannot_slip_past_the_limit(settings):
    s = settings.model_copy(update={"login_fail_per_min_ip": 5})
    async with aclient(s, "10.2.0.1") as (ac, _):
        rs = await asyncio.gather(
            *(ac.post("/auth/login", json={"code": f"WRONG{i:03d}"}) for i in range(40))
        )
        got = sorted(r.status_code for r in rs)
        assert got.count(401) == 5 and got.count(429) == 35
        waits = [int(r.headers["retry-after"]) for r in rs if r.status_code == 429]
        assert max(waits) > min(waits)  # attempts while blocked push the backoff out


async def test_open_message_stream_ends_when_the_session_is_revoked(settings):
    async with aclient(settings, "10.3.0.1") as (ac, _):
        org = {
            "Authorization": "Bearer "
            + (await ac.post("/auth/login", json={"code": "ORG001"})).json()["token"]
        }
        made = (
            await ac.post(
                "/organizer/staff", headers=org, json={"role": "mentor", "name": "Stream"}
            )
        ).json()
        h = {
            "Authorization": "Bearer "
            + (await ac.post("/auth/login", json={"code": made["code"]})).json()["token"]
        }
        stream = asyncio.create_task(ac.get("/messages/stream", headers=h))
        await asyncio.sleep(1.5)
        assert not stream.done()  # still open
        await ac.post(f"/organizer/staff/{made['id']}/rotate-code", headers=org)
        r = await asyncio.wait_for(stream, timeout=10)  # ended by the server
        assert r.status_code == 200 and "connected" in r.text


def test_code_hints_are_for_organizers_only(c, settings):
    c.post("/organizer/staff", headers=auth(c, "ORG001"), json={"role": "juror", "name": "Pista"})
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("set role gtmlab_app")
        conn.execute("select set_config('app.role', 'team', false)")
        conn.execute("select set_config('app.team_id', 't-2', false)")
        assert conn.execute("select count(*) from account_hint").fetchone()[0] == 0
        conn.rollback()
        conn.execute("set role gtmlab_app")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select code_hint from team")
        conn.rollback()
        conn.execute("set role gtmlab_app")
        conn.execute("select set_config('app.role', 'organizer', false)")
        assert conn.execute("select count(*) from account_hint").fetchone()[0] > 0
    assert all(
        len(t["code_hint"]) == 2
        for t in c.get("/organizer/teams/accounts", headers=auth(c, "ORG001")).json()
    )


def test_production_refuses_codes_shorter_than_a_current_code(settings):
    good = "ABCD2345"
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code_hash, code_hint, name) values ('t-new',%s,%s,'Nuevo')"
            " on conflict do nothing",
            (codes.hash_code(PEPPER, good), codes.hint(good)),
        )
        conn.execute(
            "insert into team (id, code_hash, code_hint, name) values ('t-short',%s,'66','Corto')"
            " on conflict do nothing",
            (codes.hash_code(PEPPER, "SHRT66"),),
        )
    with TestClient(create_app(prod(settings), backend=FakeLLM([]))) as c2:
        assert login(c2, good).json()["team_id"] == "t-new"
        assert login(c2, "SHRT66").status_code == 401  # a 6-character seed code: dead in production
    with TestClient(create_app(settings, backend=FakeLLM([]))) as c3:  # local still accepts it
        assert login(c3, "SHRT66").status_code == 200


def test_rotate_everything_covers_teams_jurors_and_mentors_but_not_the_organizer(c):
    org = auth(c, "ORG001")
    mentor = auth(c, "MENT01")
    r = c.post("/organizer/accounts/rotate-all", headers=org)
    assert r.status_code == 200
    out = r.json()
    assert {"j-old", "m-1"} <= {p["id"] for p in out["staff"]} and out["teams"]
    assert "org-1" not in {p["id"] for p in out["staff"]}
    assert login(c, "JURY01").status_code == 401 and login(c, "MENT01").status_code == 401
    assert c.get("/me", headers=mentor).status_code == 401  # their sessions are gone
    assert c.get("/me", headers=org).status_code == 200  # the organizer keeps working
    new = {p["id"]: p["code"] for p in out["staff"]}
    assert login(c, new["j-old"]).json()["role"] == "juror"
    assert (
        c.post("/organizer/accounts/rotate-all", headers=auth(c, new["j-old"])).status_code == 403
    )


def test_the_shell_hash_matches_the_service_hash(tmp_path):
    """seed.sh and rotate-organizer-code.sh hash on the operator's machine (lib-codes.sh)."""
    import subprocess
    from pathlib import Path

    lib = Path(__file__).parents[2] / "infra" / "scripts" / "lib-codes.sh"
    out = subprocess.run(
        ["bash", "-c", f'source {lib}; PEPPER="$1"; hash_code "$2"', "x", "pepper-123", "abcd-2345"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    assert out == codes.hash_code("pepper-123", "ABCD2345")


def test_admin_cli_sets_the_organizer_code_hashed_and_revokes_sessions(settings, monkeypatch):
    import asyncio

    from gtmlab_agent import admin_cli

    with TestClient(create_app(settings, backend=FakeLLM([]))) as c2:
        old = auth(c2, "ORG001")
        code = codes.generate_organizer_code()
        monkeypatch.setenv("GTMLAB_DATABASE_URL", settings.database_url)
        monkeypatch.setenv("GTMLAB_JWT_SECRET", PEPPER)
        monkeypatch.setenv("ORGANIZER_CODE_HASH", codes.hash_code(PEPPER, code))
        monkeypatch.setenv("ORGANIZER_CODE_HINT", codes.hint(code))
        assert asyncio.run(admin_cli._run("organizer-code")) == "organizer code set"
        assert c2.get("/me", headers=old).status_code == 401  # the old session is closed
        assert login(c2, code).json()["role"] == "organizer"
        assert login(c2, "ORG001").status_code == 401  # the old short code is gone
        monkeypatch.setenv("ORGANIZER_CODE_HASH", "not-a-hash")
        with pytest.raises(SystemExit):
            asyncio.run(admin_cli._run("organizer-code"))
    row = rows(settings, "select code, code_hash from staff where id = 'org-1'")[0]
    assert row["code"] is None and row["code_hash"] == codes.hash_code(PEPPER, code)
