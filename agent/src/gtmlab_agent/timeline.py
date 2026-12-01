"""Timeline reads (FR-09, FR-11). The assessment is never part of it (OQ-04)."""

from typing import Any

from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool, scoped_tx


async def team_timeline(pool: Pool, ctx: Ctx, team_id: str) -> list[dict[str, Any]]:
    async with scoped_tx(pool, ctx) as conn:
        rows = await (
            await conn.execute(
                "select team_id, at, kind, ref, detail from timeline where team_id = %s"
                " order by at, kind",
                (team_id,),
            )
        ).fetchall()
    return [{**r, "at": r["at"].isoformat()} for r in rows]
