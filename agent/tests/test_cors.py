from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_cors_allows_listed_origin_only(settings):
    with TestClient(create_app(settings)) as client:
        assert _preflight(client, "http://localhost:3000").status_code == 200
        assert _preflight(client, "https://gtmlab-git-feat-x-team.vercel.app").status_code == 400
