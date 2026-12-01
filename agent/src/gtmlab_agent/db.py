"""One async connection pool shared by the platform and agent routers (design §1)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from gtmlab_agent.context import Ctx

APP_ROLE = "gtmlab_app"

Pool = AsyncConnectionPool[AsyncConnection[DictRow]]


def make_pool(dsn: str, max_size: int = 10) -> Pool:
    # autocommit + prepare_threshold=0 are required by the LangGraph Postgres checkpointer (T-01).
    return AsyncConnectionPool(
        dsn,
        connection_class=AsyncConnection[DictRow],
        max_size=max_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )


@asynccontextmanager
async def scoped_tx(pool: AsyncConnectionPool, ctx: Ctx) -> AsyncIterator[AsyncConnection[DictRow]]:
    """A transaction that row-level security scopes to `ctx` (design §2, BR-06, NFR-05).

    Every query on team data goes through here. It drops to the non-owner `gtmlab_app` role so RLS
    applies even when the pool logs in as a superuser (local) or the RDS master user.
    """
    async with pool.connection() as conn, conn.transaction():
        await conn.execute(f"set local role {APP_ROLE}")
        await conn.execute("select set_config('app.role', %s, true)", (ctx.role,))
        await conn.execute("select set_config('app.team_id', %s, true)", (ctx.team_id or "",))
        yield cast(AsyncConnection[DictRow], conn)  # pool generics lose the row type
