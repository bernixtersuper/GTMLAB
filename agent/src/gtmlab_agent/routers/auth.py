"""Login with a team or staff code (FR-01, FR-10). Platform router: no LLM."""

import json
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from gtmlab_agent import codes, trusted
from gtmlab_agent.auth import TOKEN_TTL_S, CurrentCtx, issue_token
from gtmlab_agent.context import Ctx
from gtmlab_agent.login_limit import limiter_key

router = APIRouter()


class LoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class LoginOut(BaseModel):
    token: str
    role: str
    team_id: str | None
    name: str


def client_ip(request: Request) -> str:
    """The viewer's address, for rate limiting and the audit log.

    In production the path is browser -> CloudFront -> internal ALB, and only CloudFront can reach
    the ALB. CloudFront appends the viewer address to X-Forwarded-For and the ALB appends
    CloudFront's, so `[-2]` is the entry CloudFront wrote ("spoofed, viewer, cloudfront"); what the
    client typed sits further left. Anywhere else the header is ignored, since a client could send
    anything, and the socket peer is used.
    """
    if request.app.state.settings.env == "production":
        parts = [
            p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()
        ]
        if len(parts) >= 2:
            return parts[-2]
        if parts:
            return parts[-1]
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
    ip = client_ip(request)
    strict = codes.looks_like_organizer_code(body.code)
    # Venue networks get a high per-IP limit plus a normal limit per device (X-Device-Id). The
    # device id is client-controlled, so it is only looked at inside a trusted network. Organizer-
    # shaped codes keep the strict per-IP limiter everywhere.
    trusted_net = not strict and trusted.contains(app.state.trusted_nets, ip)
    dev = trusted.device_id(request.headers.get("x-device-id")) if trusted_net else None
    if strict:
        guards = [(app.state.organizer_limiter, ip)]
    elif trusted_net:
        guards = [(app.state.trusted_ip_limiter, ip)]
        if dev:
            guards.append((app.state.trusted_device_limiter, f"{limiter_key(ip)}|{dev}"))
    else:
        guards = [(app.state.login_limiter, ip)]

    def blocked(wait: int) -> HTTPException:
        return HTTPException(
            429,
            "Demasiados intentos. Esperá un momento y probá de nuevo.",
            headers={"Retry-After": str(wait)},
        )

    # Regular codes: the attempt is counted before any await, so a burst of concurrent requests
    # cannot pass the check together; a right code is not counted (below). Organizer-shaped codes
    # are verified first and a right one always gets in; only wrong guesses are counted. While an
    # IP is blocked nothing is recorded, audited or hashed for it, except the lookup itself.
    if not strict:
        # check every limiter first and count nothing when one of them blocks: a blocked device
        # must not eat the venue's shared budget
        if wait := max(lim.blocked_for(key) for lim, key in guards):
            raise blocked(wait)
        if wait := max(lim.record(key) for lim, key in guards):
            raise blocked(wait)
    was_blocked = bool(strict and guards[0][0].blocked_for(ip))
    pepper = settings.code_pepper or settings.jwt_secret
    code = codes.normalize(body.code)
    digest = codes.hash_code(pepper, code)  # same work for known and unknown codes
    async with app.state.pool.connection() as conn:
        if not was_blocked:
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
        prod = settings.env == "production"
        known = (
            row is not None
            and codes.same_hash(row["code_hash"], digest)
            # production: no public dev codes and nothing shorter than a current code
            and not (prod and (code in codes.DEV_CODES or len(code) < codes.MIN_CODE_LEN))
        )
        if known and row["disabled_at"] is None:
            table = "team" if row["role"] == "team" else "staff"
            await conn.execute(
                f"update {table} set last_login_at = now() where id = %s",  # noqa: S608
                (row["id"],),
            )
    if known and row is not None and row["disabled_at"] is None:
        for lim, key in guards:
            lim.success(key)
        ctx = Ctx(role=row["role"], team_id=row["team_id"], actor_id=row["id"])
        ttl = settings.organizer_token_ttl_s if ctx.role == "organizer" else TOKEN_TTL_S
        token = issue_token(settings.jwt_secret, ctx, ttl, row["session_version"])
        return LoginOut(token=token, role=ctx.role, team_id=ctx.team_id, name=row["name"])
    wait = guards[0][0].record(ip) if strict else 0  # organizer: count the wrong guess now
    if not was_blocked:  # a blocked IP is not audited again: that would be an unthrottled write
        await _audit_failed(
            request,
            ip,
            ("login_disabled" if known else "login_failed_organizer" if strict else "login_failed"),
        )
    if wait:
        raise blocked(wait)
    if known:
        raise HTTPException(
            403, "Esta cuenta está desactivada. Hablá con la organización para recuperar el acceso."
        )
    raise HTTPException(401, "Ese código no existe. Revisalo y probá de nuevo.")


@router.get("/me")
async def me(ctx: CurrentCtx) -> dict[str, str | None]:
    return asdict(ctx)
