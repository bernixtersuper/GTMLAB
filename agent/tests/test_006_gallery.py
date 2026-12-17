"""Spec 006: the gallery. Hidden from teams until staff open it, drafts never listed, reactions
unique per person."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.db import make_pool
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.migrate import migrate
from tests.conftest import ADMIN_DSN

CONFIG = Path(__file__).parents[2] / "config"
NIGHT = datetime(2026, 12, 19, 1, 10, tzinfo=UTC)
PDF = b"%PDF-1.4 fake deck"


@pytest.fixture(scope="module")
def gallery_settings(settings):
    name = f"test_ga_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    yield settings.model_copy(update={"database_url": f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}"})
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
async def teams(gallery_settings):
    p = make_pool(gallery_settings.database_url)
    await p.open()
    await migrate(p)
    async with p.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('ga-a','GAA001','Galería A'),"
            " ('ga-b','GAB001','Galería B'), ('ga-c','GAC001','Galería C') on conflict do nothing"
        )
        await conn.execute(
            "insert into staff (id, role, code, name) values ('juror-1','juror','JURY01','J'),"
            " ('mentor-1','mentor','MENT01','M'), ('org-1','organizer','ORG001','O')"
            " on conflict do nothing"
        )
    yield p
    await p.close()


@pytest.fixture
def client(gallery_settings, teams, tmp_path):
    s = gallery_settings.model_copy(
        update={
            "social_path": str(CONFIG / "social.yaml"),
            "cases_path": str(CONFIG / "cases.yaml"),
            "upload_dir": str(tmp_path / "uploads"),
        }
    )
    c = TestClient(create_app(s, backend=FakeLLM([])))
    c.__enter__()
    c.app.state.clock = lambda: NIGHT
    yield c
    c.__exit__(None, None, None)


@pytest.fixture(autouse=True)
async def reset(teams):
    """Closed gallery and no entries at the start of each test (entries are append-only, so the
    state is kept apart by unique teams per test where it matters)."""
    async with teams.connection() as conn:
        await conn.execute("update app_flag set value = 'false' where key = 'gallery_open'")


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def open_gallery(c, on=True):
    r = c.post("/organizer/gallery", headers=auth(c, "ORG001"), json={"open": on})
    assert r.status_code == 200, r.text


def new_post(c, h, caption="Nuestro reel"):
    r = c.post(
        "/posts", headers=h, json={"kind": "reel", "url": "https://x.com/r", "caption": caption}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def upload_deck(c, h):
    r = c.post("/workspace/deck", headers={**h, "Content-Type": "application/pdf"}, content=PDF)
    assert r.status_code == 201, r.text


def find_team(body, team_id):
    return next((t for t in body["teams"] if t["team"]["id"] == team_id), None)


def test_closed_gallery_is_hidden_from_teams_and_the_attempt_is_logged(client, teams):
    a = auth(client, "GAA001")
    new_post(client, auth(client, "GAB001"))
    assert client.get("/gallery/status", headers=a).json() == {"open": False, "can_view": False}
    for r in (
        client.get("/gallery", headers=a),
        client.get("/gallery/teams/ga-b/deck", headers=a),
        client.post(
            "/gallery/items/pitch:ga-b/reactions", headers=a, json={"reaction": "me-encanta"}
        ),
    ):
        assert r.status_code == 403
        assert "todavía no está abierta" in r.json()["detail"]
    with psycopg.connect(client.app.state.settings.database_url) as conn:
        n = conn.execute(
            "select count(*) from audit_event where kind = 'gallery_denied' and actor_id = 'ga-a'"
        ).fetchone()[0]
    assert n == 3


def test_staff_see_a_closed_gallery(client):
    new_post(client, auth(client, "GAB001"))
    for code in ("JURY01", "MENT01", "ORG001"):
        h = auth(client, code)
        assert client.get("/gallery/status", headers=h).json()["can_view"] is True
        assert find_team(client.get("/gallery", headers=h).json(), "ga-b")


def test_only_the_organizer_flips_the_switch_and_it_is_logged(client):
    for code in ("GAA001", "JURY01", "MENT01"):
        r = client.post("/organizer/gallery", headers=auth(client, code), json={"open": True})
        assert r.status_code == 403
    open_gallery(client)
    assert client.get("/gallery/status", headers=auth(client, "GAA001")).json()["open"] is True
    open_gallery(client, False)
    with psycopg.connect(client.app.state.settings.database_url) as conn:
        rows = conn.execute(
            "select input from audit_event where kind = 'gallery_switch' order by id desc limit 2"
        ).fetchall()
    assert [r[0]["open"] for r in rows] == [False, True]


def test_open_gallery_is_visible_to_everyone_grouped_by_team(client):
    b = auth(client, "GAB001")
    new_post(client, b, "Reel de B")
    upload_deck(client, b)
    client.post("/gallery/pitch", headers=b, json={"pitch_line": "Pagos para kioscos"})
    open_gallery(client)
    for code in ("GAA001", "GAB001", "JURY01", "MENT01", "ORG001"):
        body = client.get("/gallery", headers=auth(client, code)).json()
        team = find_team(body, "ga-b")
        assert team["team"]["name"] == "Galería B"
        assert team["pitch_line"] == "Pagos para kioscos"
        kinds = {i["kind"] for i in team["items"]}
        assert kinds == {"pitch", "reel"}
        assert len(body["reactions"]) == 6
    deck = client.get("/gallery/teams/ga-b/deck", headers=auth(client, "GAA001"))
    assert deck.status_code == 200 and deck.content == PDF


def test_drafts_are_never_listed(client):
    c = auth(client, "GAC001")
    upload_deck(client, c)  # uploaded in Pitch, not published
    client.post("/workspace", headers=c, json={"notes": "SECRETO", "description": "borrador"})
    withdrawn = new_post(client, c, "Lo retiramos")
    client.post(f"/posts/{withdrawn}/withdraw", headers=c)
    open_gallery(client)
    for code in ("GAA001", "JURY01"):
        r = client.get("/gallery", headers=auth(client, code))
        assert find_team(r.json(), "ga-c") is None
        assert "SECRETO" not in r.text and "borrador" not in r.text
    assert client.get("/gallery/teams/ga-c/deck", headers=auth(client, "GAA001")).status_code == 404
    # publishing lists it; unpublishing hides it again, and a newer deck stays a draft
    assert client.post("/gallery/pitch", headers=c, json={}).status_code == 201
    assert find_team(client.get("/gallery", headers=auth(client, "GAA001")).json(), "ga-c")
    assert client.delete("/gallery/pitch", headers=c).status_code == 200
    assert find_team(client.get("/gallery", headers=auth(client, "GAA001")).json(), "ga-c") is None
    assert client.delete("/gallery/pitch", headers=c).status_code == 409


def test_publish_needs_a_deck_or_a_video(client):
    new_team = auth(client, "GAA001")  # never uploads a deck in this module
    r = client.post("/gallery/pitch", headers=new_team, json={"pitch_line": "x"})
    assert r.status_code == 422
    r = client.post("/gallery/pitch", headers=new_team, json={"video_url": "http://insecure.com/v"})
    assert r.status_code == 422


def test_reactions_are_unique_per_person_and_reversible(client):
    owner = auth(client, "GAB001")
    key = f"post:{new_post(client, owner)}"
    open_gallery(client)
    a, j = auth(client, "GAA001"), auth(client, "JURY01")

    def counts(h):
        t = find_team(client.get("/gallery", headers=h).json(), "ga-b")
        return next(i for i in t["items"] if i["key"] == key)

    for _ in range(3):  # a double tap never counts twice
        assert (
            client.post(
                f"/gallery/items/{key}/reactions", headers=a, json={"reaction": "gran-pitch"}
            ).status_code
            == 200
        )
    client.post(f"/gallery/items/{key}/reactions", headers=j, json={"reaction": "gran-pitch"})
    client.post(f"/gallery/items/{key}/reactions", headers=a, json={"reaction": "me-encanta"})
    item = counts(a)
    assert item["reactions"]["gran-pitch"] == 2
    assert item["reactions"]["me-encanta"] == 1
    assert sorted(item["mine"]) == ["gran-pitch", "me-encanta"]
    assert counts(j)["mine"] == ["gran-pitch"]
    client.delete(f"/gallery/items/{key}/reactions/gran-pitch", headers=a)
    client.delete(f"/gallery/items/{key}/reactions/gran-pitch", headers=a)
    assert counts(a)["reactions"]["gran-pitch"] == 1
    assert counts(a)["mine"] == ["me-encanta"]


def test_reaction_rules(client):
    b = auth(client, "GAB001")
    key = f"post:{new_post(client, b)}"
    open_gallery(client)
    a = auth(client, "GAA001")
    url = f"/gallery/items/{key}/reactions"
    assert client.post(url, headers=b, json={"reaction": "me-encanta"}).status_code == 403  # own
    assert client.post(url, headers=a, json={"reaction": "😍"}).status_code == 422
    assert client.post(url, headers=a, json={"reaction": "lo-usaria"}).status_code == 422
    assert (
        client.post(
            "/gallery/items/post:nope/reactions", headers=a, json={"reaction": "me-encanta"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/gallery/items/pitch:ga-b/reactions", headers=a, json={"reaction": "me-encanta"}
        ).status_code
        == 404
    )
    assert client.post(
        "/gallery/items/..%2Fx/reactions", headers=a, json={"reaction": "me-encanta"}
    ).status_code in (404, 405)
    open_gallery(client, False)
    assert client.post(url, headers=a, json={"reaction": "me-encanta"}).status_code == 403
    assert (
        client.post(
            url, headers=auth(client, "MENT01"), json={"reaction": "me-encanta"}
        ).status_code
        == 200
    )
