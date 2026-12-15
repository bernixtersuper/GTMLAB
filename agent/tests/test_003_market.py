"""Spec 003 design §2.1 (FR-17 foundation, NFR-02, A-03): market config, deterministic persona
generator and the `persona` table."""

import time
from collections import Counter
from pathlib import Path

import psycopg
import pytest
import yaml

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.market import DEFAULT_SEED, dataset_hash, generate, hash01
from gtmlab_agent.engine_store import ensure_market, load_personas

ROOT = Path(__file__).parents[2]
MARKET = ROOT / "config" / "market.yaml"
CASES = ROOT / "config" / "cases.yaml"
VERTICALS = ROOT / "config" / "verticals.yaml"


@pytest.fixture(scope="module")
def cfg():
    return market_config.load(MARKET)


@pytest.fixture(scope="module")
def personas(cfg):
    return generate(cfg)


# ---- config ----


def test_003_fr17_config_zones_match_case_library(cfg):
    zones = yaml.safe_load(CASES.read_text(encoding="utf-8"))["game"]["zones"]
    assert [z.id for z in cfg.zones] == zones


def test_003_fr17_config_rogers_adopter_shares(cfg):
    assert {a.id: a.share for a in cfg.adopters} == {
        "innovator": 0.025,
        "early_adopter": 0.135,
        "early_majority": 0.34,
        "late_majority": 0.34,
        "laggard": 0.16,
    }


def test_003_fr17_config_verticals_and_interests(cfg):
    assert set(cfg.verticals) == {"a", "b", "c"}  # config/verticals.yaml ids (spec 004 FR-01)
    for vid, interests in cfg.verticals.items():
        assert 10 <= len(interests) <= 15, vid
        for i in interests:
            assert i.vertical == vid
            assert 0 <= i.prevalence <= 1
            assert i.source and i.label_es
    ids = [i.id for i in cfg.interests]
    assert len(ids) == len(set(ids))


def test_003_fr17_every_vertical_in_verticals_yaml_has_interests(cfg):
    doc = yaml.safe_load(VERTICALS.read_text(encoding="utf-8"))
    ids = {v["id"] for v in doc["verticals"]}
    assert ids  # the picker's verticals (spec 004 FR-01)
    assert ids == set(cfg.verticals)  # no vertical without a market, no market without a vertical
    for vid in ids:
        assert cfg.verticals[vid], f"vertical {vid} has no interests in config/market.yaml"


def test_003_fr17_config_rejects_weights_not_summing_to_one(tmp_path):
    doc = yaml.safe_load(MARKET.read_text(encoding="utf-8"))
    doc["zones"][0]["weight"] = 0.9
    bad = tmp_path / "market.yaml"
    bad.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    with pytest.raises(market_config.MarketConfigError, match="zones"):
        market_config.load(bad)


def test_003_fr17_config_rejects_unknown_age_skew(tmp_path):
    doc = yaml.safe_load(MARKET.read_text(encoding="utf-8"))
    doc["verticals"]["a"][0]["age_skew"] = "martian"
    bad = tmp_path / "market.yaml"
    bad.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    with pytest.raises(market_config.MarketConfigError, match="martian"):
        market_config.load(bad)


def test_003_nfr02_config_hash_ignores_formatting(cfg, tmp_path):
    doc = yaml.safe_load(MARKET.read_text(encoding="utf-8"))
    other = tmp_path / "market.yaml"
    other.write_text("# reformatted\n" + yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    assert market_config.load(other).config_hash == cfg.config_hash


# ---- generator ----


def test_003_nfr02_same_seed_same_dataset_hash(cfg, personas):
    assert dataset_hash(generate(cfg, seed=DEFAULT_SEED)) == dataset_hash(personas)


def test_003_nfr02_different_seed_different_dataset_hash(cfg, personas):
    assert dataset_hash(generate(cfg, seed=DEFAULT_SEED + 1)) != dataset_hash(personas)


def test_003_fr17_generates_ten_thousand_personas_fast(cfg):
    t0 = time.perf_counter()
    ps = generate(cfg)
    assert time.perf_counter() - t0 < 2.0
    assert len(ps) == 10_000
    assert ps[0].id == "p00001" and ps[-1].id == "p10000"
    assert len({p.id for p in ps}) == 10_000


def _close(observed: Counter[str], n: int, expected: dict[str, float], tol: float) -> None:
    for key, share in expected.items():
        assert abs(observed[key] / n - share) <= tol, (key, observed[key] / n, share)


def test_003_fr17_zone_distribution_matches_config(cfg, personas):
    _close(Counter(p.zone for p in personas), len(personas), cfg.zone_weights, 0.015)


def test_003_fr17_adopter_distribution_matches_config(cfg, personas):
    expected = {a.id: a.share for a in cfg.adopters}
    _close(Counter(p.adopter for p in personas), len(personas), expected, 0.015)


def test_003_fr17_age_and_budget_inside_config_ranges(cfg, personas):
    lo, hi = cfg.age_bands[0].min, cfg.age_bands[-1].max
    nse = {n.id: n for n in cfg.nse}
    for p in personas:
        assert lo <= p.age <= hi
        assert nse[p.nse].budget_min <= p.budget_usd <= nse[p.nse].budget_max
    expected = {b.id: b.weight for b in cfg.age_bands}
    _close(Counter(cfg.band_of(p.age).id for p in personas), len(personas), expected, 0.015)


def test_003_fr17_every_interest_belongs_to_a_known_vertical(cfg, personas):
    known = {i.id for i in cfg.interests}
    channels = {c.id for c in cfg.channels}
    for p in personas:
        assert p.interests <= known
        assert p.channels <= channels


def test_003_fr17_interest_prevalence_matches_config(cfg, personas):
    weights = {b.id: b.weight for b in cfg.age_bands}
    counts = Counter(i for p in personas for i in p.interests)
    for i in cfg.interests:
        expected = sum(w * i.by_band[b] for b, w in weights.items())
        assert abs(counts[i.id] / len(personas) - expected) <= 0.02, i.id


def test_003_fr17_university_events_mostly_young(personas):
    users = [p for p in personas if "university_events" in p.channels]
    assert users
    assert sum(p.age <= 25 for p in users) / len(users) > 0.85


def test_003_nfr02_hash01_stable_and_in_unit_interval():
    assert hash01("p00001", "ceguera") == hash01("p00001", "ceguera")
    assert hash01("p00001", "ceguera") != hash01("p00002", "ceguera")
    # pinned: SHA-256 of "p00001\x1fceguera", first 8 bytes / 2**64
    assert hash01("p00001", "ceguera") == 0.3058706867490937  # pinned: never change the scheme
    values = [hash01("x", i) for i in range(5000)]
    assert all(0 <= v < 1 for v in values)
    assert 0.45 < sum(values) / len(values) < 0.55


# ---- persona table (engine_store) ----

SYSTEM = Ctx(role="system", team_id=None, actor_id="system")
JUROR = Ctx(role="juror", team_id=None, actor_id="juror-1")
TEAM_A = Ctx(role="team", team_id="team-a", actor_id="team-a")


@pytest.fixture(scope="module")
async def loaded(pool, cfg):
    return await ensure_market(pool, cfg)


async def test_003_fr17_ensure_market_loads_once(pool, cfg, loaded, personas):
    assert loaded.n == 10_000
    assert loaded.seed == DEFAULT_SEED
    assert loaded.config_hash == cfg.config_hash
    assert loaded.dataset_hash == dataset_hash(personas)
    again = await ensure_market(pool, cfg)
    assert again.loaded is False
    assert again.dataset_hash == loaded.dataset_hash
    async with scoped_tx(pool, SYSTEM) as conn:
        n = (await (await conn.execute("select count(*) as n from persona")).fetchone())["n"]
        v = (await (await conn.execute("select count(*) as n from market_version")).fetchone())["n"]
    assert (n, v) == (10_000, 1)


async def test_003_nfr02_persona_table_round_trips(pool, loaded, personas):
    assert dataset_hash(await load_personas(pool)) == dataset_hash(personas)


async def test_003_fr17_persona_table_rejects_update_and_delete(pool, loaded):
    for stmt in (
        "update persona set budget_usd = 1 where id = 'p00001'",
        "delete from persona where id = 'p00001'",
        "update market_version set n = 1",
    ):
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            async with pool.connection() as conn, conn.transaction():
                await conn.execute(stmt)


async def test_003_fr17_personas_readable_by_staff_not_teams(pool, loaded):
    async with scoped_tx(pool, JUROR) as conn:
        n = (await (await conn.execute("select count(*) as n from persona")).fetchone())["n"]
    assert n == 10_000
    async with scoped_tx(pool, TEAM_A) as conn:
        n = (await (await conn.execute("select count(*) as n from persona")).fetchone())["n"]
        v = (await (await conn.execute("select count(*) as n from market_version")).fetchone())["n"]
    assert (n, v) == (0, 0)


async def test_003_fr17_teams_cannot_insert_personas(pool, loaded):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with scoped_tx(pool, TEAM_A) as conn:
            await conn.execute(
                "insert into persona (id, zone, age, nse, budget_usd, adopter, interests, channels)"
                " values ('p99999', 'CABA', 30, 'medio', 100, 'laggard', '{}', '{}')"
            )


# ---- boot ----


def test_003_fr17_app_boot_ensures_market(settings, pool):
    from fastapi.testclient import TestClient

    from gtmlab_agent.app import create_app
    from gtmlab_agent.llm.fake import FakeLLM

    s = settings.model_copy(update={"market_path": str(MARKET)})
    with TestClient(create_app(s, backend=FakeLLM([]))) as c:
        mv = c.app.state.market_version
    assert mv is not None and mv.n == 10_000


# ---- CLI ----


def test_003_fr17_cli_market_summary(capsys):
    from gtmlab_agent.engine.__main__ import main

    assert main(["market", "--summary", "--config", str(MARKET)]) == 0
    out = capsys.readouterr().out
    assert "10000" in out and "CABA" in out and "innovator" in out and "dataset_hash" in out
