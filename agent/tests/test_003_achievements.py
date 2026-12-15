"""Spec 003 FR-20, BR-08: the achievements tree matches the final side-quest roster.

Rejected side quests (§10, roster §3-§4) have no node; the confirmed ones (social tab, reactions,
encuestas, alianza, consultor, slide sorpresa, diario de la noche, fuck-up night) do. New
automatic rule kinds are computed on read from the team's rows, like 004's (NFR-01).
"""

import unicodedata
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
import yaml
from fastapi.testclient import TestClient

from gtmlab_agent import achievements as ach
from gtmlab_agent.achievements import ConfigError, Snapshot
from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.settings import Settings
from tests.conftest import ADMIN_DSN

ROOT = Path(__file__).parents[2]
CONFIG = ROOT / "config" / "achievements.yaml"

REMOVED_IDS = {
    "pitch-ghost-investor",
    "res-real-customers",
    "pitch-first-pilot",
    "mkt-public-launch",
}
# Roster §3-§4 and requirements §10, folded to lower case without accents.
REJECTED_WORDS = (
    "inversor",
    "carne y hueso",
    "piloto",
    "mentor sombra",
    "competidor",
    "sabotaje",
    "crisis",
    "feria",
    "inscribir",
    "prensa",
)
NEW_NODES = {
    "mkt-first-post": ("marketing", "auto"),
    "mkt-social-buzz": ("marketing", "auto"),
    "mkt-good-neighbour": ("marketing", "auto"),
    "mkt-alliance": ("marketing", "auto"),  # rule kind alliance (FR-16, T-16)
    "pitch-surprise-slide": ("pitch", "staff"),
    "num-paid-consultant": ("numbers", "staff"),
    "res-market-survey": ("research", "auto"),
    "res-survey-triangulation": ("research", "auto"),
    "res-fuckup-night": ("research", "staff"),
    "res-night-news": ("research", "staff"),
}


def committed() -> ach.AchievementConfig:
    return ach.parse_config(yaml.safe_load(CONFIG.read_text(encoding="utf-8")))


def fold(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def tiny(nodes: list[dict]) -> ach.AchievementConfig:
    return ach.parse_config(
        {
            "branches": [{"id": "x", "title_es": "X", "icon": "a"}],
            "achievements": [
                {"title_es": n["id"], "how_es": "…", "requires": [], **n} for n in nodes
            ],
        }
    )


def states(tree: dict) -> dict[str, str]:
    return {n["id"]: n["state"] for n in tree["nodes"]}


# ---- config (FR-20, BR-08) ----


def test_003_fr20_no_node_references_a_rejected_side_quest():
    cfg = committed()
    ids = {n.id for n in cfg.achievements}
    assert not ids & REMOVED_IDS
    for n in cfg.achievements:
        text = fold(" ".join([n.id, n.title_es, n.description_es, n.how_es]))
        for word in REJECTED_WORDS:
            assert word not in text, (n.id, word)


def test_003_fr20_br08_confirmed_side_quests_have_nodes():
    cfg = committed()
    got = {n.id: (n.branch, n.kind) for n in cfg.achievements}
    for aid, want in NEW_NODES.items():
        assert got.get(aid) == want, aid
    rules = {n.id: n.rule for n in cfg.achievements}
    assert (rules["mkt-first-post"].kind, rules["mkt-first-post"].min) == ("posts", 1)
    assert (rules["mkt-social-buzz"].kind, rules["mkt-social-buzz"].min) == (
        "reactions_received",
        5,
    )
    assert (rules["mkt-good-neighbour"].kind, rules["mkt-good-neighbour"].min) == (
        "reactions_given",
        5,
    )
    assert (rules["res-market-survey"].kind, rules["res-market-survey"].min) == ("surveys", 1)
    assert (rules["res-survey-triangulation"].kind, rules["res-survey-triangulation"].min) == (
        "surveys",
        3,
    )
    assert "res-market-survey" in cfg.node("res-survey-triangulation").requires  # type: ignore[union-attr]


def test_003_fr20_tree_is_valid_requires_exist_and_no_cycles():
    cfg = committed()
    ids = {n.id for n in cfg.achievements}
    graph = {n.id: set(n.requires) for n in cfg.achievements}
    assert all(r in ids for reqs in graph.values() for r in reqs)
    done: set[str] = set()
    while graph:  # Kahn: peel nodes whose requires are all done; a cycle would stall
        ready = {k for k, v in graph.items() if v <= done}
        assert ready, f"cycle among {sorted(graph)}"
        done |= ready
        graph = {k: v for k, v in graph.items() if k not in ready}
    for b in cfg.branches:  # 004/FR-05 still holds: every branch mixes auto and staff
        assert {n.kind for n in cfg.achievements if n.branch == b.id} == {"auto", "staff"}, b.id


@pytest.mark.parametrize("kind", ["posts", "reactions_given", "reactions_received", "surveys"])
def test_003_fr20_new_kinds_need_min(kind):
    with pytest.raises(ConfigError):
        tiny([{"id": "n1", "branch": "x", "rule": {"kind": kind}}])
    with pytest.raises(ConfigError):
        tiny([{"id": "n1", "branch": "x", "rule": {"kind": kind, "min": 1, "fields": ["a"]}}])


# ---- pure evaluation ----


def test_003_fr20_new_kinds_unlock_from_snapshot_deterministically():
    cfg = tiny(
        [
            {"id": "po", "branch": "x", "rule": {"kind": "posts", "min": 1}},
            {"id": "rg", "branch": "x", "rule": {"kind": "reactions_given", "min": 5}},
            {"id": "rr", "branch": "x", "rule": {"kind": "reactions_received", "min": 5}},
            {"id": "su", "branch": "x", "rule": {"kind": "surveys", "min": 3}},
        ]
    )
    assert set(states(ach.evaluate(cfg, Snapshot())).values()) == {"available"}
    part = ach.evaluate(cfg, Snapshot(posts=1, reactions_given=4, reactions_received=2, surveys=2))
    assert states(part) == {
        "po": "unlocked",
        "rg": "available",
        "rr": "available",
        "su": "available",
    }
    assert next(n for n in part["nodes"] if n["id"] == "rg")["progress"] == {
        "current": 4,
        "target": 5,
    }
    full = Snapshot(posts=2, reactions_given=5, reactions_received=7, surveys=3)
    first = ach.evaluate(cfg, full)
    assert set(states(first).values()) == {"unlocked"}
    assert ach.evaluate(cfg, full) == first


# ---- over HTTP, from seeded rows ----


@pytest.fixture(scope="module")
def settings() -> Iterator[Settings]:
    """A database of its own: posts, reactions and surveys are append-only."""
    name = f"test_ach3_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    s = Settings(
        database_url=f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}",
        jwt_secret="test-secret-test-secret-test-secret-0",
        llm_backend="fake",
        social_path=str(ROOT / "config" / "social.yaml"),
        achievements_path=str(CONFIG),
    )
    with TestClient(create_app(s, backend=FakeLLM([]))):  # boot migrates
        pass
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values ('ac-a','ACA001','Logros A'),"
            " ('ac-b','ACB001','Logros B'), ('ac-c','ACC001','Logros C')"
        )
        conn.execute(
            "insert into staff (id, role, code, name) values ('org-1','organizer','ORG001','O')"
        )
    yield s
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def c(settings):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def post(c, h, caption="Reel"):
    r = c.post(
        "/posts",
        headers=h,
        json={"kind": "reel", "url": "https://instagram.com/reel/x", "caption": caption},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def react(c, h, post_id, sticker):
    r = c.post(f"/posts/{post_id}/reactions", headers=h, json={"sticker": sticker})
    assert r.status_code == 200, r.text


def tree(c, code):
    r = c.get("/achievements", headers=auth(c, code))
    assert r.status_code == 200, r.text
    return r.json()


def node(t, aid):
    return next(n for n in t["nodes"] if n["id"] == aid)


STICKERS = ["me-encanta", "lo-usaria", "quiero-saber-mas", "me-hizo-reir"]


def test_003_fr20_posts_and_reactions_unlock_from_seeded_rows(c):
    a, b = auth(c, "ACA001"), auth(c, "ACB001")
    assert node(tree(c, "ACA001"), "mkt-first-post")["state"] == "available"

    p1, p2 = post(c, a, "Primero"), post(c, a, "Segundo")
    for s in STICKERS:  # B gives 4 on p1 ...
        react(c, b, p1, s)
    react(c, b, p1, "me-encanta")  # ... a repeat doesn't count twice
    t = tree(c, "ACA001")
    assert node(t, "mkt-first-post")["state"] == "unlocked"
    assert node(t, "mkt-social-buzz")["progress"] == {"current": 4, "target": 5}
    assert node(tree(c, "ACB001"), "mkt-good-neighbour")["progress"] == {
        "current": 4,
        "target": 5,
    }

    r = c.delete(f"/posts/{p1}/reactions/lo-usaria", headers=b)  # taking one back
    assert r.status_code == 200
    react(c, b, p2, "lo-usaria")
    react(c, b, p2, "me-encanta")  # 3 active on p1 + 2 on p2 = 5
    first = tree(c, "ACA001")
    assert node(first, "mkt-social-buzz")["state"] == "unlocked"
    assert node(tree(c, "ACB001"), "mkt-good-neighbour")["state"] == "unlocked"
    assert node(tree(c, "ACB001"), "mkt-first-post")["state"] == "available"  # B never posted
    assert tree(c, "ACA001") == first  # computed on read, same rows same tree


def test_003_fr20_withdrawn_posts_and_their_reactions_dont_count(c):
    cc, b = auth(c, "ACC001"), auth(c, "ACB001")
    p = post(c, cc, "Me arrepentí")
    react(c, b, p, "me-encanta")
    assert node(tree(c, "ACC001"), "mkt-first-post")["state"] == "unlocked"
    given_before = node(tree(c, "ACB001"), "mkt-good-neighbour")
    assert c.post(f"/posts/{p}/withdraw", headers=cc).status_code == 200
    t = tree(c, "ACC001")
    assert node(t, "mkt-first-post")["state"] == "available"
    assert node(t, "mkt-social-buzz")["progress"] == {"current": 0, "target": 5}
    assert node(tree(c, "ACB001"), "mkt-good-neighbour") == given_before  # still capped at 5


def _survey(conn, team, n, gap=False):
    conn.execute(
        "select set_config('app.role', 'team', true), set_config('app.team_id', %s, true)",
        (team,),
    )
    conn.execute(
        "insert into survey (team_id, launch_window, question_kind, wording, question_key,"
        " result, gap) values (%s, 1, 'behaviour', %s, %s, '{}'::jsonb, %s)",
        (team, f"¿Pregunta {n}?", f"pregunta {n}", gap),
    )


def test_003_fr20_surveys_unlock_and_gap_rows_dont_count(c, settings):
    with psycopg.connect(settings.database_url) as conn:
        _survey(conn, "ac-c", 1)
        _survey(conn, "ac-c", 2, gap=True)
        _survey(conn, "ac-c", 3, gap=True)
    t = tree(c, "ACC001")
    assert node(t, "res-market-survey")["state"] == "unlocked"
    assert node(t, "res-survey-triangulation")["progress"] == {"current": 1, "target": 3}
    with psycopg.connect(settings.database_url) as conn:
        _survey(conn, "ac-c", 4)
        _survey(conn, "ac-c", 5)
    first = tree(c, "ACC001")
    assert node(first, "res-survey-triangulation")["state"] == "unlocked"
    assert node(tree(c, "ACA001"), "res-market-survey")["state"] == "available"
    assert tree(c, "ACC001") == first


def test_003_fr20_staff_side_quest_nodes_are_awardable(c):
    org = auth(c, "ORG001")
    for aid in ("pitch-surprise-slide", "res-fuckup-night", "res-night-news"):
        r = c.post(f"/organizer/teams/ac-a/achievements/{aid}/award", headers=org, json={})
        assert r.status_code == 201, (aid, r.text)
        assert node(r.json(), aid)["state"] == "unlocked", aid
    removed = "/organizer/teams/ac-a/achievements/pitch-ghost-investor/award"
    assert c.post(removed, headers=org, json={}).status_code == 404
