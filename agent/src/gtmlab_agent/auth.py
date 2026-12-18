"""JWT issue and verification (design §2).

The service, not Next.js, checks codes and signs tokens: Next.js has no database access (design §1).
`team_id` is read only from a verified token, never from a body or model output.
"""

import time
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from gtmlab_agent.context import Ctx, Role

ALGORITHM = "HS256"
TOKEN_TTL_S = 14 * 3600  # covers the 20:00–08:00 event night

_bearer = HTTPBearer(auto_error=False)


def issue_token(secret: str, ctx: Ctx, ttl_s: int = TOKEN_TTL_S, session_version: int = 0) -> str:
    claims: dict[str, Any] = {
        "sub": ctx.actor_id,
        "role": ctx.role,
        "sv": session_version,  # bumped on code rotation or disable (#157)
        "exp": int(time.time()) + ttl_s,
    }
    if ctx.team_id:
        claims["team_id"] = ctx.team_id
    return jwt.encode(claims, secret, ALGORITHM)


def decode_token(secret: str, token: str) -> tuple[Ctx, int]:
    """The caller and the session version the token was issued with."""
    claims = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    role = claims.get("role")
    if role not in ("team", "mentor", "juror", "organizer"):  # 'system' is never granted to a token
        raise jwt.InvalidTokenError("bad role")
    ctx = Ctx(role=role, team_id=claims.get("team_id"), actor_id=claims["sub"])
    return ctx, int(claims.get("sv", 0))


def verify_token(secret: str, token: str) -> Ctx:
    return decode_token(secret, token)[0]


async def session_valid(pool: Any, ctx: Ctx, sv: int) -> bool:
    """False once the account was rotated, disabled or removed since the token was issued."""
    table = "team" if ctx.role == "team" else "staff"
    async with pool.connection() as conn:
        row = await (
            await conn.execute(
                f"select session_version, disabled_at from {table} where id = %s",  # noqa: S608
                (ctx.actor_id,),
            )
        ).fetchone()
    return row is not None and row["session_version"] == sv and row["disabled_at"] is None


async def current_ctx(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Ctx:
    if creds is None:
        raise HTTPException(401, "Falta el token. Volvé a ingresar.")
    try:
        ctx, sv = decode_token(request.app.state.settings.jwt_secret, creds.credentials)
    except (jwt.InvalidTokenError, ValueError) as e:
        raise HTTPException(401, "Token inválido o vencido. Volvé a ingresar.") from e
    # A rotated or disabled account loses every session it had (#157).
    if not await session_valid(request.app.state.pool, ctx, sv):
        raise HTTPException(401, "Tu sesión se cerró. Ingresá de nuevo con tu código.")
    request.state.session_version = sv  # long-lived streams re-check it
    return ctx


def require(*roles: Role) -> Any:
    async def dep(ctx: Annotated[Ctx, Depends(current_ctx)]) -> Ctx:
        if ctx.role not in roles:
            raise HTTPException(403, "No tenés acceso a esta sección.")
        return ctx

    return Depends(dep)


CurrentCtx = Annotated[Ctx, Depends(current_ctx)]
