"""Spec 002 rev 2 (design §9.6): event schedule and staff messages through the HTTP API."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.schedule import Item, ScheduleIn, position
from tests.conftest import ADMIN_DSN

CONFIG = Path(__file__).parents[2] / "config"
NIGHT = datetime(2026, 12, 19, 1, 10, tzinfo=UTC)  # 22:10 in Buenos Aires
L1_CLOSE = datetime(2026, 12, 19, 1, 30, tzinfo=UTC)  # 22:30
MOVED = datetime(2026, 12, 19, 2, 0, tzinfo=UTC)  # 23:00


def item(id, kind, hh_mm, day=18, **kw):
    h, m = map(int, hh_mm.split(":"))
    return Item(
        id=id,
        kind=kind,
        title_es=id,
        starts_at=datetime(2026, 12, day, h, m, tzinfo=UTC) + timedelta(hours=3),
        **kw,
    )


# ---- pure (FR-31) ----

ITEMS = [
    item("ideacion", "stage", "20:30", ends_at=datetime(2026, 12, 19, 1, 30, tzinfo=UTC)),
    item("cierre-l1", "launch_close", "22:30", launch_no=1),
    item("cp1", "checkpoint", "22:30", checkpoint_id="cp1"),
    item("cena", "event", "23:00", ends_at=datetime(2026, 12, 19, 3, 0, tzinfo=UTC)),
]


def test_002_fr31_countdown_targets_the_next_deadline():
    p = position(ITEMS, NIGHT)  # 22:10
    assert p["current"] == "ideacion"
    assert p["next_deadline"] == "cierre-l1"
    assert p["minutes_to_next"] == 20


def test_002_fr31_after_a_close_the_marker_moves_on():
    p = position(ITEMS, NIGHT + timedelta(minutes=55))  # 23:05
    assert p["current"] == "cena"  # an event during a stage shows the event
    assert p["next_deadline"] is None


def test_002_fr30_schedule_rejects_repeated_checkpoints():
    with pytest.raises(ValueError, match="repeated checkpoint_id"):
        ScheduleIn(items=[ITEMS[2], item("cp1-bis", "checkpoint", "23:30", checkpoint_id="cp1")])


def test_002_fr30_checkpoint_item_needs_its_checkpoint():
    with pytest.raises(ValueError, match="needs checkpoint_id"):
        item("cp", "checkpoint", "22:30")


# ---- HTTP ----


@pytest.fixture(scope="module")
def event_db():
    """Its own database: a saved schedule is append-only and would move other modules'
    checkpoint deadlines (FR-30 makes the schedule win over checkpoints.yaml)."""
    name = f"test_ev_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    yield f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def ev_settings(settings, event_db):
    s = settings.model_copy(update={"database_url": event_db})
    with TestClient(create_app(s, backend=FakeLLM([]))):  # runs migrations
        pass
    with psycopg.connect(event_db, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('ev-a','EVA001','Evento A'),"
            " ('ev-b','EVB001','Evento B') on conflict do nothing"
        )
        conn.execute(
            "insert into staff (id, role, code, name) values ('mentor-1','mentor','MENT01','M'),"
            " ('org-1','organizer','ORG001','O') on conflict do nothing"
        )
    return s


@pytest.fixture
def client(ev_settings, tmp_path):
    s = ev_settings.model_copy(
        update={
            "cases_path": str(CONFIG / "cases.yaml"),
            "schedule_path": str(CONFIG / "schedule.yaml"),
            "checkpoints_path": str(CONFIG / "checkpoints.yaml"),
            "upload_dir": str(tmp_path / "uploads"),
        }
    )
    c = TestClient(create_app(s, backend=FakeLLM([])))
    c.__enter__()
    c.app.state.clock = lambda: NIGHT
    yield c
    c.__exit__(None, None, None)


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def by_id(sched):
    return {i["id"]: i for i in sched["items"]}


def test_002_fr31_everyone_reads_the_default_schedule(client):
    s = client.get("/schedule", headers=auth(client, "EVA001")).json()
    assert s["version"] in (0, 1, 2)  # later tests in this module save versions
    assert s["now"].startswith("2026-12-19T01:10")
    assert "cierre-l1" in by_id(s)


def test_002_fr30_team_and_mentor_cannot_edit_the_schedule(client):
    items = client.get("/schedule", headers=auth(client, "EVA001")).json()["items"]
    for code in ("EVA001", "MENT01"):
        r = client.post("/organizer/schedule", headers=auth(client, code), json={"items": items})
        assert r.status_code == 403


def test_002_fr30_moving_a_close_moves_checkpoint_and_open_case_deadlines(client, ev_settings):
    org, team = auth(client, "ORG001"), auth(client, "EVA001")
    client.get("/cases", headers=team)  # loads the library and opens the ledger
    # An open case due at the launch 1 close (22:30). Inserted directly: its trigger needs a
    # launch, and this test is about the schedule.
    with psycopg.connect(ev_settings.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into case_instance (team_id, case_id, case_version, due_at, shown_at)"
            " select 'ev-a', id, version, %s, %s from case_def where id = 'competidor-precio'"
            " order by version desc limit 1 on conflict do nothing",
            (L1_CLOSE, NIGHT),
        )

    s = client.get("/schedule", headers=org).json()
    items = s["items"]
    for i in items:
        if i["id"] in ("cierre-l1", "cp1"):
            i["starts_at"] = "2026-12-18T23:00:00-03:00"
    r = client.post("/organizer/schedule", headers=org, json={"items": items})
    assert r.status_code == 201, r.text
    assert r.json()["version"] == s["version"] + 1

    cp1 = next(c for c in client.get("/checkpoints", headers=team).json() if c["id"] == "cp1")
    assert datetime.fromisoformat(cp1["due_at"]) == MOVED
    cases = client.get("/cases", headers=team).json()
    case = next(c for c in cases if c["case_id"] == "competidor-precio")
    assert datetime.fromisoformat(case["due_at"]) == MOVED

    hist = client.get("/organizer/schedule/history", headers=org).json()
    assert hist[0]["version"] == r.json()["version"] and hist[0]["created_by"] == "org-1"


def test_002_fr30_invalid_schedule_is_refused(client):
    bad = [
        {
            "id": "x",
            "kind": "checkpoint",
            "title_es": "Sin id",
            "starts_at": "2026-12-18T22:30:00-03:00",
        }
    ]
    r = client.post("/organizer/schedule", headers=auth(client, "ORG001"), json={"items": bad})
    assert r.status_code == 422


def test_002_fr32_broadcast_reaches_every_team_and_targeted_only_its_team(client):
    m = auth(client, "MENT01")
    r = client.post("/staff/messages", headers=m, json={"body": "Cena en 10 minutos"})
    assert r.status_code == 201
    r = client.post(
        "/staff/messages",
        headers=m,
        json={"body": "Pasen por la mesa de mentores", "level": "urgent", "targets": ["ev-b"]},
    )
    assert r.status_code == 201
    a = [x["body"] for x in client.get("/messages", headers=auth(client, "EVA001")).json()]
    b = client.get("/messages", headers=auth(client, "EVB001")).json()
    assert "Cena en 10 minutos" in a and "Pasen por la mesa de mentores" not in a
    urgent = next(x for x in b if x["body"] == "Pasen por la mesa de mentores")
    assert urgent["level"] == "urgent" and "targets" not in urgent  # BR-09


def test_002_fr32_team_cannot_send(client):
    r = client.post(
        "/staff/messages", headers=auth(client, "EVA001"), json={"body": "Hola a todos"}
    )
    assert r.status_code == 403


def test_002_fr32_unknown_target_is_refused(client):
    r = client.post(
        "/staff/messages",
        headers=auth(client, "ORG001"),
        json={"body": "Hola", "targets": ["nope"]},
    )
    assert r.status_code == 422


def test_002_fr32_withdrawn_message_disappears_for_teams(client):
    org = auth(client, "ORG001")
    mid = client.post("/staff/messages", headers=org, json={"body": "Mensaje equivocado"}).json()[
        "id"
    ]
    assert (
        client.post(
            f"/organizer/messages/{mid}/withdraw", headers=auth(client, "MENT01")
        ).status_code
        == 403
    )
    assert client.post(f"/organizer/messages/{mid}/withdraw", headers=org).status_code == 200
    team = [x["id"] for x in client.get("/messages", headers=auth(client, "EVA001")).json()]
    assert mid not in team
    staff = next(x for x in client.get("/messages", headers=org).json() if x["id"] == mid)
    assert staff["withdrawn_at"] is not None


# ---- live delivery (#130) ----


def _feed(client, code, send, want, poll_s=0.05, wait_s=0.6):
    """Open a message feed for `code`, run `send()` once it is connected, return what arrived."""
    from types import SimpleNamespace

    from gtmlab_agent.context import Ctx
    from gtmlab_agent.routers.event import message_feed

    ctx = Ctx(role="team", team_id=code, actor_id=code)
    req = SimpleNamespace(app=client.app)

    async def run():
        import asyncio

        got = []

        async def read():
            async for e in message_feed(req, ctx, poll_s=poll_s, heartbeat_s=0.2):
                if e.event == "message":
                    got.append(e.data)
                elif e.comment == "connected":
                    await asyncio.to_thread(send)
                if len(got) >= want:
                    return

        try:
            await asyncio.wait_for(read(), timeout=wait_s if want == 0 else 5)
        except TimeoutError:
            pass
        return got

    return client.portal.call(run)


def test_130_stream_requires_a_token(client):
    assert client.get("/messages/stream").status_code == 401


def test_130_stream_sends_a_broadcast_and_what_targets_this_team(client):
    org = auth(client, "ORG001")

    def send():
        client.post("/staff/messages", headers=org, json={"body": "Para todos", "level": "urgent"})
        client.post("/staff/messages", headers=org, json={"body": "Solo B", "targets": ["ev-b"]})

    got = _feed(client, "ev-a", send, want=1)
    assert [m["body"] for m in got] == ["Para todos"]
    assert got[0]["level"] == "urgent" and "targets" not in got[0]  # BR-09


def test_130_stream_does_not_leak_another_teams_message(client):
    org = auth(client, "ORG001")

    def send():
        client.post("/staff/messages", headers=org, json={"body": "Solo B", "targets": ["ev-b"]})

    assert _feed(client, "ev-a", send, want=0) == []
    assert [m["body"] for m in _feed(client, "ev-b", send, want=1)] == ["Solo B"]


def test_135_sigterm_closes_an_open_stream_within_2s(ev_settings):
    """A real uvicorn process: an open /messages/stream must not hold shutdown (it used to wait
    for --timeout-graceful-shutdown, and forever without one)."""
    import os
    import signal
    import socket
    import subprocess
    import sys
    import time

    import httpx

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {
        **os.environ,
        "GTMLAB_DATABASE_URL": ev_settings.database_url,
        "GTMLAB_JWT_SECRET": ev_settings.jwt_secret,
        "GTMLAB_LLM_BACKEND": "fake",
    }
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "gtmlab_agent.app:create_app", "--factory"]
        + ["--port", str(port), "--log-level", "warning"],
        env=env,
        cwd=Path(__file__).parents[1],
    )
    try:
        for _ in range(100):
            try:
                if httpx.get(f"{base}/health").status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(0.2)
        token = httpx.post(f"{base}/auth/login", json={"code": "EVA001"}).json()["token"]
        with httpx.stream(
            "GET", f"{base}/messages/stream", headers={"Authorization": f"Bearer {token}"}
        ) as r:
            lines = r.iter_lines()
            assert ": connected" in [next(lines) for _ in range(2)]
            t0 = time.monotonic()
            proc.send_signal(signal.SIGTERM)
            assert list(lines) is not None  # the body ends instead of hanging
            assert time.monotonic() - t0 < 2
        assert proc.wait(timeout=2) in (0, -signal.SIGTERM)  # uvicorn re-raises the signal
    finally:
        if proc.poll() is None:
            proc.kill()
