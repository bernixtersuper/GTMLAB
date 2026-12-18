"""Issue #164: request body cap (413), no-change form save (200, no new version), wording_by."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.bodylimit import (
    MAX_DECK_BYTES,
    MAX_JSON_BYTES,
    TOO_BIG_ES,
    BodyLimitMiddleware,
)
from gtmlab_agent.llm.fake import FakeLLM
from tests.test_003_alliances import auth, fresh_db


@pytest.fixture(scope="module")
def c():
    with fresh_db() as s, TestClient(create_app(s, backend=FakeLLM([]))) as cl:
        yield cl


def test_json_body_over_256kb_is_413_with_a_voseo_message(c):
    h = auth(c, "ALA111")
    big = {"fields": {"name": "x" * (2 * 1024 * 1024)}}
    r = c.post("/form", headers=h, json=big)
    assert r.status_code == 413 and r.json()["detail"] == TOO_BIG_ES
    assert c.get("/form", headers=h).json()["version"] == 0  # nothing was saved


def test_json_body_under_the_limit_still_works(c):
    h = auth(c, "ALA111")
    r = c.post("/form", headers=h, json={"fields": {"name": "x" * 1000}})
    assert r.status_code == 201


def test_a_413_still_carries_cors_headers(c):
    r = c.post(
        "/form",
        headers={**auth(c, "ALA111"), "Origin": "http://localhost:3000"},
        content=b"x" * (MAX_JSON_BYTES + 1),
    )
    assert r.status_code == 413
    assert "access-control-allow-origin" in r.headers


def test_deck_upload_keeps_its_higher_limit(c):
    h = {**auth(c, "ALA111"), "Content-Type": "application/pdf"}
    mid = b"%PDF" + b"0" * (1024 * 1024)  # 1 MB: over the JSON cap, under the deck cap
    assert c.post("/workspace/deck", headers=h, content=mid).status_code == 201
    r = c.post("/workspace/deck", headers=h, content=b"%PDF" + b"0" * MAX_DECK_BYTES)
    assert r.status_code == 413 and "20 MB" in r.json()["detail"]


def run_asgi(limit_path: str, chunks: list[bytes]):
    """Drive the middleware with a chunked body (no Content-Length) and an app that reads it all."""
    read = 0
    sent: list[dict] = []

    async def app(scope, receive, send):
        nonlocal read
        while True:
            msg = await receive()
            read += len(msg.get("body", b""))
            if not msg.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    queue = [
        {"type": "http.request", "body": ch, "more_body": i < len(chunks) - 1}
        for i, ch in enumerate(chunks)
    ]

    async def receive():
        return queue.pop(0)

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "method": "POST", "path": limit_path, "headers": []}
    asyncio.run(BodyLimitMiddleware(app)(scope, receive, send))
    return sent[0]["status"], read, len(queue)


def test_a_chunked_body_stops_being_read_past_the_limit():
    chunk = b"x" * 64 * 1024
    status, read, left = run_asgi("/form", [chunk] * 20)
    assert status == 413
    assert read <= MAX_JSON_BYTES and left > 10  # most of the body was never pulled


def test_a_chunked_body_under_the_limit_passes():
    assert run_asgi("/form", [b"x" * 1000] * 3)[0] == 200


# ---- no-change form save ----

FIELDS = {"name": "Ya", "problem": "Nadie encuentra turnos"}


def versions(c, h):
    return [v["version"] for v in c.get("/form", headers=h).json()["versions"]]


def test_saving_the_same_form_again_is_200_and_adds_no_version(c):
    h = auth(c, "ALB222")
    first = c.post("/form", headers=h, json={"fields": FIELDS})
    assert first.status_code == 201 and first.json()["version"] == 1
    again = c.post("/form", headers=h, json={"fields": FIELDS, "rationale": "lo mismo"})
    assert again.status_code == 200
    assert again.json()["version"] == 1 and again.json()["decision_id"] is None
    assert versions(c, h) == [1]


def test_a_real_change_still_creates_a_version(c):
    h = auth(c, "ALB222")
    r = c.post("/form", headers=h, json={"fields": {"name": "Ya 2"}})
    assert r.status_code == 201 and r.json()["version"] == 2
    assert c.post("/form", headers=h, json={"fields": {"name": "Ya 2"}}).status_code == 200
    assert versions(c, h) == [1, 2]
