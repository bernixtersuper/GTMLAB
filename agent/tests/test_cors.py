from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app

PREVIEW = "https://gtmlab-git-feat-x-team.vercel.app"


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_cors_allows_listed_origin_only(settings):
    with TestClient(create_app(settings)) as client:
        assert _preflight(client, "http://localhost:3000").status_code == 200
        assert _preflight(client, PREVIEW).status_code == 400


def test_cors_origin_regex_allows_vercel_previews(settings):
    s = settings.model_copy(
        update={"cors_origin_regex": r"https://gtmlab-[a-z0-9-]+-team\.vercel\.app"}
    )
    with TestClient(create_app(s)) as client:
        ok = _preflight(client, PREVIEW)
        assert ok.status_code == 200
        assert ok.headers["access-control-allow-origin"] == PREVIEW
        assert _preflight(client, "https://evil.vercel.app").status_code == 400
