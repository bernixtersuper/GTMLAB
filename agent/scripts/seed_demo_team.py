"""Scripted demo team (spec 002 FR-28): plays part of a night against a running service.

    make seed-demo            # service on http://localhost:8000, compose Postgres

Everything goes through the HTTP API like a real team would, launches included: `POST /launches`
runs the market engine (spec 003 FR-17, design §2.8), so traction, spend and revenue are engine
output, not fixtures. A team launches once per window (issue #62), so the script runs in two
passes: with the service clock inside window 1 (`make dev CLOCK=2026-12-18T21:00:00-03:00`) it
plays the night up to launch 1 and the retro. Restart the service with a clock inside window 2
(`make dev CLOCK=2026-12-19T00:30:00-03:00`) and run it again for the pivot and launch 2. Safe to
re-run: a finished team is skipped.
"""

import os
import sys
from typing import Any

import httpx
import psycopg

API = os.environ.get("GTMLAB_API", "http://localhost:8000")
DSN = os.environ.get("GTMLAB_DATABASE_URL", "postgresql://gtmlab:gtmlab@localhost:5433/gtmlab")
TEAM, CODE, NAME = "team-demo", "DEMO01", "Equipo Demo"
VERTICAL = "a"  # aprender (config/verticals.yaml)

CANVAS = {
    "name": "Hablá Ya",
    "problem": "Aprender inglés para trabajar es caro y las clases grupales aburren.",
    "value_prop": "Clases de conversación en inglés por videollamada, 30 minutos, con profes"
    " nativos.",
    "icp": "Jóvenes de 22 a 35 que trabajan y necesitan inglés para conseguir un mejor trabajo.",
    "price_usd": 40,
    "pricing_model": "suscripción mensual",
    "zones": ["CABA", "GBA Oeste"],
    "channels": ["Anuncios en Instagram", "Tincho Arregui, inglés sin vueltas"],
}
# Launch 1 stays small enough that the ads reach mostly the ICP, so the CABA vs GBA Oeste price
# gap shows: CABA converts about 2,4% and GBA Oeste about 0,3%, well under the 0.5 zone ratio of
# zona-fria (checked against the calibrated engine, spec 003 NFR-04, issue #70). GBA Sur sat at
# 0.56 after the persona reshuffle of #53, too close to the threshold to rely on.
BUDGET_1 = {"instagram_usd": 400, "influencers": [{"id": "inf-ingles-sin-vueltas"}]}
BUDGET_2 = {
    "instagram_usd": 600,
    "influencers": [{"id": "inf-ingles-sin-vueltas"}],
    "events": [{"id": "evt-feria-caba"}],
}


def pct(x: float) -> str:
    return f"{x:.1f}".replace(".", ",") + "%"


def zones_of(t: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(best, worst) zone of a traction sheet by conversion."""
    zs = sorted(t["by_zone"], key=lambda z: z["conversion"], reverse=True)
    return zs[0], zs[-1]


def ok(r: httpx.Response) -> Any:
    if r.status_code >= 300:
        sys.exit(f"{r.request.method} {r.request.url} → {r.status_code} {r.text}")
    return r.json()


def launch_2(c: httpx.Client, h: dict[str, str]) -> None:
    l2 = ok(c.post("/launches", headers=h, json=BUDGET_2))
    t2 = l2["traction"]
    print(f"Lanzamiento 2: {t2['buyers']} compradores, conversión {pct(t2['conversion'])}")
    ok(c.get("/cases", headers=h))
    print(f"{NAME} listo. Entrá con el código {CODE} en http://localhost:3000")


def second_pass(c: httpx.Client, h: dict[str, str]) -> None:
    """The team exists: launch 2 when a later window is open, otherwise say how to get there."""
    w = ok(c.get("/launches/window", headers=h))
    if w["launches_done"] != 1:
        print(f"{NAME} ya tiene datos. Código: {CODE}")
    elif not w["can_launch"]:
        print(
            f"{NAME} ya lanzó en esta ventana. Para el lanzamiento 2 levantá el servicio con un"
            " reloj dentro de la ventana 2 (make dev CLOCK=2026-12-19T00:30:00-03:00) y"
            " corré make seed-demo de nuevo."
        )
    else:
        launch_2(c, h)


def main() -> None:
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values (%s, %s, %s) on conflict do nothing",
            (TEAM, CODE, NAME),
        )
    c = httpx.Client(base_url=API, timeout=30)
    h = {"Authorization": "Bearer " + c.post("/auth/login", json={"code": CODE}).json()["token"]}
    if c.get("/form", headers=h).json()["version"] > 0:
        second_pass(c, h)
        return

    ok(c.post("/form", headers=h, json={"fields": CANVAS}))
    if not ok(c.get("/vertical", headers=h)).get("vertical"):
        ok(c.post("/vertical", headers=h, json={"vertical_id": VERTICAL}))
    c.get("/cash", headers=h)  # opens the ledger with the starting cash
    ok(
        c.post(
            "/hypotheses",
            headers=h,
            json={
                "statement": "Quien necesita inglés para trabajar paga USD 40 por mes si son"
                " clases cortas de conversación",
                "riskiest": True,
            },
        )
    )
    ok(
        c.post(
            "/hypotheses",
            headers=h,
            json={
                "statement": "Un influencer de inglés nos trae clientes más baratos que los"
                " anuncios"
            },
        )
    )
    ok(
        c.post(
            "/workspace",
            headers=h,
            json={
                "name": "Hablá Ya",
                "tagline": "Conversación en inglés, 30 minutos, cuando puedas.",
                "description": "Suscripción a clases cortas de conversación en inglés con profes"
                " nativos, pensada para gente que trabaja y necesita el idioma para crecer.",
                "landing_url": "https://hablaya.example",
            },
        )
    )

    window = ok(c.get("/launches/window", headers=h))
    if not window["open"]:
        sys.exit(
            f"La ventana del lanzamiento {window['next_launch_no']} está cerrada"
            f" (cierre {window['closes_at']}). Levantá el servicio con un reloj anterior,"
            " p. ej. make dev CLOCK=2026-12-18T21:00:00-03:00"
        )
    l1 = ok(c.post("/launches", headers=h, json=BUDGET_1))
    t1 = l1["traction"]
    hi, lo = zones_of(t1)
    by_channel = {ch["channel"]: ch for ch in t1["by_channel"]}
    ads = by_channel.get("Anuncios en Instagram", {}).get("cac", 0)
    inf = by_channel.get("Tincho Arregui, inglés sin vueltas", {}).get("cac", 0)
    print(
        f"Lanzamiento 1: {t1['buyers']} compradores, conversión {pct(t1['conversion'])},"
        f" {hi['zone']} {pct(hi['conversion'])} vs {lo['zone']} {pct(lo['conversion'])}"
    )

    new_fields = {
        "zones": [hi["zone"]],
        "channels": ["Tincho Arregui, inglés sin vueltas", "Eventos universitarios"],
    }
    rationale = (
        f"{hi['zone']} convierte {pct(hi['conversion'])} contra {pct(lo['conversion'])} en"
        f" {lo['zone']}. Con la caja que tenemos no podemos sostener dos zonas; volvemos a"
        f" {lo['zone']} cuando entendamos qué falla ahí."
    )
    inbox = ok(c.get("/cases", headers=h))
    zona = next((x for x in inbox if x["case_id"] == "zona-fria"), None)
    if zona is None:  # engine or market calibration moved: fail instead of papering over it
        sys.exit(
            "El caso zona-fria no se disparó con el canvas de la demo"
            f" ({hi['zone']} {pct(hi['conversion'])} vs {lo['zone']} {pct(lo['conversion'])})."
            " Ajustá CANVAS o BUDGET_1 en seed_demo_team.py (issue #70)."
        )
    ok(
        c.post(
            f"/cases/{zona['id']}/resolution",
            headers=h,
            json={
                "diagnosis": f"En {lo['zone']} la conversión fue {pct(lo['conversion'])} y"
                f" en {hi['zone']} {pct(hi['conversion'])}. Sospechamos que USD 40 por mes"
                f" pesa mucho más sobre el ingreso en {lo['zone']}.",
                "answers": {
                    "hypotheses": "1) Precio vs ingreso. 2) El anuncio no llegó al ICP."
                    " 3) Menos gente que necesita inglés para trabajar.",
                    "test": f"Encuesta de comportamiento en {lo['zone']} sobre cuánto pagan"
                    " hoy por aprender inglés.",
                },
                "evidence": [{"type": "launch", "id": "1"}],
                "options": [
                    {
                        "label": f"Bajar precio en {lo['zone']}",
                        "pros": "Más volumen",
                        "cons": "Margen ya ajustado por los profes",
                    },
                    {
                        "label": f"Concentrarse en {hi['zone']}",
                        "pros": "Convierte el doble",
                        "cons": "Mercado más chico",
                    },
                    {
                        "label": "Cambiar el canal",
                        "pros": "Puede llegar mejor al ICP",
                        "cons": "No explica la diferencia de precio",
                    },
                ],
                "chosen": f"Concentrarse en {hi['zone']}",
                "rationale": rationale,
                "form_changes": new_fields,
            },
        )
    )
    hyps = ok(c.get("/hypotheses", headers=h))
    ok(
        c.post(
            f"/hypotheses/{hyps[1]['id']}/status",
            headers=h,
            json={
                "status": "validated" if inf and (not ads or inf < ads) else "invalidated",
                "note": f"CAC del influencer USD {inf:.2f} contra USD {ads:.2f} de anuncios.",
                "evidence": [{"type": "launch", "id": "1"}],
            },
        )
    )
    ok(
        c.post(
            "/retros",
            headers=h,
            json={
                "launch_no": 1,
                "expected": "Unas 40 ventas repartidas entre las dos zonas.",
                "happened": f"{t1['buyers']} ventas; {hi['zone']} convirtió"
                f" {pct(hi['conversion'])} y {lo['zone']} {pct(lo['conversion'])}.",
                "change": f"Solo {hi['zone']}, menos anuncios y probamos un evento universitario.",
            },
        )
    )

    second_pass(c, h)


if __name__ == "__main__":
    main()
