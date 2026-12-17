"""Advisory assessment of a case resolution (spec 002 FR-09, same rules as 001 FR-07).

The result goes to `case_assessment`, which only staff roles can read (ADR-0004). It never changes
a resolution or a ruling. Failures are logged and leave the juror without a suggestion.
"""

import json
import logging
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.jury_assessor import INJECTION_PATTERNS
from gtmlab_agent.llm.gateway import ROLES, AgentDisabled, Gateway, LLMRole

log = logging.getLogger(__name__)
SYSTEM_CTX = Ctx(role="system", team_id=None, actor_id="case-assessor")

OUTPUT_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            "strengths": {"type": "array", "items": {"type": "string"}},
            "gaps": {"type": "array", "items": {"type": "string"}},
            "rationale": {"type": "string"},
            "injection_suspected": {"type": "boolean"},
        },
        "required": ["strengths", "gaps", "rationale", "injection_suspected"],
        "additionalProperties": False,
    },
}


class CaseAssessmentOut(BaseModel):
    strengths: list[str]
    gaps: list[str]
    rationale: str
    injection_suspected: bool


def _untrusted(text: str) -> str:
    return re.sub(r"</?team_resolution>", "", text)


def team_text(res: dict[str, Any]) -> str:
    options = "\n".join(f"- {_untrusted(str(o.get('label', '')))}" for o in res["options"])
    return (
        f"Diagnóstico: {_untrusted(res['diagnosis'])}\n"
        f"Opciones consideradas:\n{options}\n"
        f"Opción elegida: {_untrusted(res['chosen'])}\n"
        f"Fundamento: {_untrusted(res['rationale'])}"
    )


def build_prompt(res: dict[str, Any]) -> str:
    return (
        f"Caso: {res['title_es']}\n"
        f"Situación: {res['narrative_es']}\n"
        f"Evidencia citada: {json.dumps(res['evidence'], ensure_ascii=False)}"
        f"\n\n<team_resolution>\n{team_text(res)}\n</team_resolution>"
    )


async def run_model(
    gateway: Gateway, res: dict[str, Any], *, log_as: LLMRole | None = None
) -> tuple[str, CaseAssessmentOut | None]:
    """One structured call with one retry on malformed output. Returns (prompt_version, out).
    Model errors propagate; the caller decides whether they fail a case or just log."""
    version, system = prompts.load("case_assessor")
    prompt = build_prompt(res)
    for _ in range(2):
        result = await gateway.complete(
            role="assessor",
            ctx=SYSTEM_CTX,
            system=system,
            messages=[{"role": "user", "content": [{"type": "text", "text": prompt}]}],
            output_format=OUTPUT_FORMAT,
            log_as=log_as,
        )
        try:
            out = CaseAssessmentOut.model_validate_json(result.text)
        except ValidationError:
            continue
        out.injection_suspected = out.injection_suspected or bool(
            INJECTION_PATTERNS.search(team_text(res))
        )
        return version, out
    return version, None


async def assess_resolution(
    pool: Pool, gateway: Gateway, resolution_id: str
) -> dict[str, Any] | None:
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        res = await (
            await conn.execute(
                "select r.id::text, r.team_id, r.diagnosis, r.options, r.chosen, r.rationale,"
                " r.evidence, d.title_es, d.narrative_es from case_resolution r"
                " join case_instance i on i.id = r.instance_id"
                " join case_def d on d.id = i.case_id and d.version = i.case_version"
                " where r.id::text = %s",
                (resolution_id,),
            )
        ).fetchone()
    if res is None:
        return None
    try:
        version, out = await run_model(gateway, res)
    except AgentDisabled:
        return None
    except Exception:  # Bedrock down, throttled, etc.: the juror just gets no suggestion
        log.exception("case assessor call failed for resolution %s", resolution_id)
        return None
    if out is None:
        log.warning("case assessor gave no valid output for resolution %s", resolution_id)
        return None
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        await conn.execute(
            "insert into case_assessment (resolution_id, team_id, model, prompt_version,"
            " strengths, gaps, rationale, injection_suspected) values (%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                res["id"],
                res["team_id"],
                ROLES["assessor"].model,
                version,
                out.strengths,
                out.gaps,
                out.rationale,
                out.injection_suspected,
            ),
        )
        if out.injection_suspected:  # BR-08: visible to organizers (FR-18)
            await conn.execute(
                "insert into flag (team_id, kind, excerpt) values (%s, 'injection_suspected', %s)",
                (res["team_id"], team_text(res)[:500]),
            )
    return out.model_dump()


async def latest_assessment(conn: Any, resolution_id: str) -> dict[str, Any] | None:
    """Newest assessment of a resolution, for staff reads only."""
    r = await (
        await conn.execute(
            "select created_at, model, prompt_version, strengths, gaps, rationale,"
            " injection_suspected from case_assessment where resolution_id::text = %s"
            " order by created_at desc limit 1",
            (resolution_id,),
        )
    ).fetchone()
    return None if r is None else {**r, "created_at": r["created_at"].isoformat()}
