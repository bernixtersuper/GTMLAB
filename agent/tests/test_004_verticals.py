"""Spec 004 verticals: config, picker API, staff override, isolation (FR-01..FR-04, BR-01, BR-02,
BR-09; design §2-§4).

The test database is shared by the session and team_vertical is append-only, so: team-a chooses,
team-c never chooses (it stays the "no vertical yet" team), team-b is the other-team probe.
"""

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from gtmlab_agent import verticals
from gtmlab_agent.achievements import ConfigError
from gtmlab_agent.app import create_app
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.llm.fake import FakeLLM

CONFIG = Path(__file__).parents[2] / "config" / "verticals.yaml"


@pytest.fixture
def make(settings, checkpoints_loaded, tmp_path):
    cfg = tmp_path / "verticals.yaml"
    cfg.write_text(CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
    clients = []

    def _make():
        s = settings.model_copy(update={"verticals_path": str(cfg)})
        c = TestClient(create_app(s, backend=FakeLLM([])))
        c.__enter__()
        clients.append(c)
        return c

    yield _make, cfg
    for c in clients:
        c.__exit__(None, None, None)


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def ensure_team_a_chose(c):
    h = auth(c, "AAA111")
    if c.get("/vertical", headers=h).json()["vertical"] is None:
        assert c.post("/vertical", headers=h, json={"vertical_id": "a"}).status_code == 201


def test_004_fr01_committed_config_has_three_verticals():
    doc = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = verticals.parse_config(doc)
    assert len(cfg.verticals) == 3
    assert len({v.accent for v in cfg.verticals}) == 3
    assert all(v.max_teams is None for v in cfg.verticals)


@pytest.mark.parametrize("n", [2, 4])
def test_004_br01_loader_rejects_other_than_three(n):
    doc = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    base = doc["verticals"][0]
    doc["verticals"] = [{**base, "id": f"v{i}"} for i in range(n)]
    with pytest.raises(ConfigError):
        verticals.parse_config(doc)


def test_004_fr01_list_and_reload_without_redeploy(make):
    mk, cfg = make
    c = mk()
    h = auth(c, "CCC333")
    vs = c.get("/verticals", headers=h).json()["verticals"]
    assert [v["id"] for v in vs] == ["a", "b", "c"]
    assert set(vs[0]) == {"id", "name_es", "tagline_es", "description_es", "icon", "accent", "full"}
    doc = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    doc["verticals"][0]["name_es"] = "Edtech"
    cfg.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    org = auth(c, "ORG001")
    assert c.post("/organizer/verticals/reload", headers=h).status_code == 403
    assert c.post("/organizer/verticals/reload", headers=org).json() == {"verticals": 3}
    assert c.get("/verticals", headers=h).json()["verticals"][0]["name_es"] == "Edtech"
    # an invalid file is refused and the loaded config stays
    doc["verticals"] = doc["verticals"][:2]
    cfg.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    r = c.post("/organizer/verticals/reload", headers=org)
    assert r.status_code == 422 and "exactamente 3" in r.json()["detail"]
    assert len(c.get("/verticals", headers=h).json()["verticals"]) == 3


def test_004_fr02_vertical_once(make):
    mk, _ = make
    c = mk()
    h = auth(c, "AAA111")
    ensure_team_a_chose(c)
    mine = c.get("/vertical", headers=h).json()
    assert mine["vertical"]["id"] and mine["chosen_at"]
    r = c.post("/vertical", headers=h, json={"vertical_id": "b"})
    assert r.status_code == 409 and r.json()["detail"] == "Ya eligieron vertical."
    assert c.get("/vertical", headers=h).json() == mine


def test_004_fr02_new_team_has_no_vertical_and_unknown_id_is_404(make):
    mk, _ = make
    c = mk()
    h = auth(c, "CCC333")
    assert c.get("/vertical", headers=h).json() == {"vertical": None, "chosen_at": None}
    r = c.post("/vertical", headers=h, json={"vertical_id": "zz"})
    assert r.status_code == 404 and "no existe" in r.json()["detail"]
    for code in ("JURY01", "ORG001"):
        assert (
            c.post("/vertical", headers=auth(c, code), json={"vertical_id": "a"}).status_code == 403
        )


def test_004_fr02_full_vertical_is_409(make):
    mk, cfg = make
    c = mk()
    ensure_team_a_chose(c)
    taken = c.get("/vertical", headers=auth(c, "AAA111")).json()["vertical"]["id"]
    doc = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    for v in doc["verticals"]:
        if v["id"] == taken:
            v["max_teams"] = 1
    cfg.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    c.post("/organizer/verticals/reload", headers=auth(c, "ORG001"))
    h = auth(c, "CCC333")
    full = {v["id"]: v["full"] for v in c.get("/verticals", headers=h).json()["verticals"]}
    assert full[taken] is True and sum(full.values()) == 1
    r = c.post("/vertical", headers=h, json={"vertical_id": taken})
    assert r.status_code == 409 and "completa" in r.json()["detail"]
    assert c.get("/vertical", headers=h).json()["vertical"] is None


async def test_004_fr04_override_appends(make, pool):
    mk, _ = make
    c = mk()
    ensure_team_a_chose(c)
    org = auth(c, "ORG001")
    before = c.get("/vertical", headers=auth(c, "AAA111")).json()["vertical"]["id"]
    target = "b" if before != "b" else "c"
    body = {"vertical_id": target, "reason": "Se equivocaron de tarjeta"}
    assert (
        c.post("/organizer/teams/team-a/vertical", headers=auth(c, "MENT01"), json=body).status_code
        == 403
    )
    r = c.post("/organizer/teams/team-a/vertical", headers=org, json=body)
    assert r.status_code == 201 and r.json()["vertical"]["id"] == target
    assert c.get("/vertical", headers=auth(c, "AAA111")).json()["vertical"]["id"] == target
    async with pool.connection() as conn:
        rows = await (
            await conn.execute(
                "select vertical_id, chosen_by_role, reason from team_vertical"
                " where team_id = 'team-a' order by seq"
            )
        ).fetchall()
    assert len(rows) >= 2 and rows[0]["chosen_by_role"] == "team"
    assert rows[-1] == {
        "vertical_id": target,
        "chosen_by_role": "organizer",
        "reason": "Se equivocaron de tarjeta",
    }
    assert c.post("/organizer/teams/team-zz/vertical", headers=org, json=body).status_code == 404
    bad = {**body, "vertical_id": "zz"}
    assert c.post("/organizer/teams/team-a/vertical", headers=org, json=bad).status_code == 404


async def test_004_br02_vertical_rows_are_append_only(make, pool):
    mk, _ = make
    ensure_team_a_chose(mk())
    async with pool.connection() as conn:
        with pytest.raises(Exception, match="append-only"):
            await conn.execute(
                "update team_vertical set vertical_id = 'x' where team_id = 'team-a'"
            )


async def test_004_br09_team_cant_read_other_vertical(make, pool):
    mk, _ = make
    c = mk()
    ensure_team_a_chose(c)
    hb = auth(c, "BBB222")
    assert c.get("/vertical", headers=hb).json()["vertical"] is None  # its own row only
    assert c.get("/jury/teams", headers=hb).status_code == 403
    assert c.get("/organizer/teams", headers=hb).status_code == 403
    team_b = Ctx(role="team", team_id="team-b", actor_id="team-b")
    async with scoped_tx(pool, team_b) as conn:
        seen = await (
            await conn.execute("select team_id from team_vertical where team_id = 'team-a'")
        ).fetchall()
    assert seen == []
    with pytest.raises(Exception, match="row-level security"):
        async with scoped_tx(pool, team_b) as conn:
            await conn.execute(
                "insert into team_vertical (team_id, vertical_id, chosen_by_role, chosen_by)"
                " values ('team-a', 'c', 'team', 'team-b')"
            )


def test_004_fr03_team_lists_carry_vertical_and_achievements(make):
    mk, _ = make
    c = mk()
    ensure_team_a_chose(c)
    for path, code in (("/jury/teams", "JURY01"), ("/organizer/teams", "ORG001")):
        by_id = {t["id"]: t for t in c.get(path, headers=auth(c, code)).json()}
        assert by_id["team-a"]["vertical_id"] in {"a", "b", "c"}
        assert by_id["team-c"]["vertical_id"] is None
        for t in by_id.values():
            assert {"vertical_id", "specialization", "unlocked_count"} <= set(t)
            assert isinstance(t["unlocked_count"], int)
