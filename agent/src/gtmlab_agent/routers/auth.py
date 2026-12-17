"""Login with a team or staff code (FR-01, FR-10). Platform router: no LLM."""

import json
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import codes
from gtmlab_agent.auth import TOKEN_TTL_S, CurrentCtx, issue_token
from gtmlab_agent.context import Ctx

router = APIRouter()


class LoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class LoginOut(BaseModel):
    token: str
    role: str
    team_id: str | None
    name: str


def _client_ip(request: Request) -> str:
    # Behind the ALB the last X-Forwarded-For hop is the one the load balancer appended.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


async def _audit_failed(request: Request, ip: str, kind: str) -> None:
    async with request.app.state.pool.connection() as conn:
        await conn.execute(
            "insert into audit_event (actor_role, actor_id, kind, input)"
            " values ('anonymous', 'anonymous', %s, %s::jsonb)",
            (kind, json.dumps({"ip": ip})),  # the attempted code is never stored
        )


@router.post("/auth/login")
async def login(body: LoginIn, request: Request) -> LoginOut:
    app = request.app
    settings = app.state.settings
    limiter = app.state.login_limiter
    ip = _client_ip(request)
    strict = codes.looks_like_organizer_code(body.code)
    if strict:
        limiter = app.state.organizer_limiter
    wait = limiter.retry_after(ip)
    if wait:
        raise HTTPException(
            429,
            "Demasiados intentos. Esperá un momento y probá de nuevo.",
            headers={"Retry-After": str(wait)},
        )
    pepper = settings.code_pepper or settings.jwt_secret
    code = codes.normalize(body.code)
    digest = codes.hash_code(pepper, code)  # same work for known and unknown codes
    async with app.state.pool.connection() as conn:
        await codes.hash_plain_codes(conn, pepper)  # seeds insert plain codes
        row = await (
            await conn.execute(
                "select id, 'team' as role, id as team_id, name, code_hash, session_version,"
                " disabled_at from team where code_hash = %s"
                " union all"
                " select id, role, null, name, code_hash, session_version, disabled_at"
                " from staff where code_hash = %s",
                (digest, digest),
            )
        ).fetchone()
        known = (
            row is not None
            and codes.same_hash(row["code_hash"], digest)
            and not (settings.env == "production" and code in codes.DEV_CODES)
        )
        if known and row["disabled_at"] is None:
            table = "team" if row["role"] == "team" else "staff"
            await conn.execute(
                f"update {table} set last_login_at = now() where id = %s",  # noqa: S608
                (row["id"],),
            )
    if not known or row is None:
        limiter.failed(ip)
        await _audit_failed(request, ip, "login_failed_organizer" if strict else "login_failed")
        raise HTTPException(401, "Ese código no existe. Revisalo y probá de nuevo.")
    if row["disabled_at"] is not None:
        limiter.failed(ip)
        await _audit_failed(request, ip, "login_disabled")
        raise HTTPException(
            403, "Esta cuenta está desactivada. Hablá con la organización para recuperar el acceso."
        )
    ctx = Ctx(role=row["role"], team_id=row["team_id"], actor_id=row["id"])
    ttl = settings.organizer_token_ttl_s if ctx.role == "organizer" else TOKEN_TTL_S
    token = issue_token(settings.jwt_secret, ctx, ttl, row["session_version"])
    return LoginOut(token=token, role=ctx.role, team_id=ctx.team_id, name=row["name"])


@router.get("/me")
async def me(ctx: CurrentCtx) -> dict[str, str | None]:
    return asdict(ctx)
