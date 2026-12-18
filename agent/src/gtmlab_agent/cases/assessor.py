"""Advisory assessment of a case resolution (spec 002 FR-09, same rules as 001 FR-07).

The result goes to `case_assessment`, which only staff roles can read (ADR-0004). It never changes
a resolution or a ruling. Failures are logged; a juror who later finds no assessment starts one
more try (`backfill`, #183).
"""

import asyncio
import functools
import json
import logging
import re
import time
from collections.abc import Callable, Coroutine
from typing import Any

from pydantic import BaseModel, ValidationError

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.jury_assessor import INJECTION_PATTERNS, assess_submission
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


# One assessment at a time per resolution, and a failed one is not retried from a read for a
# while (one ECS task, so process memory is enough). Holds the tasks so they are not collected.
BACKFILL_COOLDOWN_S = 120.0
# Tries per key across the submit path, the read backfill and the sweep. An assessment that fails
# for good (refusal, invalid output) would otherwise cost an Opus call every 2 minutes all night.
MAX_ATTEMPTS = 3
_running: set[str] = set()
_last_try: dict[str, float] = {}
_attempts: dict[str, int] = {}
_gave_up: set[str] = set()
_tasks: set[asyncio.Task[Any]] = set()


def assessing(resolution_id: str) -> bool:
    return resolution_id in _running


def _capped(key: str) -> bool:
    return _attempts.get(key, 0) >= MAX_ATTEMPTS


def _claim(key: str) -> bool:
    """Synchronous, so two requests on the event loop can never both claim one key. Each claim is
    one try; after MAX_ATTEMPTS the key is left without an assessment."""
    if key in _running:
        return False
    if _capped(key):
        if key not in _gave_up:
            _gave_up.add(key)
            log.warning("assessment for %s failed %d times; not trying again", key, MAX_ATTEMPTS)
        return False
    _running.add(key)
    _last_try[key] = time.monotonic()
    _attempts[key] = _attempts.get(key, 0) + 1
    return True


async def _exists(pool: Pool, sql: str, ref: str) -> bool:
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        return bool(await (await conn.execute(sql, (ref,))).fetchone())


async def _resolution_claimed(
    pool: Pool, gateway: Gateway, resolution_id: str
) -> dict[str, Any] | None:
    try:
        if await _exists(pool, HAS_CASE_ASSESSMENT, resolution_id):
            return None
        return await assess_resolution(pool, gateway, resolution_id)
    finally:
        _running.discard(resolution_id)


async def _submission_claimed(pool: Pool, gateway: Gateway, submission_id: str) -> None:
    try:
        if not await _exists(pool, HAS_SUBMISSION_ASSESSMENT, submission_id):
            await assess_submission(pool, gateway, submission_id)
    finally:
        _running.discard(SUBMISSION_KEY + submission_id)


HAS_CASE_ASSESSMENT = "select 1 from case_assessment where resolution_id::text = %s"
HAS_SUBMISSION_ASSESSMENT = "select 1 from assessment where submission_id::text = %s"
SUBMISSION_KEY = "submission:"


async def assess_once(pool: Pool, gateway: Gateway, resolution_id: str) -> dict[str, Any] | None:
    """`assess_resolution` unless one is already running for this resolution or it already has
    an assessment. The submit path, the read path and the sweep all go through the guard."""
    if not _claim(resolution_id):
        return None
    return await _resolution_claimed(pool, gateway, resolution_id)


async def assess_submission_once(pool: Pool, gateway: Gateway, submission_id: str) -> None:
    """Same guard for a checkpoint submission's assessment (001 FR-07)."""
    if _claim(SUBMISSION_KEY + submission_id):
        await _submission_claimed(pool, gateway, submission_id)


def _start(key: str, run: Callable[[], Coroutine[Any, Any, Any]]) -> bool:
    if key in _running:
        return True
    last = _last_try.get(key)
    if last is not None and time.monotonic() - last < BACKFILL_COOLDOWN_S:
        return False
    if not _claim(key):
        return False
    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return True


def backfill(pool: Pool, gateway: Gateway, resolution_id: str) -> bool:
    """Start one more assessment in the background for a resolution a juror found without one
    (#183). Returns whether one is running now. The caller checked that the resolution exists."""
    return _start(resolution_id, lambda: _resolution_claimed(pool, gateway, resolution_id))


SWEEP_EVERY_S = 60.0
SWEEP_BATCH = 5  # at most 5 new Opus calls a minute from the sweep, of the 25 the quota allows
UNASSESSED = (
    "select 'case' as kind, r.id::text as id, r.created_at from case_resolution r"
    " where not exists (select 1 from case_assessment a where a.resolution_id = r.id)"
    " and r.id::text <> all(%s::text[])"
    " union all"
    " select 'submission', s.id::text, s.submitted_at from submission s"
    " where not exists (select 1 from assessment a where a.submission_id = s.id)"
    " and s.id::text <> all(%s::text[])"
    " order by 3 limit 100"
)


async def sweep_once(pool: Pool, gateway: Gateway, *, batch: int = SWEEP_BATCH) -> int:
    """Start assessments for up to `batch` case resolutions and checkpoint submissions that have
    none: their call was throttled to the end, or a restart or deploy cut its retries (#183).
    Returns how many it started."""
    if not await gateway.agent_enabled():
        return 0
    capped = [k for k in _attempts if _capped(k)]  # skipped in SQL so they never fill the batch
    cases = [k for k in capped if not k.startswith(SUBMISSION_KEY)]
    subs = [k.removeprefix(SUBMISSION_KEY) for k in capped if k.startswith(SUBMISSION_KEY)]
    async with scoped_tx(pool, SYSTEM_CTX) as conn:
        rows = await (await conn.execute(UNASSESSED, (cases, subs))).fetchall()
    started = 0
    for r in rows:
        if started >= batch:
            break
        rid: str = r["id"]
        run: Callable[[], Coroutine[Any, Any, Any]]
        if r["kind"] == "case":
            key, run = rid, functools.partial(_resolution_claimed, pool, gateway, rid)
        else:
            key = SUBMISSION_KEY + rid
            run = functools.partial(_submission_claimed, pool, gateway, rid)
        if key not in _running and _start(key, run):
            started += 1
    return started


async def run_sweep(pool: Pool, gateway: Gateway, stop: asyncio.Event) -> None:
    """`sweep_once` every minute until `stop` is set. One ECS task runs it (design §8)."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), SWEEP_EVERY_S)
        except TimeoutError:
            pass
        if stop.is_set():
            return
        try:
            if n := await sweep_once(pool, gateway):
                log.info("assessment sweep started %d assessments", n)
        except Exception:  # never let the sweep die: the next minute tries again
            log.exception("assessment sweep failed")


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
