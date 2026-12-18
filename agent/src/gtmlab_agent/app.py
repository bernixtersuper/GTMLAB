import asyncio
import dataclasses
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from gtmlab_agent import achievements, consigna, schedule, shutdown, social, trusted, verticals
from gtmlab_agent import rubric as rubric_config
from gtmlab_agent.bodylimit import BodyLimitMiddleware
from gtmlab_agent.cases import assessor as case_assessor
from gtmlab_agent.cases.service import load_library
from gtmlab_agent.checkpoints import load_checkpoints
from gtmlab_agent.codes import hash_plain_codes
from gtmlab_agent.company import Game
from gtmlab_agent.db import make_pool
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine_store import ensure_market
from gtmlab_agent.jury.qa import build_jury_qa_graph
from gtmlab_agent.llm.gateway import Gateway
from gtmlab_agent.llm.types import Backend
from gtmlab_agent.login_limit import LoginLimiter
from gtmlab_agent.market_chat import build_market_chat_graph
from gtmlab_agent.migrate import migrate
from gtmlab_agent.routers import (
    accounts,
    alliances,
    auth,
    checkpoints,
    company,
    decisions,
    event,
    influencers,
    interviews,
    journey,
    jury,
    jury_llm,
    launches,
    market,
    market_chat,
    market_events,
    organizer,
    rubric,
    strategy,
    surveys,
)
from gtmlab_agent.routers import (
    gallery as gallery_routes,
)
from gtmlab_agent.routers import social as social_routes
from gtmlab_agent.settings import Settings
from gtmlab_agent.textguard import TextGuardMiddleware, data_error_handler


def _backend(settings: Settings) -> Backend:
    if settings.llm_backend == "bedrock":
        from gtmlab_agent.llm.bedrock import BedrockRuntime

        return BedrockRuntime(settings.aws_region)
    from gtmlab_agent.llm.fake import FakeLLM, dev_fake

    return FakeLLM(dev_fake)


def _clock(start: datetime | None) -> Callable[[], datetime]:
    """Real time, or (dev and dry run) a clock that starts at `start` and runs in real time."""
    if start is None:
        return lambda: datetime.now(UTC)
    boot = datetime.now(UTC)
    return lambda: start + (datetime.now(UTC) - boot)


def create_app(settings: Settings | None = None, backend: Backend | None = None) -> FastAPI:
    settings = settings or Settings()  # type: ignore[call-arg]

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = make_pool(settings.database_url)
        await pool.open()
        checkpointer = AsyncPostgresSaver(pool)
        if settings.auto_migrate:
            await migrate(pool)
            await checkpointer.setup()
        app.state.jury_qa_graph = build_jury_qa_graph(checkpointer)
        app.state.market_chat_graph = build_market_chat_graph(checkpointer)
        cp_path = Path(settings.checkpoints_path)
        if await asyncio.to_thread(cp_path.exists):
            await load_checkpoints(pool, cp_path)
        cases_path = Path(settings.cases_path)
        app.state.game = Game()
        if await asyncio.to_thread(cases_path.exists):
            app.state.game, _ = await load_library(pool, cases_path)
        app.state.game = dataclasses.replace(
            app.state.game,
            schedule_default=await schedule.load_default(Path(settings.schedule_path)),
        )
        market_path = Path(settings.market_path)
        app.state.market_version = None
        if settings.market_autoload and await asyncio.to_thread(market_path.exists):
            cfg = await asyncio.to_thread(market_config.load, market_path)
            app.state.market_version = await ensure_market(pool, cfg)
        app.state.rubric = await rubric_config.load(Path(settings.rubric_path))
        app.state.social = await asyncio.to_thread(social.load, Path(settings.social_path))
        app.state.consigna = await consigna.load(Path(settings.consigna_path))
        app.state.verticals = await verticals.load_config(Path(settings.verticals_path))
        app.state.achievements = await achievements.load_config(Path(settings.achievements_path))
        app.state.pool = pool
        async with pool.connection() as conn:
            await hash_plain_codes(conn, settings.code_pepper or settings.jwt_secret)
        app.state.login_limiter = LoginLimiter(settings.login_fail_per_ip)
        # venue networks: a high per-IP limit, and a normal limit per (IP, device); short blocks
        app.state.trusted_ip_limiter = LoginLimiter(
            settings.trusted_fail_per_ip,
            300.0,
            settings.trusted_block_s,
            max_block_s=4 * settings.trusted_block_s,
            keep_window=True,
        )
        app.state.trusted_device_limiter = LoginLimiter(
            settings.login_fail_per_ip,
            300.0,
            settings.trusted_block_s,
            max_block_s=4 * settings.trusted_block_s,
            keep_window=True,
        )
        app.state.organizer_limiter = LoginLimiter(settings.organizer_fail_per_window, 900.0, 900.0)
        app.state.shutdown = asyncio.Event()  # set on SIGTERM/SIGINT; long streams end on it
        restore_signals = shutdown.install(app.state.shutdown)
        app.state.settings = settings
        await trusted.load(app)
        app.state.clock = _clock(settings.clock_start)  # tests may override
        app.state.gateway = Gateway(
            pool,
            backend or _backend(settings),
            spend_cap_usd=settings.spend_cap_usd,
            meter_since=settings.meter_since,
            max_cap_usd=settings.spend_cap_max_usd,
        )
        await app.state.gateway.seed_cap()
        # #183: assess resolutions left without an assessment. Bedrock only: the fake never
        # throttles, and tests and offline dev keep their scripted calls.
        sweep = (
            asyncio.create_task(
                case_assessor.run_sweep(pool, app.state.gateway, app.state.shutdown)
            )
            if settings.llm_backend == "bedrock" and settings.agent_enabled
            else None
        )
        try:
            yield
        finally:
            app.state.shutdown.set()
            if sweep:
                sweep.cancel()
            restore_signals()
            await pool.close()

    app = FastAPI(title="GTM Lab agent", lifespan=lifespan)
    app.add_exception_handler(psycopg.DataError, data_error_handler)
    app.add_middleware(TextGuardMiddleware)  # inside CORS, so its 422 still carries CORS headers
    app.add_middleware(BodyLimitMiddleware)  # outside TextGuard, so a huge body is never buffered
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Device-Id"],
    )

    app.include_router(auth.router)
    app.include_router(jury.router)
    app.include_router(organizer.router)
    app.include_router(accounts.router)
    app.include_router(decisions.router)
    app.include_router(checkpoints.router)
    app.include_router(company.router)
    app.include_router(launches.router)
    app.include_router(event.router)
    app.include_router(rubric.router)
    app.include_router(social_routes.router)
    app.include_router(gallery_routes.router)
    app.include_router(market.router)
    app.include_router(market_events.router)
    app.include_router(surveys.router)
    app.include_router(interviews.router)
    app.include_router(influencers.router)
    app.include_router(strategy.router)
    app.include_router(alliances.router)
    app.include_router(journey.router)
    if settings.agent_enabled:  # AGENT_ENABLED=0 boots platform routers only (design §4.4)
        app.include_router(jury_llm.router)
        app.include_router(market_chat.router)

    @app.get("/health")
    async def health(request: Request) -> dict[str, str]:
        async with request.app.state.pool.connection() as conn:
            await conn.execute("select 1")
        return {"status": "ok", "database": "ok"}

    return app
