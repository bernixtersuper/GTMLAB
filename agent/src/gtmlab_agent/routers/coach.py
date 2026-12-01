"""Team chat with the coach (FR-01, design §4). Streams SSE; pings every 15 s come from FastAPI."""

import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, model_validator

from gtmlab_agent.auth import require
from gtmlab_agent.coach.graph import CoachDeps, run_turn
from gtmlab_agent.context import Ctx

router = APIRouter(prefix="/coach")

TeamCtx = Annotated[Ctx, require("team")]


class ChatIn(BaseModel):
    message: str | None = Field(default=None, max_length=4000)
    resume: dict[str, Any] | None = None  # answer to a pending confirmation card (FR-05)

    @model_validator(mode="after")
    def one_of(self) -> "ChatIn":
        if (self.message is None) == (self.resume is None):
            raise ValueError("send exactly one of message or resume")
        return self


def thread_id(ctx: Ctx) -> str:
    return f"team:{ctx.team_id}"


async def chat_guard(ctx: TeamCtx, body: ChatIn, request: Request) -> Ctx:
    """Kill switch and per-team rate limit, checked before the stream opens (NFR-01, NFR-07)."""
    app = request.app
    if not await app.state.gateway.agent_enabled():
        raise HTTPException(
            503, "El coach está pausado. Usá los formularios de decisión y entrega mientras tanto."
        )
    if body.message is not None:
        async with app.state.pool.connection() as conn:
            row = await (
                await conn.execute(
                    "select count(*) as n from audit_event where kind = 'chat_message'"
                    " and team_id = %s and at > now() - interval '1 minute'",
                    (ctx.team_id,),
                )
            ).fetchone()
            if row and row["n"] >= app.state.settings.chat_rate_per_min:
                raise HTTPException(429, "Muchos mensajes seguidos. Esperá un minuto y seguimos.")
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, team_id, kind)"
                " values ('team', %s, %s, 'chat_message')",
                (ctx.actor_id, ctx.team_id),
            )
    return ctx


@router.post("/chat", response_class=EventSourceResponse)
async def chat(
    body: ChatIn, request: Request, ctx: Annotated[Ctx, Depends(chat_guard)]
) -> AsyncIterator[ServerSentEvent]:
    app = request.app
    deps = CoachDeps(
        ctx=ctx, pool=app.state.pool, gateway=app.state.gateway, now=lambda: datetime.now(UTC)
    )
    async for e in run_turn(
        app.state.coach_graph,
        deps,
        thread_id=thread_id(ctx),
        message=body.message,
        resume=body.resume,
    ):
        yield ServerSentEvent(event=e["event"], data=e["data"])


_TAG = re.compile(r"</?team_message>")


@router.get("/thread")
async def thread(ctx: TeamCtx, request: Request) -> dict[str, Any]:
    """History for (re)rendering the chat, plus any pending confirmation card."""
    state = await request.app.state.coach_graph.aget_state(
        {"configurable": {"thread_id": thread_id(ctx)}}
    )
    out = []
    for m in state.values.get("messages", []):
        blocks = (
            m["content"]
            if isinstance(m["content"], list)
            else [{"type": "text", "text": m["content"]}]
        )
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        if text:
            out.append(
                {"role": "team" if m["role"] == "user" else "coach", "text": _TAG.sub("", text)}
            )
    pending = [{"id": i.id, "value": i.value} for i in state.interrupts]
    return {"messages": out, "pending": pending}
