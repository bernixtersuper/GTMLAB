"""Issue #142: a NUL (or other text Postgres cannot store) in a request answers 422 with a
Spanish message, never 500. One boundary check (`textguard`) plus a `psycopg.DataError` net."""

import json
import logging

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.textguard import DATA_ERROR_ES, UNSTORABLE_ES, contains_unstorable
from tests.test_003_alliances import auth, fresh_db

NUL = "mal\x00dito"


@pytest.fixture(scope="module")
def c():
    with fresh_db() as s, TestClient(create_app(s, backend=FakeLLM([]))) as cl:
        yield cl


# (method, path, login code, body): the 14 endpoints of the issue
CASES = [
    ("POST", "/form", "ALA111", {"fields": {"name": NUL}}),
    ("POST", "/surveys", "ALA111", {"wording": NUL, "options": ["a", "b"]}),
    ("POST", "/surveys", "ALA111", {"wording": "¿Qué?", "options": ["a", NUL]}),
    ("POST", "/posts", "ALA111", {"url": NUL, "caption": "x"}),
    ("POST", "/posts", "ALA111", {"url": "https://x.io", "caption": NUL}),
    ("POST", "/decisions", "ALA111", {"summary": NUL}),
    ("POST", "/decisions", "ALA111", {"summary": "x", "supersedes": NUL}),
    ("POST", "/hypotheses", "ALA111", {"statement": NUL}),
    ("POST", "/retros", "ALA111", {"expected": NUL}),
    ("POST", "/workspace", "ALA111", {"name": NUL}),
    ("POST", "/gallery/pitch", "ALA111", {"pitch_line": NUL}),
    ("POST", "/staff/messages", "ORG001", {"body": NUL}),
    ("POST", "/organizer/market/events", "ORG001", {"headline_es": NUL}),
    ("POST", "/organizer/alliances", "ORG001", {"team_a": "al-a", "team_b": NUL}),
    ("POST", "/organizer/tiebreaks", "ORG001", {"teams": ["al-a", NUL], "winner": "al-a"}),
    ("POST", "/organizer/teams/team-%00/journey/unlock", "ORG001", {}),
    ("PUT", "/jury/teams/al-a/scores/problem", "JURY01", {"score": 3, "note": NUL}),
    # beyond the issue: nested keys, lone surrogates (JSON escape), query string
    ("POST", "/hypotheses", "ALA111", {"statement": "x", "extra": {NUL: 1}}),
    ("GET", "/me?x=%00", "ALA111", None),
]


@pytest.mark.parametrize(("method", "path", "code", "body"), CASES)
def test_142_unstorable_text_is_422_in_spanish(c, method, path, code, body):
    r = c.request(method, path, headers=auth(c, code), json=body)
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": UNSTORABLE_ES}


def test_142_escaped_nul_in_raw_json_is_422(c):
    r = c.post(
        "/decisions",
        headers={**auth(c, "ALA111"), "content-type": "application/json"},
        content=b'{"summary": "mal\\u0000dito"}',
    )
    assert r.status_code == 422
    assert r.json() == {"detail": UNSTORABLE_ES}


def test_142_lone_surrogate_escape_is_422(c):
    r = c.post(
        "/decisions",
        headers={**auth(c, "ALA111"), "content-type": "application/json"},
        content=b'{"summary": "ab\\ud800cd"}',
    )
    assert r.status_code == 422
    assert r.json() == {"detail": UNSTORABLE_ES}


def test_142_clean_text_and_bad_json_still_reach_the_router(c):
    h = auth(c, "ALA111")
    r = c.post("/hypotheses", headers=h, json={"statement": "Vendemos a pymes ñandú 🙂"})
    assert r.status_code != 422 or UNSTORABLE_ES not in r.text
    bad = c.post("/hypotheses", headers={**h, "content-type": "application/json"}, content=b"{")
    assert bad.status_code == 422
    assert bad.json()["detail"] != UNSTORABLE_ES


def test_142_database_data_error_maps_to_422(c):
    async def boom(request: Request) -> None:
        async with request.app.state.pool.connection() as conn:
            await conn.execute('select (\'{"a":"\\u0000"}\')::jsonb')

    c.app.add_api_route("/__boom", boom, methods=["GET"])
    r = c.get("/__boom")
    assert r.status_code == 422
    assert r.json() == {"detail": DATA_ERROR_ES}


def test_142_contains_unstorable():
    assert contains_unstorable({"a": [{"b": "x\x00"}]})
    assert contains_unstorable(["\udc00"])
    assert not contains_unstorable({"a": [1, None, True, "ñ🙂"]})


def _escaped(body: object) -> bytes:
    """The body as JSON text with every NUL spelled as the escape \\u0000 (what a client sends)."""
    raw = json.dumps(body)
    assert "\\u0000" in raw or "%00" in raw or raw == "{}"  # path case has no body
    return raw.encode()


@pytest.mark.parametrize(
    "content_type", ["application/json", None, "application/json; charset=utf-8"]
)
@pytest.mark.parametrize(("method", "path", "code", "body"), CASES[:17])
def test_142_escaped_nul_on_every_endpoint_logs_no_error(
    c, caplog, method, path, code, body, content_type
):
    headers = dict(auth(c, code))
    if content_type:
        headers["content-type"] = content_type
    with caplog.at_level(logging.DEBUG):
        r = c.request(method, path, headers=headers, content=_escaped(body))
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": UNSTORABLE_ES}
    assert not [x for x in caplog.records if x.levelno >= logging.ERROR]


def test_142_data_error_net_logs_one_warning_and_no_traceback(c, caplog):
    async def boom(request: Request) -> None:
        async with request.app.state.pool.connection() as conn:
            await conn.execute('select (\'{"a":"\\u0000"}\')::jsonb')

    c.app.add_api_route("/__boom2", boom, methods=["GET"])
    with caplog.at_level(logging.DEBUG):
        r = c.get("/__boom2")
    assert r.status_code == 422
    assert not [x for x in caplog.records if x.levelno >= logging.ERROR]
    warnings = [x for x in caplog.records if x.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].exc_info is None
