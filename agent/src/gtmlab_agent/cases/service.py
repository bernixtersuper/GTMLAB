"""Case library, firing and resolution (spec 002 design §3, FR-01–FR-08, BR-01–BR-04)."""

import asyncio
import hashlib
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from gtmlab_agent import schedule
from gtmlab_agent.cases.triggers import CaseDef, Snapshot, due_at, evaluate, plan_wave
from gtmlab_agent.company import (
    Conn,
    Game,
    balance,
    current_form,
    ensure_started,
    lock_team,
    new_form_version,
)
from gtmlab_agent.db import Pool

DEF_KEYS = (
    "title_es",
    "category",
    "required",
    "due",
    "trigger",
    "narrative_es",
    "questions",
    "form_fields",
    "rubric_hints",
    "options_hint",
    "sender",
    "exhibit",
)
JSON_KEYS = {"due", "trigger", "questions", "sender"}


def parse_game(doc: dict[str, Any]) -> Game:
    g = doc.get("game", {})
    return Game(
        starting_cash_usd=Decimal(str(g.get("starting_cash_usd", 10000))),
        expansion_cost_usd=Decimal(str(g.get("expansion_cost_usd", 500))),
        card_fee_pct=Decimal(str(g.get("card_fee_pct", 6))),
        variable_cost_usd=Decimal(str(g.get("variable_cost_usd", 5))),
        launch_closes=[datetime.fromisoformat(t) for t in g.get("launch_closes", [])],
        zones=list(g.get("zones", [])),
    )


async def load_library(pool: Pool, path: Path) -> tuple[Game, list[str]]:
    """Load config/cases.yaml (FR-01). A case whose content changed gets a new version."""
    doc = yaml.safe_load(await asyncio.to_thread(path.read_text, encoding="utf-8"))
    changed: list[str] = []
    async with pool.connection() as conn, conn.transaction():
        for i, c in enumerate(doc.get("cases", [])):
            body = {k: c.get(k) for k in DEF_KEYS}
            body["questions"] = body["questions"] or []
            for k in ("form_fields", "rubric_hints", "options_hint"):
                body[k] = body[k] or []
            body["exhibit"] = body["exhibit"] or "none"
            latest = await (
                await conn.execute(
                    f"select version, {', '.join(DEF_KEYS)} from case_def where id = %s"
                    " order by version desc limit 1",
                    (c["id"],),
                )
            ).fetchone()
            if latest and _digest(latest) == _digest(body):
                await conn.execute(
                    "update case_def set ord = %s where id = %s and version = %s",
                    (i, c["id"], latest["version"]),
                )
                continue
            await _insert_def(
                conn,
                c["id"],
                (latest["version"] + 1) if latest else 1,
                body,
                source="library",
                ord=i,
            )
            changed.append(c["id"])
    return parse_game(doc), changed


def _digest(row: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps({k: row[k] for k in DEF_KEYS}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


async def _insert_def(
    conn: Conn,
    id: str,
    version: int,
    body: dict[str, Any],
    *,
    source: str,
    ord: int = 0,
    targets: list[str] | None = None,
    published_by: str | None = None,
) -> None:
    vals = [
        json.dumps(body[k], ensure_ascii=False) if k in JSON_KEYS else body[k] for k in DEF_KEYS
    ]
    await conn.execute(
        f"insert into case_def (id, version, source, ord, targets, published_by,"
        f" {', '.join(DEF_KEYS)}) values (%s, %s, %s, %s, %s, %s,"
        f" {', '.join(['%s'] * len(DEF_KEYS))})",
        (id, version, source, ord, targets, published_by, *vals),
    )


class LiveCase(BaseModel):
    """A case a juror or organizer writes during the event (FR-03)."""

    title_es: str = Field(min_length=3, max_length=200)
    narrative_es: str = Field(min_length=10, max_length=4000)
    category: str = "otro"
    required: bool = False
    hours: float = Field(default=2, gt=0, le=12)
    targets: list[str] | None = None  # team ids; None = all
    questions: list[str] = Field(default_factory=list, max_length=6)


async def publish_live(
    conn: Conn,
    case: LiveCase,
    published_by: str,
    now: datetime,
    *,
    due: Any = None,
) -> str:
    """Insert a live case; it fires on each targeted team's next read. `due` overrides
    `{hours: case.hours}` with any due rule `triggers.due_at` knows (e.g. "next_launch_close")."""
    id = f"live-{int(now.timestamp())}-{hashlib.sha1(case.title_es.encode()).hexdigest()[:6]}"
    body = {
        "title_es": case.title_es,
        "category": case.category,
        "required": case.required,
        "due": due if due is not None else {"hours": case.hours},
        "trigger": {"type": "manual"},
        "narrative_es": case.narrative_es,
        "questions": [{"key": f"q{i + 1}", "label_es": q} for i, q in enumerate(case.questions)],
        "form_fields": [],
        "rubric_hints": [],
        "options_hint": [],
        "sender": {"name_es": "Organización", "role_es": "Staff del evento"},
        "exhibit": "none",
    }
    await _insert_def(
        conn, id, 1, body, source="live", ord=-1, targets=case.targets, published_by=published_by
    )
    return id


# ---- per-team state ----


async def snapshot(conn: Conn, team_id: str, game: Game) -> Snapshot:
    forms = await (
        await conn.execute(
            "select fields from form_version where team_id = %s order by version", (team_id,)
        )
    ).fetchall()
    launches = await (
        await conn.execute(
            "select launch_no, traction from launch where team_id = %s order by launch_no",
            (team_id,),
        )
    ).fetchall()
    res = await (
        await conn.execute(
            """
            select distinct on (i.case_id) i.case_id, r.chosen,
              (select max(launch_no) from launch l
                where l.team_id = r.team_id and l.ran_at <= r.created_at) as after_launch_no
            from case_resolution r join case_instance i on i.id = r.instance_id
            where r.team_id = %s order by i.case_id, r.created_at desc
            """,
            (team_id,),
        )
    ).fetchall()
    return Snapshot(
        form=forms[-1]["fields"] if forms else {},
        forms=[f["fields"] for f in forms],
        launches=[dict(x) for x in launches],
        resolutions={r["case_id"]: dict(r) for r in res},
        cash_usd=float(await balance(conn, team_id)),
        card_fee_pct=float(game.card_fee_pct),
    )


async def _defs(conn: Conn, team_id: str) -> dict[str, tuple[CaseDef, dict[str, Any]]]:
    rows = await (
        await conn.execute(
            "select distinct on (id) * from case_def"
            " where targets is null or %s = any(targets) order by id, version desc",
            (team_id,),
        )
    ).fetchall()
    return {
        r["id"]: (
            CaseDef(r["id"], r["version"], r["required"], r["trigger"], r["ord"], r["source"]),
            dict(r),
        )
        for r in rows
    }


async def sync(conn: Conn, team_id: str, now: datetime, game: Game) -> None:
    """Fire new cases for this team and show queued ones when there's room (FR-02, FR-04)."""
    await ensure_started(conn, team_id, game)
    await lock_team(conn, team_id)
    defs = await _defs(conn, team_id)
    existing = {
        r["case_id"]
        for r in await (
            await conn.execute("select case_id from case_instance where team_id = %s", (team_id,))
        ).fetchall()
    }
    closes = await _launch_closes(conn, game)
    snap = await snapshot(conn, team_id, game)
    candidates = [d for d, _ in defs.values() if d.id not in existing]
    fired = evaluate(candidates, snap, now)
    values = {f.case_id: f.values for f in fired}
    wave = max((x["launch_no"] for x in snap.launches), default=0) or None
    open_n = await _open_count(conn, team_id, now)
    shown, queued = plan_wave([defs[f.case_id][0] for f in fired], open_n)
    for c in shown + queued:
        row = defs[c.id][1]
        await conn.execute(
            "insert into case_instance (team_id, case_id, case_version, fired_at, due_at, wave,"
            " trigger_values, shown_at) values (%s, %s, %s, %s, %s, %s, %s, %s)"
            " on conflict (team_id, case_id) do nothing",
            (
                team_id,
                c.id,
                c.version,
                now,
                due_at(row["due"], now, closes) if c in shown else None,
                wave,
                json.dumps(values[c.id], ensure_ascii=False, default=str),
                now if c in shown else None,
            ),
        )
    # a queued case shows once the team has room again
    room = 3 - await _open_count(conn, team_id, now)
    if room > 0:
        waiting = await (
            await conn.execute(
                "select i.id, d.due from case_instance i join case_def d"
                " on d.id = i.case_id and d.version = i.case_version"
                " where i.team_id = %s and i.shown_at is null"
                " order by d.required desc, d.ord limit %s",
                (team_id, room),
            )
        ).fetchall()
        for w in waiting:
            await conn.execute(
                "update case_instance set shown_at = %s, due_at = %s where id = %s",
                (now, due_at(w["due"], now, closes), w["id"]),
            )


async def _launch_closes(conn: Conn, game: Game) -> list[datetime]:
    """Launch closes from the event schedule (BR-12, FR-30); the YAML list is the fallback."""
    _, items = await schedule.current(conn, game.schedule_default)
    return schedule.launch_closes(items) or game.launch_closes


async def _open_count(conn: Conn, team_id: str, now: datetime) -> int:
    row = await (
        await conn.execute(
            "select count(*) as n from case_instance i join case_def d"
            " on d.id = i.case_id and d.version = i.case_version"
            " where i.team_id = %s and i.shown_at is not null and d.source = 'library'"
            " and not exists (select 1 from case_resolution r where r.instance_id = i.id)"
            " and (i.due_at is null or i.due_at > %s)",
            (team_id, now),
        )
    ).fetchone()
    return int(row["n"]) if row else 0


class _SafeDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def fill(text: str, values: dict[str, Any]) -> str:
    """Only data the trigger returned goes into the narrative (FR-07)."""

    def fmt(v: Any) -> str:
        if isinstance(v, float):
            return (
                f"{v:,.2f}".rstrip("0")
                .rstrip(".")
                .replace(",", "X")
                .replace(".", ",")
                .replace("X", ".")
            )
        return str(v)

    return text.format_map(_SafeDict({k: fmt(v) for k, v in values.items()}))


async def event_over(conn: Conn, game: Game, now: datetime) -> bool:
    """FR-10, OQ-08: teams see juror rulings only once the schedule has finished."""
    _, items = await schedule.current(conn, game.schedule_default)
    return bool(schedule.position(items, now)["finished"])


async def rulings_for(conn: Conn, team_id: str, *, staff: bool) -> dict[str, list[dict[str, Any]]]:
    """Rulings per resolution id, oldest first (FR-10). Teams get no juror ID."""
    rows = await (
        await conn.execute(
            "select id::text, resolution_id::text, juror_id, verdict, comment, created_at"
            " from case_ruling where team_id = %s order by created_at, id",
            (team_id,),
        )
    ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        item: dict[str, Any] = {
            "id": r["id"],
            "verdict": r["verdict"],
            "comment": r["comment"],
            "created_at": r["created_at"].isoformat(),
        }
        if staff:
            item["juror_id"] = r["juror_id"]
        out.setdefault(r["resolution_id"], []).append(item)
    return out


class CaseRulingIn(BaseModel):
    verdict: Literal["approved", "needs_work", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


async def rule(
    conn: Conn, resolution_id: str, body: CaseRulingIn, juror_id: str
) -> tuple[str, dict[str, Any]]:
    """Append a ruling on a resolution (FR-10). Returns the team id and the stored row."""
    res = await (
        await conn.execute(
            "select team_id from case_resolution where id::text = %s", (resolution_id,)
        )
    ).fetchone()
    if res is None:
        raise CaseNotFound(resolution_id)
    row = await (
        await conn.execute(
            "insert into case_ruling (resolution_id, team_id, juror_id, verdict, comment)"
            " values (%s, %s, %s, %s, %s)"
            " returning id::text, resolution_id::text, team_id, juror_id, verdict, comment,"
            " created_at",
            (resolution_id, res["team_id"], juror_id, body.verdict, body.comment),
        )
    ).fetchone()
    assert row is not None
    return res["team_id"], {**row, "created_at": row["created_at"].isoformat()}


async def list_cases(
    conn: Conn, team_id: str, now: datetime, *, rulings: Literal["staff", "team", "hide"] = "hide"
) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            """
            select i.id::text, i.case_id, i.case_version, i.fired_at, i.shown_at, i.due_at, i.wave,
                   i.trigger_values, d.title_es, d.category, d.required, d.narrative_es,
                   d.questions, d.form_fields, d.options_hint, d.source,
                   coalesce(d.sender, p.sender) as sender,
                   case when d.exhibit = 'none' then coalesce(p.exhibit, 'none')
                        else d.exhibit end as exhibit,
                   r.id::text as resolution_id, r.created_at as resolved_at, r.late, r.chosen,
                   r.diagnosis, r.rationale, r.options, r.answers, r.evidence,
                   r.form_version, r.form_changes
            from case_instance i
            join case_def d on d.id = i.case_id and d.version = i.case_version
            -- presentation (FR-33) follows the latest template; content stays as fired
            left join lateral (select sender, exhibit from case_def y where y.id = i.case_id
                               order by version desc limit 1) p on true
            left join lateral (select * from case_resolution x where x.instance_id = i.id
                               order by created_at desc limit 1) r on true
            where i.team_id = %s and i.shown_at is not null
            order by i.due_at nulls last, i.shown_at
            """,
            (team_id,),
        )
    ).fetchall()
    ruled = await rulings_for(conn, team_id, staff=rulings == "staff") if rulings != "hide" else {}
    out = []
    for r in rows:
        if r["resolution_id"]:
            status = "resolved"
        elif r["due_at"] and r["due_at"] <= now:
            status = "expired"
        else:
            status = "open"
        resolution = None
        if r["resolution_id"]:
            resolution = {
                "id": r["resolution_id"],
                "created_at": r["resolved_at"].isoformat(),
                "late": r["late"],
                "chosen": r["chosen"],
                "diagnosis": r["diagnosis"],
                "rationale": r["rationale"],
                "options": r["options"],
                "answers": r["answers"],
                "evidence": r["evidence"],
                "form_version": r["form_version"],
                "form_changes": r["form_changes"],
            }
            if rulings != "hide":
                resolution["rulings"] = ruled.get(r["resolution_id"], [])
        out.append(
            {
                "id": r["id"],
                "case_id": r["case_id"],
                "title": r["title_es"],
                "category": r["category"],
                "required": r["required"],
                "live": r["source"] == "live",
                "narrative": fill(r["narrative_es"], r["trigger_values"]),
                "questions": r["questions"],
                "form_fields": r["form_fields"],
                "options_hint": r["options_hint"],
                "sender": r["sender"],
                "exhibit": r["exhibit"],
                "shown_at": r["shown_at"].isoformat(),
                "due_at": r["due_at"].isoformat() if r["due_at"] else None,
                "minutes_left": int((r["due_at"] - now).total_seconds() // 60)
                if r["due_at"]
                else None,
                "status": status,
                "trigger_values": r["trigger_values"],
                "resolution": resolution,
            }
        )
    return out


# ---- resolution (FR-06, FR-08, BR-03, BR-04) ----


class OptionIn(BaseModel):
    label: str = Field(min_length=2, max_length=200)
    pros: str = Field(default="", max_length=1000)
    cons: str = Field(default="", max_length=1000)


class EvidenceIn(BaseModel):
    type: Literal["launch", "survey", "traction", "case", "interview", "form", "hypothesis"]
    id: str = Field(max_length=64)


class ResolutionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    diagnosis: str = Field(min_length=10, max_length=4000)
    answers: dict[str, str] = Field(default_factory=dict)
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=20)
    options: list[OptionIn] = Field(min_length=2, max_length=6)
    chosen: str = Field(min_length=2, max_length=200)
    rationale: str = Field(min_length=10, max_length=4000)
    form_changes: dict[str, Any] = Field(default_factory=dict)


class CaseNotFound(LookupError):
    pass


async def resolve(
    conn: Conn,
    team_id: str,
    instance_id: str,
    body: ResolutionIn,
    *,
    now: datetime,
    game: Game,
    source: Literal["chat", "manual_form"] = "manual_form",
) -> dict[str, Any]:
    """Resolution + decision + optional form version (+ expansion cash) in one transaction."""
    await lock_team(conn, team_id)
    inst = await (
        await conn.execute(
            "select i.id, i.case_id, i.due_at, d.title_es from case_instance i"
            " join case_def d on d.id = i.case_id and d.version = i.case_version"
            " where i.id::text = %s and i.team_id = %s and i.shown_at is not null",
            (instance_id, team_id),
        )
    ).fetchone()
    if inst is None:
        raise CaseNotFound(instance_id)
    evidence = [{"type": "case", "id": instance_id}] + [e.model_dump() for e in body.evidence]
    decision = await (
        await conn.execute(
            "insert into decision (team_id, kind, summary, alternatives, rationale, evidence,"
            " author, source) values (%s, 'case', %s, %s, %s, %s, 'team', %s) returning id::text",
            (
                team_id,
                f"{inst['title_es']}: {body.chosen}"[:500],
                [o.label for o in body.options if o.label != body.chosen],
                body.rationale,
                json.dumps(evidence, ensure_ascii=False),
                source,
            ),
        )
    ).fetchone()
    assert decision
    version = None
    if body.form_changes:
        version = await new_form_version(
            conn,
            team_id,
            body.form_changes,
            game=game,
            created_by="team",
            case_instance_id=instance_id,
            decision_id=decision["id"],
        )
    late = bool(inst["due_at"] and now > inst["due_at"])
    row = await (
        await conn.execute(
            "insert into case_resolution (instance_id, team_id, answers, diagnosis, evidence,"
            " options, chosen, rationale, form_changes, late, form_version, decision_id, source)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " returning id::text, created_at",
            (
                instance_id,
                team_id,
                json.dumps(body.answers, ensure_ascii=False),
                body.diagnosis,
                json.dumps(evidence, ensure_ascii=False),
                json.dumps([o.model_dump() for o in body.options], ensure_ascii=False),
                body.chosen,
                body.rationale,
                json.dumps(body.form_changes, ensure_ascii=False),
                late,
                version,
                decision["id"],
                source,
            ),
        )
    ).fetchone()
    assert row
    await sync(conn, team_id, now, game)  # a resolution or new form can fire chained cases
    return {
        "id": row["id"],
        "late": late,
        "decision_id": decision["id"],
        "form_version": version,
        "form": (await current_form(conn, team_id)),
    }
