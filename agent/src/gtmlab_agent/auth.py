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


def issue_token(secret: str, ctx: Ctx, ttl_s: int = TOKEN_TTL_S) -> str:
    claims: dict[str, Any] = {
        "sub": ctx.actor_id,
        "role": ctx.role,
        "exp": int(time.time()) + ttl_s,
    }
    if ctx.team_id:
        claims["team_id"] = ctx.team_id
    return jwt.encode(claims, secret, ALGORITHM)


def verify_token(secret: str, token: str) -> Ctx:
    claims = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    role = claims.get("role")
    if role not in ("team", "mentor", "juror", "organizer"):  # 'system' is never granted to a token
        raise jwt.InvalidTokenError("bad role")
    return Ctx(role=role, team_id=claims.get("team_id"), actor_id=claims["sub"])


async def current_ctx(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Ctx:
    if creds is None:
        raise HTTPException(401, "Falta el token. Volvé a ingresar.")
    try:
        return verify_token(request.app.state.settings.jwt_secret, creds.credentials)
    except (jwt.InvalidTokenError, ValueError) as e:
        raise HTTPException(401, "Token inválido o vencido. Volvé a ingresar.") from e


def require(*roles: Role) -> Any:
    async def dep(ctx: Annotated[Ctx, Depends(current_ctx)]) -> Ctx:
        if ctx.role not in roles:
            raise HTTPException(403, "No tenés acceso a esta sección.")
        return ctx

    return Depends(dep)


CurrentCtx = Annotated[Ctx, Depends(current_ctx)]
