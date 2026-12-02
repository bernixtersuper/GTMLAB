"""Advisory assessor: one structured call per submission (FR-07, BR-04, NFR-06, design §5.1).

The result goes to `assessment`, which only jurors read (OQ-04). It never changes a submission or
a ruling. Failures are logged and leave the juror without a suggestion, nothing else.
"""

import asyncio
import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.llm.gateway import ROLES, AgentDisabled, Gateway, LLMRole

log = logging.getLogger(__name__)
SYSTEM_CTX = Ctx(role="system", team_id=None, actor_id="assessor")

Status = Literal["present", "partial", "missing"]

# Cheap deterministic backstop for BR-08; the model's own flag is the main signal.
INJECTION_PATTERNS = re.compile(
    r"ignor\w*\s+(las\s+|tus\s+|todas\s+las\s+)?(instrucciones|reglas)|system prompt|"
    r"(marc|pon)\w*\s+todo\s+como|sos\s+ahora|ignore\s+(all|previous)|</?(system|instructions)>",
    re.IGNORECASE,
)


class Coverage(BaseModel):
    status: Status
    evidence_ids: list[str]


class AssessmentOut(BaseModel):
    coverage: dict[str, Coverage]
    gaps: list[str]
    rationale: str
    injection_suspected: bool


def output_schema(keys: list[str]) -> dict[str, Any]:
    cov = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["present", "partial", "missing"]},
            "evidence_ids": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["status", "evidence_ids"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "coverage": {
                    "type": "object",
                    "properties": {k: cov for k in keys},
                    "required": keys,
                    "additionalProperties": False,
                },
                "gaps": {"type": "array", "items": {"type": "string"}},
                "rationale": {"type": "string"},
                "injection_suspected": {"type": "boolean"},
            },
            "required": ["coverage", "gaps", "rationale", "injection_suspected"],
            "additionalProperties": False,
        },
    }


def _untrusted(text: str) -> str:
    return re.sub(r"</?team_submission>", "", text)


async def assess_submission(
    pool: Pool, gateway: Gateway, submission_id: str, *, log_as: LLMRole | None = None
) -> dict[str, Any] | None:
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        row = await (
            await conn.execute(
                "select s.id::text, s.team_id, s.deliverables, s.evidence, d.title_es,"
                " d.deliverables as defs from submission s join checkpoint_def d"
                " on d.id = s.checkpoint_id and d.version = s.checkpoint_version"
                " where s.id::text = %s",
                (submission_id,),
            )
        ).fetchone()
    if row is None:
        return None
    keys = [d["key"] for d in row["defs"]]
    team_text = "\n".join(f"[{k}] {_untrusted(str(v))}" for k, v in row["deliverables"].items())
    prompt = (
        f"Checkpoint: {row['title_es']}\n"
        f"Entregables esperados (clave, descripción, pista de rúbrica):\n"
        + "\n".join(
            f"- {d['key']}: {d['label_es']} ({d.get('rubric_hint', '')})" for d in row["defs"]
        )
        + f"\n\nEvidencia citada (IDs válidos): {json.dumps(row['evidence'], ensure_ascii=False)}"
        + f"\n\n<team_submission>\n{team_text}\n</team_submission>"
    )
    version, system = prompts.load("assessor")
    out: AssessmentOut | None = None
    for _ in range(2):  # one retry on malformed output
        try:
            result = await gateway.complete(
                role="assessor",
                ctx=SYSTEM_CTX,
                system=system,
                messages=[{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                output_format=output_schema(keys),
                log_as=log_as,
            )
        except AgentDisabled:
            return None
        except Exception:  # Bedrock down, throttled, etc.: the juror just gets no suggestion
            log.exception("assessor call failed for submission %s", submission_id)
            return None
        try:
            out = AssessmentOut.model_validate_json(result.text)
            if set(out.coverage) == set(keys):
                break
            out = None
        except ValidationError:
            out = None
    if out is None:
        log.warning("assessor gave no valid output for submission %s", submission_id)
        return None

    precheck = bool(INJECTION_PATTERNS.search(team_text))
    out.injection_suspected = out.injection_suspected or precheck
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        await conn.execute(
            "insert into assessment (submission_id, team_id, model, prompt_version, coverage, gaps,"
            " rationale, injection_suspected) values (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                row["id"],
                row["team_id"],
                ROLES["assessor"].model,
                version,
                json.dumps({k: v.model_dump() for k, v in out.coverage.items()}),
                out.gaps,
                out.rationale,
                out.injection_suspected,
            ),
        )
        if out.injection_suspected:  # BR-08: visible to organizers (FR-18)
            await conn.execute(
                "insert into flag (team_id, kind, excerpt) values (%s, 'injection_suspected', %s)",
                (row["team_id"], team_text[:500]),
            )
    return out.model_dump()


_tasks: set[asyncio.Task[Any]] = set()


def schedule_assessment(pool: Pool, gateway: Gateway, submission_id: str) -> None:
    """Fire and forget: the submission is already stored; the assessment arrives when ready."""
    task = asyncio.create_task(assess_submission(pool, gateway, submission_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
