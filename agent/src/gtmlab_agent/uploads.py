"""Uploaded files in Postgres (`upload_blob`, migration 039).

Decks used to live on the task's local disk, which every deploy replaces. The bytes now live in
the database under the same relative path (`<team>/deck-<id>.pdf`) that `workspace_version` and
`gallery_entry` store. A path with no row falls back to the old disk folder, so a deck written
by a task that is still running reads until it's gone.
"""

import asyncio
from pathlib import Path

from gtmlab_agent.company import Conn

PDF = "application/pdf"


async def save(conn: Conn, team_id: str, path: str, data: bytes) -> None:
    await conn.execute(
        "insert into upload_blob (path, team_id, content_type, data) values (%s, %s, %s, %s)",
        (path, team_id, PDF, data),
    )


async def load(conn: Conn, path: str, upload_dir: str) -> bytes | None:
    """The file's bytes, or None when neither the database nor the old disk has it."""
    row = await (
        await conn.execute("select data from upload_blob where path = %s", (path,))
    ).fetchone()
    if row is not None:
        return bytes(row["data"])
    disk = Path(upload_dir) / path
    if await asyncio.to_thread(disk.is_file):
        return await asyncio.to_thread(disk.read_bytes)
    return None
