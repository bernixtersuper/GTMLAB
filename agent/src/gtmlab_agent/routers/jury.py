"""Jury and mentor views (FR-10, FR-11, FR-12). Platform router: no LLM."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.routers.strategy import team_summaries
from gtmlab_agent.timeline import team_timeline

router = APIRouter(prefix="/jury")

Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]
Juror = Annotated[Ctx, require("juror", "organizer")]


@router.get("/teams")
async def list_teams(ctx: Staff, request: Request) -> list[dict[str, Any]]:
    """Each team with its vertical and achievements summary (spec 004 design §4)."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute("select id, name from team order by length(id), id")
        ).fetchall()
        summary = await team_summaries(
            conn, request.app.state.achievements, [r["id"] for r in rows]
        )
    return [
        {
            **r,
            "vertical_id": summary[r["id"]]["vertical_id"],
            "specialization": summary[r["id"]]["specialization"],
            "unlocked_count": summary[r["id"]]["unlocked_count"],
        }
        for r in rows
    ]


@router.get("/teams/{team_id}/timeline")
async def timeline(team_id: str, ctx: Staff, request: Request) -> list[dict[str, Any]]:
    return await team_timeline(request.app.state.pool, ctx, team_id)


@router.get("/teams/{team_id}/submissions")
async def submissions(team_id: str, ctx: Juror, request: Request) -> list[dict[str, Any]]:
    """Submissions with the advisory assessment alongside (FR-12). Jurors only, never teams."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        rows = await (
            await conn.execute(
                """
                select s.id::text, s.checkpoint_id, s.submitted_at, s.late, s.deliverables,
                       s.evidence, s.source,
                       (select to_jsonb(a) - 'team_id' from assessment a
                         where a.submission_id = s.id order by a.created_at desc limit 1)
                         as assessment,
                       coalesce((select jsonb_agg(jsonb_build_object('verdict', r.verdict,
                                  'comment', r.comment, 'juror_id', r.juror_id,
                                  'at', r.created_at) order by r.created_at)
                                 from ruling r where r.submission_id = s.id), '[]') as rulings
                from submission s where s.team_id = %s order by s.submitted_at
                """,
                (team_id,),
            )
        ).fetchall()
    return [{**r, "submitted_at": r["submitted_at"].isoformat()} for r in rows]


class RulingIn(BaseModel):
    verdict: Literal["approved", "needs_work", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/submissions/{submission_id}/ruling", status_code=201)
async def rule(submission_id: str, body: RulingIn, ctx: Juror, request: Request) -> dict[str, Any]:
    """A human juror rules (BR-04, ADR-0004). The agent never calls this."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        sub = await (
            await conn.execute(
                "select team_id from submission where id::text = %s", (submission_id,)
            )
        ).fetchone()
        if sub is None:
            raise HTTPException(404, "No encontramos esa entrega.")
        row = await (
            await conn.execute(
                "insert into ruling (submission_id, team_id, juror_id, verdict, comment)"
                " values (%s, %s, %s, %s, %s)"
                " returning id::text, submission_id::text, team_id, juror_id, created_at, verdict,"
                " comment",
                (submission_id, sub["team_id"], ctx.actor_id, body.verdict, body.comment),
            )
        ).fetchone()
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, team_id, kind, input, output_ref)"
            " values (%s, %s, %s, 'ruling', %s, %s)",
            (
                ctx.role,
                ctx.actor_id,
                sub["team_id"],
                body.model_dump_json(),
                row["id"] if row else None,
            ),
        )
    assert row is not None
    return {**row, "created_at": row["created_at"].isoformat()}
