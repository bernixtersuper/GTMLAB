"""Decision log (FR-04, FR-05, FR-19, BR-03, BR-09, ADR-0003). Insert-only."""

import json
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx

Kind = Literal[
    "icp",
    "channel",
    "price",
    "pivot",
    "hypothesis_dropped",
    "other",
    "case",
    "expansion",
    "hypothesis",
    "product",
]

# The coach's tool keeps the 001 kinds, so its schema (and evals) are unchanged.
CoachKind = Literal["icp", "channel", "price", "pivot", "hypothesis_dropped", "other"]


class Evidence(BaseModel):
    type: Literal["launch", "survey", "traction", "case", "interview", "form", "hypothesis"]
    id: str = Field(max_length=64)


class DecisionDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")  # a body's team_id never counts (design §2)

    kind: Kind
    summary: str = Field(min_length=3, max_length=500)
    alternatives: list[str] = Field(default_factory=list, max_length=10)
    rationale: str = Field(min_length=3, max_length=2000)
    evidence: list[Evidence] = Field(default_factory=list, max_length=20)
    author: Literal["team", "agent"] = "team"
    supersedes: str | None = None


class SupersedeNotFound(LookupError):
    pass


COLUMNS = (
    "id, team_id, created_at, kind, summary, alternatives, rationale, evidence, author,"
    " source, supersedes, thread_id, tool_call_id"
)


async def insert_decision(
    pool: Pool,
    ctx: Ctx,
    draft: DecisionDraft,
    *,
    source: Literal["chat", "manual_form"],
    thread_id: str | None = None,
    tool_call_id: str | None = None,
) -> dict[str, Any]:
    """Insert one entry. Idempotent on (thread_id, tool_call_id): a resumed interrupt re-runs."""
    async with scoped_tx(pool, ctx) as conn:
        if draft.supersedes:
            found = await (
                await conn.execute(
                    "select 1 from decision where id::text = %s", (draft.supersedes,)
                )
            ).fetchone()
            if not found:  # RLS hides other teams' rows, so this also blocks cross-team supersede
                raise SupersedeNotFound(draft.supersedes)
        row = await (
            await conn.execute(
                f"insert into decision (team_id, kind, summary, alternatives, rationale, evidence,"
                f" author, source, supersedes, thread_id, tool_call_id)"
                f" values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                f" on conflict (thread_id, tool_call_id) do nothing returning {COLUMNS}",
                (
                    ctx.team_id,
                    draft.kind,
                    draft.summary,
                    draft.alternatives,
                    draft.rationale,
                    json.dumps([e.model_dump() for e in draft.evidence]),
                    draft.author,
                    source,
                    draft.supersedes,
                    thread_id,
                    tool_call_id,
                ),
            )
        ).fetchone()
        if row is None:
            row = await (
                await conn.execute(
                    f"select {COLUMNS} from decision where thread_id = %s and tool_call_id = %s",
                    (thread_id, tool_call_id),
                )
            ).fetchone()
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, input, output_ref)"
            " values (%s, %s, %s, 'decision_logged', %s, %s)",
            (
                ctx.role,
                ctx.actor_id,
                ctx.team_id,
                draft.model_dump_json(),
                str(row["id"]) if row else None,
            ),
        )
    assert row is not None
    return _jsonable(row)


async def list_decisions(pool: Pool, ctx: Ctx, team_id: str) -> list[dict[str, Any]]:
    async with scoped_tx(pool, ctx) as conn:
        rows = await (
            await conn.execute(
                f"select {COLUMNS} from decision where team_id = %s order by created_at", (team_id,)
            )
        ).fetchall()
    return [_jsonable(r) for r in rows]


def _jsonable(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["id"] = str(out["id"])
    out["supersedes"] = str(out["supersedes"]) if out["supersedes"] else None
    out["created_at"] = out["created_at"].isoformat()
    return out


DECISION_TOOL_SCHEMA: dict[str, Any] = {
    "name": "log_decision",
    "description": (
        "Propone registrar una decisión del equipo (ICP, canal, precio, pivot, hipótesis "
        "descartada). No guarda nada: el equipo ve una tarjeta y confirma, corrige o descarta. "
        "Usala cuando el equipo decide algo. Si la idea concreta la propusiste vos, author='agent'."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(get_args(CoachKind))},
            "summary": {"type": "string", "description": "La decisión en una oración"},
            "alternatives": {"type": "array", "items": {"type": "string"}},
            "rationale": {"type": "string", "description": "Por qué, en palabras del equipo"},
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": ["launch", "survey", "traction"]},
                        "id": {"type": "string"},
                    },
                    "required": ["type", "id"],
                    "additionalProperties": False,
                },
            },
            "author": {"type": "string", "enum": ["team", "agent"]},
            "supersedes": {
                "type": "string",
                "description": "id de la decisión que corrige, si corrige una",
            },
        },
        "required": ["kind", "summary", "rationale", "author"],
        "additionalProperties": False,
    },
}
