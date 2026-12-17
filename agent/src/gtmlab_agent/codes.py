"""Access codes: generation, hashing and the dev-code guard (#157).

A code is 8 characters from an unambiguous alphabet (no 0/O, 1/I/L), drawn with `secrets`.
Only an HMAC-SHA256 of the code, keyed with a server-side pepper, is stored. Codes carry about
40 bits of entropy and are rate-limited at login, so a fast keyed hash is enough.
"""

import hashlib
import hmac
import secrets

from psycopg import AsyncConnection
from psycopg.rows import DictRow

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # seed.sh: tr -dc 'A-HJKMNP-Z2-9'
CODE_LEN = 8

# Public codes from agent/scripts/seed_dev.sql. They exist only for local work and are refused
# when GTMLAB_ENV=production.
DEV_CODES = frozenset(
    {"EQ1A2B", "EQ2C3D", "EQ3E4F", "EQ4G5H", "EQ5J6K", "EQ6L7M", "EQ7N8P", "EQ8Q9R", "EQ9S2T"}
    | {"EQ0U3V", "JUR001", "JUR002", "MEN001", "ORG001", "DEMO01"}
)


MIN_CODE_LEN = CODE_LEN  # production refuses anything shorter (old 6-character seed codes)
ORGANIZER_CODE_LEN = 20  # printed as XXXX-XXXX-XXXX-XXXX-XXXX


def generate_organizer_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(ORGANIZER_CODE_LEN))
    return "-".join(raw[i : i + 4] for i in range(0, ORGANIZER_CODE_LEN, 4))


def looks_like_organizer_code(code: str) -> bool:
    """Used to apply the strict login limiter: a failed attempt cannot name its account."""
    c = normalize(code)
    return len(c) >= ORGANIZER_CODE_LEN or c == "ORG001"


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def normalize(code: str) -> str:
    """Case, spaces and the dashes of grouped codes (XXXX-XXXX-...) do not matter."""
    return "".join(code.split()).replace("-", "").upper()


def hash_code(pepper: str, code: str) -> str:
    return hmac.new(pepper.encode(), normalize(code).encode(), hashlib.sha256).hexdigest()


def hint(code: str) -> str:
    return normalize(code)[-2:]


def same_hash(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


async def code_in_use(conn: AsyncConnection[DictRow], pepper: str, code: str) -> bool:
    """Team and staff codes share one login box, so a new code must be free in both tables.
    Needs the unscoped connection: the app role cannot read `code_hash`. The unique indexes
    on `code_hash` are the backstop for a race between two organizers."""
    h = hash_code(pepper, code)
    row = await (
        await conn.execute(
            "select 1 from team where code_hash = %s union all"
            " select 1 from staff where code_hash = %s",
            (h, h),
        )
    ).fetchone()
    return row is not None


async def fresh_code(
    conn: AsyncConnection[DictRow], pepper: str, taken: set[str] | None = None
) -> str:
    """A random code not used by any account (and not among `taken`, for bulk generation)."""
    for _ in range(50):
        code = generate_code()
        if (taken and code in taken) or code in DEV_CODES:
            continue
        if not await code_in_use(conn, pepper, code):
            return code
    raise RuntimeError("could not find a free code")  # 31^8 codes: unreachable in practice


async def hash_plain_codes(conn: AsyncConnection[DictRow], pepper: str) -> int:
    """Hash rows that were inserted with a plain `code` (seeds, tests) and null the plain value."""
    n = 0
    for table in ("team", "staff"):
        rows = await (
            await conn.execute(f"select id, code from {table} where code is not null")  # noqa: S608
        ).fetchall()
        for r in rows:
            await conn.execute(
                f"update {table} set code_hash = %s, code_hint = %s, code = null"  # noqa: S608
                " where id = %s",
                (hash_code(pepper, r["code"]), hint(r["code"]), r["id"]),
            )
            n += 1
    return n
