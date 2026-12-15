"""Buyer feedback after a launch (spec 002 FR-25, spec 003 ADR-0001).

Pure and deterministic: 3 to 6 short reviews or complaints from buyers and from reached
non-buyers. Every item carries the engine reason code behind it (`low_affinity`,
`price_vs_income`, `age_mismatch`, `late_adopter`, `no_click`, `not_reached`), or `bought` for a
buyer's praise, so the text never says anything the engine didn't compute. The wording is a fixed
Spanish template per code (Rioplatense, voseo); which persona speaks and which variant they use
come from `hash01`, so the same launch always gives the same feedback. An optional LLM rewording
lives outside the engine (`feedback_wording.py`) and never changes the code of an item.
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from gtmlab_agent.engine.market import Persona, hash01

__all__ = ["BOUGHT", "MAX_ITEMS", "MIN_ITEMS", "TEMPLATES", "build_feedback", "render"]

BOUGHT = "bought"
MIN_ITEMS = 3
MAX_ITEMS = 6
MAX_BUYERS = 2  # in the first round; the rest of the slots go to complaints

# {zone} {age} {price} {budget}: persona and canvas numbers. {price} is the whole phrase, e.g.
# "USD 12 por clase" (see `price_phrase`). Several variants per code.
TEMPLATES: dict[str, tuple[str, ...]] = {
    BOUGHT: (
        "Lo necesitaba. Soy de {zone}, tengo {age} años y por {price} lo recomiendo.",
        "Me lo mostraron y lo compré enseguida. Hace justo lo que busco.",
        "Para mí vale lo que cuesta. Ya se lo pasé a un par de conocidos de {zone}.",
    ),
    "price_vs_income": (
        "{price} me pesa. Con lo que me queda por mes, tengo que pensarlo.",
        "Está lindo, pero a {price} no me cierra. Si bajan el precio, lo compro.",
        "Soy de {zone} y a fin de mes no llego a pagar {price} por esto.",
    ),
    "low_affinity": (
        "No entiendo para qué me serviría. No es algo que yo busque.",
        "No es para mí. Capaz le sirve a otra gente, pero yo no lo usaría.",
        "Me da igual, no tiene nada que ver con lo que me interesa.",
    ),
    "age_mismatch": (
        "Tengo {age} años y siento que esto no está pensado para mi edad.",
        "Se nota que apuntan a otra franja. A los {age} no me siento el público.",
        "Con {age} años no me veo usándolo. Parece hecho para otra generación.",
    ),
    "late_adopter": (
        "Prefiero esperar a que lo pruebe más gente antes de gastar mi plata.",
        "Todavía no. Cuando vea que a otros les funciona, me lo replanteo.",
        "No soy de ser el primero en probar cosas. Avísenme cuando tenga más reseñas.",
    ),
    "no_click": (
        "Lo vi en las redes, me pareció bien, pero no hice clic y me olvidé.",
        "Me apareció el anuncio y lo dejé pasar. Con otro mensaje capaz entraba.",
        "Lo vi dando vueltas, pero no me dieron una razón para tocar el anuncio.",
    ),
    "not_reached": (
        "Nunca me enteré de que existía. No los vi en ningún lado.",
        "Si les interesa gente como yo en {zone}, tienen que aparecer donde yo ando.",
        "Me hubiera interesado, pero no me llegó nada. Ni una publicidad.",
    ),
}


def _price(price_usd: float) -> str:
    return (
        f"{price_usd:,.0f}".replace(",", ".")
        if price_usd >= 10
        else f"{price_usd:.2f}".replace(".", ",")
    )


_UNITS = (  # (keywords found in the normalized pricing model, unit phrase)
    (("mes", "mensual", "suscripcion"), "por mes"),
    (("clase",), "por clase"),
    (("semana", "semanal"), "por semana"),
    (("anual", "ano", "anio"), "por año"),
    (("venta", "compra", "unico", "unica"), "por compra"),
)


def price_phrase(price_usd: float, pricing_model: str = "") -> str:
    """ "USD 12 por clase" from the team's pricing model; plain "USD 12" when it is empty or not
    one we recognize (free text), so the copy never claims a period the team didn't pick."""
    text = "".join(
        c
        for c in unicodedata.normalize("NFD", pricing_model.lower())
        if not unicodedata.combining(c)
    )
    words = set(re.findall(r"[a-z]+", text))
    for keys, unit in _UNITS:
        if words.intersection(keys):
            return f"USD {_price(price_usd)} {unit}"
    return f"USD {_price(price_usd)}"


def render(
    code: str, persona: Persona, price_usd: float, variant: int, pricing_model: str = ""
) -> str:
    """The template text for one reason code and persona. `variant` picks among the templates."""
    options = TEMPLATES[code]
    return options[variant % len(options)].format(
        zone=persona.zone,
        age=persona.age,
        price=price_phrase(price_usd, pricing_model),
        budget=_price(persona.budget_usd),
    )


def _pick(ids: Sequence[str], team_id: str, launch_no: int, salt: str) -> list[str]:
    return sorted(ids, key=lambda pid: (hash01(team_id, launch_no, "fb", salt, pid), pid))


def build_feedback(
    *,
    team_id: str,
    launch_no: int,
    price_usd: float,
    pricing_model: str = "",
    personas: Mapping[str, Persona],
    buyers: Sequence[str],
    complaints: Mapping[str, str],
    code_counts: Mapping[str, int],
) -> list[dict[str, Any]]:
    """Up to `MAX_ITEMS` items as JSON for `traction["feedback"]`.

    `buyers`: ids of the personas that bought. `complaints`: persona id -> the reason code that
    explains why that reached (or not reached) persona didn't buy. `code_counts`: how many
    personas each code explains, which orders the complaints (most common first).

    Round one takes up to two buyers and one persona for each code, most common code first.
    Round two fills up to `MIN_ITEMS` with the next persona for the top codes, or the next buyer.
    """
    by_code: dict[str, list[str]] = {}
    for pid in complaints:
        by_code.setdefault(complaints[pid], []).append(pid)
    ranked_codes = sorted(by_code, key=lambda c: (-code_counts.get(c, 0), c))
    queues = {c: _pick(by_code[c], team_id, launch_no, c) for c in ranked_codes}
    buyer_queue = _pick(buyers, team_id, launch_no, BOUGHT)

    chosen: list[tuple[str, str]] = []  # (code, persona id)
    chosen += [(BOUGHT, pid) for pid in buyer_queue[:MAX_BUYERS]]
    buyer_queue = buyer_queue[MAX_BUYERS:]
    for c in ranked_codes:
        if len(chosen) < MAX_ITEMS:
            chosen.append((c, queues[c].pop(0)))
    while len(chosen) < MIN_ITEMS:
        before = len(chosen)
        for c in ranked_codes:
            if len(chosen) < MIN_ITEMS and queues[c]:
                chosen.append((c, queues[c].pop(0)))
        if len(chosen) < MIN_ITEMS and buyer_queue:
            chosen.append((BOUGHT, buyer_queue.pop(0)))
        if len(chosen) == before:
            break

    # buyers first, then complaints in the order of their code; ties by id for stability
    used: dict[str, int] = {}
    out: list[dict[str, Any]] = []
    for code, pid in chosen:
        p = personas[pid]
        n = used[code] = used.get(code, -1) + 1
        variant = int(hash01(team_id, launch_no, "fbv", code, pid) * len(TEMPLATES[code])) + n
        out.append(
            {
                "code": code,
                "kind": "buyer" if code == BOUGHT else "non_buyer",
                "persona_id": pid,
                "zone": p.zone,
                "age": p.age,
                "text_es": render(code, p, price_usd, variant, pricing_model),
            }
        )
    return out
