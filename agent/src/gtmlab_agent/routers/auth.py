"""Login with a team or staff code (FR-01, FR-10). Platform router: no LLM."""

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent.auth import CurrentCtx, issue_token
from gtmlab_agent.context import Ctx

router = APIRouter()


class LoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class LoginOut(BaseModel):
    token: str
    role: str
    team_id: str | None
    name: str


@router.post("/auth/login")
async def login(body: LoginIn, request: Request) -> LoginOut:
    code = body.code.strip().upper()
    async with request.app.state.pool.connection() as conn:
        row = await (
            await conn.execute(
                "select id, 'team' as role, id as team_id, name from team where upper(code) = %s"
                " union all"
                " select id, role, null, name from staff where upper(code) = %s",
                (code, code),
            )
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Ese código no existe. Revisalo y probá de nuevo.")
    ctx = Ctx(role=row["role"], team_id=row["team_id"], actor_id=row["id"])
    token = issue_token(request.app.state.settings.jwt_secret, ctx)
    return LoginOut(token=token, role=ctx.role, team_id=ctx.team_id, name=row["name"])


@router.get("/me")
async def me(ctx: CurrentCtx) -> dict[str, str | None]:
    return asdict(ctx)
