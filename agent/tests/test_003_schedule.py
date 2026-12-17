"""Spec 003 (design §8): scheduling pass for the side quests, and the consigna served to the app."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gtmlab_agent.app import create_app
from gtmlab_agent.llm.fake import FakeLLM
from gtmlab_agent.schedule import Item, ScheduleIn, position
from tests.conftest import ADMIN_DSN

CONFIG = Path(__file__).parents[2] / "config"
BA = timedelta(hours=-3)
SIDE_QUESTS = {
    "fuck-up-night": "2026-12-18T23:15:00-03:00",
    "consultor": "2026-12-19T00:00:00-03:00",
    "diario": "2026-12-19T03:30:00-03:00",
    "slide-sorpresa": "2026-12-19T06:00:00-03:00",
}


def ba(day: int, hh_mm: str) -> datetime:
    h, m = map(int, hh_mm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=UTC) - BA


# ---- the YAML default (pure) ----


@pytest.fixture(scope="module")
def default() -> list[Item]:
    import yaml

    doc = yaml.safe_load((CONFIG / "schedule.yaml").read_text(encoding="utf-8"))
    return ScheduleIn.model_validate({"items": doc["items"]}).sorted_items()


def test_003_fr19_yaml_lists_items_in_chronological_order():
    import yaml

    raw = yaml.safe_load((CONFIG / "schedule.yaml").read_text(encoding="utf-8"))["items"]
    starts = [datetime.fromisoformat(i["starts_at"]) for i in raw]
    assert starts == sorted(starts)


def test_003_fr19_side_quests_are_event_items_at_their_times(default):
    items = {i.id: i for i in default}
    for id_, at in SIDE_QUESTS.items():
        assert items[id_].kind == "event"
        assert items[id_].starts_at == datetime.fromisoformat(at)
    assert items["consultor"].ends_at == datetime.fromisoformat("2026-12-19T04:30:00-03:00")


def test_003_fr19_diario_comes_before_the_last_launch_close(default):
    items = {i.id: i for i in default}
    assert items["diario"].starts_at < items["cierre-l3"].starts_at
    assert (items["diario"].ends_at or items["diario"].starts_at) <= items["cierre-l3"].starts_at


def test_003_fr19_slide_sorpresa_is_handed_out_at_the_start_of_pitches(default):
    items = {i.id: i for i in default}
    assert items["slide-sorpresa"].starts_at == items["pitches"].starts_at


def test_003_fr15_fuck_up_night_sits_inside_cena(default):
    items = {i.id: i for i in default}
    fun, cena = items["fuck-up-night"], items["cena"]
    assert fun.ends_at == datetime.fromisoformat("2026-12-18T23:45:00-03:00")
    assert cena.starts_at <= fun.starts_at and cena.ends_at and fun.ends_at <= cena.ends_at


def test_003_fr19_side_quests_do_not_hide_the_stage_marker(default):
    """Short side-quest items show while they run, then the stage underneath shows again."""
    assert position(default, ba(18, "23:30"))["current"] == "fuck-up-night"
    assert position(default, ba(18, "23:50"))["current"] == "cena"
    assert position(default, ba(19, "00:10"))["current"] == "iteracion"  # not consultor
    assert position(default, ba(19, "03:35"))["current"] == "diario"
    assert position(default, ba(19, "04:00"))["current"] == "pivot"
    assert position(default, ba(19, "06:30"))["current"] == "pitches"


def test_003_fr19_deadlines_are_unchanged_by_the_new_items(default):
    p = position(default, ba(19, "03:35"))
    assert p["next_deadline"] == "cierre-l3" and p["minutes_to_next"] == 55


# ---- HTTP ----


@pytest.fixture(scope="module")
def sched_db():
    """Its own database, so a schedule saved by another module can't hide the YAML default."""
    name = f"test_003s_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    yield f"{ADMIN_DSN.rsplit('/', 1)[0]}/{name}"
    with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def client(settings, sched_db, tmp_path_factory):
    s = settings.model_copy(
        update={
            "database_url": sched_db,
            "cases_path": str(CONFIG / "cases.yaml"),
            "schedule_path": str(CONFIG / "schedule.yaml"),
            "checkpoints_path": str(CONFIG / "checkpoints.yaml"),
            "consigna_path": str(CONFIG / "consigna.yaml"),
            "upload_dir": str(tmp_path_factory.mktemp("uploads")),
        }
    )
    with TestClient(create_app(s, backend=FakeLLM([]))) as c:
        with psycopg.connect(sched_db, autocommit=True) as conn:
            conn.execute("insert into team (id, code, name) values ('s-a','SCA001','Sched A')")
            conn.execute(
                "insert into staff (id, role, code, name) values"
                " ('juror-s','juror','JURS01','J'), ('mentor-s','mentor','MENS01','M'),"
                " ('org-s','organizer','ORGS01','O')"
            )
        c.app.state.clock = lambda: ba(18, "22:10")
        yield c


def auth(c, code):
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"code": code}).json()["token"]}


def test_003_fr19_get_schedule_lists_the_side_quests(client):
    s = client.get("/schedule", headers=auth(client, "SCA001")).json()
    items = {i["id"]: i for i in s["items"]}
    for id_, at in SIDE_QUESTS.items():
        assert items[id_]["kind"] == "event"
        assert datetime.fromisoformat(items[id_]["starts_at"]) == datetime.fromisoformat(at)
    ids = [i["id"] for i in s["items"]]
    assert ids.index("diario") < ids.index("cierre-l3")
    assert ids.index("cena") < ids.index("fuck-up-night") < ids.index("iteracion")


def test_003_fr19_organizer_can_move_a_side_quest(client):
    org = auth(client, "ORGS01")
    items = client.get("/schedule", headers=org).json()["items"]
    for i in items:
        if i["id"] == "diario":
            i["starts_at"], i["ends_at"] = "2026-12-19T03:00:00-03:00", "2026-12-19T03:15:00-03:00"
    r = client.post("/organizer/schedule", headers=org, json={"items": items})
    assert r.status_code == 201, r.text
    diario = next(i for i in r.json()["items"] if i["id"] == "diario")
    assert datetime.fromisoformat(diario["starts_at"]) == datetime.fromisoformat(
        "2026-12-19T03:00:00-03:00"
    )


@pytest.mark.parametrize("code", ["SCA001", "JURS01", "MENS01", "ORGS01"])
def test_003_fr07_every_role_reads_the_consigna(client, code):
    r = client.get("/consigna", headers=auth(client, code))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title_es"] == "Cómo se juega"
    assert [i["n"] for i in body["items"]] == list(range(1, 11))
    assert "B2C" in body["items"][0]["text_md"]
    assert "Builders off the record" in body["items"][8]["text_md"]
    assert "Vas a volver a pasos anteriores" in body["items"][9]["text_md"]  # 005 FR-08


def test_003_fr07_consigna_does_not_undersell_the_simulator(client):
    items = client.get("/consigna", headers=auth(client, "SCA001")).json()["items"]
    text = " ".join(i["text_md"] for i in items)
    assert "hasta 3 veces" in text and "casos" in text and "misiones secundarias" in text


def test_003_fr07_consigna_needs_a_token(client):
    assert client.get("/consigna").status_code in (401, 403)
    bad = {"Authorization": "Bearer nope"}
    assert client.get("/consigna", headers=bad).status_code in (401, 403)
