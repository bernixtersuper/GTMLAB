"""Staff market chat (spec 003 FR-11, design §4 `/organizer/market/chat`). Uses the LLM, so it is
mounted only when the agent is enabled at boot; the kill switch turns it off at runtime (NFR-01).
The platform query (`POST /organizer/market/query`) keeps working either way."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from gtmlab_agent.auth import require
from gtmlab_agent.context import Ctx
from gtmlab_agent.market_chat import ChatDeps, run_question
from gtmlab_agent.routers.market import cached_personas, market_cfg

router = APIRouter()

Consultor = Annotated[Ctx, require("organizer", "mentor")]


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


async def chat_guard(ctx: Consultor, request: Request) -> Ctx:
    if not await request.app.state.gateway.agent_enabled():
        raise HTTPException(
            503, "El agente está pausado. La consulta de mercado sigue disponible sin el chat."
        )
    return ctx


@router.post("/organizer/market/chat", response_class=EventSourceResponse)
async def chat(
    body: ChatIn, request: Request, ctx: Annotated[Ctx, Depends(chat_guard)]
) -> AsyncIterator[ServerSentEvent]:
    app = request.app
    deps = ChatDeps(
        ctx=ctx,
        pool=app.state.pool,
        gateway=app.state.gateway,
        cfg=await asyncio.to_thread(market_cfg, request),
        personas=await cached_personas(request),
    )
    async for e in run_question(app.state.market_chat_graph, deps, body.question):
        yield ServerSentEvent(event=e["event"], data=e["data"])
