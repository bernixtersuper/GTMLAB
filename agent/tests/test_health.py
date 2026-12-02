from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app


def test_nfr11_service_boots_and_reports_health(settings):
    with TestClient(create_app(settings)) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["database"] == "ok"
