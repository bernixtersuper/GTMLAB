"""Event schedule, consigna and staff messages (spec 002 FR-30–FR-32, design §9.1–9.2;
spec 003 FR-07).

Platform router: no LLM, never blocked by the kill switch (001 design §4.4).
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from gtmlab_agent import schedule
from gtmlab_agent.auth import CurrentCtx, require
from gtmlab_agent.consigna import Consigna
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx

router = APIRouter()

Organizer = Annotated[Ctx, require("organizer")]
Sender = Annotated[Ctx, require("organizer", "mentor", "juror")]


# ---- schedule (FR-30, FR-31) ----


@router.get("/schedule")
async def get_schedule(ctx: CurrentCtx, request: Request) -> dict[str, Any]:
    app = request.app
    async with scoped_tx(app.state.pool, ctx) as conn:
        version, items = await schedule.current(conn, app.state.game.schedule_default)
    return schedule.view(version, items, app.state.clock())


@router.post("/organizer/schedule", status_code=201)
async def save_schedule(
    body: schedule.ScheduleIn, ctx: Organizer, request: Request
) -> dict[str, Any]:
    app = request.app
    async with scoped_tx(app.state.pool, ctx) as conn:
        await schedule.save(conn, body, ctx.actor_id, app.state.game.schedule_default)
        version, items = await schedule.current(conn, app.state.game.schedule_default)
    return schedule.view(version, items, app.state.clock())


@router.get("/organizer/schedule/history")
async def schedule_history(ctx: Organizer, request: Request) -> list[dict[str, Any]]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await schedule.history(conn)


# ---- consigna (spec 003 FR-07) ----


@router.get("/consigna")
async def get_consigna(ctx: CurrentCtx, request: Request) -> dict[str, Any]:
    """The "Cómo se juega" page: the apertura script (requirements §6), for every signed-in role."""
    c: Consigna = request.app.state.consigna
    return c.model_dump()


# ---- staff messages (FR-32, BR-14) ----


class MessageIn(BaseModel):
    body: str = Field(min_length=2, max_length=280)
    level: Literal["info", "urgent"] = "info"
    targets: list[str] | None = Field(default=None, max_length=50)  # null = every team
    link: str | None = Field(
        default=None, max_length=120, pattern=r"^(/equipo/[a-z]+|case:[0-9a-f-]{36})$"
    )

    @field_validator("targets")
    @classmethod
    def not_empty(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and not v:
            raise ValueError("targets must name at least one team, or be null for all")
        return v


MESSAGE_COLS = (
    "m.id::text, m.body, m.level, m.targets, m.link, m.sent_by, m.sent_by_role, m.created_at,"
    " w.withdrawn_at"
)


def _row(r: dict[str, Any], staff: bool) -> dict[str, Any]:
    out = {
        "id": r["id"],
        "body": r["body"],
        "level": r["level"],
        "link": r["link"],
        "from_role": r["sent_by_role"],
        "created_at": r["created_at"].isoformat(),
    }
    if staff:  # teams never see who else was targeted (BR-09)
        out |= {
            "targets": r["targets"],
            "sent_by": r["sent_by"],
            "withdrawn_at": r["withdrawn_at"].isoformat() if r["withdrawn_at"] else None,
        }
    return out


@router.post("/staff/messages", status_code=201)
async def send(body: MessageIn, ctx: Sender, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        if body.targets:
            known = await (
                await conn.execute("select id from team where id = any(%s)", (body.targets,))
            ).fetchall()
            missing = set(body.targets) - {r["id"] for r in known}
            if missing:
                raise HTTPException(422, f"No existen esos equipos: {', '.join(sorted(missing))}")
        row = await (
            await conn.execute(
                "insert into staff_message (body, level, targets, link, sent_by, sent_by_role)"
                " values (%s, %s, %s, %s, %s, %s) returning id::text, created_at",
                (body.body, body.level, body.targets, body.link, ctx.actor_id, ctx.role),
            )
        ).fetchone()
    assert row
    return {"id": row["id"], "created_at": row["created_at"].isoformat()}


@router.get("/messages")
async def messages(ctx: CurrentCtx, request: Request) -> list[dict[str, Any]]:
    staff = ctx.role != "team"
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                f"select {MESSAGE_COLS} from staff_message m"
                " left join staff_message_withdrawal w on w.message_id = m.id"
                + ("" if staff else " where w.message_id is null")
                + " order by m.created_at desc limit 100"
            )
        ).fetchall()
    return [_row(r, staff) for r in rows]


@router.post("/organizer/messages/{message_id}/withdraw")
async def withdraw(message_id: str, ctx: Organizer, request: Request) -> dict[str, bool]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        row = await (
            await conn.execute("select 1 from staff_message where id::text = %s", (message_id,))
        ).fetchone()
        if not row:
            raise HTTPException(404, "Ese mensaje no existe.")
        await conn.execute(
            "insert into staff_message_withdrawal (message_id, withdrawn_by) values (%s, %s)"
            " on conflict do nothing",
            (message_id, ctx.actor_id),
        )
    return {"ok": True}
