"""Checkpoint submissions (FR-06, BR-05, FR-19). Late ones are accepted and flagged."""

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.decisions import Evidence
from gtmlab_agent.schedule import saved_checkpoint_dues


class SubmissionDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    checkpoint_id: str = Field(max_length=32)
    deliverables: dict[str, str] = Field(max_length=20)
    evidence: list[Evidence] = Field(default_factory=list, max_length=30)


class CheckpointNotFound(LookupError):
    pass


class MissingDeliverables(ValueError):
    def __init__(self, keys: list[str]):
        super().__init__(", ".join(keys))
        self.keys = keys


COLUMNS = (
    "id, team_id, checkpoint_id, checkpoint_version, submitted_at, late, deliverables,"
    " evidence, source, thread_id, tool_call_id"
)


async def insert_submission(
    pool: Pool,
    ctx: Ctx,
    draft: SubmissionDraft,
    *,
    now: datetime,
    source: Literal["chat", "manual_form"],
    thread_id: str | None = None,
    tool_call_id: str | None = None,
) -> dict[str, Any]:
    async with scoped_tx(pool, ctx) as conn:
        cp = await (
            await conn.execute(
                "select id, version, due_at, deliverables from checkpoint_def where id = %s"
                " order by version desc limit 1",
                (draft.checkpoint_id,),
            )
        ).fetchone()
        if cp is None:
            raise CheckpointNotFound(draft.checkpoint_id)
        missing = [
            d["key"]
            for d in cp["deliverables"]
            if d.get("required") and not draft.deliverables.get(d["key"], "").strip()
        ]
        if missing:
            raise MissingDeliverables(missing)
        due = (await saved_checkpoint_dues(conn)).get(cp["id"], cp["due_at"])  # FR-30
        row = await (
            await conn.execute(
                f"insert into submission (team_id, checkpoint_id, checkpoint_version, submitted_at,"
                f" late, deliverables, evidence, source, thread_id, tool_call_id)"
                f" values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                f" on conflict (thread_id, tool_call_id) do nothing returning {COLUMNS}",
                (
                    ctx.team_id,
                    cp["id"],
                    cp["version"],
                    now,
                    now > due,  # BR-05
                    json.dumps(draft.deliverables, ensure_ascii=False),
                    json.dumps([e.model_dump() for e in draft.evidence]),
                    source,
                    thread_id,
                    tool_call_id,
                ),
            )
        ).fetchone()
        if row is None:
            row = await (
                await conn.execute(
                    f"select {COLUMNS} from submission where thread_id = %s and tool_call_id = %s",
                    (thread_id, tool_call_id),
                )
            ).fetchone()
        assert row is not None
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, input, output_ref)"
            " values (%s, %s, %s, 'submission', %s, %s)",
            (ctx.role, ctx.actor_id, ctx.team_id, draft.model_dump_json(), str(row["id"])),
        )
    out = dict(row)
    out["id"] = str(out["id"])
    out["submitted_at"] = out["submitted_at"].isoformat()
    return out


SUBMISSION_TOOL_SCHEMA: dict[str, Any] = {
    "name": "draft_submission",
    "description": (
        "Prepara la entrega de un checkpoint con los entregables que el equipo escribió. No "
        "entrega nada: el equipo ve una tarjeta y confirma, corrige o descarta. Usá los textos "
        "del equipo tal cual; no los escribas vos. Llamá antes a list_checkpoints para ver las "
        "claves de los entregables."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "checkpoint_id": {"type": "string"},
            "deliverables": {
                "type": "object",
                "description": "clave del entregable → texto del equipo",
                "additionalProperties": {"type": "string"},
            },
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
        },
        "required": ["checkpoint_id", "deliverables"],
        "additionalProperties": False,
    },
}
