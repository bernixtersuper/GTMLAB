"""Rubric evidence per criterion (spec 003 FR-03, BR-04, design §4 `/evidence`, §5).

Each criterion in `config/rubric.yaml` lists its `evidence` sources. Every source is a read-only
query over existing tables, run in the caller's `scoped_tx` so RLS applies as for any staff read.
A source can be narrowed with a suffix: `submission:cp1` means only checkpoint cp1's submissions.
An empty list (pitch, competencia) means the criterion is judged on the pitch only: no items.

Item: `{type, id, at, title_es, summary_es, link, refs}`. `refs` (an extension of the design §4
shape) lists what a decision or case resolution cites, `{type, id, title_es, link}`, so a juror
sees the launch or case behind each change (BR-04); other items have `refs: []`.

Order: chronological (oldest first) for every criterion, so the story reads in order, mainly for
adaptabilidad: launch 1, the pivot that cites it, the next launch. Ties: source order, then id.

Sources:
- `decision`: only kinds that change product or strategy (`ADAPT_KINDS`): pivot, persevere (no
  such kind in the log yet; kept like surprise.py so it counts once it exists), product, price,
  channel, icp, expansion and case. Left out: `hypothesis` (stating a bet is not a change),
  `hypothesis_dropped` (a learning, not a change of course by itself) and `other` (unknown).
  Superseded entries are hidden: the correction replaces them. A `case` decision linked from a
  case resolution is skipped when `case_resolution` is also a source: the resolution item already
  carries that choice with the case title.
- `case_resolution`: the newest resolution per case instance, with the case title, chosen option
  and rationale.
- `launch`: the provisional `launch` table (conversion, buyers, CAC, budget).
- `cash`: every ledger entry.
- `form`: one item per form version listing the fields that changed against the previous one.
- `submission[:<checkpoint>]`: checkpoint submissions with their deliverables.
- `survey`: the team's encuestas (T-09): question, kind and yes count, or the data gap.

Links are relative web routes for the jury view: `/jurado?team=<team>&tab=<tab>#<type>-<id>`.
`tab` is `cash` for cash entries and `timeline` for everything else (all of those are timeline
events); the fragment is the item's `type` and `id`, e.g. `#decision-<uuid>`, `#launch-2`,
`#form-3`. Refs to things without a page (an interview, a hypothesis) have `link: null`.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from decimal import Decimal
from typing import Any, TypedDict

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from gtmlab_agent.engine import poll

Conn = AsyncConnection[DictRow]

ADAPT_KINDS = ("pivot", "persevere", "product", "price", "channel", "icp", "expansion", "case")

KIND_ES = {
    "pivot": "Pivot",
    "persevere": "Seguimos así",
    "product": "Cambio de producto",
    "price": "Cambio de precio",
    "channel": "Cambio de canal",
    "icp": "Cambio de ICP",
    "expansion": "Expansión",
    "case": "Decisión por un caso",
}

FIELD_ES = {
    "name": "Nombre",
    "problem": "Problema",
    "value_prop": "Propuesta de valor",
    "icp": "ICP",
    "price_usd": "Precio (USD)",
    "pricing_model": "Modelo de precio",
    "card_fee_pct": "Comisión de tarjeta (%)",
    "variable_cost_usd": "Costo variable (USD)",
    "zones": "Zonas",
    "channels": "Canales",
}

CASH_ES = {
    "initial": "Caja inicial",
    "launch": "Gasto en lanzamiento",
    "influencer": "Gasto en influencers",
    "interviews": "Gasto en entrevistas",
    "expansion": "Gasto en expansión",
    "revenue": "Ingresos",
    "other": "Otro movimiento",
}

SURVEY_KIND_ES = {
    "poll": "Encuesta con opciones",
    "interest": "Pregunta de interés",
    "behaviour": "Pregunta por lo que ya hacen",
    "hypothetical": "Pregunta hipotética (¿lo comprarías?)",
    "attribute": "Pregunta por un dato del mercado",
}

REF_ES = {
    "survey": "Encuesta",
    "traction": "Tracción",
    "interview": "Entrevista",
    "hypothesis": "Hipótesis",
}


class Ref(TypedDict):
    type: str
    id: str
    title_es: str
    link: str | None


class Item(TypedDict):
    type: str
    id: str
    at: str
    title_es: str
    summary_es: str
    link: str
    refs: list[Ref]


Row = tuple[datetime, Item]
Source = Callable[[Conn, str, str | None, set[str]], Awaitable[list[Row]]]


def link(team_id: str, type_: str, id_: str) -> str:
    tab = "cash" if type_ == "cash" else "timeline"
    return f"/jurado?team={team_id}&tab={tab}#{type_}-{id_}"


def _item(team_id: str, type_: str, id_: str, when: datetime, title: str, summary: str) -> Row:
    return when, {
        "type": type_,
        "id": id_,
        "at": when.isoformat(),
        "title_es": title,
        "summary_es": summary,
        "link": link(team_id, type_, id_),
        "refs": [],
    }


def _short(value: Any, limit: int = 80) -> str:
    if isinstance(value, list):
        text = ", ".join(str(v) for v in value) or "(vacío)"
    elif value is None or value == "":
        text = "(vacío)"
    else:
        text = str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _num(value: Any) -> str:
    """Rioplatense number: 2.000, 3,2."""
    d = Decimal(str(value))
    whole = d == d.to_integral_value()
    text = f"{d:,.0f}" if whole else f"{d:,.2f}".rstrip("0")
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def _usd(value: Any) -> str:
    d = Decimal(str(value))
    return f"{'-' if d < 0 else ''}USD {_num(abs(d))}"


def _launch_summary(budget: Any, traction: dict[str, Any]) -> str:
    parts = []
    if traction.get("conversion") is not None:
        parts.append(f"conversión {_num(traction['conversion'])}%")
    if traction.get("buyers") is not None:
        parts.append(f"{traction['buyers']} compradores")
    if traction.get("cac") is not None:
        parts.append(f"CAC {_usd(traction['cac'])}")
    parts.append(f"presupuesto {_usd(budget)}")
    text = ", ".join(parts)
    return text[0].upper() + text[1:] + "."


# ---- refs: what a decision or resolution cites ----


async def _ref_titles(conn: Conn, team_id: str) -> dict[tuple[str, str], str]:
    titles: dict[tuple[str, str], str] = {}
    for r in await (
        await conn.execute("select launch_no from launch where team_id = %s", (team_id,))
    ).fetchall():
        titles[("launch", str(r["launch_no"]))] = f"Lanzamiento {r['launch_no']}"
    for r in await (
        await conn.execute(
            "select i.id::text, d.title_es from case_instance i"
            " join case_def d on d.id = i.case_id and d.version = i.case_version"
            " where i.team_id = %s",
            (team_id,),
        )
    ).fetchall():
        titles[("case", r["id"])] = f"Caso: {r['title_es']}"
    return titles


def _refs(
    team_id: str, cited: list[dict[str, Any]], titles: dict[tuple[str, str], str]
) -> list[Ref]:
    out: list[Ref] = []
    for e in cited:
        type_, id_ = str(e.get("type", "")), str(e.get("id", ""))
        if type_ == "launch":
            out.append(
                {
                    "type": "launch",
                    "id": id_,
                    "title_es": titles.get(("launch", id_), f"Lanzamiento {id_}"),
                    "link": link(team_id, "launch", id_),
                }
            )
        elif type_ == "case":
            out.append(
                {
                    "type": "case",
                    "id": id_,
                    "title_es": titles.get(("case", id_), "Caso"),
                    "link": link(team_id, "case", id_),
                }
            )
        elif type_ == "form":
            out.append(
                {
                    "type": "form",
                    "id": id_,
                    "title_es": f"Formulario v{id_.lstrip('v')}",
                    "link": link(team_id, "form", id_.lstrip("v")),
                }
            )
        else:
            label = REF_ES.get(type_, type_.capitalize() or "Evidencia")
            out.append({"type": type_, "id": id_, "title_es": f"{label} {id_}", "link": None})
    return out


# ---- sources ----


async def decisions(conn: Conn, team_id: str, _: str | None, sources: set[str]) -> list[Row]:
    skip_case_linked = "case_resolution" in sources
    rows = await (
        await conn.execute(
            "select d.id::text, d.created_at, d.kind, d.summary, d.alternatives, d.rationale,"
            " d.evidence from decision d"
            " where d.team_id = %s and d.kind = any(%s)"
            " and not exists (select 1 from decision s where s.supersedes = d.id)"
            " and not (%s and exists (select 1 from case_resolution r where r.decision_id = d.id))"
            " order by d.created_at",
            (team_id, list(ADAPT_KINDS), skip_case_linked),
        )
    ).fetchall()
    titles = await _ref_titles(conn, team_id)
    out = []
    for r in rows:
        summary = f"Por qué: {r['rationale']}"
        if r["alternatives"]:
            summary += f" Descartaron: {', '.join(r['alternatives'])}."
        refs = _refs(team_id, r["evidence"] or [], titles)
        if not refs:
            summary += " Sin evidencia citada."
        when, item = _item(
            team_id,
            "decision",
            r["id"],
            r["created_at"],
            f"{KIND_ES[r['kind']]}: {r['summary']}",
            summary,
        )
        item["refs"] = refs
        out.append((when, item))
    return out


async def case_resolutions(conn: Conn, team_id: str, _: str | None, __: set[str]) -> list[Row]:
    rows = await (
        await conn.execute(
            "select distinct on (r.instance_id) r.id::text, r.instance_id::text, r.created_at,"
            " r.chosen, r.rationale, r.late, r.evidence, d.title_es"
            " from case_resolution r join case_instance i on i.id = r.instance_id"
            " join case_def d on d.id = i.case_id and d.version = i.case_version"
            " where r.team_id = %s order by r.instance_id, r.created_at desc",
            (team_id,),
        )
    ).fetchall()
    titles = await _ref_titles(conn, team_id)
    out = []
    for r in rows:
        summary = f"Eligieron: {r['chosen']}. Por qué: {r['rationale']}"
        if r["late"]:
            summary += " (resuelto fuera de término)"
        cited = [
            e
            for e in r["evidence"] or []
            if not (e.get("type") == "case" and e.get("id") == r["instance_id"])
        ]
        when, item = _item(
            team_id, "case_resolution", r["id"], r["created_at"], f"Caso: {r['title_es']}", summary
        )
        item["refs"] = _refs(team_id, cited, titles)
        out.append((when, item))
    return out


async def launches(conn: Conn, team_id: str, _: str | None, __: set[str]) -> list[Row]:
    rows = await (
        await conn.execute(
            "select launch_no, ran_at, budget_usd, traction from launch where team_id = %s",
            (team_id,),
        )
    ).fetchall()
    return [
        _item(
            team_id,
            "launch",
            str(r["launch_no"]),
            r["ran_at"],
            f"Lanzamiento {r['launch_no']}",
            _launch_summary(r["budget_usd"], r["traction"] or {}),
        )
        for r in rows
    ]


async def cash(conn: Conn, team_id: str, _: str | None, __: set[str]) -> list[Row]:
    rows = await (
        await conn.execute(
            "select id, at, amount_usd, category, reason from cash_entry where team_id = %s",
            (team_id,),
        )
    ).fetchall()
    return [
        _item(
            team_id,
            "cash",
            str(r["id"]),
            r["at"],
            CASH_ES.get(r["category"]) or str(r["category"]),
            f"{_usd(r['amount_usd'])}: {r['reason']}",
        )
        for r in rows
    ]


async def forms(conn: Conn, team_id: str, _: str | None, __: set[str]) -> list[Row]:
    rows = await (
        await conn.execute(
            "select version, created_at, fields from form_version where team_id = %s"
            " order by version",
            (team_id,),
        )
    ).fetchall()
    out = []
    prev: dict[str, Any] | None = None
    for r in rows:
        fields = r["fields"] or {}
        keys = [k for k in FIELD_ES if k in fields or (prev and k in prev)]
        if prev is None:
            summary = "Primera versión: " + "; ".join(
                f"{FIELD_ES[k]}: {_short(fields[k])}" for k in keys
            )
        else:
            changed = [
                f"{FIELD_ES[k]}: {_short(prev.get(k))} → {_short(fields.get(k))}"
                for k in keys
                if prev.get(k) != fields.get(k)
            ]
            summary = ("Cambió " + "; ".join(changed)) if changed else "Sin cambios de campos"
        out.append(
            _item(
                team_id,
                "form",
                str(r["version"]),
                r["created_at"],
                f"Formulario v{r['version']}",
                summary + ".",
            )
        )
        prev = fields
    return out


async def submissions(conn: Conn, team_id: str, checkpoint: str | None, __: set[str]) -> list[Row]:
    rows = await (
        await conn.execute(
            "select s.id::text, s.submitted_at, s.late, s.deliverables, d.title_es,"
            " d.deliverables as defs from submission s join checkpoint_def d"
            " on d.id = s.checkpoint_id and d.version = s.checkpoint_version"
            " where s.team_id = %s and (%s::text is null or s.checkpoint_id = %s)",
            (team_id, checkpoint, checkpoint),
        )
    ).fetchall()
    out = []
    for r in rows:
        labels = {d["key"]: d.get("label_es", d["key"]) for d in r["defs"] or []}
        parts = [
            f"{labels.get(k, k)}: {_short(v, 160)}" for k, v in (r["deliverables"] or {}).items()
        ]
        summary = "; ".join(parts) + "."
        if r["late"]:
            summary += " (entregado tarde)"
        out.append(_item(team_id, "submission", r["id"], r["submitted_at"], r["title_es"], summary))
    return out


def poll_summary(res: dict[str, Any]) -> str:
    """One line for an encuesta con opciones: each option's share, and for the top one the
    archetype that answered it most."""
    d = poll.digest(res)
    mode = "una sola opción" if d["answer_mode"] == "single" else "varias opciones"
    parts = []
    for o in d["options"]:
        tag = " (hipotética)" if o["hypothetical"] else ""
        parts.append(f"«{o['text']}»{tag} {_num(Decimal(str(o['pct'])))}%")
    out = f"Encuesta de opciones ({mode}, {d['sample_size']} personas): " + "; ".join(parts) + "."
    top = max(d["options"], key=lambda o: o["pct"], default=None)
    if top and top["best_archetype"]:
        b = top["best_archetype"]
        out += f" La opción más elegida la eligieron más {b['label_es']} ({_num(Decimal(str(b['pct'])))}%)."
    return out


async def surveys(conn: Conn, team_id: str, _: str | None, __: set[str]) -> list[Row]:
    """The team's encuestas (FR-13): the question, its kind and how many said yes."""
    rows = await (
        await conn.execute(
            "select id, created_at, question_kind, wording, result, gap from survey"
            " where team_id = %s",
            (team_id,),
        )
    ).fetchall()
    out = []
    for r in rows:
        res = r["result"] or {}
        kind = SURVEY_KIND_ES.get(r["question_kind"], r["question_kind"])
        if r["question_kind"] == "poll":
            summary = poll_summary(res)
        elif r["gap"]:
            summary = f"{kind}. El mercado no tenía ese dato: quedó pedido a la organización."
        else:
            n, yes = int(res.get("sample_size", 0)), int(res.get("yes", 0))
            pct = _num(round(Decimal(str(res.get("share", 0))) * 100, 1))
            summary = f"{kind}. Dijeron que sí {yes} de {n} ({pct}%)."
        out.append(
            _item(
                team_id,
                "survey",
                str(r["id"]),
                r["created_at"],
                f"Encuesta: {r['wording']}",
                summary,
            )
        )
    return out


SOURCES: dict[str, Source] = {
    "decision": decisions,
    "case_resolution": case_resolutions,
    "launch": launches,
    "cash": cash,
    "form": forms,
    "submission": submissions,
    "survey": surveys,
}


async def for_criterion(conn: Conn, team_id: str, sources: list[str]) -> list[Item]:
    """Every item the criterion's sources yield for one team, oldest first."""
    names = {s.split(":", 1)[0] for s in sources}
    rows: list[tuple[datetime, int, str, Item]] = []
    for order, source in enumerate(sources):
        name, _, arg = source.partition(":")
        fetch = SOURCES.get(name)
        if fetch is None:  # a typo in rubric.yaml shows nothing rather than failing the jury view
            continue
        for when, item in await fetch(conn, team_id, arg or None, names):
            rows.append((when, order, item["id"], item))
    rows.sort(key=lambda r: r[:3])
    return [r[3] for r in rows]
