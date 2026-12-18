"""Scripted local dry run of the event night (issue #68, part of #102). Offline, one command.

    make dry-run                          # or: cd agent && uv run python scripts/dry_run.py
    make dry-run ARGS="--keep --seed 7"
    make dry-run ARGS="--backend bedrock"   # real model, real spend (see below)

It creates a fresh database (`gtmlab_dryrun` on the shared Postgres at :5433), starts the API on
its own port (8199) with the fake LLM and a fake event clock, and plays one compressed night
through the HTTP API exactly as the web does: 10 teams, 2 jurors, a mentor and an organizer.
The API is restarted for each phase of the night with the clock set inside that phase.

    P1  18 Dec 20:35  window 1: rules, vertical, Lab, encuestas, interviews, social, influencer,
                      checkpoint 1, launch 1, cases, retro
    P2  19 Dec 00:10  window 2: small pivots, alliance, shared buy, launch 2, cases, retro
    P3  19 Dec 03:35  window 3: diario (market event), launch 3, cases, retro
    P4  19 Dec 06:05  pitches: jurors score, staff messages (SSE), unlock, Galería, close,
                      tie-break, slide sorpresa
    P5  19 Dec 08:05  event over: teams see the rulings

Teams are seeded (`--seed`): ideas come from `calibration_ideas.yaml` (good, mid and bad tiers) and
one team never gets going. Assertions run along the way (no 5xx, team isolation, append-only logs,
the jury total, engine ranking, p95 per endpoint); a failed assertion is recorded and the run goes
on, so one run finds as many problems as it can. The exit code is 1 when anything failed. The
database is dropped at the end unless `--keep`.

By default nothing leaves the machine: the API runs with `GTMLAB_LLM_BACKEND=fake` and a guard that
refuses any connection to a non-loopback address.

`--backend bedrock` plays the same night against the real model, with the production settings (the
models and region of infra/variables.tf: Sonnet 4.6 fast, Opus 4.6 smart, sa-east-1) and local AWS
credentials. THIS SPENDS REAL MONEY: expect a few USD for one run. The guard then also lets the API
resolve and reach the Bedrock runtime and STS endpoints, and still refuses everything else. The
in-app spend cap is raised so the run is never paused. Every call through the LLM gateway is timed
and checked (structured output, non-empty, voseo), and the report adds a per-feature table with the
total from the app's own spend accounting.
"""

import argparse
import atexit
import concurrent.futures as cf
import ipaddress
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import psycopg
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADMIN_DSN = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql://gtmlab:gtmlab@localhost:5433/postgres"
)
JWT_SECRET = "dry-run-secret-not-for-prod-0000000"
PROD_REGION = "sa-east-1"
PROD_MODEL_FAST = "global.anthropic.claude-sonnet-4-6"  # infra/variables.tf model_fast
PROD_MODEL_SMART = "global.anthropic.claude-opus-4-6-v1"  # infra/variables.tf model_smart
SPEND_CAP_USD = 100000  # GTMLAB_SPEND_CAP_USD (and its max): the run must never be paused
HTTP_TIMEOUT_S = 300  # Opus with thinking can take a minute on a brief
TZ = "-03:00"
CLOCKS = {
    "P1": f"2026-12-18T20:35:00{TZ}",
    "P2": f"2026-12-19T00:10:00{TZ}",
    "P3": f"2026-12-19T03:35:00{TZ}",
    "P4": f"2026-12-19T06:05:00{TZ}",
    "P5": f"2026-12-19T08:05:00{TZ}",
}
TIERS = {"good": 3, "mid": 3, "bad": 3}  # the tenth team is the ghost: it never gets going
CRITERIA = ("problema", "icp", "precio_canales", "adaptabilidad", "pitch", "competencia")
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
TOPIC = {"a": "aprender", "b": "manejar tu plata", "c": "cuidar tu salud"}
# Tables whose rows another team may legitimately see (Social feed, Galería, public vertical).
PUBLIC_TABLES = {"post", "post_withdrawal", "reaction_event", "gallery_entry", "gallery_reaction"}


# ---------------------------------------------------------------------------------------------
# API under test: runs in a child process (`dry_run.py serve`) with a scripted fake model
# ---------------------------------------------------------------------------------------------


def _fake_script(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> Any:
    """Scripted model: valid advisory assessments and a cited brief, `dev_fake` for the rest."""
    from gtmlab_agent.llm.fake import dev_fake, text_reply

    first = ""
    for block in messages[0].get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            first = str(block.get("text", ""))
            break
    if "<team_resolution>" in first:
        return text_reply(
            json.dumps(
                {
                    "strengths": ["Cita el lanzamiento que motivó la decisión."],
                    "gaps": ["No compara las opciones con números."],
                    "rationale": "Sugerencia automática de la dry run: la decide el jurado.",
                    "injection_suspected": False,
                }
            )
        )
    if "<team_submission>" in first:
        head = first.split("Evidencia citada")[0]
        keys = re.findall(r"^- (\w+): ", head, flags=re.M)
        return text_reply(
            json.dumps(
                {
                    "coverage": {k: {"status": "partial", "evidence_ids": []} for k in keys},
                    "gaps": ["Falta el número de dónde sale."],
                    "rationale": "Sugerencia automática de la dry run: la decide el jurado.",
                    "injection_suspected": False,
                }
            )
        )
    cites = re.findall(r'"cite": "([dcls]:[A-Za-z0-9-]+)"', first)
    if cites and not tools:
        key = next((k for k in cites if k.startswith("d:")), cites[0])
        return text_reply(f"## Problema\nEl equipo documentó sus decisiones [{key}].")
    return dev_fake(messages, tools)  # type: ignore[arg-type]


# Hosts the API may reach with `--backend bedrock`: the Bedrock runtime and STS, nothing else.
BEDROCK_HOSTS = re.compile(
    r"^(bedrock-runtime(-fips)?\.[a-z0-9-]+\.amazonaws\.com|sts(-fips)?(\.[a-z0-9-]+)?\.amazonaws\.com)$"
)
# Free-text roles whose output a person reads in Spanish (voseo check). The structured ones
# (classifier, survey_options, assessor) are JSON, checked on their shape.
TEXT_ROLES = ("brief", "jury_qa", "market_chat", "influencer", "case_wording")
JSON_ROLES = ("classifier", "survey_options", "assessor")
LLM_ROLES = (*TEXT_ROLES, *JSON_ROLES)
# Tuteo forms that voseo replaces (tenés, podés, querés, sos...). "estás" and "tu" are also voseo.
TUTEO = re.compile(
    r"\b(tú|tienes|puedes|quieres|piensas|necesitas|debes|sabes|eres|haces|vienes|decides|"
    r"prefieres|crees|pagas tú|dime|cuéntame|revisa tus)\b",
    re.I,
)
VOSEO = re.compile(r"\b(vos|tenés|podés|querés|pensás|necesitás|sabés|sos|hacés|elegí|fijate|mirá|decidí)\b", re.I)  # fmt: skip


def _guard_network(allow_bedrock: bool) -> None:
    """Refuse every non-loopback connection; with `allow_bedrock`, let BEDROCK_HOSTS through."""
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo
    allowed: set[str] = set()

    def is_loopback(host: str) -> bool:
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return host == "localhost"

    def getaddrinfo(host: Any, *a: Any, **kw: Any) -> Any:
        if isinstance(host, bytes):
            host = host.decode()
        if host is None or is_loopback(host):
            return real_getaddrinfo(host, *a, **kw)
        if allow_bedrock and BEDROCK_HOSTS.match(str(host)):
            infos = real_getaddrinfo(host, *a, **kw)
            allowed.update(i[4][0] for i in infos)
            return infos
        try:  # an IP literal goes through to connect(), which decides
            ipaddress.ip_address(host)
            return real_getaddrinfo(host, *a, **kw)
        except ValueError:
            raise RuntimeError(f"dry run: refusing non-local connection to {host}") from None

    def guarded(self: socket.socket, address: Any) -> Any:
        if isinstance(address, tuple) and not is_loopback(address[0]) and address[0] not in allowed:
            raise RuntimeError(f"dry run: refusing non-local connection to {address[0]}")
        return real_connect(self, address)

    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
    socket.socket.connect = guarded  # type: ignore[method-assign]


def _record_llm_calls(path: str) -> None:
    """Wrap `Gateway.complete`: one JSON line per call with role, latency, outcome and the text."""
    from gtmlab_agent.llm.gateway import Gateway

    real = Gateway.complete
    lock = threading.Lock()

    def write(row: dict[str, Any]) -> None:
        with lock, open(path, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    async def timed(self: Any, *, role: str, **kw: Any) -> Any:
        t0 = time.perf_counter()
        row: dict[str, Any] = {"role": role, "team": getattr(kw.get("ctx"), "team_id", None)}
        row["structured"] = bool(kw.get("output_format"))
        try:
            r = await real(self, role=role, **kw)
        except BaseException as e:
            row |= {"ms": (time.perf_counter() - t0) * 1000, "ok": False, "error": repr(e)[:300]}
            raise
        else:
            row |= {
                "ms": (time.perf_counter() - t0) * 1000,
                "ok": True,
                "stop": r.stop_reason,
                "text": r.text[:4000],
                "usd": str(r.usd),
            }
            return r
        finally:
            write(row)

    Gateway.complete = timed  # type: ignore[method-assign]


def serve(port: int, backend: str = "fake") -> None:
    """The API as the dry run runs it: fake backend and loopback only, or Bedrock and the AWS
    endpoints it needs."""
    _guard_network(allow_bedrock=backend == "bedrock")

    import uvicorn

    from gtmlab_agent.app import create_app
    from gtmlab_agent.llm.fake import FakeLLM
    from gtmlab_agent.settings import Settings

    settings = Settings()  # type: ignore[call-arg]
    assert settings.llm_backend == backend, f"expected the {backend} backend"
    if os.environ.get("GTMLAB_DRYRUN_LLM_LOG"):
        _record_llm_calls(os.environ["GTMLAB_DRYRUN_LLM_LOG"])
    app = create_app(settings, backend=FakeLLM(_fake_script) if backend == "fake" else None)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


# ---------------------------------------------------------------------------------------------
# Recording: timings, checks, failures
# ---------------------------------------------------------------------------------------------

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def endpoint(method: str, path: str) -> str:
    """`GET /jury/teams/team-3/scores/icp` -> `GET /jury/teams/{id}/scores/{criterion}`."""
    parts = path.split("?")[0].strip("/").split("/")
    out: list[str] = []
    for i, seg in enumerate(parts):
        prev = parts[i - 1] if i else ""
        if UUID.match(seg) or seg.isdigit() or re.fullmatch(r"team-\d+", seg):
            out.append("{id}")
        elif prev == "scores":
            out.append("{criterion}")
        elif prev in ("items", "reactions") or (prev == "approaches" and seg.isdigit()):
            out.append("{key}")
        elif seg.startswith(("post:", "pitch:")):
            out.append("{key}")
        else:
            out.append(seg)
    return f"{method} /" + "/".join(out)


@dataclass
class Recorder:
    timings: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    statuses: dict[str, dict[int, int]] = field(default_factory=lambda: defaultdict(dict))
    passed: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    failures: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    phase: str = "setup"
    lock: threading.Lock = field(default_factory=threading.Lock)

    def timing(self, ep: str, status: int, ms: float) -> None:
        with self.lock:
            self.timings[ep].append(ms)
            by = self.statuses[ep]
            by[status] = by.get(status, 0) + 1

    def fail(self, check: str, detail: str, repro: str = "") -> None:
        with self.lock:
            self.failures.append(
                {"phase": self.phase, "check": check, "detail": detail[:600], "repro": repro}
            )

    def check(self, name: str, ok: bool, detail: str = "", repro: str = "") -> bool:
        if ok:
            with self.lock:
                self.passed[name] += 1
        else:
            self.fail(name, detail, repro)
        return ok

    def note(self, text: str) -> None:
        with self.lock:
            self.notes.append(f"[{self.phase}] {text}")


# Endpoints that wait for the model with `--backend bedrock` (survey options, influencer wording,
# classifier on launch, case wording on read, brief, SSE answers). They get the AI limit instead.
AI_ENDPOINTS = {
    "GET /jury/teams/{id}/brief",
    "POST /surveys",
    "POST /influencers/approaches",
    "POST /launches",
    "GET /cases",
}


def _strings(v: Any) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [x for i in v.values() for x in _strings(i)]
    if isinstance(v, list):
        return [x for i in v for x in _strings(i)]
    return []


def _sse_text(data: str) -> str:
    try:
        v = json.loads(data)
    except ValueError:
        return data
    return v if isinstance(v, str) else ""


def pctl(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(round(q * len(s) + 0.5)) - 1))] if s else 0.0


class Actor:
    """One logged-in person (team or staff), calling the API through `rec`."""

    def __init__(self, base: str, rec: Recorder, code: str, label: str):
        self.rec, self.label, self.code = rec, label, code
        self.base = base
        self.http = httpx.Client(base_url=base, timeout=HTTP_TIMEOUT_S)
        self.token = ""
        self.team_id: str | None = None
        self.login()

    def login(self) -> None:
        r = self.call("POST", "/auth/login", json={"code": self.code}, auth=False)
        self.token = r.json().get("token", "")
        self.team_id = r.json().get("team_id")

    def call(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        content: bytes | None = None,
        expect: tuple[int, ...] = (200, 201),
        auth: bool = True,
        token: str | None = None,
        timed: bool = True,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        h = dict(headers or {})
        if auth:
            h["Authorization"] = f"Bearer {token if token is not None else self.token}"
        t0 = time.perf_counter()
        try:
            try:
                r = self.http.request(method, path, json=json, content=content, headers=h)
            except (
                httpx.ReadError,
                httpx.RemoteProtocolError,
            ):  # a kept-alive socket the server closed
                self.http.close()
                self.http = httpx.Client(base_url=self.base, timeout=HTTP_TIMEOUT_S)
                r = self.http.request(method, path, json=json, content=content, headers=h)
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            self.rec.fail("request-error", f"{self.label} {method} {path}: {e!r}")
            return httpx.Response(599, text=repr(e), request=httpx.Request(method, path))
        ms = (time.perf_counter() - t0) * 1000
        if timed:
            self.rec.timing(endpoint(method, path), r.status_code, ms)
        repro = f"{method} {path} as {self.label}" + (f" body={json!r}"[:300] if json else "")
        if r.status_code >= 500:
            self.rec.fail("no-5xx", f"{r.status_code} {r.text[:200]}", repro)
        elif r.status_code not in expect:
            self.rec.fail(
                "unexpected-status",
                f"{method} {path} gave {r.status_code}, expected {expect}: {r.text[:200]}",
                repro,
            )
        else:
            self.rec.passed["expected-status"] += 1
        return r

    def get(self, path: str, **kw: Any) -> httpx.Response:
        return self.call("GET", path, **kw)

    def post(self, path: str, body: Any = None, **kw: Any) -> httpx.Response:
        return self.call("POST", path, json=body, **kw)

    def j(self, r: httpx.Response) -> Any:
        try:
            return r.json()
        except ValueError:
            return None


# ---------------------------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------------------------


@dataclass
class Team:
    n: int
    id: str
    code: str
    name: str
    tier: str  # good | mid | bad | ghost
    idea: dict[str, Any]
    rng: random.Random
    actor: Any = None
    marker: str = ""
    launches: list[dict[str, Any]] = field(default_factory=list)
    resolutions: list[str] = field(default_factory=list)  # case resolution ids
    post_id: str | None = None
    hypothesis_id: str | None = None
    instance_ids: list[str] = field(default_factory=list)
    ally: str | None = None
    deck: bool = False
    survey_ids: list[int] = field(default_factory=list)

    @property
    def vertical(self) -> str:
        return str(self.idea["canvas"]["vertical"]) if self.idea else "-"

    def canvas(self) -> dict[str, Any]:
        c = {k: v for k, v in self.idea["canvas"].items() if k != "vertical"}
        c["name"] = f"Proyecto {self.marker}"
        c["channels"] = ["Anuncios en Instagram"]
        return c

    def budget(self, window: int, ally: str | None = None) -> dict[str, Any]:
        b = self.idea["budget"]
        scale = {1: 1.0, 2: 0.7, 3: 0.5}[window]
        events = [{"id": e} for e in b.get("events", [])]
        if ally and events:
            events[0]["shared_with"] = ally
        influencers = [{"id": i} for i in b.get("influencers", [])] if window < 3 else []
        out: dict[str, Any] = {
            "instagram_usd": round(b.get("instagram_usd", 0) * scale),
            "tiktok_usd": round(b.get("tiktok_usd", 0) * scale),
            "influencers": influencers,
            "events": events if window < 3 else events[:1],
        }
        if not (out["instagram_usd"] or out["tiktok_usd"] or out["influencers"] or out["events"]):
            out["instagram_usd"] = 200
        return out


def make_teams(seed: int, ideas: list[dict[str, Any]], rec: Recorder) -> list[Team]:
    rng = random.Random(seed)
    picked: list[tuple[str, dict[str, Any]]] = []
    for tier, k in TIERS.items():
        pool = [i for i in ideas if i["tier"] == tier]
        picked += [(tier, i) for i in rng.sample(pool, k)]
    rng.shuffle(picked)
    picked.append(("ghost", {}))
    teams = []
    for n, (tier, idea) in enumerate(picked, 1):
        t = Team(
            n=n,
            id=f"team-{n}",
            code=f"DRYT{n:02d}",
            name=f"Equipo {n}",
            tier=tier,
            idea=idea,
            rng=random.Random(f"{seed}:{n}"),
        )
        t.marker = f"DRYMK{n:02d}"
        teams.append(t)
    return teams


# ---------------------------------------------------------------------------------------------
# The night
# ---------------------------------------------------------------------------------------------


class Night:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.rec = Recorder()
        self.base = f"http://127.0.0.1:{args.port}"
        self.db = args.db
        self.dsn = ADMIN_DSN.rsplit("/", 1)[0] + "/" + self.db
        self.uploads = tempfile.mkdtemp(prefix="gtmlab-dryrun-")
        self.bedrock = args.backend == "bedrock"
        self.llm_log = Path(tempfile.gettempdir()) / f"gtmlab-dryrun-{args.port}-llm.jsonl"
        self.server: subprocess.Popen[bytes] | None = None
        self.log_path = Path(tempfile.gettempdir()) / f"gtmlab-dryrun-{args.port}.log"
        ideas = yaml.safe_load((HERE / "calibration_ideas.yaml").read_text())["ideas"]
        self.teams = make_teams(args.seed, ideas, self.rec)
        self.staff: dict[str, Actor] = {}
        self.ai_rows: dict[str, list[dict[str, Any]]] = {}
        self.ai_db: dict[str, tuple[int, Decimal]] = {}
        self.spend: dict[str, Any] = {}
        self.voseo_seen: dict[str, int] = defaultdict(int)
        self.snapshots: list[dict[str, set[str]]] = []
        self.sheet: dict[str, dict[str, dict[str, int]]] = {}  # juror -> team -> criterion -> score
        self.weights: dict[str, float] = {}
        self.sse: dict[str, list[dict[str, Any]]] = {}
        self.final: dict[str, Any] = {}
        self.race_team = next(t.id for t in self.teams if t.tier == "good")

    # ---- infrastructure ----

    def admin(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.dsn, autocommit=True)

    def create_db(self) -> None:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{self.db}" WITH (FORCE)')
            c.execute(f'CREATE DATABASE "{self.db}"')

    def drop_db(self) -> None:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{self.db}" WITH (FORCE)')

    def start(self, phase: str) -> None:
        """(Re)start the API with the event clock inside `phase`."""
        self.stop()
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", self.args.port)) == 0:
                sys.exit(f"port {self.args.port} is in use; pass --port or stop what runs there")
        env = {
            **os.environ,
            "GTMLAB_DATABASE_URL": self.dsn,
            "GTMLAB_ENV": "local",
            "GTMLAB_JWT_SECRET": JWT_SECRET,
            "GTMLAB_LLM_BACKEND": self.args.backend,
            "GTMLAB_CLOCK_START": CLOCKS[phase],
            "GTMLAB_UPLOAD_DIR": self.uploads,
            "GTMLAB_CORS_ORIGINS": '["http://localhost:3199"]',
            "GTMLAB_DRYRUN_LLM_LOG": str(self.llm_log),
        }
        if self.bedrock:
            # What infra/agent.tf sets in the task (variables.tf defaults; terraform.tfvars only
            # sets llm_backend), except the spend cap: raised so the run is never paused.
            env |= {
                "GTMLAB_AWS_REGION": PROD_REGION,
                "GTMLAB_MODEL_FAST": PROD_MODEL_FAST,
                "GTMLAB_MODEL_SMART": PROD_MODEL_SMART,
                "GTMLAB_SPEND_CAP_USD": str(SPEND_CAP_USD),
                "GTMLAB_SPEND_CAP_MAX_USD": str(SPEND_CAP_USD),
                # Off in prod by default (Settings); on here so the case wording role is exercised
                "GTMLAB_CASE_WORDING_LLM": "true",
            }
            env.pop("AWS_BEARER_TOKEN_BEDROCK", None)  # it would override the credential chain
        else:
            for var in ("AWS_PROFILE", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
                env.pop(var, None)
        log = open(self.log_path, "ab")  # noqa: SIM115 (kept open for the child)
        log.write(f"\n=== {phase} clock {CLOCKS[phase]} ===\n".encode())
        log.flush()
        self.server = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "serve",
                "--port",
                str(self.args.port),
                "--backend",
                self.args.backend,
            ],
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=HERE.parent,
        )
        deadline = time.time() + 120
        while time.time() < deadline:
            if self.server.poll() is not None:
                sys.exit(f"API exited on start, see {self.log_path}")
            try:
                if httpx.get(f"{self.base}/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            sys.exit(f"API did not come up in 120 s, see {self.log_path}")
        print(f"  API up on :{self.args.port}, clock {CLOCKS[phase]}")

    def stop(self) -> None:
        if self.server and self.server.poll() is None:
            self.server.terminate()
            try:
                self.server.wait(15)
            except subprocess.TimeoutExpired:
                self.server.kill()
        self.server = None

    def seed(self) -> None:
        with self.admin() as c:
            for t in self.teams:
                c.execute(
                    "insert into team (id, code, name) values (%s, %s, %s)", (t.id, t.code, t.name)
                )
            for sid, role, code, name in (
                ("juror-1", "juror", "JURY01", "Jurada Uno"),
                ("juror-2", "juror", "JURY02", "Jurado Dos"),
                ("mentor-1", "mentor", "MENT01", "Mentora Uno"),
                ("org-1", "organizer", "ORG001", "Organización"),
            ):
                c.execute(
                    "insert into staff (id, role, code, name) values (%s, %s, %s, %s)",
                    (sid, role, code, name),
                )

    def login_all(self) -> None:
        for t in self.teams:
            t.actor = Actor(self.base, self.rec, t.code, t.id)
            self.rec.check("login-team-id", t.actor.team_id == t.id, f"{t.id}: {t.actor.team_id}")
        for key, code in (
            ("j1", "JURY01"),
            ("j2", "JURY02"),
            ("mentor", "MENT01"),
            ("org", "ORG001"),
        ):
            self.staff[key] = Actor(self.base, self.rec, code, key)

    def each_team(self, fn: Any, teams: list[Team] | None = None) -> None:
        """Run `fn(team)` for every team at once (the whole room works at the same time)."""
        with cf.ThreadPoolExecutor(max_workers=10) as ex:
            futs = {ex.submit(fn, t): t for t in teams or self.teams}
            for f, t in futs.items():
                try:
                    f.result()
                except Exception as e:  # a bug in the API or in this script: record, keep going
                    self.rec.fail("script-error", f"{t.id} in {fn.__name__}: {e!r}", fn.__name__)

    # ---- P1 ----

    def p1_team(self, t: Team) -> None:
        a: Actor = t.actor
        a.get("/me")
        a.get("/consigna")
        steps = {s["id"]: s for s in a.j(a.get("/journey"))["steps"]}
        self.rec.check("journey-start", steps["rules"]["status"] == "current", f"{t.id}: {steps}")
        self.rec.check("journey-locked", steps["lab"]["status"] == "locked", f"{t.id}: {steps}")
        if t.tier == "ghost":
            a.get("/verticals")
            return
        a.get("/verticals")
        a.post("/vertical", {"vertical_id": t.vertical})
        self.rec.check("vertical-saved", a.j(a.get("/vertical"))["vertical"]["id"] == t.vertical)
        a.post("/journey/rules-read")
        again = a.post("/journey/rules-read")  # idempotent
        self.rec.check("rules-read-idempotent", again.status_code == 200)
        steps = {s["id"]: s for s in a.j(a.get("/journey"))["steps"]}
        self.rec.check("journey-rules-done", steps["rules"]["status"] == "done", str(steps))
        self.rec.check("journey-lab-open", steps["lab"]["status"] == "current", str(steps["lab"]))
        # Lab: canvas, hypotheses, workspace
        a.post("/form", {"fields": t.canvas()})
        h = a.j(
            a.post(
                "/hypotheses",
                {
                    "statement": f"Quien necesita {TOPIC[t.vertical]} paga USD "
                    f"{t.idea['canvas']['price_usd']} por mes",
                    "riskiest": True,
                },
            )
        )
        t.hypothesis_id = h["id"]
        a.post("/hypotheses/bet", {"hypothesis_id": t.hypothesis_id})
        a.get("/hypotheses")
        a.post(
            "/workspace",
            {"name": f"Proyecto {t.marker}", "tagline": "Lo hacemos simple", "notes": "notas"},
        )
        a.get("/cash")
        # encuestas with team-written options (2 per window; repeating one costs nothing)
        topic = TOPIC[t.vertical]
        polls = [
            {
                "wording": f"¿Qué hacés hoy para {topic}?",
                "answer_mode": "single",
                "options": ["Ya pago por algo así", "Lo probaría si existiera", "No me interesa"],
            },
            {
                "wording": f"¿Cuánto pagarías por mes para {topic}?",
                "answer_mode": "multiple",
                "options": ["Hasta USD 5", "Entre USD 5 y 15", "Más de USD 15", "Nada"],
            },
        ]
        a.get("/surveys/options")
        for p in polls[: 1 if t.tier == "bad" else 2]:
            r = a.post("/surveys", p)
            if r.status_code == 201:
                t.survey_ids.append(a.j(r)["id"])
        rep = a.post("/surveys", polls[0], expect=(200,))
        self.rec.check("survey-repeat-free", a.j(rep).get("repeated") is True, a.j(rep) or "")
        # interviews (ICP profile, then a zone profile)
        a.get("/interviews/options")
        a.post("/interviews", {"profile": {"icp": True}, "question_id": "past_paid"})
        if t.tier != "bad":
            a.post(
                "/interviews",
                {
                    "profile": {"zone": "CABA", "age_min": 18, "age_max": 35},
                    "question_id": "hyp_buy",
                },
                expect=(201, 422),
            )
        a.get("/interviews")
        # Social: a post
        p = a.j(
            a.post(
                "/posts",
                {
                    "kind": ("reel", "video", "post")[t.n % 3],
                    "url": f"https://social.example/{t.id}/1",
                    "caption": f"Probando {topic} con {t.marker}",
                },
            )
        )
        t.post_id = p.get("id") or p.get("post", {}).get("id")
        # influencer approach
        a.get("/influencers/approaches/options")
        inf = (t.idea["budget"].get("influencers") or [None])[0]
        if inf:
            r = a.j(
                a.post(
                    "/influencers/approaches",
                    {
                        "influencer_id": inf,
                        "approach": "collab",
                        "pitch": "Probar el producto a tu estilo y compartirlo con tu comunidad",
                    },
                )
            )
            if r.get("decision") == "counter":
                a.post(f"/influencers/approaches/{r['id']}/accept")
            a.get("/influencers/deals")
        # checkpoint 1
        cps = {c["id"]: c for c in a.j(a.get("/checkpoints"))}
        cp1 = cps["cp1"]["deliverables"]
        a.post(
            "/submissions",
            {
                "checkpoint_id": "cp1",
                "deliverables": {d["key"]: f"{d['key']}: {t.idea['canvas']['icp']}" for d in cp1},
                "evidence": [{"type": "form", "id": "1"}],
            },
        )
        a.get("/timeline")

    def launch(self, t: Team, window: int, ally: str | None = None) -> None:
        a: Actor = t.actor
        w = a.j(a.get("/launches/window"))
        self.rec.check(
            "window-open",
            w["open"] and w["window_no"] == window and w["can_launch"],
            f"{t.id} window {window}: {w}",
            "GET /launches/window",
        )
        n = 4 if (window == 2 and t.id == self.race_team) else 1  # the same launch, n at once
        with cf.ThreadPoolExecutor(max_workers=n) as ex:
            rs = list(ex.map(lambda _: a.post("/launches", t.budget(window, ally), expect=(201, 409)), range(n)))  # fmt: skip
        if n > 1:
            codes = sorted(x.status_code for x in rs)
            self.rec.check("race-launch-once", codes.count(201) == 1, f"{t.id}: {codes}", f"{n} x POST /launches at once")  # fmt: skip
        r = next((x for x in rs if x.status_code == 201), rs[0])
        if r.status_code == 409:
            self.rec.note(f"{t.id} launch {window}: 409 {a.j(r).get('detail')}")
            return
        body = a.j(r)
        t.launches.append(body)
        tr = body["traction"]
        self.rec.check(
            "launch-numbers", body["launch_no"] == window, f"{t.id}: {body['launch_no']}"
        )
        self.rec.check(
            "launch-buyers<=reach", 0 <= tr["buyers"] <= tr["reach"], f"{t.id}: {tr['buyers']}"
        )
        # a second launch in the same window is refused (issue #62)
        again = a.post("/launches", t.budget(window), expect=(409,))
        self.rec.check("one-launch-per-window", again.status_code == 409)
        price = float(t.idea["canvas"]["price_usd"])
        self.rec.check(
            "launch-revenue-is-buyers-x-price",
            abs(tr["revenue_usd"] - tr["buyers"] * price) < 0.02,
            f"{t.id} launch {window}: revenue {tr['revenue_usd']} vs {tr['buyers']} x {price}",
            "POST /launches",
        )
        cash = a.j(a.get("/cash"))
        spent = round(
            -sum(
                e["amount_usd"]
                for e in cash["entries"]
                if e["amount_usd"] < 0 and f"Lanzamiento {window}:" in (e["reason"] or "")
            ),
            2,
        )
        self.rec.check(
            "launch-spend-booked-in-cash",
            abs(spent - body["budget_usd"]) < 0.02,
            f"{t.id} launch {window}: ledger {spent} vs budget_usd {body['budget_usd']}",
            "GET /cash after POST /launches",
        )
        # cash ledger adds up
        total = round(sum(e["amount_usd"] for e in cash["entries"]), 2)
        self.rec.check(
            "cash-ledger-sums",
            abs(total - cash["balance_usd"]) < 0.02 and cash["balance_usd"] >= 0,
            f"{t.id}: entries {total} vs balance {cash['balance_usd']}",
            "GET /cash",
        )

    def resolve_cases(self, t: Team) -> None:
        a: Actor = t.actor
        cases = a.j(a.get("/cases")) or []
        n = len(t.launches)
        for c in cases:
            if c["status"] != "open" or c["id"] in t.instance_ids:
                continue
            answers = {
                q["key"]: f"Lo pensamos con los datos del lanzamiento {n}." for q in c["questions"]
            }
            hints = (c.get("options_hint") or ["Seguir igual", "Cambiar algo"])[:3]
            opts = [{"label": h, "pros": "Rápido", "cons": "Riesgo"} for h in hints]
            if len(opts) < 2:
                opts.append({"label": "No hacer nada", "pros": "", "cons": ""})
            r = a.post(
                f"/cases/{c['id']}/resolution",
                {
                    "diagnosis": f"En el lanzamiento {n} vimos {c['title']}; lo atribuimos a "
                    f"{TOPIC[t.vertical]} y al precio.",
                    "answers": answers,
                    "evidence": [{"type": "launch", "id": str(n)}],
                    "options": opts,
                    "chosen": opts[0]["label"],
                    "rationale": f"Elegimos {opts[0]['label']} porque el lanzamiento {n} lo muestra.",
                },
                expect=(201, 409),
            )
            if r.status_code == 201:
                t.instance_ids.append(c["id"])
                t.resolutions.append(a.j(r)["id"])
            else:
                self.rec.note(f"{t.id} case {c['case_id']}: {r.status_code} {a.j(r)}")
        if cases and t.instance_ids:
            c0 = a.j(a.get("/cases"))
            self.rec.check(
                "team-sees-no-rulings-yet",
                all(not (x.get("resolution") or {}).get("rulings") for x in c0),
                "a team saw a ruling before the event ended",
                "GET /cases as team during the night",
            )

    def retro(self, t: Team, n: int) -> None:
        a: Actor = t.actor
        tr = t.launches[n - 1]["traction"] if len(t.launches) >= n else {}
        a.post(
            "/retros",
            {
                "launch_no": n,
                "expected": "Esperábamos más compradores.",
                "happened": f"Compraron {tr.get('buyers', 0)} con CAC {tr.get('cac', 0)}.",
                "change": "Ajustamos precio y canal.",
            },
        )

    def p1_launch(self, t: Team) -> None:
        if t.tier == "ghost":
            a: Actor = t.actor
            r = a.post("/launches", {"instagram_usd": 100}, expect=(409,))
            self.rec.check("ghost-cannot-launch", r.status_code == 409, r.text[:120])
            return
        self.launch(t, 1)
        self.resolve_cases(t)
        self.retro(t, 1)
        steps = {s["id"]: s["status"] for s in t.actor.j(t.actor.get("/journey"))["steps"]}
        self.rec.check(
            "journey-after-launch-1",
            steps["launch"] == "done" and steps["cash"] == "done" and steps["pitch"] == "current",
            f"{t.id}: {steps}",
        )

    def p1_social(self, t: Team) -> None:
        """Teams react to other teams' posts."""
        a: Actor = t.actor
        feed = a.j(a.get("/feed")) or []
        others = [p for p in feed if p.get("team", {}).get("id", p.get("team_id")) != t.id]
        for p in t.rng.sample(others, min(2, len(others))):
            a.post(f"/posts/{p['id']}/reactions", {"sticker": "me-encanta"}, expect=(200, 201))
        if t.post_id:
            r = a.post(f"/posts/{t.post_id}/reactions", {"sticker": "me-encanta"}, expect=(403,))
            self.rec.check("no-self-reaction", r.status_code == 403)

    def phase1(self) -> None:
        self.rec.phase = "P1"
        print("P1  window 1: Lab, encuestas, interviews, social, launch 1, cases")
        self.each_team(self.p1_team)
        self.each_team(self.p1_launch)
        self.each_team(self.p1_social)
        org = self.staff["org"]
        # alliance between the two teams with the best-fit budgets that have an event
        playing = [t for t in self.teams if t.tier != "ghost" and t.idea["budget"].get("events")]
        if len(playing) >= 2:
            x, y = playing[0], playing[1]
            r = org.post("/organizer/alliances", {"team_a": x.id, "team_b": y.id})
            if r.status_code == 201:
                x.ally, y.ally = y.id, x.id
                self.rec.check(
                    "alliance-visible", x.actor.j(x.actor.get("/alliance"))["ally"]["id"] == y.id
                )
        # survey cap: the 4th new encuesta in a window is refused
        t0 = next(t for t in self.teams if t.tier != "ghost")
        for i in range(3):
            t0.actor.post(
                "/surveys",
                {
                    "wording": f"Pregunta extra {i} de {t0.marker}",
                    "answer_mode": "single",
                    "options": [f"Opción {i}a", f"Opción {i}b"],
                },
                expect=(201, 409),
            )
        r = t0.actor.post(
            "/surveys",
            {"wording": "Una más de la cuenta", "answer_mode": "single", "options": ["Sí", "No"]},
            expect=(409,),
        )
        self.rec.check("survey-cap-enforced", r.status_code == 409, r.text[:150])
        self.isolation_sweep()
        self.snapshot()

    # ---- P2, P3 ----

    def pivot(self, t: Team, window: int) -> None:
        a: Actor = t.actor
        price = float(t.idea["canvas"]["price_usd"])
        if t.tier == "bad":
            new = {
                "price_usd": max(3, round(price * 0.4)),
                "icp": t.idea["canvas"]["icp"] + " Foco AMBA.",
            }
            kind, summary = "pivot", "Bajamos el precio y acotamos el ICP"
        elif t.tier == "mid":
            new = {"price_usd": round(price * 0.9, 2)}
            kind, summary = "price", "Ajustamos el precio un 10%"
        else:
            new = {}
            kind, summary = "other", "Seguimos con el mismo rumbo: el lanzamiento anterior funcionó"
        if new:
            a.post(
                "/form", {"fields": new, "rationale": f"{summary} tras el lanzamiento {window - 1}"}
            )
            t.idea = {**t.idea, "canvas": {**t.idea["canvas"], **new}}
        a.post(
            "/decisions",
            {
                "kind": kind,
                "summary": summary,
                "rationale": f"El lanzamiento {window - 1} dio {t.launches[-1]['traction']['buyers']} compras.",
                "evidence": [{"type": "launch", "id": str(window - 1)}],
                "author": "team",
            },
        )
        a.get("/decisions")

    def p2_team(self, t: Team) -> None:
        a: Actor = t.actor
        if t.tier == "ghost":
            return
        w = a.j(a.get("/launches/window"))
        self.rec.check(
            "window-2-reopens", w["window_no"] == 2 and not w["launched_in_window"], str(w)
        )
        a.get("/launches")
        self.rec.check("data-survives-restart", len(a.j(a.get("/launches"))) == 1, t.id)
        self.pivot(t, 2)
        topic = TOPIC[t.vertical]
        a.post(
            "/surveys",
            {
                "wording": f"¿Qué te frena para {topic}?",
                "answer_mode": "multiple",
                "options": ["El precio", "No sé por dónde empezar", "No tengo tiempo"],
            },
            expect=(201,),
        )
        a.post(
            "/interviews",
            {"profile": {"icp": True}, "question_id": "hyp_recommend"},
            expect=(201, 422),
        )
        inf = (t.idea["budget"].get("influencers") or [None])[0]
        if inf:
            a.post(
                "/influencers/approaches",
                {
                    "influencer_id": inf,
                    "approach": "paid_post",
                    "pitch": "Un post para tu comunidad",
                },
                expect=(201, 200, 409),
            )
        if t.id == self.race_team:
            self.race_surveys(t)
        self.launch(t, 2, ally=t.ally)
        self.resolve_cases(t)
        self.retro(t, 2)
        a.post(
            "/posts",
            {
                "kind": "video",
                "url": f"https://social.example/{t.id}/2",
                "caption": "Segundo lanzamiento",
            },
        )
        cps = {c["id"]: c for c in a.j(a.get("/checkpoints"))}
        a.post(
            "/submissions",
            {
                "checkpoint_id": "cp2",
                "deliverables": {
                    d["key"]: f"{d['key']}: aprendimos del lanzamiento 1"
                    for d in cps["cp2"]["deliverables"]
                },
                "evidence": [{"type": "launch", "id": "1"}],
            },
        )

    def race_surveys(self, t: Team) -> None:
        """The same encuesta four times at once: one row, nobody gets a 5xx."""
        a: Actor = t.actor
        poll = {
            "wording": "¿Carrera de encuestas?",
            "answer_mode": "single",
            "options": ["Sí", "No"],
        }
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            got = list(ex.map(lambda _: a.post("/surveys", poll, expect=(200, 201, 409)).status_code, range(4)))  # fmt: skip
        self.rec.check("race-survey-once", got.count(201) <= 1, f"{t.id}: {sorted(got)}", "4 x POST /surveys at once")  # fmt: skip
        rows = [s for s in a.j(a.get("/surveys")) if s["wording"] == poll["wording"]]
        self.rec.check("race-survey-one-row", len(rows) == 1, f"{len(rows)} rows for one survey")

    def hostile(self) -> None:
        """Malformed and hostile inputs: refused with a 4xx, never a 5xx, never stored half-way."""
        t = self.teams[2]
        a: Actor = t.actor
        org, j1 = self.staff["org"], self.staff["j1"]
        ok4 = tuple(range(200, 500))
        nul = "mal\x00dito"
        bodies: list[tuple[str, str, Any]] = [
            ("POST", "/form", {"fields": {"price_usd": -5}}),
            ("POST", "/form", {"fields": {"price_usd": "abc"}}),
            ("POST", "/form", {"fields": {"price_usd": 1e300}}),
            ("POST", "/form", {"fields": {"zones": "CABA"}}),
            ("POST", "/form", {"fields": {"zones": ["Narnia"]}}),
            ("POST", "/form", {"fields": {"channels": [1, 2, {"a": 1}]}}),
            ("POST", "/form", {"fields": {"name": "x" * 20000}}),
            ("POST", "/form", {"fields": {"name": nul}}),
            ("POST", "/form", {"fields": None}),
            ("POST", "/form", {}),
            ("POST", "/launches", {"instagram_usd": -1}),
            ("POST", "/launches", {"instagram_usd": "NaN"}),
            ("POST", "/launches", {"instagram_usd": 1e300}),
            ("POST", "/launches", {}),
            ("POST", "/launches", {"influencers": [{"id": "nope"}]}),
            ("POST", "/launches", {"events": [{"id": "evt-feria-caba"}, {"id": "evt-feria-caba"}]}),
            ("POST", "/launches", {"influencers": [{"id": "inf-ingles-sin-vueltas", "shared_with": nul}]}),  # fmt: skip
            ("POST", "/surveys", {"wording": nul, "answer_mode": "single", "options": ["a", "b"]}),
            ("POST", "/surveys", {"wording": "ok", "answer_mode": "single", "options": [nul, "b"]}),
            ("POST", "/surveys", {"wording": "ok", "answer_mode": "single", "options": ["a", "a"]}),
            ("POST", "/surveys", {"wording": "ok", "answer_mode": "single", "options": ["", "b"]}),
            ("POST", "/surveys", {"wording": "ok", "answer_mode": "nope", "options": ["a", "b"]}),
            ("POST", "/surveys", {"wording": "😀" * 100, "answer_mode": "single", "options": ["😀", "🙂"]}),  # fmt: skip
            ("POST", "/surveys", {"question_kind": "x", "wording": "q", "target": nul}),
            ("POST", "/interviews", {"profile": {"zone": nul}, "question_id": "past_paid"}),
            ("POST", "/interviews", {"profile": {"age_min": 90, "age_max": 10}, "question_id": "past_paid"}),  # fmt: skip
            ("POST", "/interviews", {"profile": {}, "question_id": nul}),
            ("POST", "/posts", {"kind": "reel", "url": "https://a b", "caption": "x"}),
            ("POST", "/posts", {"kind": "reel", "url": "javascript:alert(1)", "caption": "x"}),
            ("POST", "/posts", {"kind": "reel", "url": "https://ok.example/" + nul, "caption": "x"}),
            ("POST", "/posts", {"kind": "reel", "url": "https://ok.example/x", "caption": nul}),
            ("POST", "/decisions", {"kind": "other", "summary": nul, "rationale": "valid text"}),
            ("POST", "/decisions", {"kind": "other", "summary": "ok ok", "rationale": "valid text", "supersedes": nul}),  # fmt: skip
            ("POST", "/decisions", {"kind": "other", "summary": "ok ok", "rationale": "valid text", "supersedes": "not-a-uuid"}),  # fmt: skip
            ("POST", "/hypotheses", {"statement": nul + " largo"}),
            ("POST", "/retros", {"launch_no": 9, "expected": "aaa", "happened": "bbb", "change": "ccc"}),  # fmt: skip
            ("POST", "/retros", {"launch_no": 1, "expected": nul, "happened": "bbb", "change": "ccc"}),  # fmt: skip
            ("POST", "/workspace", {"name": nul}),
            ("POST", "/workspace/deck", None),
            ("POST", "/gallery/pitch", {"pitch_line": nul, "video_url": "https://v.example/x"}),
            ("POST", "/gallery/pitch", {"pitch_line": "ok", "video_url": "http://insecure.example"}),
            ("POST", "/influencers/approaches", {"influencer_id": "inf-ingles-sin-vueltas", "approach": "collab", "pitch": nul}),  # fmt: skip
            ("POST", "/influencers/approaches/99999999/accept", None),
            ("POST", "/influencers/approaches/notanumber/accept", None),
            ("POST", "/cases/not-a-uuid/resolution", {"diagnosis": "x" * 12, "options": [{"label": "aa"}, {"label": "bb"}], "chosen": "aa", "rationale": "y" * 12}),  # fmt: skip
            ("POST", "/hypotheses/not-a-uuid/status", {"status": "open", "note": "nnn"}),
            ("POST", "/hypotheses/bet", {"hypothesis_id": "not-a-uuid"}),
            ("POST", "/posts/not-a-uuid/withdraw", None),
            ("POST", "/posts/not-a-uuid/reactions", {"sticker": "me-encanta"}),
            ("DELETE", "/posts/not-a-uuid/reactions/me-encanta", None),
            ("POST", "/gallery/items/post:not-a-uuid/reactions", {"reaction": "gran-pitch"}),
            ("POST", "/gallery/items/%00/reactions", {"reaction": "gran-pitch"}),
            ("GET", "/gallery/teams/%00/deck", None),
            ("GET", "/jury/teams/team-%00/company", None),
        ]  # fmt: skip
        for method, path, body in bodies:
            a.call(method, path, json=body, expect=ok4)
        staff = [
            (org, "POST", "/organizer/messages/not-a-uuid/withdraw", None),
            (org, "POST", "/organizer/market/events/999999/withdraw", None),
            (org, "POST", "/organizer/alliances/999999/dissolve", {"reason": "nada"}),
            (org, "POST", "/organizer/alliances", {"team_a": "team-1", "team_b": "team-1"}),
            (org, "POST", "/organizer/alliances", {"team_a": "team-1", "team_b": nul}),
            (org, "POST", "/staff/messages", {"body": nul + "x", "level": "info"}),
            (org, "POST", "/staff/messages", {"body": "hola", "level": "info", "targets": ["nope"]}),
            (org, "POST", "/staff/messages", {"body": "hola", "level": "info", "link": "/equipo/x"}),
            (org, "POST", "/organizer/market/events", {"kind": "budget_shift", "params": {"factor": 99}, "headline_es": "uno"}),  # fmt: skip
            (org, "POST", "/organizer/market/events", {"kind": "budget_shift", "params": {"factor": 0.9}, "headline_es": nul}),  # fmt: skip
            (org, "POST", "/organizer/teams/team-1/journey/unlock", {"step": "nope", "reason": "x"}),
            (org, "POST", "/organizer/teams/team-%00/journey/unlock", {"step": "*", "reason": "x"}),
            (org, "POST", "/organizer/teams/team-1/vertical", {"vertical_id": "zzz"}),
            (org, "POST", "/organizer/tiebreaks", None),
            (org, "POST", "/organizer/tiebreaks", {"teams": ["a"], "winner": "a", "reason": "x"}),
            (org, "POST", "/organizer/tiebreaks", {"teams": ["team-1", nul], "winner": "team-1", "reason": "x"}),  # fmt: skip
            (org, "POST", "/organizer/market/query", {"filters": {"zone": nul}}),
            (j1, "PUT", "/jury/teams/team-1/scores/icp", {"score": 6}),
            (j1, "PUT", "/jury/teams/team-1/scores/icp", {"score": 3, "note": nul}),
            (j1, "PUT", "/jury/teams/team-1/scores/nope", {"score": 3}),
            (j1, "PUT", "/jury/teams/nope/scores/icp", {"score": 3}),
            (j1, "POST", "/jury/case-resolutions/not-a-uuid/ruling", {"verdict": "approved"}),
            (j1, "GET", "/jury/case-resolutions/not-a-uuid/assessment", None),
            (j1, "POST", "/jury/submissions/not-a-uuid/ruling", {"verdict": "approved"}),
            (j1, "GET", "/jury/teams/team-1/evidence?criterion=%00", None),
            (j1, "POST", "/jury/teams/nope/ask", {"question": "hola"}),
        ]  # fmt: skip
        for who, method, path, body in staff:
            who.call(method, path, json=body, expect=ok4)
        self.rec.note(f"hostile inputs: {len(bodies) + len(staff)} requests, none may answer 5xx")

    def phase2(self) -> None:
        self.rec.phase = "P2"
        print("P2  window 2: pivots, alliance, shared buy, launch 2")
        self.each_team(self.p2_team)
        self.snapshot()

    def p3_team(self, t: Team) -> None:
        a: Actor = t.actor
        if t.tier == "ghost":
            r = a.post("/launches", {"instagram_usd": 100}, expect=(409,))
            self.rec.check("ghost-still-cannot-launch", r.status_code == 409)
            return
        w = a.j(a.get("/launches/window"))
        self.rec.check("window-3", w["window_no"] == 3, str(w))
        self.pivot(t, 3)
        self.launch(t, 3)
        self.resolve_cases(t)
        self.retro(t, 3)
        r = a.post("/launches", t.budget(3), expect=(409,))
        self.rec.check("max-launches", r.status_code == 409)
        cps = {c["id"]: c for c in a.j(a.get("/checkpoints"))}
        a.post(
            "/submissions",
            {
                "checkpoint_id": "cp3",
                "deliverables": {
                    d["key"]: f"{d['key']}: seguimos" for d in cps["cp3"]["deliverables"]
                },
                "evidence": [{"type": "launch", "id": "2"}],
            },
        )

    def phase3(self) -> None:
        self.rec.phase = "P3"
        print("P3  window 3: diario, launch 3")
        org = self.staff["org"]
        r = org.post(
            "/organizer/market/events",
            {
                "kind": "budget_shift",
                "params": {"factor": 0.9},
                "headline_es": "El presupuesto de las familias se achica un 10%",
                "body_es": "Diario de la noche.",
            },
        )
        self.rec.check("diario-published", r.status_code == 201)
        self.rec.check("diario-listed", len(org.j(org.get("/organizer/market/events")) or []) == 1)
        self.each_team(self.p3_team)
        self.snapshot()

    # ---- P4: jury, staff, gallery ----

    def sse_listen(self, who: str, actor: Actor, stop: threading.Event) -> None:
        def run() -> None:
            try:
                with httpx.Client(base_url=self.base, timeout=httpx.Timeout(60, connect=10)) as c:
                    with c.stream(
                        "GET",
                        "/messages/stream",
                        headers={"Authorization": f"Bearer {actor.token}"},
                    ) as r:
                        self.rec.check(
                            "sse-connects", r.status_code == 200, f"{who}: {r.status_code}"
                        )
                        event = ""
                        for line in r.iter_lines():
                            if stop.is_set():
                                return
                            if line.startswith("event:"):
                                event = line.split(":", 1)[1].strip()
                            elif line.startswith("data:") and event == "message":
                                self.sse[who].append(json.loads(line.split(":", 1)[1]))
            except Exception as e:  # closed by the main thread at the end
                if not stop.is_set():
                    self.rec.fail("sse-stream", f"{who}: {e!r}")

        threading.Thread(target=run, daemon=True).start()

    def staff_messages(self) -> None:
        org, mentor = self.staff["org"], self.staff["mentor"]
        t1, t2 = self.teams[0], self.teams[1]
        stop = threading.Event()
        for who, actor in (("team1", t1.actor), ("team2", t2.actor), ("org", org)):
            self.sse[who] = []
            self.sse_listen(who, actor, stop)
        time.sleep(2.5)  # the streams are connected before anything is sent
        info = org.post(
            "/staff/messages", {"body": "Quedan 30 minutos para los pitches.", "level": "info"}
        )
        urgent = mentor.post(
            "/staff/messages",
            {"body": "Pasá por la mesa de mentores ahora.", "level": "urgent", "targets": [t1.id]},
        )
        deadline = time.time() + 12
        want = {"team1": 2, "team2": 1, "org": 2}
        while time.time() < deadline and any(len(self.sse[k]) < n for k, n in want.items()):
            time.sleep(0.5)
        ids = {k: {m["id"] for m in v} for k, v in self.sse.items()}
        i, u = info.json().get("id"), urgent.json().get("id")
        self.rec.check("sse-team1-gets-info-and-urgent", {i, u} <= ids["team1"], str(ids["team1"]))
        self.rec.check("sse-team2-gets-only-info", ids["team2"] == {i}, str(ids["team2"]))
        self.rec.check("sse-organizer-gets-both", {i, u} <= ids["org"], str(ids["org"]))
        levels = {m["id"]: m["level"] for m in self.sse["team1"]}
        self.rec.check("sse-urgent-level", levels.get(u) == "urgent", str(levels))
        team_view = t2.actor.j(t2.actor.get("/messages"))
        self.rec.check(
            "team2-messages-list",
            i in [m["id"] for m in team_view] and u not in [m["id"] for m in team_view],
            str(team_view),
        )
        self.rec.check(
            "team-never-sees-targets",
            all("targets" not in m and "sent_by" not in m for m in team_view),
            str(team_view),
        )
        wd = org.post(f"/organizer/messages/{i}/withdraw")
        self.rec.check("withdraw-ok", wd.status_code == 200)
        self.rec.check(
            "withdrawn-hidden-from-team",
            all(m["id"] != i for m in t2.actor.j(t2.actor.get("/messages"))),
        )
        staff_view = {m["id"]: m for m in org.j(org.get("/messages"))}
        self.rec.check("withdrawn-kept-for-staff", staff_view[i]["withdrawn_at"] is not None)
        stop.set()

    def unlock_step(self) -> None:
        org = self.staff["org"]
        ghost = self.teams[-1]
        a: Actor = ghost.actor
        before = {s["id"]: s for s in a.j(a.get("/journey"))["steps"]}
        self.rec.check("ghost-pitch-locked", before["pitch"]["status"] == "locked", str(before))
        r = org.post(
            f"/organizer/teams/{ghost.id}/journey/unlock",
            {"step": "pitch", "reason": "Llegaron tarde; que puedan subir el pitch"},
        )
        after = {s["id"]: s for s in a.j(a.get("/journey"))["steps"]}
        self.rec.check(
            "unlock-opens-step",
            r.status_code == 201
            and after["pitch"]["status"] == "current"
            and after["pitch"]["override"] is True,
            str(after["pitch"]),
        )
        self.rec.check(
            "unlock-leaves-others-locked",
            after["lab"]["status"] == "locked" and after["launch"]["status"] == "locked",
            str(after),
        )
        log = org.j(org.get(f"/organizer/teams/{ghost.id}/journey"))
        self.rec.check(
            "unlock-logged", len(log["unlocks"]) == 1 and log["unlocks"][0]["step"] == "pitch"
        )
        a.post(
            "/gallery/pitch",
            {
                "pitch_line": "Llegamos tarde pero llegamos",
                "video_url": "https://video.example/ghost",
            },
        )

    def pitch(self, t: Team) -> None:
        a: Actor = t.actor
        if t.tier == "ghost":
            return
        has_deck = t.n % 4 != 0  # most teams upload a deck, some only paste a video
        if has_deck:
            a.call(
                "POST", "/workspace/deck", content=PDF, headers={"Content-Type": "application/pdf"}
            )
            t.deck = True
        a.post(
            "/gallery/pitch",
            {
                "pitch_line": f"{t.marker}: {TOPIC[t.vertical]} sin vueltas",
                "video_url": f"https://video.example/{t.id}" if (t.n % 2 or not has_deck) else None,
            },
        )
        pitch = a.j(a.get("/gallery/pitch"))
        self.rec.check("pitch-published", pitch["published"] is True, str(pitch))

    def gallery_flow(self) -> None:
        org = self.staff["org"]
        t = self.teams[2]
        r = t.actor.get("/gallery", expect=(403,))
        self.rec.check("gallery-closed-for-teams", r.status_code == 403, r.text[:100])
        self.rec.check(
            "gallery-closed-status",
            t.actor.j(t.actor.get("/gallery/status"))["can_view"] is False,
        )
        self.rec.check(
            "gallery-open-for-staff", self.staff["j1"].get("/gallery").status_code == 200
        )
        with self.admin() as c:
            denied = c.execute(
                "select count(*) from audit_event where kind ilike %s", ("%gallery%",)
            ).fetchone()
        self.rec.check("gallery-denial-logged", bool(denied and denied[0] >= 1), str(denied))
        org.post("/organizer/gallery", {"open": True})

        def browse(tm: Team) -> None:
            a: Actor = tm.actor
            g = a.j(a.get("/gallery"))
            others = [
                it for team in g["teams"] if team["team"]["id"] != tm.id for it in team["items"]
            ]
            self.rec.check("gallery-lists-items", len(others) > 0, f"{tm.id}: {g.keys()}")
            for it in tm.rng.sample(others, min(3, len(others))):
                if it["kind"] == "pitch":
                    continue
                a.post(f"/gallery/items/{it['key']}/reactions", {"reaction": "gran-pitch"})
            pitches = [it for it in others if it["kind"] == "pitch"]
            if pitches:  # a team can react to another team's pitch, not only to its posts
                key = pitches[tm.n % len(pitches)]["key"]
                r = a.post(
                    f"/gallery/items/{key}/reactions", {"reaction": "gran-pitch"}, expect=(200, 404)
                )
                self.rec.check(
                    "team-can-react-to-pitch",
                    r.status_code == 200,
                    f"{tm.id} -> {key}: {r.status_code} {r.text[:80]}",
                    f"POST /gallery/items/{key}/reactions as {tm.id} (Galería open)",
                )
            own = [it for team in g["teams"] if team["team"]["id"] == tm.id for it in team["items"]]
            if own:
                r = a.post(
                    f"/gallery/items/{own[0]['key']}/reactions",
                    {"reaction": "gran-pitch"},
                    expect=(403,),
                )
                self.rec.check("gallery-no-self-reaction", r.status_code == 403)
            posts = [it for it in others if it["kind"] != "pitch"]
            if posts:
                a.call("DELETE", f"/gallery/items/{posts[0]['key']}/reactions/gran-pitch")

        self.each_team(browse)
        g = self.staff["j1"].j(self.staff["j1"].get("/gallery"))
        total = sum(sum(it["reactions"].values()) for team in g["teams"] for it in team["items"])
        self.rec.check("gallery-reactions-counted", total > 0, str(total))

    def jury(self) -> None:
        j1, j2, org, mentor = (self.staff[k] for k in ("j1", "j2", "org", "mentor"))
        rubric = j1.j(j1.get("/jury/rubric"))
        self.weights = {k: float(v) for k, v in rubric["weights"].items()}
        self.rec.check("rubric-criteria", set(self.weights) == set(CRITERIA), str(self.weights))
        companies: dict[str, Any] = {}
        for t in self.teams:
            companies[t.id] = j1.j(j1.get(f"/jury/teams/{t.id}/company"))
            j1.get(f"/jury/teams/{t.id}/timeline")
            for crit in CRITERIA[:3]:
                j1.get(f"/jury/teams/{t.id}/evidence?criterion={crit}")
            j1.get(f"/jury/teams/{t.id}/surveys")
            j1.get(f"/jury/teams/{t.id}/posts")
            j1.get(f"/jury/teams/{t.id}/decisions")
            j1.get(f"/jury/teams/{t.id}/achievements")
        j1.get("/jury/teams")
        # AI suggestions: visible to jurors, never to teams, and they move no score
        shown = 0
        total = 0
        for t in self.teams:
            for rid in t.resolutions:
                total += 1
                got = j1.j(j1.get(f"/jury/case-resolutions/{rid}/assessment"))
                shown += 1 if got and got.get("strengths") else 0
        self.rec.check(
            "ai-assessments-visible-to-jurors",
            total == 0 or shown >= total * 0.9,
            f"{shown}/{total}",
        )
        if total:
            rid = next(r for t in self.teams for r in t.resolutions)
            tm = self.teams[0]
            r = tm.actor.get(f"/jury/case-resolutions/{rid}/assessment", expect=(403,))
            self.rec.check("ai-assessment-hidden-from-teams", r.status_code == 403)
        subs = j1.j(j1.get(f"/jury/teams/{self.teams[0].id}/submissions")) or []
        self.rec.check(
            "submissions-carry-assessment", all(s.get("assessment") for s in subs), str(subs)[:300]
        )
        r = mentor.get(f"/jury/teams/{self.teams[0].id}/submissions", expect=(403,))
        self.rec.check("mentor-cannot-read-juror-submissions", r.status_code == 403)
        before = org.j(org.get("/organizer/scores"))
        for t in self.teams[:3]:
            for s in subs[:1] if t is self.teams[0] else []:
                j1.post(
                    f"/jury/submissions/{s['id']}/ruling", {"verdict": "approved", "comment": "ok"}
                )
            for rid in t.resolutions[:2]:
                j1.post(
                    f"/jury/case-resolutions/{rid}/ruling",
                    {"verdict": "approved", "comment": "Bien razonado"},
                )
        after = org.j(org.get("/organizer/scores"))
        self.rec.check(
            "rulings-move-no-score", before["teams"] == after["teams"], "rulings changed the board"
        )
        # brief and one streamed question
        brief = j1.get(f"/jury/teams/{self.teams[0].id}/brief")
        self.rec.check("brief-served", brief.status_code == 200, brief.text[:150])
        j1.get(f"/jury/teams/{self.teams[0].id}/thread")
        ev = self.stream(j1, f"/jury/teams/{self.teams[0].id}/ask", "¿Qué decisiones tomaron?")
        self.rec.check(
            "jury-ask-streams", ev["status"] == 200 and "event:" in ev["raw"], ev["raw"][:200]
        )
        self.check_sse("jury-ask", ev)
        # juror scores, from what the jury read
        self.score_everyone(companies)
        # a mentor cannot score; a team cannot read scores
        r = mentor.call(
            "PUT", f"/jury/teams/{self.teams[0].id}/scores/icp", json={"score": 5}, expect=(403,)
        )
        self.rec.check("mentor-cannot-score", r.status_code == 403)
        r = self.teams[0].actor.get("/organizer/scores", expect=(403,))
        self.rec.check("team-cannot-read-board", r.status_code == 403)

    def stream(self, who: Actor, path: str, question: str) -> dict[str, Any]:
        """POST a question and read the SSE answer to the end (token, tool_*, error, done)."""
        raw: list[str] = []
        events: list[tuple[str, str]] = []
        status, first_ms = 0, 0.0
        t0 = time.perf_counter()
        try:
            with who.http.stream(
                "POST",
                path,
                json={"question": question},
                headers={"Authorization": f"Bearer {who.token}"},
            ) as r:
                status = r.status_code
                event = ""
                for line in r.iter_lines():
                    raw.append(line)
                    if line.startswith("event:"):
                        event = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        events.append((event, line.split(":", 1)[1].strip()))
                        if event == "token" and not first_ms:
                            first_ms = (time.perf_counter() - t0) * 1000
        except httpx.HTTPError as e:
            self.rec.fail("request-error", f"{who.label} POST {path}: {e!r}")
        ms = (time.perf_counter() - t0) * 1000
        self.rec.timing(endpoint("POST", path) + " (SSE)", status, ms)
        if first_ms:
            self.rec.timing(endpoint("POST", path) + " (SSE first token)", status, first_ms)
        if status >= 500:
            self.rec.fail("no-5xx", f"{status} on POST {path}")
        text = "".join(_sse_text(d) for e, d in events if e == "token")
        return {"status": status, "events": events, "text": text, "ms": ms, "raw": "\n".join(raw)}

    def check_sse(self, name: str, ev: dict[str, Any]) -> None:
        """An AI answer streamed to the end: 200, tokens, no error event, a final `done`."""
        kinds = [e for e, _ in ev["events"]]
        self.rec.check(
            f"{name}-sse-completes",
            ev["status"] == 200 and kinds[-1:] == ["done"] and "error" not in kinds,
            f"status {ev['status']}, events {kinds[-6:]}, {ev['raw'][-300:]}",
        )
        if not self.bedrock:
            return
        self.rec.check(f"{name}-answer-not-empty", len(ev["text"].strip()) > 20, ev["text"][:200])

    def ai_extras(self) -> None:
        """The AI features the night above does not reach: the second juror's brief and question,
        and the consultor chat (organizer and mentor). Real model only: the fake answers are canned."""
        if not self.bedrock:
            return
        j1, j2, org, mentor = (self.staff[k] for k in ("j1", "j2", "org", "mentor"))
        good = next(t for t in self.teams if t.tier == "good")
        ghost = next(t for t in self.teams if t.tier == "ghost")
        for who, team in ((j2, good), (j2, ghost)):
            r = who.get(f"/jury/teams/{team.id}/brief")
            self.rec.check("brief-served", r.status_code == 200, r.text[:150])
        ev = self.stream(j2, f"/jury/teams/{good.id}/ask", "¿Cuál fue su mejor decisión y por qué?")
        self.check_sse("jury-ask", ev)
        ev = self.stream(j1, f"/jury/teams/{ghost.id}/ask", "¿Qué hicieron durante la noche?")
        self.check_sse("jury-ask", ev)
        for who, name in ((org, "organizer"), (mentor, "mentor")):
            ev = self.stream(
                who,
                "/organizer/market/chat",
                "¿Cuántas personas de 18 a 25 años hay en el mercado y qué zonas concentran más?",
            )
            self.check_sse(f"market-chat-{name}", ev)
        for t in (good, next(t for t in self.teams if t.tier == "bad")):
            r = org.get(f"/organizer/teams/{t.id}/classification")
            self.rec.check(
                "classification-served", r.status_code == 200 and bool(org.j(r)), r.text[:150]
            )

    def score_everyone(self, companies: dict[str, Any]) -> None:
        j1, j2 = self.staff["j1"], self.staff["j2"]
        sig: dict[str, float] = {}
        buyers = {
            tid: sum(ln["traction"]["buyers"] for ln in c["launches"])
            for tid, c in companies.items()
        }
        top = max(buyers.values()) or 1
        for tid, c in companies.items():
            ltv = max([ln["traction"]["ltv_cac"] or 0 for ln in c["launches"]] or [0])
            effort = min(1.0, (len(c["retros"]) + len(c["cases"]) / 3) / 5)
            sig[tid] = 0.55 * buyers[tid] / top + 0.25 * min(1.0, ltv / 6) + 0.2 * effort
        for ji, juror in enumerate((j1, j2)):
            rng = random.Random(f"{self.args.seed}:jury:{ji}")
            for t in self.teams:
                scores = {}
                for crit in CRITERIA:
                    v = sig[t.id] + rng.uniform(-0.12, 0.12)
                    scores[crit] = max(1, min(5, round(1 + 4 * v)))
                for crit, sc in scores.items():
                    r = juror.call(
                        "PUT",
                        f"/jury/teams/{t.id}/scores/{crit}",
                        json={"score": sc, "note": f"{crit} visto en la evidencia"},
                    )
                    self.rec.check("score-saved", r.status_code == 200, r.text[:100])
                self.sheet.setdefault(juror.label, {})[t.id] = scores
        # partial sheet: a third juror line is not complete, so it must not count
        t = self.teams[3]
        before = self.staff["org"].j(self.staff["org"].get("/organizer/scores"))
        # re-score one criterion (append-only: the latest counts, the first stays in the log)
        old = self.sheet["j1"][t.id]["icp"]
        new = 5 if old != 5 else 4
        j1.call("PUT", f"/jury/teams/{t.id}/scores/icp", json={"score": new})
        self.sheet["j1"][t.id]["icp"] = new
        mine = j1.j(j1.get(f"/jury/teams/{t.id}/scores"))
        self.rec.check("rescore-latest-wins", mine["icp"]["score"] == new, str(mine["icp"]))
        with self.admin() as c:
            n = c.execute(
                "select count(*) from rubric_score where juror_id = 'juror-1' and team_id = %s"
                " and criterion = 'icp'",
                (t.id,),
            ).fetchone()
        self.rec.check("rescore-appends", bool(n and n[0] == 2), f"rows: {n}")
        after = self.staff["org"].j(self.staff["org"].get("/organizer/scores"))
        self.rec.check("board-moves-on-rescore", before != after or old == new)

    def expected_total(self, team_id: str) -> float | None:
        totals = []
        for per_team in self.sheet.values():
            s = per_team.get(team_id)
            if s and len(s) == len(CRITERIA):
                totals.append(sum(self.weights[k] * s[k] for k in CRITERIA))
        return round(sum(totals) / len(totals), 2) if totals else None

    def check_board(self) -> dict[str, Any]:
        org = self.staff["org"]
        board = org.j(org.get("/organizer/scores"))
        bad = []
        for row in board["teams"]:
            exp = self.expected_total(row["id"])
            if exp is None or row["total"] is None or abs(exp - row["total"]) > 0.011:
                bad.append(f"{row['id']}: board {row['total']} vs sheet {exp}")
            by = row.get("by_criterion") or {}
            if (
                by
                and abs(sum(self.weights[k] * by[k] for k in CRITERIA) - (row["total"] or 0)) > 0.06
            ):
                bad.append(f"{row['id']}: by_criterion does not add up to total")
        self.rec.check("jury-total-matches-sheet", not bad, "; ".join(bad), "GET /organizer/scores")
        order = [r["id"] for r in board["teams"]]
        exp_order = sorted(order, key=lambda i: -(self.expected_total(i) or 0))
        self.rec.check(
            "board-order-by-total",
            [self.expected_total(i) for i in order] == [self.expected_total(i) for i in exp_order],
            f"{order}",
        )
        return board

    def close_and_tiebreak(self) -> None:
        org, j1 = self.staff["org"], self.staff["j1"]
        board = self.check_board()
        if not board["ties"]:  # force one so the tie-break path runs: copy a neighbour's sheet
            a, b = board["teams"][1]["id"], board["teams"][2]["id"]
            for juror in (self.staff["j1"], self.staff["j2"]):
                for crit, sc in self.sheet[juror.label][a].items():
                    juror.call("PUT", f"/jury/teams/{b}/scores/{crit}", json={"score": sc})
                self.sheet[juror.label][b] = dict(self.sheet[juror.label][a])
            self.rec.note(f"no natural tie: {b} re-scored to equal {a}")
            board = self.check_board()
        r = org.post("/organizer/scores/close")
        self.rec.check("scoring-closed", r.status_code == 200)
        r = j1.call(
            "PUT", f"/jury/teams/{self.teams[0].id}/scores/icp", json={"score": 3}, expect=(409,)
        )
        self.rec.check("closed-board-refuses-scores", r.status_code == 409, r.text[:100])
        a, b, _ = board["ties"][0]
        far = next(r["id"] for r in reversed(board["teams"]) if r["id"] not in (a, b))
        nope = org.post(
            "/organizer/tiebreaks",
            {"teams": [a, far], "winner": a, "reason": "No están empatados"},
            expect=(409,),
        )
        if far in {x for tie in board["ties"] for x in tie[:2]}:
            self.rec.note("tie-break negative case skipped: the far team is tied too")
        else:
            self.rec.check(
                "tiebreak-refused-when-not-tied", nope.status_code == 409, nope.text[:150]
            )
        r = org.post(
            "/organizer/tiebreaks",
            {"teams": [a, b], "winner": b, "reason": "Mejor evidencia de validación en el pitch"},
        )
        self.rec.check("tiebreak-recorded", r.status_code == 201, r.text[:150])
        after = org.j(org.get("/organizer/scores"))
        self.rec.check(
            "tiebreak-in-board", bool(after["tie_details"]), str(after.get("tie_details"))[:200]
        )
        self.final["board"] = after
        self.final["tie"] = (a, b, b)
        tb = org.j(org.get("/organizer/tiebreaks"))
        self.rec.check("tiebreak-listed", len(tb) == 1, str(tb)[:200])
        # slide sorpresa for every team with decisions
        ok = 0
        for t in self.teams:
            r = org.get(f"/organizer/teams/{t.id}/surprise-slide", expect=(200, 404))
            if t.tier == "ghost":
                self.rec.check("ghost-has-no-slide", r.status_code == 404)
            else:
                ok += r.status_code == 200
                again = org.get(f"/organizer/teams/{t.id}/surprise-slide")
                self.rec.check("slide-deterministic", r.json() == again.json(), t.id)
        self.rec.check("slides-for-playing-teams", ok == len(self.teams) - 1, f"{ok}")

    def phase4(self) -> None:
        self.rec.phase = "P4"
        print("P4  pitches: gallery, jury, staff messages, unlock, close, tie-break, slide")
        self.hostile()
        self.each_team(self.pitch)
        self.staff_messages()
        self.unlock_step()
        self.gallery_flow()
        self.jury()
        self.ai_extras()
        self.close_and_tiebreak()
        self.isolation_sweep()
        self.snapshot()

    def phase5(self) -> None:
        self.rec.phase = "P5"
        print("P5  event over: rulings visible to teams")
        seen = []
        for t in self.teams[:3]:
            cases = t.actor.j(t.actor.get("/cases")) or []
            seen += [c for c in cases if (c.get("resolution") or {}).get("rulings")]
        self.rec.check("rulings-visible-after-event", len(seen) > 0, "no ruling reached a team")

    # ---- isolation, append-only ----

    PRIVATE_GETS = (
        "/form", "/launches", "/launches/window", "/cash", "/hypotheses", "/retros", "/workspace",
        "/surveys", "/interviews", "/decisions", "/cases", "/influencers/approaches",
        "/influencers/deals", "/timeline", "/checkpoints", "/alliance", "/journey", "/vertical",
        "/achievements", "/messages", "/gallery/status", "/feed",
    )  # fmt: skip

    def scan(self, owner: Team, path: str, value: Any, text: str) -> None:
        def walk(v: Any) -> Any:
            if isinstance(v, dict):
                for k, x in v.items():
                    if k == "team_id" and x not in (None, owner.id):
                        yield x
                    yield from walk(x)
            elif isinstance(v, list):
                for x in v:
                    yield from walk(x)

        if path not in ("/feed", "/alliance"):  # public by design: Social posts, the ally
            foreign = {x for x in walk(value)}
            self.rec.check(
                "isolation-team-id",
                not foreign,
                f"{owner.id} GET {path} shows {foreign}",
                f"GET {path}",
            )
        if path == "/feed":  # public by design: other teams' posts carry their own captions
            return
        leaked = [o.marker for o in self.teams if o is not owner and o.marker in text] + [
            o.code for o in self.teams if o is not owner and o.code in text
        ]
        self.rec.check(
            "isolation-no-foreign-data",
            not leaked,
            f"{owner.id} GET {path} contains {leaked}",
            f"GET {path}",
        )

    def isolation_sweep(self) -> None:
        print("  isolation sweep (every team, every private read)")

        def one(t: Team) -> None:
            a: Actor = t.actor
            for path in self.PRIVATE_GETS:
                r = a.get(path)
                if r.status_code == 200:
                    self.scan(t, path, a.j(r), r.text)

        self.each_team(one)
        # cross-team probes: team A against the data of team B
        a_t, b_t = self.teams[0], self.teams[1]
        a: Actor = a_t.actor
        denied = (
            f"/jury/teams/{b_t.id}/company", f"/jury/teams/{b_t.id}/timeline",
            f"/jury/teams/{b_t.id}/scores", f"/jury/teams/{b_t.id}/surveys",
            f"/jury/teams/{b_t.id}/decisions", f"/jury/teams/{b_t.id}/achievements",
            f"/jury/teams/{b_t.id}/posts", f"/jury/teams/{b_t.id}/submissions",
            f"/jury/teams/{b_t.id}/case-rulings", f"/jury/teams/{b_t.id}/deck",
            f"/organizer/teams/{b_t.id}/journey", f"/organizer/teams/{b_t.id}/surprise-slide",
            f"/organizer/teams/{b_t.id}/classification", "/organizer/scores", "/organizer/alliances",
            "/jury/rubric", "/jury/teams", "/organizer/teams", "/organizer/flags", f"/jury/teams/{b_t.id}/brief",
        )  # fmt: skip
        for path in denied:
            r = a.get(path, expect=(401, 403))
            self.rec.check(
                "team-denied-staff-routes",
                r.status_code in (401, 403),
                f"{path}: {r.status_code}",
                f"GET {path} as {a_t.id}",
            )
        # token tampering: a token for team B signed with the wrong key, and one with no signature
        import jwt

        forged = jwt.encode(
            {"sub": b_t.id, "role": "team", "team_id": b_t.id, "exp": int(time.time()) + 600},
            "x" * 40,
            "HS256",
        )
        r = a.get("/form", token=forged, expect=(401,))
        self.rec.check("forged-token-refused", r.status_code == 401)
        # team B's ids, used by team A
        b: Actor = b_t.actor
        if b_t.post_id:
            r = a.post(f"/posts/{b_t.post_id}/withdraw", expect=(403,))
            self.rec.check("cannot-withdraw-foreign-post", r.status_code == 403)
        if b_t.instance_ids:
            r = a.post(
                f"/cases/{b_t.instance_ids[0]}/resolution",
                {
                    "diagnosis": "x" * 12,
                    "options": [{"label": "aa"}, {"label": "bb"}],
                    "chosen": "aa",
                    "rationale": "y" * 12,
                },
                expect=(404,),
            )
            self.rec.check("cannot-resolve-foreign-case", r.status_code == 404, r.text[:100])
        if b_t.hypothesis_id:
            r = a.post(
                f"/hypotheses/{b_t.hypothesis_id}/status",
                {"status": "validated", "note": "mine now"},
                expect=(404,),
            )
            self.rec.check("cannot-touch-foreign-hypothesis", r.status_code == 404)
            r = a.post("/hypotheses/bet", {"hypothesis_id": b_t.hypothesis_id}, expect=(404,))
            self.rec.check("cannot-bet-on-foreign-hypothesis", r.status_code == 404)
        # a body can't change whose data it is
        n_b = len(b.j(b.get("/decisions")) or [])
        spoof = a.post(
            "/decisions",
            {
                "kind": "other",
                "summary": "spoof",
                "rationale": "spoof",
                "team_id": b_t.id,
                "author": "team",
            },
        )
        self.rec.check(
            "body-team-id-ignored",
            len(b.j(b.get("/decisions")) or []) == n_b,
            "decision landed on team B",
            "POST /decisions with team_id of another team",
        )
        self.rec.check("spoofed-decision-is-mine", spoof.status_code == 201)
        # staff-only routes refuse the wrong staff role
        m, j = self.staff["mentor"], self.staff["j1"]
        r = m.post("/organizer/scores/close", expect=(403,))
        self.rec.check("mentor-cannot-close-scoring", r.status_code == 403)
        r = j.post("/organizer/gallery", {"open": False}, expect=(403,))
        self.rec.check("juror-cannot-switch-gallery", r.status_code == 403)
        r = j.post("/organizer/alliances", {"team_a": a_t.id, "team_b": b_t.id}, expect=(403,))
        self.rec.check("juror-cannot-register-alliance", r.status_code == 403)
        # row-level security, read as the app role (what the API runs as)
        self.rls_sweep()

    def rls_sweep(self) -> None:
        t = self.teams[0]
        leaks: dict[str, int] = {}
        with self.admin() as c:
            tables = [
                r[0]
                for r in c.execute(
                    "select table_name from information_schema.columns where table_schema = 'public'"
                    " and column_name = 'team_id' order by 1"
                ).fetchall()
            ]
            for tb in tables:
                with c.transaction():
                    c.execute("set local role gtmlab_app")
                    c.execute("select set_config('app.role', 'team', true)")
                    c.execute("select set_config('app.team_id', %s, true)", (t.id,))
                    row = c.execute(
                        f'select count(*) from "{tb}" where team_id <> %s', (t.id,)
                    ).fetchone()
                    if row and row[0]:
                        leaks[tb] = row[0]
        bad = {k: v for k, v in leaks.items() if k not in PUBLIC_TABLES}
        self.rec.check(
            "rls-team-sees-only-own-rows",
            not bad,
            f"{t.id} reads other teams' rows in {bad}",
            "set role gtmlab_app; app.role=team; app.team_id=team-1; select from <table> where team_id <> 'team-1'",
        )
        if leaks:
            self.rec.note(
                f"tables where a team reads other teams' rows (expected public): {sorted(leaks)}"
            )

    def snapshot(self) -> None:
        """Hash of every row of the append-only tables, to check later that none changed."""
        snap: dict[str, set[str]] = {}
        with self.admin() as c:
            for tb in self.append_only_tables(c):
                rows = c.execute(f'select md5(t::text) from "{tb}" t').fetchall()
                snap[tb] = {r[0] for r in rows}
        self.snapshots.append(snap)

    @staticmethod
    def append_only_tables(c: psycopg.Connection[Any]) -> list[str]:
        rows = c.execute(
            "select distinct c.relname from pg_trigger t join pg_class c on c.oid = t.tgrelid"
            " join pg_proc p on p.oid = t.tgfoid where p.proname = 'forbid_change'"
            " and not t.tgisinternal order by 1"
        ).fetchall()
        return [r[0] for r in rows]

    def check_append_only(self) -> None:
        print("  append-only checks")
        with self.admin() as c:
            guarded = self.append_only_tables(c)
            self.rec.note(f"{len(guarded)} tables have the append-only trigger")
            logs = ("decision", "cash_entry", "launch", "form_version", "rubric_score", "audit_event", "case_resolution", "submission", "survey", "interview", "staff_message", "retro", "journey_unlock", "tiebreak", "gallery_entry", "post", "post_reaction", "influencer_approach", "alliance")  # fmt: skip
            existing = {
                r[0]
                for r in c.execute(
                    "select tablename from pg_tables where schemaname='public'"
                ).fetchall()
            }
            for tb in logs:
                if tb not in existing:
                    continue
                n0 = c.execute(f'select count(*) from "{tb}"').fetchone()
                if not n0 or not n0[0]:
                    continue
                for verb, sql in (
                    ("update", f'update "{tb}" set ctid = ctid'),
                    ("delete", f'delete from "{tb}"'),
                ):
                    if verb == "update":
                        col = c.execute(
                            "select column_name from information_schema.columns where"
                            " table_name = %s and table_schema = 'public' order by ordinal_position limit 1",
                            (tb,),
                        ).fetchone()
                        assert col
                        sql = f'update "{tb}" set "{col[0]}" = "{col[0]}"'
                    refused = False
                    try:
                        with c.transaction():
                            c.execute("set local role gtmlab_app")
                            c.execute("select set_config('app.role', 'organizer', true)")
                            cur = c.execute(sql)
                            if cur.rowcount:
                                raise _Rollback(cur.rowcount)
                    except _Rollback as e:
                        self.rec.fail(
                            "append-only", f"{verb} on {tb} changed {e.n} rows as the app role", sql
                        )
                        continue
                    except psycopg.Error:
                        refused = True
                    if refused:
                        self.rec.passed["append-only"] += 1
                n1 = c.execute(f'select count(*) from "{tb}"').fetchone()
                self.rec.check("append-only-count-intact", n1 == n0, f"{tb}: {n0} -> {n1}")
            now = {
                tb: {r[0] for r in c.execute(f'select md5(t::text) from "{tb}" t').fetchall()}
                for tb in guarded
            }
        for i, snap in enumerate(self.snapshots):
            for tb, hashes in snap.items():
                missing = hashes - now.get(tb, set())
                self.rec.check(
                    "append-only-rows-unchanged",
                    not missing,
                    f"{tb}: {len(missing)} rows changed or vanished since snapshot {i + 1}",
                )

    # ---- results ----

    def results(self) -> dict[str, Any]:
        org = self.staff["org"]
        board = self.final.get("board") or org.j(org.get("/organizer/scores"))
        order = [r["id"] for r in board["teams"]]
        tie = self.final.get("tie")
        if tie:  # the tie-break winner goes above the other team of the pair
            a, b, win = tie
            if a in order and b in order:
                lo, hi = sorted((order.index(a), order.index(b)))
                order[lo], order[hi] = win, (a if win == b else b)
        totals = {r["id"]: r["total"] for r in board["teams"]}
        rows = []
        for t in self.teams:
            ls = t.launches
            spend = sum(ln["traction"]["spend_usd"] for ln in ls)
            buyers = sum(ln["traction"]["buyers"] for ln in ls)
            cac = round(spend / buyers, 2) if buyers else None
            ltv = ls[-1]["traction"]["ltv_usd"] if ls else None
            rows.append(
                {
                    "team": t.id,
                    "tier": t.tier,
                    "vertical": t.vertical,
                    "idea": t.idea.get("id", "-"),
                    "launches": len(ls),
                    "buyers": buyers,
                    "cac": cac,
                    "ltv_cac": round(ltv / cac, 2) if cac and ltv else None,
                    "total": totals.get(t.id),
                    "rank": order.index(t.id) + 1,
                    "b1": ls[0]["traction"]["buyers"] if ls else 0,
                }
            )
        return {"rows": rows}

    def engine_vs_jury(self, rows: list[dict[str, Any]]) -> None:
        def mean(tier: str, key: str) -> float:
            v = [r[key] for r in rows if r["tier"] == tier and r[key] is not None]
            return sum(v) / len(v) if v else 0.0

        for key, label in (
            ("b1", "launch 1 buyers"),
            ("buyers", "total buyers"),
            ("total", "jury total"),
        ):
            g, b = mean("good", key), mean("bad", key)
            self.rec.check(
                f"strong-above-weak-{key}", g > b, f"good {g:.1f} vs bad {b:.1f} ({label})"
            )
        ranks = {t: sum(r["rank"] for r in rows if r["tier"] == t) / TIERS[t] for t in TIERS}
        self.rec.check(
            "strong-rank-better-than-weak", ranks["good"] < ranks["bad"], f"avg rank {ranks}"
        )
        ghost = next(r for r in rows if r["tier"] == "ghost")
        self.rec.check(
            "ghost-ranks-last", ghost["rank"] == len(rows), f"ghost rank {ghost['rank']}"
        )

    # ---- AI features: latency, outcome, content checks, spend ----

    def ai_report(self) -> None:
        """Read what the gateway wrapper logged, check every call, and read the spend from the
        app's own accounting (`GET /organizer/agent`, the sum of `llm_call.usd`)."""
        rows = [json.loads(ln) for ln in self.llm_log.read_text().splitlines() if ln.strip()]
        by: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by[r["role"]].append(r)
        self.ai_rows = by
        for role, calls in by.items():
            for c in calls:
                where = f"{role} (team {c['team']})"
                if not c["ok"]:
                    self.rec.check("ai-call-succeeds", False, f"{where}: {c['error']}")
                    continue
                self.rec.check("ai-call-succeeds", True)
                if not self.bedrock:
                    continue
                text = c["text"].strip()
                self.rec.check("ai-output-not-empty", bool(text), f"{where}: empty")
                self.rec.check(
                    "ai-stop-reason",
                    c["stop"] in ("end_turn", "tool_use", "stop_sequence"),
                    f"{where}: stopped with {c['stop']}",
                )
                strings = [text]
                if role in JSON_ROLES:
                    try:
                        doc = json.loads(text)
                        ok = isinstance(doc, dict) and bool(doc)
                        if role == "assessor" and ok:
                            ok = isinstance(doc.get("rationale"), str) and isinstance(
                                doc.get("injection_suspected"), bool
                            )
                            strings = _strings(doc)
                        else:
                            strings = []
                    except ValueError:
                        ok = False
                    self.rec.check("ai-structured-valid", ok, f"{where}: {text[:200]}")
                bad = [m.group(0) for s_ in strings if (m := TUTEO.search(s_))]
                self.rec.check("ai-voseo", not bad, f"{where}: tuteo {bad[:3]} in {text[:240]!r}")
                if any(VOSEO.search(s_) for s_ in strings):
                    self.voseo_seen[role] += 1
        if self.bedrock:
            for role in LLM_ROLES:
                self.rec.check(
                    f"ai-feature-exercised:{role}",
                    bool(by.get(role)),
                    f"no call to the {role} role during the night",
                )
        org = self.staff["org"]
        st = org.j(org.get("/organizer/agent")) or {}
        with self.admin() as c:
            db = {
                r[0]: (r[1], r[2])
                for r in c.execute(
                    "select role, count(*), coalesce(sum(usd), 0) from llm_call group by role"
                )
            }
        self.ai_db = db
        self.spend = st
        db_total = sum((v[1] for v in db.values()), Decimal(0))
        self.rec.check(
            "ai-spend-accounting-agrees",
            Decimal(str(st.get("spent_usd", "-1"))) == db_total,
            f"organizer/agent says {st.get('spent_usd')}, llm_call sums to {db_total}",
        )
        self.rec.check(
            "ai-not-paused",
            bool(st.get("enabled")) and not st.get("over_cap"),
            f"the agent was paused: {st}",
        )
        ok_calls = sum(1 for r in rows if r["ok"])
        self.rec.check(
            "ai-every-call-metered",
            ok_calls == sum(v[0] for v in db.values()),
            f"{ok_calls} successful gateway calls vs {sum(v[0] for v in db.values())} llm_call rows",
        )

    def limit_for(self, ep: str, p95_limit: float) -> float:
        """The p95 limit of an endpoint: the AI limit for those that wait for the real model."""
        if self.bedrock and (ep in AI_ENDPOINTS or ep.endswith("(SSE)")):
            return float(self.args.ai_p95_limit_ms)
        return p95_limit

    def timings_table(self) -> list[tuple[str, int, float, float, float]]:
        out = []
        for ep, vals in self.rec.timings.items():
            out.append((ep, len(vals), pctl(vals, 0.5), pctl(vals, 0.95), max(vals)))
        return sorted(out, key=lambda r: -r[3])

    def server_log_findings(self) -> None:
        text = self.log_path.read_text(errors="replace") if self.log_path.exists() else ""
        errors = [ln for ln in text.splitlines() if "Traceback" in ln or "Exception in ASGI" in ln]
        self.rec.check(
            "server-log-clean", not errors, f"{len(errors)} tracebacks in {self.log_path}"
        )
        refused = [ln for ln in text.splitlines() if "refusing non-local" in ln]
        self.rec.check("no-network-egress", not refused, "; ".join(refused[:3]))


class _Rollback(Exception):
    def __init__(self, n: int):
        super().__init__(n)
        self.n = n


# ---------------------------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------------------------


def render(night: Night, res: dict[str, Any], p95_limit: float, wall: float) -> str:
    rec = night.rec
    lines = [f"# Dry run 003, local ({time.strftime('%Y-%m-%d %H:%M')})", ""]
    lines += [f"Seed {night.args.seed}, {len(night.teams)} teams, wall time {wall:.0f} s.", ""]
    lines += ["## Final table", "", "| team | tier | vertical | idea | launches | buyers | CAC (USD) | LTV/CAC | jury total | rank |", "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in sorted(res["rows"], key=lambda r: r["rank"]):
        lines.append(
            f"| {r['team']} | {r['tier']} | {r['vertical']} | {r['idea']} | {r['launches']} | {r['buyers']}"
            f" | {r['cac'] if r['cac'] is not None else '-'} | {r['ltv_cac'] if r['ltv_cac'] is not None else '-'}"
            f" | {r['total'] if r['total'] is not None else '-'} | {r['rank']} |"
        )
    tie = night.final.get("tie")
    if tie:
        lines += [
            "",
            f"{tie[0]} and {tie[1]} were within the tie margin; the tie-break gave the win to {tie[2]}.",
        ]
    lines += ["", "## Response times (ms), slowest p95 first", "", "| endpoint | calls | p50 | p95 | max |", "|---|---|---|---|---|"]  # fmt: skip
    for ep, n, p50, p95, mx in night.timings_table():
        mark = " ⚠" if p95 > night.limit_for(ep, p95_limit) else ""
        lines.append(f"| `{ep}` | {n} | {p50:.0f} | {p95:.0f}{mark} | {mx:.0f} |")
    calls = sum(len(v) for v in rec.timings.values())
    five = sum(n for by in rec.statuses.values() for s, n in by.items() if s >= 500)
    lines += ["", f"{calls} calls, {five} answered 5xx.", ""]
    lines += ["## AI features (LLM gateway)", ""]
    lines += [f"Backend `{night.args.backend}`."]
    if night.bedrock:
        lines += [
            f"Models: fast `{PROD_MODEL_FAST}`, smart `{PROD_MODEL_SMART}`, region {PROD_REGION}."
            " Case wording is switched on for the run (off by default in prod).",
        ]
    lines += ["", "| feature (role) | calls | p50 ms | p95 ms | max ms | failures | USD |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for role in sorted(set(night.ai_rows) | set(LLM_ROLES)):
        calls = night.ai_rows.get(role, [])
        ms = [c["ms"] for c in calls]
        failed = sum(1 for c in calls if not c["ok"])
        usd = night.ai_db.get(role, (0, Decimal(0)))[1]
        lines.append(
            f"| {role} | {len(calls)} | {pctl(ms, 0.5):.0f} | {pctl(ms, 0.95):.0f} | {max(ms, default=0):.0f}"
            f" | {failed} | {usd:.4f} |"
        )
    allms = [c["ms"] for cs in night.ai_rows.values() for c in cs]
    total_calls = sum(len(cs) for cs in night.ai_rows.values())
    lines += [
        f"| **all** | {total_calls} | {pctl(allms, 0.5):.0f} | {pctl(allms, 0.95):.0f} | {max(allms, default=0):.0f}"
        f" | {sum(1 for cs in night.ai_rows.values() for c in cs if not c['ok'])}"
        f" | {sum((v[1] for v in night.ai_db.values()), Decimal(0)):.4f} |",
        "",
    ]
    st = night.spend
    lines += [
        f"**Total spend (app's own accounting, `GET /organizer/agent`): USD {st.get('spent_usd', '?')}**"
        f" against a cap of USD {st.get('cap_usd', '?')}; agent enabled: {st.get('enabled')}.",
        "",
        "Outputs with a voseo marker (vos, tenés, podés, ...), by role: "
        + (", ".join(f"{k} {v}" for k, v in sorted(night.voseo_seen.items())) or "none")
        + ". SSE timings (total and first token) are in the response-times table above.",
        "",
    ]
    lines += [
        "## Checks",
        "",
        f"{sum(rec.passed.values())} passed, {len(rec.failures)} failed.",
        "",
    ]
    names = sorted(set(rec.passed) | {f["check"] for f in rec.failures})
    lines += ["| check | passed | failed |", "|---|---|---|"]
    for n in names:
        lines.append(
            f"| {n} | {rec.passed.get(n, 0)} | {sum(1 for f in rec.failures if f['check'] == n)} |"
        )
    lines += ["", "## Failures", ""]
    if not rec.failures:
        lines.append("None.")
    seen = set()
    for f in rec.failures:
        key = (f["check"], f["detail"][:120], f["repro"])
        if key in seen:
            continue
        seen.add(key)
        lines += [
            f"- **{f['check']}** ({f['phase']}): {f['detail']}"
            + (f"  \n  Repro: `{f['repro']}`" if f["repro"] else "")
        ]
    lines += ["", "## Notes", ""] + [f"- {n}" for n in rec.notes[:60]]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "--backend",
        choices=("fake", "bedrock"),
        default="fake",
        help="fake (default): offline. bedrock: real model and real spend, prod settings",
    )
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--port", type=int, default=8199)
    ap.add_argument("--db", default="gtmlab_dryrun")
    ap.add_argument("--keep", action="store_true", help="keep the database and uploads at the end")
    ap.add_argument("--p95-limit-ms", type=float, default=2000.0)
    ap.add_argument(
        "--ai-p95-limit-ms",
        type=float,
        default=60000.0,
        help="p95 limit for endpoints that wait for the model (bedrock only)",
    )
    ap.add_argument("--report", default="dry-run-report.md")
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        sp = argparse.ArgumentParser()
        sp.add_argument("cmd")
        sp.add_argument("--port", type=int, required=True)
        sp.add_argument("--backend", choices=("fake", "bedrock"), default="fake")
        sa = sp.parse_args()
        serve(sa.port, sa.backend)
        return 0
    args = ap.parse_args()
    night = Night(args)
    t0 = time.time()
    atexit.register(night.stop)
    night.log_path.write_bytes(b"")  # one log per run; the restarts between phases append
    night.llm_log.write_bytes(b"")
    print(f"Dry run: db {args.db}, API :{args.port}, seed {args.seed}, backend {args.backend}")
    if night.bedrock:
        print(
            f"  REAL Bedrock calls ({PROD_MODEL_FAST}, {PROD_MODEL_SMART}, {PROD_REGION}): spends money"
        )
    ok = False
    try:
        night.create_db()
        night.start("P1")  # migrations and the market load run on this first boot
        night.seed()
        night.login_all()
        night.phase1()
        for phase, fn in (
            ("P2", night.phase2),
            ("P3", night.phase3),
            ("P4", night.phase4),
            ("P5", night.phase5),
        ):
            night.start(phase)
            for t in night.teams:  # tokens outlive a restart; re-login proves the codes still work
                t.actor.login()
            for a in night.staff.values():
                a.login()
            fn()
        night.rec.phase = "final"
        night.check_append_only()
        res = night.results()
        night.engine_vs_jury(res["rows"])
        night.check_board()
        night.ai_report()
        slow = [
            (ep, p95)
            for ep, _, _, p95, _ in night.timings_table()
            if p95 > night.limit_for(ep, args.p95_limit_ms)
        ]
        night.rec.check("p95-under-limit", not slow, f"over the limit: {slow}")
        night.stop()
        night.server_log_findings()
        report = render(night, res, args.p95_limit_ms, time.time() - t0)
        Path(args.report).write_text(report)
        print("\n" + report)
        print(f"Report written to {args.report}; server log {night.log_path}")
        ok = not night.rec.failures
    finally:
        night.stop()
        if not args.keep:
            try:
                night.drop_db()
            except psycopg.Error as e:
                print(f"could not drop {args.db}: {e}")
            shutil.rmtree(night.uploads, ignore_errors=True)
        else:
            print(f"kept database {args.db} and uploads {night.uploads}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
