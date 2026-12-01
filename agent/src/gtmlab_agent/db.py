"""One async connection pool shared by the platform and agent routers (design §1)."""

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def make_pool(dsn: str, max_size: int = 10) -> AsyncConnectionPool:
    # autocommit + prepare_threshold=0 are required by the LangGraph Postgres checkpointer (T-01).
    return AsyncConnectionPool(
        dsn,
        max_size=max_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
