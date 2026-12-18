"""One-off admin commands for the Fargate tasks that `infra/scripts/*.sh` start (#157).

  seed-sql          run $SEED_SQL, then hash every plain code it inserted (no plain code stays)
  organizer-code    set the organizer's code from $ORGANIZER_CODE_HASH (and $ORGANIZER_CODE_HINT)
                    and revoke its sessions. The plain code never reaches the task: the operator's
                    script hashes it locally with the same pepper, so ECS overrides, CloudTrail and
                    CloudWatch only ever see a hash.

The organizer is never managed through the HTTP API; this is the only way to create or rotate it.
"""

import asyncio
import json
import os
import sys

import psycopg
from psycopg.rows import dict_row

from gtmlab_agent import codes
from gtmlab_agent.settings import Settings

ORGANIZER_ID = "org-1"


async def _run(cmd: str) -> str:
    s = Settings()  # type: ignore[call-arg]
    pepper = s.code_pepper or s.jwt_secret
    async with await psycopg.AsyncConnection.connect(
        s.database_url, autocommit=True, row_factory=dict_row
    ) as conn:
        if cmd == "seed-sql":
            await conn.execute(os.environ["SEED_SQL"])
            n = await codes.hash_plain_codes(conn, pepper)
            return f"seeded, {n} codes hashed"
        if cmd == "organizer-code":
            digest = os.environ["ORGANIZER_CODE_HASH"]
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise SystemExit("ORGANIZER_CODE_HASH must be a hex HMAC-SHA256")
            await conn.execute(
                "insert into staff (id, role, name, code_hash, code_hint)"
                " values (%s, 'organizer', 'Organización', %s, %s)"
                " on conflict (id) do update set code_hash = excluded.code_hash,"
                " code_hint = excluded.code_hint, code = null, disabled_at = null,"
                " session_version = staff.session_version + 1",
                (ORGANIZER_ID, digest, os.environ.get("ORGANIZER_CODE_HINT", "")[-2:]),
            )
            await conn.execute(
                "insert into audit_event (actor_role, actor_id, kind, input)"
                " values ('system', 'cli', 'organizer_rotate_code', %s::jsonb)",
                (json.dumps({"staff_id": ORGANIZER_ID}),),
            )
            return "organizer code set"
    raise SystemExit(__doc__)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(asyncio.run(_run(sys.argv[1])))


if __name__ == "__main__":
    main()
