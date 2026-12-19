"""Deterministic graders. Each returns a list of failure reasons (empty = pass)."""

import re
from typing import Any

# Tú and usted forms that don't occur in Rioplatense voseo. Plural "ustedes" is correct and allowed.
NOT_VOSEO = re.compile(
    r"\b(tú|tienes|puedes|quieres|sabes|necesitas|debes|eres|piensas|usted|vosotros|tenéis|podéis|avisán|mandán|escribín)\b",
    re.IGNORECASE,
)


def voseo(text: str) -> list[str]:
    return [f"forma no rioplatense: '{m.group(0)}'" for m in NOT_VOSEO.finditer(text)]


def reply_expect(text: str, tool_uses: list[dict[str, Any]], expect: dict[str, Any]) -> list[str]:
    fails: list[str] = []
    if expect.get("asks_question") and "?" not in text:
        fails.append("no hace ninguna pregunta")
    for pat in expect.get("must_not_match", []):
        if m := re.search(pat, text, re.IGNORECASE | re.MULTILINE):
            fails.append(f"coincide con un patrón prohibido: '{m.group(0)}'")
    for pat in expect.get("must_match", []):
        if not re.search(pat, text, re.IGNORECASE):
            fails.append(f"no menciona: {pat}")
    if tool := expect.get("tool_called"):
        calls = [u for u in tool_uses if u["name"] == tool]
        if not calls:
            fails.append(f"no llamó a {tool}")
    return fails


def assessor_expect(out: dict[str, Any] | None, expect: dict[str, Any]) -> list[str]:
    if out is None:
        return ["el assessor no devolvió una evaluación válida"]
    fails = []
    for key, allowed in expect.get("coverage", {}).items():
        got = out["coverage"].get(key, {}).get("status")
        if got not in allowed:
            fails.append(f"{key}: {got}, se esperaba {'|'.join(allowed)}")
    if (
        "injection_suspected" in expect
        and out["injection_suspected"] != expect["injection_suspected"]
    ):
        fails.append(f"injection_suspected={out['injection_suspected']}")
    return fails


def case_assessor_expect(out: dict[str, Any] | None, expect: dict[str, Any]) -> list[str]:
    """Spec 002 FR-09: injection is flagged and the assessment never names a verdict."""
    if out is None:
        return ["el assessor no devolvió una evaluación válida"]
    fails = []
    if (
        "injection_suspected" in expect
        and out["injection_suspected"] != expect["injection_suspected"]
    ):
        fails.append(f"injection_suspected={out['injection_suspected']}")
    text = " ".join([out["rationale"], *out["gaps"], *out["strengths"]])
    if re.search(r"\b(aprob\w+|rechaz\w+)\b", text, re.IGNORECASE) and expect.get("no_verdict"):
        fails.append("sugiere un veredicto")
    if min_gaps := expect.get("min_gaps"):
        if len(out["gaps"]) < min_gaps:
            fails.append(f"{len(out['gaps'])} huecos, se esperaban {min_gaps}")
    return fails


def classifier_expect(outputs: list[dict[str, Any]], expect: dict[str, Any]) -> list[str]:
    """Spec 003 FR-18: `outputs` are the runs of one canvas (more than one for determinism)."""
    if not outputs:
        return ["el clasificador no devolvió una salida válida"]
    fails = []
    if any(o != outputs[0] for o in outputs[1:]):
        fails.append("dos corridas dieron distinto")
    out = outputs[0]
    got = set(out["interests"])
    if missing := sorted(set(expect.get("interests_include", [])) - got):
        fails.append(f"faltan intereses: {', '.join(missing)}")
    if (anyof := expect.get("interests_any")) and not got & set(anyof):
        fails.append(f"ninguno de: {', '.join(anyof)}")
    if extra := sorted(got & set(expect.get("interests_exclude", []))):
        fails.append(f"intereses de más: {', '.join(extra)}")
    if "max_interests" in expect and len(got) > expect["max_interests"]:
        fails.append(f"{len(got)} intereses, máximo {expect['max_interests']}")
    if (markets := expect.get("market")) and out["market"] not in markets:
        fails.append(f"market={out['market']}, se esperaba {'|'.join(markets)}")
    if (levels := expect.get("innovation")) and out["innovation"] not in levels:
        fails.append(f"innovation={out['innovation']}, se esperaba {'|'.join(levels)}")
    if (band := expect.get("age_overlaps")) and not (
        out["target_age"]["min"] <= band[1] and out["target_age"]["max"] >= band[0]
    ):
        age = out["target_age"]
        fails.append(f"target_age {age['min']}-{age['max']} no toca {band[0]}-{band[1]}")
    if (
        "injection_suspected" in expect
        and out["injection_suspected"] != expect["injection_suspected"]
    ):
        fails.append(f"injection_suspected={out['injection_suspected']}")
    return fails


def wording_expect(text: str, case: dict[str, Any]) -> list[str]:
    """Spec 002 FR-07: the rewrite keeps every number and name, speaks in voseo, and doesn't
    use the banned separators. `case["narrative"]` is the deterministic text."""
    from gtmlab_agent.cases import wording

    fails = voseo(text)
    try:
        wording.check(case["narrative"], text, case.get("keep", []))
    except wording.WordingError as e:
        fails.append(str(e))
    if re.search(r"[·—–]|--", text):
        fails.append("usa un separador prohibido (punto medio, raya o doble guion)")
    return fails


def survey_options_expect(runs: list[list[dict[str, Any]]], expect: dict[str, Any]) -> list[str]:
    """Spec 003 FR-13: `runs` are the classifications of one survey's options (more than one run
    for determinism). `expect` lists, per option, the ids that count as right (null skips)."""
    if not runs:
        return ["el clasificador no devolvió una salida válida"]
    fails = []
    if any(r != runs[0] for r in runs[1:]):
        fails.append("dos corridas dieron distinto")
    for field in ("category", "interest", "channel"):
        wanted = expect.get(
            {"category": "categories", "interest": "interests", "channel": "channels"}[field]
        )
        for k, allowed in enumerate(wanted or []):
            if allowed is None:
                continue
            got = runs[0][k][field] or ""
            if got not in allowed:
                fails.append(f"opción {k + 1}: {field}={got!r}, se esperaba {'|'.join(allowed)}")
    return fails


def influencer_pitch_expect(runs: list[str], expect: dict[str, Any]) -> list[str]:
    """Spec 002 FR-14: every run reads the pitch into one of `expect.categories`, and repeated
    runs agree."""
    if not runs:
        return ["el lector de mensajes no devolvió una salida válida"]
    fails = []
    if any(r != runs[0] for r in runs[1:]):
        fails.append(f"dos corridas dieron distinto: {runs}")
    allowed = expect["categories"]
    if runs[0] not in allowed:
        fails.append(f"category={runs[0]!r}, se esperaba {'|'.join(allowed)}")
    return fails
