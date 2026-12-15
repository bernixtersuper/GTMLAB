"""Achievements tree (spec 004 FR-05..FR-09, BR-03..BR-06, NFR-01; design §2-§4; spec 003
FR-20: nodes for the side-quest roster, BR-08).

Config comes from config/achievements.yaml. Automatic unlocks are pure functions of one team's
stored rows (`Snapshot`), computed on read and never stored, so they can't drift from the data.
Staff awards live in the append-only `achievement_award` table; the newest row per
(team, achievement) wins. Achievements are recognition only: nothing here feeds the engine,
cases, cash or jury scoring (BR-03).
"""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from gtmlab_agent.company import Conn

RuleKind = Literal[
    "channels",
    "form_fields",
    "form_versions",
    "decisions",
    "case_resolutions",
    "hypotheses_resolved",
    "main_bet",
    "retros",
    "workspace_fields",
    "launches",
    "posts",
    "reactions_given",
    "reactions_received",
    "surveys",
    "alliance",
    "staff",
]
MIN_KINDS = {
    "channels",
    "form_versions",
    "decisions",
    "case_resolutions",
    "hypotheses_resolved",
    "retros",
    "launches",
    "posts",
    "reactions_given",
    "reactions_received",
    "surveys",
}
FIELDS_KINDS = {"form_fields", "workspace_fields"}
ID = r"^[a-z0-9][a-z0-9-]{0,39}$"


class ConfigError(ValueError):
    """The YAML is invalid; the message is in Spanish so the organizer can fix it."""


# ---- config ----


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: RuleKind
    min: int | None = Field(default=None, ge=1)
    fields: tuple[str, ...] | None = None
    with_evidence: bool = False
    decision_kind: str | None = None  # `decisions` only, e.g. pivot

    @model_validator(mode="after")
    def params(self) -> "Rule":
        if self.kind in MIN_KINDS and self.min is None:
            raise ValueError(f"la regla {self.kind} necesita min")
        if self.kind not in MIN_KINDS and self.min is not None:
            raise ValueError(f"la regla {self.kind} no lleva min")
        if self.kind in FIELDS_KINDS and not self.fields:
            raise ValueError(f"la regla {self.kind} necesita fields")
        if self.kind not in FIELDS_KINDS and self.fields is not None:
            raise ValueError(f"la regla {self.kind} no lleva fields")
        if self.kind != "decisions" and (self.with_evidence or self.decision_kind):
            raise ValueError("with_evidence y decision_kind son solo para la regla decisions")
        return self


class Branch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=ID)
    title_es: str = Field(min_length=1, max_length=60)
    description_es: str = Field(default="", max_length=300)
    icon: str = Field(min_length=1, max_length=40)


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=ID)
    branch: str
    title_es: str = Field(min_length=1, max_length=80)
    description_es: str = Field(default="", max_length=400)
    how_es: str = Field(min_length=1, max_length=400)
    requires: tuple[str, ...] = ()
    rule: Rule

    @property
    def kind(self) -> Literal["auto", "staff"]:
        return "staff" if self.rule.kind == "staff" else "auto"


class AchievementConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    branches: tuple[Branch, ...] = ()
    achievements: tuple[Node, ...] = ()

    @model_validator(mode="after")
    def refs(self) -> "AchievementConfig":
        branch_ids = [b.id for b in self.branches]
        if len(set(branch_ids)) != len(branch_ids):
            raise ValueError("hay ramas con el mismo id")
        seen: set[str] = set()
        for n in self.achievements:
            if n.id in seen:
                raise ValueError(f"el logro {n.id} está repetido")
            if n.branch not in branch_ids:
                raise ValueError(f"el logro {n.id} usa una rama que no existe: {n.branch}")
            for r in n.requires:
                if r not in seen:  # earlier nodes only: no cycles, evaluation in file order
                    raise ValueError(
                        f"el logro {n.id} requiere {r}, que no existe antes en la lista"
                    )
            seen.add(n.id)
        return self

    def node(self, achievement_id: str) -> Node | None:
        return next((n for n in self.achievements if n.id == achievement_id), None)


EMPTY = AchievementConfig()


def parse_config(doc: Any) -> AchievementConfig:
    try:
        return AchievementConfig.model_validate(doc or {})
    except ValueError as e:
        raise ConfigError(f"config/achievements.yaml inválido: {e}") from e


async def load_config(path: Path) -> AchievementConfig:
    if not await asyncio.to_thread(path.exists):
        return EMPTY
    text = await asyncio.to_thread(path.read_text, encoding="utf-8")
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"config/achievements.yaml no es YAML válido: {e}") from e
    return parse_config(doc)


# ---- snapshot of one team's rows ----


@dataclass(frozen=True)
class Award:
    action: Literal["award", "revoke"]
    by_actor: str
    note: str | None
    created_at: datetime


@dataclass(frozen=True)
class Snapshot:
    form_fields: dict[str, Any] = field(default_factory=dict)
    form_versions: int = 0
    decisions: tuple[tuple[str, bool], ...] = ()  # (kind, cites evidence)
    case_resolutions: int = 0  # distinct resolved case instances
    hypotheses_resolved: int = 0  # latest status validated or invalidated
    main_bet: bool = False
    retros: int = 0  # distinct launches with a retro
    workspace_fields: dict[str, Any] = field(default_factory=dict)
    has_deck: bool = False
    launches: int = 0
    posts: int = 0  # not withdrawn (spec 003 FR-08)
    reactions_given: int = 0  # active, on other teams' live posts (003 FR-09)
    reactions_received: int = 0  # active, from other teams on this team's live posts
    surveys: int = 0  # encuestas that ran; gap rows excluded (003 FR-13)
    alliance: bool = False  # part of an alliance that isn't dissolved (003 FR-16)
    awards: dict[str, Award] = field(default_factory=dict)  # newest row per achievement


async def fetch_snapshots(conn: Conn, team_ids: Iterable[str]) -> dict[str, Snapshot]:
    """One grouped query per source table, whatever the number of teams. RLS scopes `conn`."""
    ids = list(team_ids)
    raw: dict[str, dict[str, Any]] = {t: {} for t in ids}

    async def rows(sql: str) -> list[dict[str, Any]]:
        return await (await conn.execute(sql, (ids,))).fetchall()

    for r in await rows(
        "select distinct on (team_id) team_id, fields from form_version"
        " where team_id = any(%s) order by team_id, version desc"
    ):
        raw[r["team_id"]]["form_fields"] = r["fields"] or {}
    for r in await rows(
        "select team_id, count(*)::int as n from form_version where team_id = any(%s)"
        " group by team_id"
    ):
        raw[r["team_id"]]["form_versions"] = r["n"]
    decisions: dict[str, list[tuple[str, bool]]] = {t: [] for t in ids}
    for r in await rows(
        "select team_id, kind, case when jsonb_typeof(evidence) = 'array'"
        " then jsonb_array_length(evidence) > 0 else false end as has_evidence"
        " from decision where team_id = any(%s) order by created_at, id"
    ):
        decisions[r["team_id"]].append((r["kind"], bool(r["has_evidence"])))
    for t, ds in decisions.items():
        raw[t]["decisions"] = tuple(ds)
    for r in await rows(
        "select team_id, count(distinct instance_id)::int as n from case_resolution"
        " where team_id = any(%s) group by team_id"
    ):
        raw[r["team_id"]]["case_resolutions"] = r["n"]
    for r in await rows(
        """
        select h.team_id, count(*)::int as n from hypothesis h
        join lateral (select status from hypothesis_status s where s.hypothesis_id = h.id
                      order by s.created_at desc, s.id desc limit 1) s on true
        where h.team_id = any(%s) and s.status in ('validated', 'invalidated')
        group by h.team_id
        """
    ):
        raw[r["team_id"]]["hypotheses_resolved"] = r["n"]
    bets: dict[str, bool] = {}
    for r in await rows(
        "select distinct on (team_id) team_id, hypothesis_id is not null as set"
        " from hypothesis_bet where team_id = any(%s) order by team_id, seq desc"
    ):
        bets[r["team_id"]] = bool(r["set"])
    for r in await rows(  # no bet rows yet: the creation flag counts (company.hypotheses)
        "select distinct team_id from hypothesis where team_id = any(%s) and riskiest"
    ):
        bets.setdefault(r["team_id"], True)
    for t, b in bets.items():
        raw[t]["main_bet"] = b
    for r in await rows(
        "select team_id, count(distinct launch_no)::int as n from retro where team_id = any(%s)"
        " group by team_id"
    ):
        raw[r["team_id"]]["retros"] = r["n"]
    for r in await rows(
        "select distinct on (team_id) team_id, fields, deck_path from workspace_version"
        " where team_id = any(%s) order by team_id, version desc"
    ):
        raw[r["team_id"]]["workspace_fields"] = r["fields"] or {}
        raw[r["team_id"]]["has_deck"] = bool(r["deck_path"])
    for r in await rows(
        "select team_id, count(*)::int as n from launch where team_id = any(%s) group by team_id"
    ):
        raw[r["team_id"]]["launches"] = r["n"]
    for r in await rows(
        "select team_id, count(*)::int as n from post p where team_id = any(%s)"
        " and not exists (select 1 from post_withdrawal w where w.post_id = p.id)"
        " group by team_id"
    ):
        raw[r["team_id"]]["posts"] = r["n"]
    # Reactions: the latest event per (post, reacting team, sticker) is the state (014_social),
    # on posts that aren't withdrawn and belong to another team.
    live_reactions = """
        select p.team_id as owner, r.team_id as giver from (
          select distinct on (post_id, team_id, sticker) post_id, team_id, action
          from reaction_event where {where}
          order by post_id, team_id, sticker, id desc) r
        join post p on p.id = r.post_id
        where r.action = 'add' and p.team_id <> r.team_id
          and not exists (select 1 from post_withdrawal w where w.post_id = p.id)
    """
    for r in await rows(
        "select giver as team_id, count(*)::int as n from ("
        + live_reactions.format(where="team_id = any(%s)")
        + ") x group by giver"
    ):
        raw[r["team_id"]]["reactions_given"] = r["n"]
    for r in await rows(
        "select owner as team_id, count(*)::int as n from ("
        + live_reactions.format(where="post_id in (select id from post where team_id = any(%s))")
        + ") x group by owner"
    ):
        raw[r["team_id"]]["reactions_received"] = r["n"]
    for r in await rows(
        "select team_id, count(*)::int as n from survey where team_id = any(%s) and not gap"
        " group by team_id"
    ):
        raw[r["team_id"]]["surveys"] = r["n"]
    for r in await rows(
        "select t.id as team_id from unnest(%s::text[]) t(id) where exists ("
        " select 1 from alliance a where t.id in (a.team_a, a.team_b) and not exists"
        " (select 1 from alliance_dissolution d where d.alliance_id = a.id))"
    ):
        raw[r["team_id"]]["alliance"] = True
    awards: dict[str, dict[str, Award]] = {t: {} for t in ids}
    for r in await rows(
        "select distinct on (team_id, achievement_id) team_id, achievement_id, action, by_actor,"
        " note, created_at from achievement_award where team_id = any(%s)"
        " order by team_id, achievement_id, seq desc"
    ):
        awards[r["team_id"]][r["achievement_id"]] = Award(
            r["action"], r["by_actor"], r["note"], r["created_at"]
        )
    for t, a in awards.items():
        raw[t]["awards"] = a
    return {t: Snapshot(**v) for t, v in raw.items()}


async def fetch_snapshot(conn: Conn, team_id: str) -> Snapshot:
    return (await fetch_snapshots(conn, [team_id]))[team_id]


# ---- pure evaluation ----


def _set(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, str | list | dict | tuple):
        return len(v) > 0 if not isinstance(v, str) else bool(v.strip())
    return True  # numbers, including 0 (a 0 % card fee is a real answer)


def _count_progress(current: int, target: int) -> tuple[bool, dict[str, int]]:
    return current >= target, {"current": min(current, target), "target": target}


def rule_status(
    rule: Rule, snap: Snapshot, achievement_id: str
) -> tuple[bool, dict[str, int] | None]:
    """(rule is true, progress). Deterministic: same snapshot, same answer (NFR-01)."""
    k = rule.kind
    if k == "staff":
        a = snap.awards.get(achievement_id)
        return (a is not None and a.action == "award"), None
    if k == "main_bet":
        return snap.main_bet, None
    if k == "alliance":
        return snap.alliance, None
    if k in FIELDS_KINDS:
        assert rule.fields
        if k == "form_fields":
            done = sum(_set(snap.form_fields.get(f)) for f in rule.fields)
        else:
            done = sum(
                snap.has_deck if f == "deck" else _set(snap.workspace_fields.get(f))
                for f in rule.fields
            )
        return _count_progress(done, len(rule.fields))
    assert rule.min is not None
    if k == "channels":
        ch = snap.form_fields.get("channels")
        current = len(ch) if isinstance(ch, list) else int(_set(ch))
    elif k == "decisions":
        current = sum(
            1
            for kind, ev in snap.decisions
            if (not rule.with_evidence or ev)
            and (rule.decision_kind is None or kind == rule.decision_kind)
        )
    else:
        current = int(getattr(snap, k))
    return _count_progress(current, rule.min)


def specialization(cfg: AchievementConfig, unlocked: Iterable[str]) -> str | None:
    """The branch with the most unlocked nodes; none on a tie or with zero (BR-06)."""
    counts = {b.id: 0 for b in cfg.branches}
    for aid in unlocked:
        n = cfg.node(aid)
        if n:
            counts[n.branch] += 1
    if not counts:
        return None
    best = max(counts.values())
    leaders = [b for b, c in counts.items() if c == best]
    return leaders[0] if best > 0 and len(leaders) == 1 else None


def evaluate(cfg: AchievementConfig, snap: Snapshot) -> dict[str, Any]:
    """The `AchievementTree` of design §4 for one team."""
    states: dict[str, str] = {}
    nodes = []
    for n in cfg.achievements:  # file order: every `requires` is already evaluated
        ok, progress = rule_status(n.rule, snap, n.id)
        reqs_met = all(states.get(r) == "unlocked" for r in n.requires)
        state = "unlocked" if ok and reqs_met else "available" if reqs_met else "locked"
        states[n.id] = state
        award = snap.awards.get(n.id) if n.kind == "staff" else None
        awarded = award is not None and award.action == "award"
        nodes.append(
            {
                "id": n.id,
                "branch": n.branch,
                "title_es": n.title_es,
                "description_es": n.description_es,
                "how_es": n.how_es,
                "requires": list(n.requires),
                "kind": n.kind,
                "state": state,
                "unlocked_at": award.created_at.isoformat()
                if award and awarded and state == "unlocked"
                else None,
                "awarded_by": award.by_actor if award and awarded else None,
                "note": award.note if award and awarded else None,
                "progress": progress,
            }
        )
    unlocked = [aid for aid, s in states.items() if s == "unlocked"]
    return {
        "branches": [b.model_dump() for b in cfg.branches],
        "nodes": nodes,
        "specialization": specialization(cfg, unlocked),
        "unlocked_count": len(unlocked),
    }


def unlocked_ids(tree: dict[str, Any]) -> list[str]:
    return [n["id"] for n in tree["nodes"] if n["state"] == "unlocked"]


# ---- staff awards (FR-07) ----


async def record(
    conn: Conn,
    team_id: str,
    achievement_id: str,
    action: Literal["award", "revoke"],
    by_actor: str,
    note: str | None,
) -> bool:
    """Append an award or revocation. A repeat of the current state is a no-op (FR-07)."""
    await conn.execute(
        "select pg_advisory_xact_lock(hashtext('award:' || %s || ':' || %s))",
        (team_id, achievement_id),
    )
    cur = await (
        await conn.execute(
            "select action from achievement_award where team_id = %s and achievement_id = %s"
            " order by seq desc limit 1",
            (team_id, achievement_id),
        )
    ).fetchone()
    current = cur["action"] if cur else "revoke"
    if current == action:
        return False
    await conn.execute(
        "insert into achievement_award (team_id, achievement_id, action, by_actor, note)"
        " values (%s, %s, %s, %s, %s)",
        (team_id, achievement_id, action, by_actor, note),
    )
    return True
