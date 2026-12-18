"""Team checkpoint list and form submission (FR-06, FR-19). Platform router: no LLM."""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from gtmlab_agent.auth import require
from gtmlab_agent.cases.assessor import assess_submission_once
from gtmlab_agent.checkpoints import list_for_team
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import scoped_tx
from gtmlab_agent.submissions import (
    CheckpointNotFound,
    MissingDeliverables,
    SubmissionDraft,
    insert_submission,
)

router = APIRouter()

TeamCtx = Annotated[Ctx, require("team")]


@router.get("/checkpoints")
async def checkpoints(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    assert ctx.team_id
    async with scoped_tx(request.app.state.pool, ctx) as conn:
        return await list_for_team(conn, ctx.team_id, request.app.state.clock())


@router.post("/submissions", status_code=201)
async def submit(
    body: SubmissionDraft, ctx: TeamCtx, request: Request, background: BackgroundTasks
) -> dict[str, Any]:
    app = request.app
    try:
        row = await insert_submission(
            app.state.pool, ctx, body, now=app.state.clock(), source="manual_form"
        )
    except CheckpointNotFound as e:
        raise HTTPException(404, "Ese checkpoint no existe.") from e
    except MissingDeliverables as e:
        raise HTTPException(422, f"Faltan entregables obligatorios: {', '.join(e.keys)}") from e
    # FR-07: advisory assessment after the response; skipped silently if the agent is off
    background.add_task(assess_submission_once, app.state.pool, app.state.gateway, row["id"])
    return row


@router.get("/timeline")
async def my_timeline(ctx: TeamCtx, request: Request) -> list[dict[str, Any]]:
    """The team's own timeline (FR-09)."""
    from gtmlab_agent.timeline import team_timeline

    assert ctx.team_id
    return await team_timeline(request.app.state.pool, ctx, ctx.team_id)
