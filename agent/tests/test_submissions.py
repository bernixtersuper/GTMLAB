"""Checkpoint submissions (FR-06, FR-16, BR-05, FR-19)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM

CONFIG = Path(__file__).parents[2] / "config" / "checkpoints.yaml"
BEFORE_CP1 = datetime(2026, 12, 19, 1, 0, tzinfo=UTC)  # 22:00 ART, CP1 due 22:30
AFTER_CP1 = datetime(2026, 12, 19, 1, 45, tzinfo=UTC)  # 22:45 ART
CP1 = {
    "checkpoint_id": "cp1",
    "deliverables": {
        "icp": "Mujeres de 25 a 35 que hacen pilates en CABA",
        "beachhead": "Palermo, ~12.000 personas según el mercado",
        "riskiest_hypothesis": "Pagan USD 8 por mes",
    },
    "evidence": [{"type": "survey", "id": "s1"}],
}


@pytest.fixture
def make_client(settings, checkpoints_loaded, tmp_path):
    cfg = tmp_path / "checkpoints.yaml"
    cfg.write_text(CONFIG.read_text())

    def make(now=BEFORE_CP1):
        s = settings.model_copy(update={"checkpoints_path": str(cfg)})
        c = TestClient(create_app(s, backend=FakeLLM([])))
        c.__enter__()
        c.app.state.clock = lambda: now
        return c

    yield make, cfg


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def status(c, h, cp_id):
    return next(cp for cp in c.get("/checkpoints", headers=h).json() if cp["id"] == cp_id)


def test_fr06_form_submission_marks_checkpoint_submitted(make_client):
    make, _ = make_client
    c = make()
    h = auth(c, "BBB222")
    r = c.post("/submissions", headers=h, json=CP1)
    assert r.status_code == 201
    assert r.json()["late"] is False and r.json()["source"] == "manual_form"
    assert status(c, h, "cp1")["status"] == "entregado"


def test_br05_late_submission_is_accepted_and_flagged(make_client):
    make, _ = make_client
    c = make(now=AFTER_CP1)
    h = auth(c, "AAA111")
    r = c.post("/submissions", headers=h, json=CP1)
    assert r.status_code == 201 and r.json()["late"] is True
    assert status(c, h, "cp1")["late"] is True


def test_fr06_missing_required_deliverable_rejected(make_client):
    make, _ = make_client
    c = make()
    body = {**CP1, "deliverables": {"icp": "algo"}}
    r = c.post("/submissions", headers=auth(c, "AAA111"), json=body)
    assert r.status_code == 422
    assert "beachhead" in r.json()["detail"]


def test_fr06_unknown_checkpoint_rejected(make_client):
    make, _ = make_client
    c = make()
    r = c.post("/submissions", headers=auth(c, "AAA111"), json={**CP1, "checkpoint_id": "cp9"})
    assert r.status_code == 404


def test_fr16_deadline_change_shows_without_redeploy(make_client):
    make, cfg = make_client
    c = make()
    h = auth(c, "AAA111")
    cfg.write_text(
        cfg.read_text().replace("2026-12-18T22:30:00-03:00", "2026-12-18T23:00:00-03:00")
    )
    r = c.post("/organizer/checkpoints/reload", headers=auth(c, "ORG001"))
    assert r.json()["changed"] == ["cp1"]
    cp1 = status(c, h, "cp1")
    assert cp1["due_at"].startswith("2026-12-19T02:00") and cp1["version"] >= 2
    # restore so other tests see the original deadline
    cfg.write_text(CONFIG.read_text())
    c.post("/organizer/checkpoints/reload", headers=auth(c, "ORG001"))


def test_fr16_only_organizers_reload(make_client):
    make, _ = make_client
    c = make()
    assert c.post("/organizer/checkpoints/reload", headers=auth(c, "JURY01")).status_code == 403
