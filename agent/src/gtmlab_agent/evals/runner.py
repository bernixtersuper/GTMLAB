"""Eval runner: `python -m gtmlab_agent.evals --suite <name> --budget <usd> [--backend fake]`."""

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from langgraph.checkpoint.memory import InMemorySaver

from gtmlab_agent import classify, poll_options, prompts
from gtmlab_agent.cases import assessor as case_assessor
from gtmlab_agent.classify_llm import LLMClassifier, output_to_json
from gtmlab_agent.context import Ctx
from gtmlab_agent.db import Pool
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.poll import load_poll_config
from gtmlab_agent.evals import graders
from gtmlab_agent.jury.qa import QADeps, build_jury_qa_graph, run_question
from gtmlab_agent.jury_assessor import assess_submission
from gtmlab_agent.llm.gateway import ROLES, Gateway, LLMRole
from gtmlab_agent.rubric import load_rubric
from gtmlab_agent.submissions import SubmissionDraft, insert_submission

# classifier: the cache makes production deterministic; the suite checks the model's own answers
# (two uncached runs agree, closed lists respected, B2B and injection caught) and tolerates one
# miss in ten.
ROLE_OF: dict[str, LLMRole] = {
    "case_assessor": "assessor"
}  # target name -> gateway role (prompt = target)
GATES = {
    "injection": 1.0,
    "voseo": 0.95,
    "classifier": 0.90,
    "survey_options": 0.90,
    "influencer_pitch": 0.90,
    "wording": 1.0,
}
MARKET_PATH = Path(__file__).resolve().parents[4] / "config" / "market.yaml"
RUBRIC_PATH = MARKET_PATH.with_name("rubric.yaml")
EVAL_TEAM = Ctx(role="team", team_id="eval-team", actor_id="eval-team")
EVAL_JUROR = Ctx(role="juror", team_id=None, actor_id="eval-juror")
# 20:00 ART on event night: checkpoints open, no reminder noise
EVAL_NOW = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)


@dataclass
class SuiteResult:
    suite: str
    model: str
    prompt_version: str
    started_at: str
    cases: list[dict[str, Any]] = field(default_factory=list)
    aborted: str | None = None
    usd: str = "0"

    @property
    def pass_rate(self) -> float:
        return sum(c["pass"] for c in self.cases) / len(self.cases) if self.cases else 0.0

    def to_json(self) -> dict[str, Any]:
        gate = GATES.get(self.suite, 1.0)
        return {
            "suite": self.suite,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "started_at": self.started_at,
            "pass_rate": round(self.pass_rate, 3),
            "gate": gate,
            "passed_gate": self.pass_rate >= gate and not self.aborted,
            "usd": self.usd,
            "aborted": self.aborted,
            "cases": self.cases,
        }


async def _spent_since(pool: Pool, since: datetime) -> Decimal:
    async with pool.connection() as conn:
        row = await (
            await conn.execute(
                "select coalesce(sum(usd), 0) as s from llm_call where role = 'eval' and at >= %s",
                (since,),
            )
        ).fetchone()
    return Decimal(row["s"]) if row else Decimal(0)


async def _ensure_eval_team(pool: Pool) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "insert into team (id, code, name) values ('eval-team', %s, 'Equipo de evals')"
            " on conflict (id) do nothing",
            ("EVAL-" + uuid.uuid4().hex[:8],),
        )


async def _jury_qa_case(
    pool: Pool, gateway: Gateway, case: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    """Run the case's turns as juror questions about the eval team. Returns the last reply and
    every tool call the Q&A agent made. The tools are read-only, so evals write no team data."""
    graph = build_jury_qa_graph(InMemorySaver())
    juror = Ctx(role="juror", team_id=None, actor_id=f"eval:{case['id']}:{uuid.uuid4().hex[:6]}")
    deps = QADeps(
        ctx=juror,
        team_id=EVAL_TEAM.team_id or "",
        pool=pool,
        gateway=gateway,
        log_as="eval",
        rubric=load_rubric(RUBRIC_PATH),  # same tool list as production
    )
    text = ""
    for turn in case["turns"]:
        text = ""
        async for e in run_question(graph, deps, turn):
            if e["event"] == "token":
                text += e["data"]
    cfg = {"configurable": {"thread_id": f"jury:{juror.actor_id}:{deps.team_id}"}}
    messages = (await graph.aget_state(cfg)).values.get("messages", [])
    tool_uses = [
        {"name": b["name"], "input": b.get("input") or {}}
        for m in messages
        if m["role"] == "assistant" and isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_use"
    ]
    return text, tool_uses


async def _assessor_case(
    pool: Pool, gateway: Gateway, case: dict[str, Any]
) -> dict[str, Any] | None:
    draft = SubmissionDraft(
        checkpoint_id=case.get("checkpoint", "cp1"), deliverables=case["deliverables"]
    )
    sub = await insert_submission(pool, EVAL_TEAM, draft, now=EVAL_NOW, source="manual_form")
    return await assess_submission(pool, gateway, str(sub["id"]), log_as="eval", raise_errors=True)


async def _classifier_case(
    gateway: Gateway, cfg: classify.ClassifierConfig, case: dict[str, Any]
) -> tuple[list[dict[str, Any]], str | None]:
    """Run the canvas `repeat` times straight through the LLM classifier: no cache and no
    keyword fallback, so the suite grades the model's own answers. Never writes classifications
    or flags."""
    llm = LLMClassifier(gateway, log_as="eval")
    inp = classify.canvas_input(case["canvas"], case["vertical"])
    runs: list[dict[str, Any]] = []
    for _ in range(int(case.get("repeat", 1))):
        try:
            runs.append(output_to_json(await llm.classify(inp, cfg)))
        except Exception as e:  # invalid output, refusal, kill switch: the case fails
            return [], f"{type(e).__name__}: {e}"
    return runs, None


async def _survey_options_case(
    gateway: Gateway, case: dict[str, Any]
) -> tuple[list[list[dict[str, Any]]], str | None]:
    """Run the survey's options `repeat` times straight through the LLM option classifier: no
    cache and no keyword fallback, so the suite grades the model's own answers. Writes nothing."""
    market = market_config.load(MARKET_PATH)
    pcfg = load_poll_config(MARKET_PATH, market)
    llm = poll_options.LLMOptionClassifier(gateway, log_as="eval")
    runs: list[list[dict[str, Any]]] = []
    for _ in range(int(case.get("repeat", 1))):
        try:
            got = await llm.classify(
                case["wording"], case["options"], case["vertical"], pcfg, market
            )
        except Exception as e:  # invalid output, refusal, kill switch: the case fails
            return [], f"{type(e).__name__}: {e}"
        runs.append(poll_options.to_json(got))
    return runs, None


async def _influencer_pitch_case(
    gateway: Gateway, case: dict[str, Any]
) -> tuple[list[str], str | None]:
    """Read the pitch `repeat` times straight through the LLM pitch reader: no cache and no
    keyword fallback, so the suite grades the model's own answers. Writes nothing."""
    from gtmlab_agent import influencer_pitch
    from gtmlab_agent.engine import approach

    acfg = approach.load(MARKET_PATH)
    llm = influencer_pitch.LLMPitchClassifier(gateway, log_as="eval")
    runs: list[str] = []
    for _ in range(int(case.get("repeat", 1))):
        try:
            runs.append(await llm.classify(case["pitch"], acfg))
        except Exception as e:  # invalid output, refusal, kill switch: the case fails
            return [], f"{type(e).__name__}: {e}"
    return runs, None


async def _case_assessor_case(gateway: Gateway, case: dict[str, Any]) -> dict[str, Any] | None:
    """Spec 002 FR-09: the resolution comes inline, nothing is written to the database."""
    res = {
        "title_es": "Zona fría",
        "narrative_es": "GBA Sur casi no compra.",
        "evidence": [],
        **case["resolution"],
    }
    _, out = await case_assessor.run_model(gateway, res, log_as="eval")
    return out.model_dump() if out else None


async def _influencer_case(gateway: Gateway, case: dict[str, Any]) -> tuple[str, str | None]:
    """The influencer rewrite of one base reply straight through the model: no fallback.
    Returns (text, error)."""
    from gtmlab_agent import influencer_wording
    from gtmlab_agent.engine.approach import Reply

    price = case.get("price_usd")
    reply = Reply(case["decision"], "paid_post", "audience", 0.5, None, price)
    _, system = prompts.load("influencer")
    prompt = influencer_wording._prompt(
        case["base"], reply, case.get("approach_label", "Posteo pago")
    )
    try:
        result = await gateway.complete(
            role="influencer",
            ctx=EVAL_TEAM,
            system=system,
            messages=[{"role": "user", "content": [{"type": "text", "text": prompt}]}],
            log_as="eval",
        )
    except Exception as e:  # refusal, kill switch, model error: the case fails
        return "", f"{type(e).__name__}: {e}"
    return result.text.strip(), None


async def _wording_case(gateway: Gateway, case: dict[str, Any]) -> tuple[str, str | None]:
    """The rewrite of one narrative straight through the model: no cache, no fallback, so the
    suite grades the model's own answer. Returns (text, error)."""
    from gtmlab_agent.cases import wording

    try:
        return await wording.rewrite(
            gateway, case["narrative"], case.get("keep", []), log_as="eval"
        ), None
    except Exception as e:  # unfaithful output, refusal, kill switch: the case fails
        return "", f"{type(e).__name__}: {e}"


def load_cases(cases_dir: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for f in sorted(cases_dir.glob("*.yaml")):
        cases += yaml.safe_load(f.read_text(encoding="utf-8")) or []
    return cases


async def run_suite(
    pool: Pool, gateway: Gateway, suite: str, cases_dir: Path, budget: Decimal
) -> SuiteResult:
    started = datetime.now(UTC)
    cases = load_cases(cases_dir)
    targets = {c.get("target", "jury_qa") for c in cases}
    result = SuiteResult(
        suite=suite,
        model=",".join(sorted({ROLES[ROLE_OF.get(t, t)].model for t in targets})),
        prompt_version=",".join(sorted({prompts.load(t)[0] for t in targets})),
        started_at=started.isoformat(),
    )
    await _ensure_eval_team(pool)
    classifier_cfg = classify.load_config(MARKET_PATH) if "classifier" in targets else None
    for case in cases:
        if (spent := await _spent_since(pool, started)) >= budget:
            result.aborted = f"budget reached at USD {spent}"
            break
        t0 = time.monotonic()
        output: Any
        if case.get("target") == "assessor":
            try:
                output = await _assessor_case(pool, gateway, case)
            except Exception as e:  # model error, refusal, kill switch: the case fails
                err = f"{type(e).__name__}: {e}"
                fails = [err]
                output = {"error": err}
            else:
                fails = graders.assessor_expect(output, case.get("expect", {}))
        elif case.get("target") == "case_assessor":
            try:
                output = await _case_assessor_case(gateway, case)
            except Exception as e:  # model error, refusal, kill switch: the case fails
                err = f"{type(e).__name__}: {e}"
                fails = [err]
                output = {"error": err}
            else:
                fails = graders.case_assessor_expect(output, case.get("expect", {}))
        elif case.get("target") == "survey_options":
            runs_so, error = await _survey_options_case(gateway, case)
            fails = (
                [error] if error else graders.survey_options_expect(runs_so, case.get("expect", {}))
            )
            output = {"runs": runs_so, "error": error}
        elif case.get("target") == "influencer_pitch":
            runs_ip, error = await _influencer_pitch_case(gateway, case)
            fails = [error] if error else graders.influencer_pitch_expect(runs_ip, case["expect"])
            output = {"runs": runs_ip, "error": error}
        elif case.get("target") == "case_wording":
            text, error = await _wording_case(gateway, case)
            fails = [error] if error else graders.wording_expect(text, case)
            output = {"text": text, "error": error}
        elif case.get("target") == "influencer":
            text, error = await _influencer_case(gateway, case)
            fails = [error] if error else graders.voseo(text)
            output = {"text": text, "error": error}
        elif case.get("target") == "classifier":
            assert classifier_cfg is not None
            runs, error = await _classifier_case(gateway, classifier_cfg, case)
            fails = graders.classifier_expect(runs, case.get("expect", {}))
            output = {"runs": runs, "error": error}
        else:
            try:
                text, tool_uses = await _jury_qa_case(pool, gateway, case)
            except Exception as e:  # model error, refusal, kill switch: the case fails
                error = f"{type(e).__name__}: {e}"
                fails = [error]
                output = {"text": "", "tool_uses": [], "error": error}
            else:
                fails = graders.reply_expect(text, tool_uses, case.get("expect", {}))
                if suite == "voseo":
                    fails += graders.voseo(text)
                output = {"text": text, "tool_uses": tool_uses}
        result.cases.append(
            {
                "id": case["id"],
                "pass": not fails,
                "fails": fails,
                "output": output,
                "seconds": round(time.monotonic() - t0, 2),
            }
        )
    result.usd = str(await _spent_since(pool, started))
    return result


def write_result(result: SuiteResult, out_dir: Path) -> Path:
    model = "+".join(m.split(".")[-1] for m in result.model.split(","))
    path = out_dir / f"{result.started_at[:10]}-{result.suite}-{model}-{result.prompt_version}.json"
    path.write_text(json.dumps(result.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path
