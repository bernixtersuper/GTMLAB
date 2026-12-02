"""Plain-SQL migrations, applied in file order under an advisory lock."""

from importlib import resources

from gtmlab_agent.db import Pool

LOCK_ID = 7_310_001


async def migrate(pool: Pool) -> list[str]:
    files = sorted(
        (
            f
            for f in resources.files("gtmlab_agent.migrations").iterdir()
            if f.name.endswith(".sql")
        ),
        key=lambda f: f.name,
    )
    applied: list[str] = []
    async with pool.connection() as conn:
        await conn.execute("select pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            await conn.execute(
                "create table if not exists schema_migration"
                " (name text primary key, applied_at timestamptz not null default now())"
            )
            done = {
                r["name"]
                for r in await (await conn.execute("select name from schema_migration")).fetchall()
            }
            for f in files:
                if f.name in done:
                    continue
                async with conn.transaction():
                    await conn.execute(f.read_text(), prepare=False)
                    await conn.execute("insert into schema_migration (name) values (%s)", (f.name,))
                applied.append(f.name)
        finally:
            await conn.execute("select pg_advisory_unlock(%s)", (LOCK_ID,))
    return applied
