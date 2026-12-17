"""Team brief for the jury (FR-13, NFR-08, NFR-06; design §5.2).

Deterministic pull (timeline, launches' traction sheets, encuestas) → one Sonnet call → citation
post-check (one regeneration) → cache by the hash of the pulled rows, so every juror reads the same
brief until the data changes.
"""

import hashlib
import json
import re
from datetime import datetime
from typing import Any

from gtmlab_agent import prompts
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx
from gtmlab_agent.jury.qa import team_surveys
from gtmlab_agent.llm.gateway import Gateway
from gtmlab_agent.llm.types import Message
from gtmlab_agent.timeline import team_timeline

CITE = re.compile(r"\[((?:[dcls]|case):[A-Za-z0-9-]+|form:v\d+)\]")
# Sentences that tell a decision need a citation even without a number.
DECISION_WORDS = re.compile(
    r"\b(decidi|decidier|eligi|eligier|pivote|cambi|descart|optaron|apostaron)", re.IGNORECASE
)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


class BriefRejected(Exception):
    """The model's brief failed the citation check twice. Nothing was stored."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _system_ctx(team_id: str) -> Ctx:
    return Ctx(role="system", team_id=team_id, actor_id="brief")


def cite_key(row: dict[str, Any]) -> str:
    if row["kind"] == "decision":
        return f"d:{row['ref']}"
    if row["kind"] == "ruling":  # a ruling is cited through the submission it rules on
        return f"c:{row['detail']['submission_id']}"
    if row["kind"] == "launch":
        return f"l:{row['ref']}"
    if row["kind"] == "survey":
        return f"s:{row['ref']}"
    if row["kind"] == "case_resolved":  # one per case instance, the newest resolution
        return f"case:{row['ref']}"
    if row["kind"] == "form_version":
        return f"form:v{row['ref']}"
    return f"c:{row['ref']}"


# Traction-sheet fields the brief cites per launch (spec 003 T-24): the timeline view only carries
# buyers and CAC, so these are read from the launch table.
LAUNCH_FIELDS = ("reach", "buyers", "conversion", "cac", "ltv_cac", "pmf_pct", "revenue_usd")
CASE_FIELDS = ("case_id", "title", "chosen", "diagnosis", "rationale", "late", "form_version")
SURVEY_FIELDS = (
    "question_kind",
    "target",
    "wording",
    "sample_size",
    "yes",
    "share",
    "gap",
    "answer_mode",
    "options",
    "none_pct",
    "archetypes",
)


async def brief_rows(pool: Pool, ctx: Ctx, team_id: str) -> list[dict[str, Any]]:
    """The deterministic pull: the timeline, with each launch's traction sheet (conversion, CAC,
    PMF), one row per encuesta, one per resolved case (newest resolution per instance) and one per
    form version, in time order. Its hash keys the cache."""
    # Cases and form versions are pulled below with their content; the timeline's thin rows go.
    rows = [
        r
        for r in await team_timeline(pool, ctx, team_id)
        if r["kind"] not in ("case_resolved", "form_version")
    ]
    async with scoped_tx(pool, ctx) as conn:
        sheets = {
            str(r["launch_no"]): r["traction"] or {}
            for r in await (
                await conn.execute(
                    "select launch_no, traction from launch where team_id = %s", (team_id,)
                )
            ).fetchall()
        }
        surveys = await team_surveys(conn, team_id)
        resolutions = await (
            await conn.execute(
                "select distinct on (r.instance_id) r.instance_id, r.created_at, r.chosen,"
                " r.diagnosis, r.rationale, r.late, r.form_version, i.case_id, d.title_es as title"
                " from case_resolution r"
                " join case_instance i on i.id = r.instance_id"
                " join case_def d on d.id = i.case_id and d.version = i.case_version"
                " where r.team_id = %s order by r.instance_id, r.created_at desc, r.id desc",
                (team_id,),
            )
        ).fetchall()
        forms = await (
            await conn.execute(
                "select version, created_at, fields, case_instance_id, decision_id"
                " from form_version where team_id = %s order by version",
                (team_id,),
            )
        ).fetchall()
    for r in rows:
        if r["kind"] == "launch":
            sheet = sheets.get(r["ref"], {})
            r["detail"] = {**r["detail"], **{k: sheet[k] for k in LAUNCH_FIELDS if k in sheet}}
    rows += [
        {
            "team_id": team_id,
            "at": s["created_at"],
            "kind": "survey",
            "ref": str(s["id"]),
            "detail": {k: s[k] for k in SURVEY_FIELDS if k in s},
        }
        for s in surveys
    ]
    rows += [
        {
            "team_id": team_id,
            "at": c["created_at"].isoformat(),
            "kind": "case_resolved",
            "ref": str(c["instance_id"]),
            "detail": {k: c[k] for k in CASE_FIELDS if k in c},
        }
        for c in resolutions
    ]
    rows += [
        {
            "team_id": team_id,
            "at": f["created_at"].isoformat(),
            "kind": "form_version",
            "ref": str(f["version"]),
            "detail": {
                "fields": f["fields"],
                "case_instance_id": f["case_instance_id"],
                "decision_id": f["decision_id"],
            },
        }
        for f in forms
    ]
    rows.sort(key=lambda r: (datetime.fromisoformat(r["at"]), r["kind"]))
    return rows


def input_hash(rows: list[dict[str, Any]]) -> str:
    raw = json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def render_input(rows: list[dict[str, Any]]) -> str:
    """Team text as delimited data (NFR-06). A closing tag inside team text is neutralized."""
    data = [{"cite": cite_key(r), "at": r["at"], "kind": r["kind"], **r["detail"]} for r in rows]
    payload = json.dumps(data, ensure_ascii=False, indent=1, default=str)
    payload = payload.replace("timeline_data>", "timeline_data&gt;")
    return f"<timeline_data>\n{payload}\n</timeline_data>"


def check(text: str, allowed: set[str]) -> list[str]:
    """Problems with the brief: unknown citation keys, and claims without a citation."""
    problems = [
        f"La clave [{k}] no está en los datos; usá solo claves del campo cite."
        for k in dict.fromkeys(CITE.findall(text))
        if k not in allowed
    ]
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for sentence in SENTENCE_END.split(line):
            bare = CITE.sub("", sentence)
            needs = re.search(r"\d", bare) or DECISION_WORDS.search(bare)
            if needs and not CITE.search(sentence):
                problems.append(f'Falta la cita en: "{sentence.strip()}"')
    return problems


async def team_exists(pool: Pool, team_id: str) -> bool:
    async with pool.connection() as conn:
        row = await (await conn.execute("select 1 from team where id = %s", (team_id,))).fetchone()
    return row is not None


async def get_or_create_brief(pool: Pool, gateway: Gateway, team_id: str) -> dict[str, Any]:
    ctx = _system_ctx(team_id)
    rows = await brief_rows(pool, ctx, team_id)
    digest = input_hash(rows)
    async with scoped_tx(pool, ctx) as conn:
        cached = await (
            await conn.execute(
                "select body_md, citations, generated_at from team_brief"
                " where team_id = %s and input_hash = %s",
                (team_id, digest),
            )
        ).fetchone()
    if cached:
        return _out(cached, cached=True)

    allowed = {cite_key(r) for r in rows}
    _, system = prompts.load("brief")
    messages: list[Message] = [
        {"role": "user", "content": [{"type": "text", "text": render_input(rows)}]}
    ]
    problems: list[str] = []
    for attempt in range(2):  # the first try plus one regeneration (design §5.2)
        result = await gateway.complete(role="brief", ctx=ctx, system=system, messages=messages)
        text = result.text.strip()
        problems = check(text, allowed)
        if not problems:
            return await _store(pool, ctx, team_id, digest, text)
        if attempt == 0:
            feedback = "Corregí estos problemas y devolvé el resumen completo:\n- " + "\n- ".join(
                problems
            )
            messages = [
                *messages,
                {"role": "assistant", "content": [{"type": "text", "text": text}]},
                {"role": "user", "content": [{"type": "text", "text": feedback}]},
            ]
    raise BriefRejected(problems)


async def _store(pool: Pool, ctx: Ctx, team_id: str, digest: str, text: str) -> dict[str, Any]:
    citations = list(dict.fromkeys(CITE.findall(text)))
    async with scoped_tx(pool, ctx) as conn:
        await conn.execute(
            "insert into team_brief (team_id, input_hash, body_md, citations)"
            " values (%s, %s, %s, %s) on conflict (team_id, input_hash) do nothing",
            (team_id, digest, text, json.dumps(citations)),
        )
        row = await (
            await conn.execute(
                "select body_md, citations, generated_at from team_brief"
                " where team_id = %s and input_hash = %s",
                (team_id, digest),
            )
        ).fetchone()
    assert row is not None
    return _out(row, cached=False)


def _out(row: dict[str, Any], *, cached: bool) -> dict[str, Any]:
    return {
        "body_md": row["body_md"],
        "citations": row["citations"],
        "generated_at": row["generated_at"].isoformat(),
        "cached": cached,
    }
