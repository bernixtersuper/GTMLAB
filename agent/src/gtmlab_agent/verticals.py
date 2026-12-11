"""Verticals (spec 004 FR-01..FR-04, BR-01, BR-02; design §2-§4).

Config comes from config/verticals.yaml (exactly 3). The team's choice lives in the append-only
`team_vertical` table; the newest row per team wins.
"""

import asyncio
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from gtmlab_agent.achievements import ConfigError
from gtmlab_agent.company import Conn

VERTICAL_COUNT = 3  # BR-01


class Vertical(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    name_es: str = Field(min_length=1, max_length=60)
    tagline_es: str = Field(default="", max_length=120)
    description_es: str = Field(default="", max_length=600)
    icon: str = Field(min_length=1, max_length=40)
    accent: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    max_teams: int | None = Field(default=None, ge=1)  # OQ-02: null = no cap


class VerticalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    verticals: tuple[Vertical, ...] = ()

    @model_validator(mode="after")
    def three(self) -> "VerticalConfig":
        if len(self.verticals) != VERTICAL_COUNT:
            raise ValueError(f"tiene que haber exactamente {VERTICAL_COUNT} verticales")
        ids = [v.id for v in self.verticals]
        if len(set(ids)) != len(ids):
            raise ValueError("hay verticales con el mismo id")
        return self

    def get(self, vertical_id: str) -> Vertical | None:
        return next((v for v in self.verticals if v.id == vertical_id), None)


# Boot without config/verticals.yaml (e.g. a bare test env): no verticals offered.
EMPTY = VerticalConfig.model_construct(version=1, verticals=())


def parse_config(doc: Any) -> VerticalConfig:
    try:
        return VerticalConfig.model_validate(doc or {})
    except ValueError as e:
        raise ConfigError(f"config/verticals.yaml inválido: {e}") from e


async def load_config(path: Path) -> VerticalConfig:
    if not await asyncio.to_thread(path.exists):
        return EMPTY
    text = await asyncio.to_thread(path.read_text, encoding="utf-8")
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"config/verticals.yaml no es YAML válido: {e}") from e
    return parse_config(doc)


async def current(conn: Conn, team_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Newest choice per team: {team_id: {vertical_id, chosen_at}}. RLS scopes `conn`."""
    rows = await (
        await conn.execute(
            "select distinct on (team_id) team_id, vertical_id, created_at from team_vertical"
            " where team_id = any(%s) order by team_id, seq desc",
            (list(team_ids),),
        )
    ).fetchall()
    return {
        r["team_id"]: {"vertical_id": r["vertical_id"], "chosen_at": r["created_at"]} for r in rows
    }


async def vertical_ids(conn: Conn) -> dict[str, str]:
    """{team_id: current vertical_id} for every team RLS lets `conn` see. The social feed shows
    every team's vertical (spec 003 §4 `/feed`), so it reads this on a `system` connection."""
    rows = await (
        await conn.execute(
            "select distinct on (team_id) team_id, vertical_id from team_vertical"
            " order by team_id, seq desc"
        )
    ).fetchall()
    return {r["team_id"]: r["vertical_id"] for r in rows}


async def counts(conn: Conn) -> dict[str, int]:
    """Teams per vertical (current choice). Call it on a `system` connection: RLS would hide other
    teams' rows from a team ctx."""
    rows = await (
        await conn.execute(
            "select vertical_id, count(*)::int as n from ("
            " select distinct on (team_id) team_id, vertical_id from team_vertical"
            " order by team_id, seq desc) c group by vertical_id"
        )
    ).fetchall()
    return {r["vertical_id"]: r["n"] for r in rows}


def view(cfg: VerticalConfig, vertical_id: str, taken: dict[str, int]) -> dict[str, Any]:
    """The `Vertical` of design §4. An id no longer in config still renders (renamed config)."""
    v = cfg.get(vertical_id)
    if v is None:
        return {
            "id": vertical_id,
            "name_es": vertical_id,
            "tagline_es": "",
            "description_es": "",
            "icon": "circle",
            "accent": "#a1a1aa",
            "full": False,
        }
    return {
        **v.model_dump(exclude={"max_teams"}),
        "full": v.max_teams is not None and taken.get(v.id, 0) >= v.max_teams,
    }


async def choose(
    conn: Conn,
    team_id: str,
    vertical_id: str,
    *,
    by_role: Literal["team", "organizer"],
    by: str,
    reason: str | None = None,
) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "insert into team_vertical (team_id, vertical_id, chosen_by_role, chosen_by, reason)"
            " values (%s, %s, %s, %s, %s) returning created_at",
            (team_id, vertical_id, by_role, by, reason),
        )
    ).fetchone()
    assert row is not None
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
        " values (%s, %s, %s, 'vertical_chosen', %s)",
        (
            by_role,
            by,
            team_id,
            json.dumps({"vertical_id": vertical_id, "reason": reason}, ensure_ascii=False),
        ),
    )
    return {"vertical_id": vertical_id, "chosen_at": row["created_at"]}
