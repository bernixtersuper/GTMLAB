"""Spec 004 achievements: config, deterministic auto unlocks, staff awards, views (FR-05..FR-09,
BR-03..BR-06, BR-09, NFR-01; design §2-§4)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from gtmlab_agent import achievements as ach
from gtmlab_agent.achievements import Award, ConfigError, Snapshot
from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM

CONFIG = Path(__file__).parents[2] / "config" / "achievements.yaml"
T0 = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)


def committed() -> ach.AchievementConfig:
    return ach.parse_config(yaml.safe_load(CONFIG.read_text(encoding="utf-8")))


def tiny(nodes: list[dict]) -> ach.AchievementConfig:
    return ach.parse_config(
        {
            "branches": [
                {"id": "x", "title_es": "X", "icon": "a"},
                {"id": "y", "title_es": "Y", "icon": "b"},
            ],
            "achievements": [
                {"title_es": n["id"], "how_es": "…", "requires": [], **n} for n in nodes
            ],
        }
    )


def states(tree: dict) -> dict[str, str]:
    return {n["id"]: n["state"] for n in tree["nodes"]}


# ---- config (FR-05) ----


def test_004_fr05_committed_config_has_four_branches_mixing_auto_and_staff():
    cfg = committed()
    assert [b.id for b in cfg.branches] == ["marketing", "pitch", "numbers", "research"]
    for b in cfg.branches:
        kinds = {n.kind for n in cfg.achievements if n.branch == b.id}
        assert kinds == {"auto", "staff"}, b.id


@pytest.mark.parametrize(
    "node",
    [
        {"id": "n1", "branch": "x", "rule": {"kind": "telepathy"}},
        {"id": "n1", "branch": "x", "rule": {"kind": "channels"}},  # min missing
        {"id": "n1", "branch": "zz", "rule": {"kind": "staff"}},
        {"id": "n1", "branch": "x", "requires": ["ghost"], "rule": {"kind": "staff"}},
    ],
)
def test_004_fr05_loader_rejects_bad_nodes(node):
    with pytest.raises(ConfigError):
        tiny([node])


# ---- pure evaluation (FR-06, NFR-01, BR-06) ----


def test_004_fr06_auto_unlock_deterministic():
    cfg = committed()
    snap = Snapshot(
        form_fields={"channels": ["instagram"], "price_usd": 8, "pricing_model": "subscription"},
        decisions=(("price", True), ("channel", True), ("other", False), ("pivot", True)),
    )
    first = ach.evaluate(cfg, snap)
    assert ach.evaluate(cfg, snap) == first
    s = states(first)
    assert s["mkt-first-channel"] == "unlocked"
    assert s["mkt-channel-mix"] == "available"
    assert s["num-price-set"] == "unlocked"
    assert s["num-data-decisions"] == "unlocked"  # 3 of the 4 decisions cite evidence
    mix = next(n for n in first["nodes"] if n["id"] == "mkt-channel-mix")
    assert mix["progress"] == {"current": 1, "target": 2}
    assert first["unlocked_count"] == 3


def test_004_fr06_requires_gate():
    cfg = tiny(
        [
            {"id": "base", "branch": "x", "rule": {"kind": "channels", "min": 1}},
            {
                "id": "next",
                "branch": "x",
                "requires": ["base"],
                "rule": {"kind": "retros", "min": 1},
            },
        ]
    )
    s = states(ach.evaluate(cfg, Snapshot(retros=1)))
    assert s == {"base": "available", "next": "locked"}  # next's rule is true but base isn't
    s = states(ach.evaluate(cfg, Snapshot(retros=1, form_fields={"channels": ["x"]})))
    assert s == {"base": "unlocked", "next": "unlocked"}


def test_004_fr06_rule_kinds():
    cfg = tiny(
        [
            {
                "id": "ws",
                "branch": "x",
                "rule": {"kind": "workspace_fields", "fields": ["tagline", "deck"]},
            },
            {"id": "bet", "branch": "x", "rule": {"kind": "main_bet"}},
            {"id": "hyp", "branch": "x", "rule": {"kind": "hypotheses_resolved", "min": 2}},
            {
                "id": "pivot",
                "branch": "y",
                "rule": {
                    "kind": "decisions",
                    "min": 1,
                    "with_evidence": True,
                    "decision_kind": "pivot",
                },
            },
            {"id": "cases", "branch": "y", "rule": {"kind": "case_resolutions", "min": 1}},
            {"id": "fv", "branch": "y", "rule": {"kind": "form_versions", "min": 2}},
            {"id": "ln", "branch": "y", "rule": {"kind": "launches", "min": 1}},
        ]
    )
    empty = states(ach.evaluate(cfg, Snapshot()))
    assert set(empty.values()) == {"available"}
    full = Snapshot(
        workspace_fields={"tagline": "Viandas sanas"},
        has_deck=True,
        main_bet=True,
        hypotheses_resolved=2,
        decisions=(("pivot", False), ("pivot", True)),
        case_resolutions=1,
        form_versions=2,
        launches=1,
    )
    assert set(states(ach.evaluate(cfg, full)).values()) == {"unlocked"}
    no_ev = Snapshot(decisions=(("pivot", False), ("price", True)))
    assert states(ach.evaluate(cfg, no_ev))["pivot"] == "available"


def test_004_br06_specialization_tie_is_null():
    cfg = tiny(
        [
            {"id": "x1", "branch": "x", "rule": {"kind": "retros", "min": 1}},
            {"id": "y1", "branch": "y", "rule": {"kind": "launches", "min": 1}},
            {"id": "y2", "branch": "y", "rule": {"kind": "main_bet"}},
        ]
    )
    assert ach.evaluate(cfg, Snapshot())["specialization"] is None  # zero
    assert ach.evaluate(cfg, Snapshot(retros=1, launches=1))["specialization"] is None  # 1-1 tie
    tree = ach.evaluate(cfg, Snapshot(retros=1, launches=1, main_bet=True))
    assert tree["specialization"] == "y" and tree["unlocked_count"] == 3


def test_004_fr07_staff_node_follows_latest_award_row():
    cfg = tiny([{"id": "s", "branch": "x", "rule": {"kind": "staff"}}])
    awarded = Snapshot(awards={"s": Award("award", "org-1", "Gran reel", T0)})
    [n] = ach.evaluate(cfg, awarded)["nodes"]
    assert (n["state"], n["kind"], n["awarded_by"], n["note"]) == (
        "unlocked",
        "staff",
        "org-1",
        "Gran reel",
    )
    assert n["unlocked_at"] == T0.isoformat() and n["progress"] is None
    revoked = Snapshot(awards={"s": Award("revoke", "org-1", None, T0)})
    [n] = ach.evaluate(cfg, revoked)["nodes"]
    assert (n["state"], n["unlocked_at"], n["awarded_by"]) == ("available", None, None)


# ---- HTTP (FR-06..FR-09, BR-09) ----


@pytest.fixture
def c(settings, checkpoints_loaded):
    with TestClient(create_app(settings, backend=FakeLLM([]))) as client:
        yield client


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def node(tree, aid):
    return next(n for n in tree["nodes"] if n["id"] == aid)


DECISION = {
    "kind": "price",
    "summary": "Bajamos el precio a USD 6",
    "rationale": "La encuesta mostró que USD 8 es caro",
    "evidence": [{"type": "survey", "id": "s1"}],
}


def test_004_fr06_three_decisions_with_evidence_unlock_over_http(c):
    h = auth(c, "BBB222")
    for _ in range(3):
        assert c.post("/decisions", headers=h, json=DECISION).status_code == 201
    first = c.get("/achievements", headers=h).json()
    assert node(first, "num-data-decisions")["state"] == "unlocked"
    assert c.get("/achievements", headers=h).json() == first
    assert set(first) == {"branches", "nodes", "specialization", "unlocked_count"}
    assert set(first["nodes"][0]) == {
        "id",
        "branch",
        "title_es",
        "description_es",
        "how_es",
        "requires",
        "kind",
        "state",
        "unlocked_at",
        "awarded_by",
        "note",
        "progress",
    }


def test_004_fr07_award_staff_only(c, pool):
    org = auth(c, "ORG001")
    url = "/organizer/teams/team-c/achievements/pitch-surprise-slide/award"
    for code in ("JURY01", "MENT01", "CCC333"):
        assert c.post(url, headers=auth(c, code), json={}).status_code == 403
    auto = "/organizer/teams/team-c/achievements/num-data-decisions/award"
    assert c.post(auto, headers=org, json={}).status_code == 400
    ghost = "/organizer/teams/team-c/achievements/nope/award"
    assert c.post(ghost, headers=org, json={}).status_code == 404
    no_team = "/organizer/teams/team-zz/achievements/pitch-surprise-slide/award"
    assert c.post(no_team, headers=org, json={}).status_code == 404

    r = c.post(url, headers=org, json={"note": "Armaron la slide sorpresa"})
    assert r.status_code == 201
    n = node(r.json(), "pitch-surprise-slide")
    assert (
        n["state"] == "unlocked"
        and n["awarded_by"] == "org-1"
        and n["note"] == "Armaron la slide sorpresa"
    )
    again = c.post(url, headers=org)  # no body: note is optional; a repeat is a no-op
    assert (
        again.status_code == 201
        and node(again.json(), "pitch-surprise-slide")["note"] == "Armaron la slide sorpresa"
    )
    assert (
        node(c.get("/achievements", headers=auth(c, "CCC333")).json(), "pitch-surprise-slide")[
            "state"
        ]
        == "unlocked"
    )


async def test_004_fr07_revoke(c, pool):
    org = auth(c, "ORG001")
    base = "/organizer/teams/team-c/achievements/res-fuckup-night"
    c.post(f"{base}/award", headers=org, json={"note": "Contaron el primer lanzamiento"})
    r = c.post(f"{base}/revoke", headers=org, json={"note": "No se presentaron"})
    assert r.status_code == 201 and node(r.json(), "res-fuckup-night")["state"] == "available"
    c.post(f"{base}/revoke", headers=org, json={})  # no-op
    async with pool.connection() as conn:
        rows = await (
            await conn.execute(
                "select action from achievement_award where team_id = 'team-c'"
                " and achievement_id = 'res-fuckup-night' order by seq"
            )
        ).fetchall()
        assert [r["action"] for r in rows] == ["award", "revoke"]
        with pytest.raises(Exception, match="append-only"):
            await conn.execute("delete from achievement_award where team_id = 'team-c'")


def test_004_fr06_staff_award_still_needs_requires(c):
    # mkt-social-content requires mkt-first-post; team-c has no posts
    org = auth(c, "ORG001")
    r = c.post("/organizer/teams/team-c/achievements/mkt-social-content/award", headers=org)
    n = node(r.json(), "mkt-social-content")
    assert n["state"] == "locked" and n["awarded_by"] == "org-1" and n["unlocked_at"] is None


def test_004_fr09_jury_and_staff_views(c):
    for code in ("JURY01", "MENT01", "ORG001"):
        r = c.get("/jury/teams/team-c/achievements", headers=auth(c, code))
        assert r.status_code == 200 and "nodes" in r.json()
    assert c.get("/jury/teams/team-zz/achievements", headers=auth(c, "JURY01")).status_code == 404
    overview = c.get("/organizer/achievements", headers=auth(c, "MENT01"))
    assert overview.status_code == 200
    body = overview.json()
    assert set(body) == {"branches", "achievements", "teams"}
    assert set(body["achievements"][0]) == {"id", "branch", "title_es", "kind"}
    t = next(t for t in body["teams"] if t["team_id"] == "team-c")
    assert set(t) == {
        "team_id",
        "name",
        "vertical_id",
        "unlocked",
        "specialization",
        "unlocked_count",
    }
    assert t["unlocked_count"] == len(t["unlocked"])
    assert c.get("/organizer/achievements", headers=auth(c, "JURY01")).status_code == 403


def test_004_br09_team_sees_only_its_own_tree(c):
    h = auth(c, "AAA111")
    assert c.get("/jury/teams/team-c/achievements", headers=h).status_code == 403
    assert c.get("/organizer/achievements", headers=h).status_code == 403
    mine = c.get("/achievements", headers=h).json()
    assert node(mine, "pitch-surprise-slide")["state"] != "unlocked"  # awarded to team-c only
    assert c.get("/achievements", headers=auth(c, "JURY01")).status_code == 403


def test_004_fr05_reload(c):
    org = auth(c, "ORG001")
    n = len(committed().achievements)
    assert c.post("/organizer/achievements/reload", headers=org).json() == {"achievements": n}
    assert c.post("/organizer/achievements/reload", headers=auth(c, "MENT01")).status_code == 403
