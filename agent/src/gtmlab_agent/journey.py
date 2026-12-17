"""Guided journey (spec 005 FR-02, FR-05; design §1, §2).

Progress is derived from what the team already saved, never stored. Locks guide navigation only:
the write endpoints stay open (spec 005 C-04).
"""

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from gtmlab_agent.company import Conn

type Status = Literal["done", "current", "locked"]

ALL = "*"


@dataclass(frozen=True)
class StepDef:
    id: str
    gates: bool
    needs_es: str  # what the team has to do to finish this step, for the locked message


# Main quest order: side-quest-roster §1.
STEPS: tuple[StepDef, ...] = (
    StepDef("rules", True, "Leé las reglas de la noche y marcalas como leídas."),
    StepDef("lab", True, "Guardá el problema, el cliente ideal y la propuesta de valor."),
    StepDef("validate", True, "Corré al menos una encuesta o una entrevista."),
    StepDef("launch", True, "Hacé tu primer lanzamiento."),
    StepDef("cases", True, "Resolvé un caso."),
    StepDef("cash", True, "Guardá la retro de un lanzamiento."),
    StepDef("pitch", True, "Subí el deck del pitch."),
)
STEP_IDS = tuple(s.id for s in STEPS)
LAB_FIELDS = ("problem", "icp", "value_prop")


@dataclass(frozen=True)
class Snapshot:
    """What the team has saved so far."""

    form: dict[str, Any] = field(default_factory=dict)
    form_versions: int = 0
    rules_read: bool = False
    validations: int = 0  # surveys + interviews
    launches: int = 0
    cases_shown: int = 0
    cases_resolved: int = 0
    retros: int = 0
    decks: int = 0


def _filled(v: Any) -> bool:
    return bool(str(v).strip()) if v is not None else False


def signals(s: Snapshot) -> dict[str, bool]:
    return {
        "rules": s.rules_read or s.form_versions > 0,
        "lab": all(_filled(s.form.get(k)) for k in LAB_FIELDS),
        "validate": s.validations > 0,
        "launch": s.launches > 0,
        "cases": s.launches > 0 and (s.cases_resolved > 0 or s.cases_shown == 0),
        "cash": s.retros > 0,
        "pitch": s.decks > 0,
    }


def compute(s: Snapshot, unlocked: set[str]) -> list[dict[str, Any]]:
    """Per step: `status` (done, current, locked), `override` (open only because staff said so),
    `blocked_by` (the step that has to be done first, for locked ones)."""
    sig = signals(s)
    # Data further down the path means the earlier steps were passed (a team can launch without
    # running a survey): a step is done when its own signal or any later gating step's holds.
    ids = [d.id for d in STEPS]
    for i, step_id in enumerate(ids):
        if not sig[step_id] and any(sig[x] for x in ids[i + 1 :]):
            sig[step_id] = True
    out: list[dict[str, Any]] = []
    blocker: StepDef | None = None  # first incomplete gating step so far
    for step in STEPS:
        forced = ALL in unlocked or step.id in unlocked
        was_blocked = blocker is not None
        status: Status
        if not was_blocked or forced:
            status = "done" if sig[step.id] else "current"
        else:
            status = "locked"
        out.append(
            {
                "id": step.id,
                "status": status,
                "override": was_blocked and forced and status == "current",
                "blocked_by": blocker.id if status == "locked" and blocker else None,
                "needs_es": step.needs_es,
            }
        )
        # an override opens a step but does not complete the one blocking the path
        if blocker is None and step.gates and not sig[step.id]:
            blocker = step
    return out


async def snapshot(conn: Conn, team_id: str) -> Snapshot:
    """One query per signal, all under the caller's RLS scope."""
    row = await (
        await conn.execute(
            """
            select
              (select fields from form_version where team_id = %(t)s
                order by version desc limit 1) as form,
              (select count(*) from form_version where team_id = %(t)s) as form_versions,
              exists (select 1 from rules_read where team_id = %(t)s) as rules_read,
              (select count(*) from survey where team_id = %(t)s)
                + (select count(*) from interview where team_id = %(t)s) as validations,
              (select count(*) from launch where team_id = %(t)s) as launches,
              (select count(*) from case_instance
                where team_id = %(t)s and shown_at is not null) as cases_shown,
              (select count(distinct instance_id) from case_resolution
                where team_id = %(t)s) as cases_resolved,
              (select count(*) from retro where team_id = %(t)s) as retros,
              (select count(*) from workspace_version
                where team_id = %(t)s and deck_path is not null) as decks
            """,
            {"t": team_id},
        )
    ).fetchone()
    assert row is not None
    return Snapshot(
        form=row["form"] or {},
        form_versions=int(row["form_versions"]),
        rules_read=bool(row["rules_read"]),
        validations=int(row["validations"]),
        launches=int(row["launches"]),
        cases_shown=int(row["cases_shown"]),
        cases_resolved=int(row["cases_resolved"]),
        retros=int(row["retros"]),
        decks=int(row["decks"]),
    )


async def unlocked_steps(conn: Conn, team_id: str) -> set[str]:
    rows = await (
        await conn.execute(
            "select distinct step from journey_unlock where team_id = %s", (team_id,)
        )
    ).fetchall()
    return {r["step"] for r in rows}


async def view(conn: Conn, team_id: str) -> list[dict[str, Any]]:
    return compute(await snapshot(conn, team_id), await unlocked_steps(conn, team_id))


async def unlock(
    conn: Conn, team_id: str, step: str, reason: str, by: str, role: str
) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "insert into journey_unlock (team_id, step, reason, created_by)"
            " values (%s, %s, %s, %s) returning id, created_at",
            (team_id, step, reason, by),
        )
    ).fetchone()
    assert row is not None
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
        " values (%s, %s, %s, 'journey_unlock', %s::jsonb)",
        (role, by, team_id, json.dumps({"step": step, "reason": reason})),
    )
    return {
        "id": row["id"],
        "team_id": team_id,
        "step": step,
        "reason": reason,
        "created_by": by,
        "created_at": row["created_at"].isoformat(),
    }


async def mark_rules_read(conn: Conn, team_id: str, by: str) -> bool:
    """Record that the team read the rules (005 FR-02). Idempotent: returns True only the first
    time, which is also the only time it is written to the audit log."""
    row = await (
        await conn.execute(
            "insert into rules_read (team_id, read_by) values (%s, %s)"
            " on conflict (team_id) do nothing returning team_id",
            (team_id, by),
        )
    ).fetchone()
    if row is None:
        return False
    await conn.execute(
        "insert into audit_event (actor_role, actor_id, team_id, kind, input)"
        " values ('team', %s, %s, 'rules_read', '{}'::jsonb)",
        (by, team_id),
    )
    return True
