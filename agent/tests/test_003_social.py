"""Spec 003 design §6: social tab, posts and reactions (FR-06, FR-08, FR-09, BR-10)."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent import social
from gtmlab_agent.app import create_app
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import make_pool, scoped_tx
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.migrate import migrate
from tests.conftest import ADMIN_DSN

CONFIG = Path(__file__).parents[2] / "config"
NIGHT = datetime(2026, 12, 19, 1, 10, tzinfo=UTC)
ITEM_KEYS = {"id", "team", "kind", "url", "caption", "created_at", "reactions", "mine"}


@pytest.fixture(scope="module")
def social_settings(settings):
    """Its own database: this file sorts before test_auth, which expects exactly the
    conftest teams in the shared one."""
    name = f"test_so_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    yield settings.model_copy(update={"database_url": f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}"})
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
async def teams(social_settings):
    p = make_pool(social_settings.database_url)
    await p.open()
    await migrate(p)
    async with p.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('so-a','SOA001','Social A'),"
            " ('so-b','SOB001','Social B'), ('so-c','SOC001','Social C') on conflict do nothing"
        )
        await conn.execute(
            "insert into staff (id, role, code, name) values ('juror-1','juror','JURY01','J'),"
            " ('mentor-1','mentor','MENT01','M'), ('org-1','organizer','ORG001','O')"
            " on conflict do nothing"
        )
    yield p
    await p.close()


@pytest.fixture
def client(social_settings, teams, tmp_path):
    s = social_settings.model_copy(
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


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def new_post(c, h, caption="Nuestro reel", url="https://instagram.com/reel/abc", kind="reel"):
    r = c.post("/posts", headers=h, json={"kind": kind, "url": url, "caption": caption})
    assert r.status_code == 201, r.text
    return r.json()


def find(items, post_id):
    return next((i for i in items if i["id"] == post_id), None)


# ---- config (FR-09) ----


def test_003_fr09_config_has_the_stickers_and_post_kinds():
    cfg = social.load(CONFIG / "social.yaml")
    ids = [s.id for s in cfg.stickers]
    assert {"me-encanta", "lo-usaria", "quiero-saber-mas"} <= set(ids)
    labels = {s.id: s.label_es for s in cfg.stickers}
    assert labels["me-encanta"] == "Me encanta" and labels["lo-usaria"] == "Lo usaría"
    assert labels["quiero-saber-mas"] == "Quiero saber más"
    assert all(s.emoji for s in cfg.stickers)
    assert cfg.kinds == ["reel", "video", "post"]


def test_003_fr09_stickers_endpoint(client):
    r = client.get("/stickers", headers=auth(client, "SOA001"))
    assert r.status_code == 200
    assert {"id": "lo-usaria", "label_es": "Lo usaría"}.items() <= next(
        s for s in r.json() if s["id"] == "lo-usaria"
    ).items()
    assert all(set(s) == {"id", "label_es", "emoji"} for s in r.json())


# ---- posts (FR-08, BR-10) ----


def test_003_fr08_br10_team_a_posts_and_team_b_sees_it_newest_first(client):
    a, b = auth(client, "SOA001"), auth(client, "SOB001")
    first = new_post(client, a, caption="Primero")
    second = new_post(client, a, caption="Segundo", kind="video", url="https://youtu.be/x")
    assert second["team"] == {"id": "so-a", "name": "Social A", "vertical": None}

    feed = client.get("/feed", headers=b).json()
    ids = [i["id"] for i in feed]
    assert ids.index(second["id"]) < ids.index(first["id"])  # newest first
    item = find(feed, first["id"])
    assert set(item) == ITEM_KEYS  # only post fields, nothing else of team A (BR-10)
    assert set(item["team"]) == {"id", "name", "vertical"}
    assert item["caption"] == "Primero" and item["kind"] == "reel"
    assert item["reactions"] == {s: 0 for s in item["reactions"]} and item["mine"] == []
    for code in ("JURY01", "MENT01", "ORG001"):
        assert find(client.get("/feed", headers=auth(client, code)).json(), first["id"])


async def test_003_br10_posts_are_public_but_other_team_data_is_not(client, teams):
    a = auth(client, "SOA001")
    assert client.post("/form", headers=a, json={"fields": {"name": "Secreto"}}).status_code == 201
    post = new_post(client, a)
    async with scoped_tx(teams, Ctx(role="team", team_id="so-b", actor_id="so-b")) as conn:
        posts = await (
            await conn.execute("select id::text from post where team_id = 'so-a'")
        ).fetchall()
        forms = await (
            await conn.execute("select 1 from form_version where team_id = 'so-a'")
        ).fetchall()
        cash = await (
            await conn.execute("select 1 from cash_entry where team_id = 'so-a'")
        ).fetchall()
    assert post["id"] in {r["id"] for r in posts}
    assert forms == [] and cash == []


async def test_003_fr08_a_team_cannot_withdraw_another_teams_post_in_the_db(client, teams):
    post = new_post(client, auth(client, "SOA001"))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with scoped_tx(teams, Ctx(role="team", team_id="so-b", actor_id="so-b")) as conn:
            await conn.execute(
                "insert into post_withdrawal (post_id, withdrawn_by) values (%s, 'so-b')",
                (post["id"],),
            )


async def test_003_br10_a_team_cannot_post_as_another_team(teams):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with scoped_tx(teams, Ctx(role="team", team_id="so-b", actor_id="so-b")) as conn:
            await conn.execute(
                "insert into post (team_id, kind, url, caption)"
                " values ('so-a', 'reel', 'https://x.com/a', 'falso')"
            )
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # staff don't post either
        async with scoped_tx(teams, Ctx(role="organizer", team_id=None, actor_id="org-1")) as conn:
            await conn.execute(
                "insert into post (team_id, kind, url, caption)"
                " values ('so-a', 'reel', 'https://x.com/a', 'falso')"
            )


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "reel", "url": "http://instagram.com/reel/abc", "caption": "x"},
        {"kind": "reel", "url": "javascript:alert(1)", "caption": "x"},
        {"kind": "reel", "url": "https://x.com/" + "a" * 500, "caption": "x"},
        {"kind": "reel", "url": "https://x.com/a", "caption": "a" * 281},
        {"kind": "story", "url": "https://x.com/a", "caption": "x"},
    ],
)
def test_003_fr08_invalid_post_is_422(client, body):
    r = client.post("/posts", headers=auth(client, "SOA001"), json=body)
    assert r.status_code == 422


def test_003_fr08_only_teams_post(client):
    for code in ("JURY01", "MENT01", "ORG001"):
        r = client.post(
            "/posts",
            headers=auth(client, code),
            json={"kind": "post", "url": "https://x.com/a", "caption": "x"},
        )
        assert r.status_code == 403


async def test_003_fr08_withdrawn_post_disappears_but_the_row_remains(client, teams):
    a, b = auth(client, "SOA001"), auth(client, "SOB001")
    post = new_post(client, a, caption="Me arrepentí")
    assert client.post(f"/posts/{post['id']}/withdraw", headers=b).status_code == 403
    assert client.post(f"/posts/{post['id']}/withdraw", headers=a).status_code == 200
    assert client.post(f"/posts/{post['id']}/withdraw", headers=a).status_code == 409
    for h in (a, b, auth(client, "JURY01")):
        assert find(client.get("/feed", headers=h).json(), post["id"]) is None
    assert (
        find(
            client.get("/jury/teams/so-a/posts", headers=auth(client, "JURY01")).json(), post["id"]
        )
        is None
    )
    async with teams.connection() as conn:
        row = await (
            await conn.execute("select caption from post where id::text = %s", (post["id"],))
        ).fetchone()
        assert row and row["caption"] == "Me arrepentí"
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            await conn.execute("delete from post where id::text = %s", (post["id"],))
    assert (
        client.post(
            f"/posts/{post['id']}/reactions", headers=b, json={"sticker": "me-encanta"}
        ).status_code
        == 404
    )


def test_003_fr08_unknown_post_is_404(client):
    a = auth(client, "SOA001")
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"/posts/{missing}/withdraw", headers=a).status_code == 404
    assert client.post("/posts/not-a-uuid/withdraw", headers=a).status_code == 404


# ---- reactions (FR-09) ----


def test_003_fr09_reacting_twice_counts_once(client):
    a, b, c = auth(client, "SOA001"), auth(client, "SOB001"), auth(client, "SOC001")
    post = new_post(client, a)
    url = f"/posts/{post['id']}/reactions"
    for _ in range(2):
        r = client.post(url, headers=b, json={"sticker": "lo-usaria"})
        assert r.status_code == 200, r.text
    assert client.post(url, headers=c, json={"sticker": "lo-usaria"}).status_code == 200

    item = find(client.get("/feed", headers=b).json(), post["id"])
    assert item["reactions"]["lo-usaria"] == 2 and item["reactions"]["me-encanta"] == 0
    assert item["mine"] == ["lo-usaria"]
    assert find(client.get("/feed", headers=a).json(), post["id"])["mine"] == []


def test_003_fr09_remove_then_add_again(client):
    a, b = auth(client, "SOA001"), auth(client, "SOB001")
    post = new_post(client, a)
    url = f"/posts/{post['id']}/reactions"
    assert client.post(url, headers=b, json={"sticker": "me-encanta"}).status_code == 200
    assert client.delete(f"{url}/me-encanta", headers=b).status_code == 200
    item = find(client.get("/feed", headers=b).json(), post["id"])
    assert item["reactions"]["me-encanta"] == 0 and item["mine"] == []
    assert client.delete(f"{url}/me-encanta", headers=b).status_code == 200  # not active: no-op
    assert client.post(url, headers=b, json={"sticker": "me-encanta"}).status_code == 200
    item = find(client.get("/feed", headers=b).json(), post["id"])
    assert item["reactions"]["me-encanta"] == 1 and item["mine"] == ["me-encanta"]


async def test_003_fr09_own_post_reaction_is_403(client, teams):
    a = auth(client, "SOA001")
    post = new_post(client, a)
    r = client.post(f"/posts/{post['id']}/reactions", headers=a, json={"sticker": "lo-usaria"})
    assert r.status_code == 403
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # RLS backs it up
        async with scoped_tx(teams, Ctx(role="team", team_id="so-a", actor_id="so-a")) as conn:
            await conn.execute(
                "insert into reaction_event (post_id, team_id, sticker, action)"
                " values (%s, 'so-a', 'lo-usaria', 'add')",
                (post["id"],),
            )


def test_003_fr09_unknown_sticker_is_422_and_staff_cannot_react(client):
    a, b = auth(client, "SOA001"), auth(client, "SOB001")
    post = new_post(client, a)
    url = f"/posts/{post['id']}/reactions"
    assert client.post(url, headers=b, json={"sticker": "odio"}).status_code == 422
    assert client.delete(f"{url}/odio", headers=b).status_code == 422
    assert (
        client.post(url, headers=auth(client, "JURY01"), json={"sticker": "lo-usaria"}).status_code
        == 403
    )


# ---- jury view (FR-06) ----


def test_003_fr06_jury_sees_one_teams_posts_read_only(client):
    a, b = auth(client, "SOA001"), auth(client, "SOB001")
    pa = new_post(client, a, caption="De A")
    pb = new_post(client, b, caption="De B")
    for code in ("JURY01", "MENT01", "ORG001"):
        items = client.get("/jury/teams/so-a/posts", headers=auth(client, code)).json()
        assert find(items, pa["id"]) and not find(items, pb["id"])
        assert all(set(i) == ITEM_KEYS and i["team"]["id"] == "so-a" for i in items)
    assert client.get("/jury/teams/so-a/posts", headers=a).status_code == 403
    assert client.get("/jury/teams/nope/posts", headers=auth(client, "JURY01")).status_code == 404
