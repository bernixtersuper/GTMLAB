"""Auth and roles at the HTTP seam (design §2, FR-01, FR-10, NFR-05)."""

import time

import jwt
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app


@pytest.fixture
def client(settings, pool):  # pool: migrated + seeded teams
    with TestClient(create_app(settings)) as c:
        yield c


def login(client, code):
    return client.post("/auth/login", json={"code": code})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_fr01_valid_team_code_gets_team_scoped_token(client):
    r = login(client, "AAA111")
    assert r.status_code == 200
    me = client.get("/me", headers=bearer(r.json()["token"])).json()
    assert me == {"role": "team", "team_id": "team-a", "actor_id": "team-a"}


def test_fr01_invalid_code_rejected(client):
    r = login(client, "NOPE00")
    assert r.status_code == 401
    assert "código" in r.json()["detail"].lower()


def test_fr01_code_is_case_and_space_insensitive(client):
    assert login(client, "  aaa111 ").status_code == 200


def test_fr10_juror_code_gets_juror_token_and_sees_all_teams(client):
    token = login(client, "JURY01").json()["token"]
    r = client.get("/jury/teams", headers=bearer(token))
    assert r.status_code == 200
    ids = [t["id"] for t in r.json()]
    # other modules seed their own teams, and test order varies; the fixture's three must all show
    assert {"team-a", "team-b", "team-c"} <= set(ids) and ids == sorted(ids)


def test_fr10_team_token_cannot_reach_jury_routes(client):
    token = login(client, "AAA111").json()["token"]
    assert client.get("/jury/teams", headers=bearer(token)).status_code == 403


def test_nfr05_missing_forged_or_expired_token_rejected(client, settings):
    assert client.get("/me").status_code == 401
    forged = jwt.encode(
        {"role": "juror", "sub": "x", "exp": time.time() + 60},
        "wrong-secret-wrong-secret-wrong-secret",
        "HS256",
    )
    assert client.get("/me", headers=bearer(forged)).status_code == 401
    expired = jwt.encode(
        {"role": "juror", "sub": "x", "exp": time.time() - 1}, settings.jwt_secret, "HS256"
    )
    assert client.get("/me", headers=bearer(expired)).status_code == 401
