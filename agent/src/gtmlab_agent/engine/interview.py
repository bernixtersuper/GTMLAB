"""Entrevistas a perfiles (spec 002 FR-13, OQ-07; spec 003 design §2.7, §9). Pure: no I/O.

A profile is a sample of `profile_size` personas matching filters (zone, age, NSE, interest) or
the team's ICP resolved from its classified canvas. The team asks one question from a closed menu
(`interviews.questions` in config/market.yaml), past-behaviour or hypothetical (The Mom Test).

The draw ranks the matching personas by `hash01(team_id, 'interview', profile_key, persona.id)`,
so the same team and profile get the same people, and the same question the same answers.
Answers come from persona data and reuse the survey rules (engine/survey.answer); no LLM (ADR-0001):

- `behaviour` / `interest` (past): faithful. Has the interest and the price fits the budget.
- `hypothetical` ("¿lo comprarías?"): affinity at least `hypothetical_threshold`, below the
  purchase bar, so it comes back inflated on purpose.
"""

import dataclasses
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

import yaml

from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona, hash01
from gtmlab_agent.engine.survey import AnswerCtx, answer
from gtmlab_agent.engine.types import ClassifiedForm

__all__ = [
    "KINDS",
    "InterviewAnswer",
    "InterviewConfig",
    "InterviewConfigError",
    "InterviewError",
    "InterviewResult",
    "Profile",
    "Question",
    "ask",
    "icp_profile",
    "load_interview_config",
    "match",
    "parse_interview_config",
    "profile_key",
    "resolve_profile",
    "sample",
    "check_askable",
]

KINDS = ("interest", "behaviour", "hypothetical")  # survey kinds an interview can reuse


class InterviewConfigError(ValueError):
    pass


class InterviewError(ValueError):
    """A request the API refuses (422). The message is product copy."""


@dataclass(frozen=True)
class Question:
    id: str
    kind: str  # one of KINDS
    text_es: str  # may hold `{price}`: the team's current price, in USD


@dataclass(frozen=True)
class InterviewConfig:
    """The `interviews:` section of config/market.yaml. Defaults are OQ-07's."""

    cap_per_window: int = 30  # answers (one per profile and question) per launch window
    profile_size: int = 10
    questions: tuple[Question, ...] = ()


@dataclass(frozen=True)
class Profile:
    """Resolved filters. Empty tuple / None = no filter on that field."""

    zones: tuple[str, ...] = ()
    age_min: int | None = None
    age_max: int | None = None
    nse: tuple[str, ...] = ()
    interests: tuple[str, ...] = ()  # any of
    icp: bool = False  # came from the team's canvas

    def as_dict(self) -> dict[str, Any]:
        return {
            "zones": list(self.zones),
            "age_min": self.age_min,
            "age_max": self.age_max,
            "nse": list(self.nse),
            "interests": list(self.interests),
            "icp": self.icp,
        }


def parse_interview_config(doc: Mapping[str, Any]) -> InterviewConfig:
    raw = doc.get("interviews") or {}
    if not isinstance(raw, Mapping):
        raise InterviewConfigError("interviews: expected a mapping")
    unknown = set(raw) - {f.name for f in dataclasses.fields(InterviewConfig)}
    if unknown:
        raise InterviewConfigError(f"interviews: unknown keys {sorted(unknown)}")
    d = InterviewConfig()
    try:
        questions = tuple(
            Question(id=str(q["id"]), kind=str(q["kind"]), text_es=str(q["text_es"]))
            for q in raw.get("questions", [])
        )
        cfg = InterviewConfig(
            cap_per_window=int(raw.get("cap_per_window", d.cap_per_window)),
            profile_size=int(raw.get("profile_size", d.profile_size)),
            questions=questions,
        )
    except (KeyError, TypeError, ValueError) as e:
        raise InterviewConfigError(f"interviews: {e!r}") from e
    if cfg.cap_per_window < 0 or cfg.profile_size < 1:
        raise InterviewConfigError("interviews: need cap_per_window >= 0 and profile_size >= 1")
    ids = [q.id for q in cfg.questions]
    if len(set(ids)) != len(ids):
        raise InterviewConfigError("interviews: duplicate question ids")
    bad = [q.id for q in cfg.questions if q.kind not in KINDS]
    if bad:
        raise InterviewConfigError(f"interviews: unknown question kind in {bad}")
    return cfg


def load_interview_config(path: Path) -> InterviewConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise InterviewConfigError(f"{path}: not a mapping")
    return parse_interview_config(doc)


def resolve_profile(
    market: MarketConfig,
    *,
    zone: str | None = None,
    age_min: int | None = None,
    age_max: int | None = None,
    nse: str | None = None,
    interest: str | None = None,
) -> Profile:
    """Filters from the picker, validated against the closed market lists."""
    if zone and zone not in {z.id for z in market.zones}:
        raise InterviewError(f"No conocemos la zona «{zone}».")
    if nse and nse not in {x.id for x in market.nse}:
        raise InterviewError(f"No conocemos el nivel socioeconómico «{nse}».")
    if interest and interest not in {i.id for i in market.interests}:
        raise InterviewError(f"No conocemos el interés «{interest}».")
    if age_min is not None and age_max is not None and age_min > age_max:
        raise InterviewError("La edad mínima no puede ser mayor que la máxima.")
    return Profile(
        zones=(zone,) if zone else (),
        age_min=age_min,
        age_max=age_max,
        nse=(nse,) if nse else (),
        interests=(interest,) if interest else (),
    )


def icp_profile(form: ClassifiedForm) -> Profile:
    """The team's ICP: where they sell, the age they target, the interests of their product."""
    return Profile(
        zones=tuple(sorted(form.zones)),
        age_min=form.target_age_min,
        age_max=form.target_age_max,
        nse=tuple(sorted(form.nse)),
        interests=tuple(sorted(form.interests)),
        icp=True,
    )


def profile_key(profile: Profile) -> str:
    """The profile's identity: canonical JSON of the resolved filters. An ICP profile follows the
    canvas, so a canvas that changes the ICP is a different profile."""
    return json.dumps(profile.as_dict(), sort_keys=True, separators=(",", ":"))


def match(personas: Sequence[Persona], profile: Profile) -> list[Persona]:
    out = []
    for p in personas:
        if profile.zones and p.zone not in profile.zones:
            continue
        if profile.age_min is not None and p.age < profile.age_min:
            continue
        if profile.age_max is not None and p.age > profile.age_max:
            continue
        if profile.nse and p.nse not in profile.nse:
            continue
        if profile.interests and not (p.interests & set(profile.interests)):
            continue
        out.append(p)
    return out


def check_askable(profile: Profile, question: Question, form: ClassifiedForm | None) -> None:
    """A past question needs an interest to ask about: the profile's, or the product's. Without
    one every answer would be a silent «no», so refuse it."""
    if question.kind == "hypothetical" or profile.interests:
        return
    if form is None or not form.interests:
        raise InterviewError(
            "Para preguntar por lo que ya hicieron necesitamos un interés. Elegí uno en el perfil"
            " o completá el producto en el Lab para que lo tomemos de ahí."
        )


def sample(personas: Sequence[Persona], team_id: str, key: str, n: int) -> list[Persona]:
    """The first `n` of `personas` ranked by hash for this team and profile; ties break by id,
    so input order doesn't matter."""
    ranked = sorted(personas, key=lambda p: (hash01(team_id, "interview", key, p.id), p.id))
    return ranked[:n]


class InterviewAnswer(TypedDict):
    persona_id: str
    zone: str
    age: int
    nse: str
    yes: bool


class InterviewResult(TypedDict):
    matched: int  # personas in the market matching the profile
    sample_size: int
    yes: int
    share: float
    answers: list[InterviewAnswer]


def ask(
    personas: Sequence[Persona],
    team_id: str,
    profile: Profile,
    question: Question,
    ctx: AnswerCtx,
    profile_size: int,
) -> InterviewResult:
    """Draw the profile and have each persona answer. Assumes the profile matches someone."""
    matching = match(personas, profile)
    drawn = sample(matching, team_id, profile_key(profile), profile_size)
    targets = profile.interests or (tuple(sorted(ctx.form.interests)) if ctx.form else ())
    answers: list[InterviewAnswer] = []
    for p in drawn:
        if question.kind == "hypothetical":
            said = answer("hypothetical", None, p, ctx)
        else:  # past: any of the profile's interests (or the product's) counts
            said = any(answer(question.kind, t, p, ctx) for t in targets)
        answers.append(
            {"persona_id": p.id, "zone": p.zone, "age": p.age, "nse": p.nse, "yes": said}
        )
    yes = sum(a["yes"] for a in answers)
    size = len(answers)
    return {
        "matched": len(matching),
        "sample_size": size,
        "yes": yes,
        "share": round(yes / size, 4) if size else 0.0,
        "answers": answers,
    }
