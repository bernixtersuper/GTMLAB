"""Jury rubric, evidence and scoreboard (spec 003 FR-02–FR-05, design §4–§5). Platform router: no
LLM."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gtmlab_agent import evidence, rubric
from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.rubric import Conn

router = APIRouter()

Staff = Annotated[Ctx, require("juror", "mentor", "organizer")]
Juror = Annotated[Ctx, require("juror")]
Board = Annotated[Ctx, require("organizer", "mentor")]
Organizer = Annotated[Ctx, require("organizer")]

CLOSED_ES = (
    "La puntuación está cerrada. Pedile a la organización que la reabra si necesitás cambiar algo."
)


class ScoreIn(BaseModel):
    score: int = Field(ge=1, le=5)
    note: str | None = Field(default=None, max_length=2000)


def _rubric(request: Request) -> rubric.Rubric:
    r: rubric.Rubric = request.app.state.rubric
    return r


async def _team_exists(conn: Conn, team_id: str) -> None:
    row = await (await conn.execute("select 1 from team where id = %s", (team_id,))).fetchone()
    if row is None:
        raise HTTPException(404, "No encontramos ese equipo.")


@router.get("/jury/rubric")
async def get_rubric(ctx: Staff, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        closed = await rubric.is_closed(conn)
    return {**_rubric(request).public(), "closed": closed}


@router.get("/jury/teams/{team_id}/scores")
async def my_scores(team_id: str, ctx: Juror, request: Request) -> dict[str, Any]:
    """The calling juror's latest score per criterion for one team."""
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_exists(conn, team_id)
        rows = await (
            await conn.execute(
                "select distinct on (criterion) criterion, score, note, created_at"
                " from rubric_score where juror_id = %s and team_id = %s"
                " order by criterion, id desc",
                (ctx.actor_id, team_id),
            )
        ).fetchall()
    return {
        r["criterion"]: {"score": r["score"], "note": r["note"], "at": r["created_at"].isoformat()}
        for r in rows
    }


@router.get("/jury/teams/{team_id}/evidence")
async def criterion_evidence(
    team_id: str, criterion: str, ctx: Staff, request: Request
) -> list[evidence.Item]:
    """Platform data a criterion is judged from, oldest first (FR-03, BR-04). Read-only."""
    found = next((c for c in _rubric(request).criteria if c.id == criterion), None)
    if found is None:
        raise HTTPException(404, "Ese criterio no está en la rúbrica.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_exists(conn, team_id)
        return await evidence.for_criterion(conn, team_id, found.evidence)


@router.put("/jury/teams/{team_id}/scores/{criterion}", response_model=None)
async def put_score(
    team_id: str, criterion: str, body: ScoreIn, ctx: Juror, request: Request
) -> dict[str, Any] | JSONResponse:
    """Appends a row; the latest one counts, earlier ones stay (FR-04)."""
    if not _rubric(request).has(criterion):
        raise HTTPException(404, "Ese criterio no está en la rúbrica.")
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        await _team_exists(conn, team_id)
        if await rubric.is_closed(conn):
            return JSONResponse({"detail": CLOSED_ES, "detail_es": CLOSED_ES}, status_code=409)
        row = await (
            await conn.execute(
                "insert into rubric_score (juror_id, team_id, criterion, score, note)"
                " values (%s, %s, %s, %s, %s) returning score, note, created_at",
                (ctx.actor_id, team_id, criterion, body.score, body.note),
            )
        ).fetchone()
    assert row
    return {
        "criterion": criterion,
        "score": row["score"],
        "note": row["note"],
        "at": row["created_at"].isoformat(),
    }


@router.get("/organizer/scores")
async def scoreboard(ctx: Board, request: Request) -> dict[str, Any]:
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        teams = await (await conn.execute("select id, name from team order by id")).fetchall()
        rows = await rubric.latest_rows(conn)
        closed = await rubric.is_closed(conn)
    board = rubric.aggregate(_rubric(request), [(t["id"], t["name"]) for t in teams], rows)
    return {**board, "closed": closed}


async def _set_closed(ctx: Ctx, request: Request, closed: bool) -> dict[str, bool]:
    async with request.app.state.pool.connection() as conn:
        await rubric.set_closed(conn, closed, by=ctx.actor_id)
    return {"closed": closed}


@router.post("/organizer/scores/close")
async def close_scoring(ctx: Organizer, request: Request) -> dict[str, bool]:
    return await _set_closed(ctx, request, True)


@router.post("/organizer/scores/reopen")
async def reopen_scoring(ctx: Organizer, request: Request) -> dict[str, bool]:
    return await _set_closed(ctx, request, False)
