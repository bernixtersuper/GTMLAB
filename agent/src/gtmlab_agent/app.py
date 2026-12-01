from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from gtmlab_agent.db import make_pool
from gtmlab_agent.llm.gateway import Gateway
from gtmlab_agent.llm.types import Backend
from gtmlab_agent.migrate import migrate
from gtmlab_agent.routers import auth, jury
from gtmlab_agent.settings import Settings


def _backend(settings: Settings) -> Backend:
    if settings.llm_backend == "bedrock":
        from gtmlab_agent.llm.bedrock import BedrockMantle

        return BedrockMantle(settings.aws_region)
    from gtmlab_agent.llm.fake import FakeLLM, dev_fake

    return FakeLLM(dev_fake)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()  # type: ignore[call-arg]

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = make_pool(settings.database_url)
        await pool.open()
        if settings.auto_migrate:
            await migrate(pool)
        app.state.pool = pool
        app.state.settings = settings
        app.state.gateway = Gateway(
            pool,
            _backend(settings),
            spend_cap_usd=settings.spend_cap_usd,
            meter_since=settings.meter_since,
        )
        try:
            yield
        finally:
            await pool.close()

    app = FastAPI(title="GTM Lab agent", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(auth.router)
    app.include_router(jury.router)

    @app.get("/health")
    async def health(request: Request) -> dict[str, str]:
        async with request.app.state.pool.connection() as conn:
            await conn.execute("select 1")
        return {"status": "ok", "database": "ok"}

    return app
