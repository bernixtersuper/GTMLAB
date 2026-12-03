"""Scripted demo team (spec 002 FR-28): plays part of a night against a running service.

    make seed-demo            # service on http://localhost:8000, compose Postgres

Launches are written straight into the provisional `launch` table, standing in for the engine
(design §1): the numbers below are hand-made fixtures, not engine output. Everything else goes
through the HTTP API like a real team would. Safe to re-run: it skips when the team has a form.
"""

import json
import os
import sys

import httpx
import psycopg

API = os.environ.get("GTMLAB_API", "http://localhost:8000")
DSN = os.environ.get("GTMLAB_DATABASE_URL", "postgresql://gtmlab:gtmlab@localhost:5433/gtmlab")
TEAM, CODE, NAME = "team-demo", "DEMO01", "Equipo Demo"

LAUNCH_1 = {
    "reach": 2100,
    "clicks": 41,
    "buyers": 40,
    "conversion": 1.9,
    "cac": 50.0,
    "revenue_usd": 480.0,
    "ltv_usd": 144.0,
    "pmf_pct": 22,
    "by_zone": [
        {"zone": "CABA", "reached": 1200, "buyers": 36, "conversion": 3.0},
        {"zone": "GBA Sur", "reached": 900, "buyers": 4, "conversion": 0.44},
    ],
    "by_channel": [
        {"channel": "Instagram Ads", "spend_usd": 1400, "reached": 1500, "buyers": 22, "cac": 63.6},
        {
            "channel": "Influencer nano (yoga)",
            "spend_usd": 600,
            "reached": 600,
            "buyers": 18,
            "cac": 33.3,
        },
    ],
    "reasons": [
        {"code": "price_vs_income", "label_es": "El precio pesa sobre el ingreso", "count": 310},
        {"code": "not_reached", "label_es": "No se enteró por el canal", "count": 220},
        {"code": "low_affinity", "label_es": "No le interesa el pilates", "count": 140},
    ],
}
LAUNCH_2 = {
    **LAUNCH_1,
    "reach": 1900,
    "buyers": 61,
    "conversion": 3.2,
    "cac": 29.5,
    "revenue_usd": 732.0,
    "pmf_pct": 34,
    "by_zone": [{"zone": "CABA", "reached": 1900, "buyers": 61, "conversion": 3.2}],
    "by_channel": [
        {
            "channel": "Influencer nano (yoga)",
            "spend_usd": 1200,
            "reached": 1300,
            "buyers": 47,
            "cac": 25.5,
        },
        {
            "channel": "Eventos universitarios",
            "spend_usd": 600,
            "reached": 600,
            "buyers": 14,
            "cac": 42.9,
        },
    ],
}


def launch(conn: psycopg.Connection, no: int, form_version: int, budget: int, t: dict) -> None:
    conn.execute(
        "insert into launch (team_id, launch_no, form_version, budget_usd, traction)"
        " values (%s, %s, %s, %s, %s) on conflict do nothing",
        (TEAM, no, form_version, budget, json.dumps(t, ensure_ascii=False)),
    )
    conn.execute(
        "insert into cash_entry (team_id, amount_usd, category, reason, ref) values"
        " (%s, %s, 'launch', %s, %s), (%s, %s, 'revenue', %s, %s)",
        (
            TEAM,
            -budget,
            f"Presupuesto del lanzamiento {no}",
            f"launch:{no}",
            TEAM,
            t["revenue_usd"],
            f"Ingresos del lanzamiento {no}",
            f"launch:{no}",
        ),
    )


def main() -> None:
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(
            "insert into team (id, code, name) values (%s, %s, %s) on conflict do nothing",
            (TEAM, CODE, NAME),
        )
    c = httpx.Client(base_url=API, timeout=10)
    h = {"Authorization": "Bearer " + c.post("/auth/login", json={"code": CODE}).json()["token"]}
    if c.get("/form", headers=h).json()["version"] > 0:
        print(f"{NAME} ya tiene datos. Código: {CODE}")
        return

    def ok(r: httpx.Response) -> dict:
        if r.status_code >= 300:
            sys.exit(f"{r.request.method} {r.request.url} → {r.status_code} {r.text}")
        return r.json()

    ok(
        c.post(
            "/form",
            headers=h,
            json={
                "fields": {
                    "name": "Pilates Ya",
                    "problem": "Las clases de pilates reformer son caras y hay que reservar con semanas.",
                    "value_prop": "Reservá una clase suelta de reformer cerca tuyo, hoy, sin abono.",
                    "icp": "Mujeres de 25 a 40, trabajan en oficina, ya hicieron pilates y lo dejaron por precio u horario.",
                    "price_usd": 12,
                    "pricing_model": "Clase suelta",
                    "card_fee_pct": 6,
                    "variable_cost_usd": 7,
                    "zones": ["CABA", "GBA Sur"],
                    "channels": ["Instagram Ads", "Influencer nano (yoga)"],
                }
            },
        )
    )
    c.get("/cash", headers=h)  # opens the ledger with the starting cash
    ok(
        c.post(
            "/hypotheses",
            headers=h,
            json={
                "statement": "Quien dejó pilates por precio vuelve si puede pagar clase suelta a USD 12",
                "riskiest": True,
            },
        )
    )
    ok(
        c.post(
            "/hypotheses",
            headers=h,
            json={
                "statement": "Las nano influencers de yoga traen clientes más baratos que los anuncios"
            },
        )
    )
    ok(
        c.post(
            "/workspace",
            headers=h,
            json={
                "name": "Pilates Ya",
                "tagline": "Clases sueltas de reformer, cerca y hoy.",
                "description": "Marketplace de cupos libres en estudios de pilates reformer. Los estudios "
                "llenan huecos de su grilla y las alumnas pagan solo la clase que toman.",
                "landing_url": "https://pilatesya.example",
            },
        )
    )

    with psycopg.connect(DSN, autocommit=True) as conn:
        launch(conn, 1, 1, 2000, LAUNCH_1)

    inbox = ok(c.get("/cases", headers=h))
    zona = next(x for x in inbox if x["case_id"] == "zona-fria")
    ok(
        c.post(
            f"/cases/{zona['id']}/resolution",
            headers=h,
            json={
                "diagnosis": "En GBA Sur la mayoría de los alcanzados no podía pagar USD 12 por clase y "
                "nuestros estudios están en CABA: el viaje mata la propuesta de 'cerca y hoy'.",
                "answers": {
                    "hypotheses": "1) Precio vs ingreso. 2) No hay estudios cerca. 3) El anuncio no llegó al ICP.",
                    "test": "Encuesta de comportamiento a 30 personas de GBA Sur sobre cómo y dónde entrenan.",
                },
                "evidence": [{"type": "launch", "id": "1"}],
                "options": [
                    {
                        "label": "Bajar precio en GBA Sur",
                        "pros": "Más volumen",
                        "cons": "Margen ya ajustado por la comisión",
                    },
                    {
                        "label": "Concentrarse en CABA",
                        "pros": "Convierte 7x",
                        "cons": "Mercado más chico",
                    },
                    {
                        "label": "Sumar estudios en GBA Sur",
                        "pros": "Resuelve la cercanía",
                        "cons": "Lleva semanas",
                    },
                ],
                "chosen": "Concentrarse en CABA",
                "rationale": "CABA convierte 3% contra 0,44%. Con la caja que tenemos no podemos sostener "
                "dos zonas; volvemos a GBA cuando tengamos estudios allá.",
                "form_changes": {
                    "zones": ["CABA"],
                    "channels": ["Influencer nano (yoga)", "Eventos universitarios"],
                },
            },
        )
    )
    hyps = ok(c.get("/hypotheses", headers=h))
    ok(
        c.post(
            f"/hypotheses/{hyps[1]['id']}/status",
            headers=h,
            json={
                "status": "validated",
                "note": "CAC de influencers USD 33 contra USD 64 de anuncios.",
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
                "expected": "Unas 80 ventas repartidas entre CABA y GBA Sur.",
                "happened": "40 ventas, 36 en CABA. Los anuncios salieron el doble de caros que las influencers.",
                "change": "Solo CABA, más presupuesto a influencers y probamos eventos universitarios.",
            },
        )
    )

    with psycopg.connect(DSN, autocommit=True) as conn:
        launch(conn, 2, 2, 1800, LAUNCH_2)
    ok(c.get("/cases", headers=h))
    print(f"{NAME} listo. Entrá con el código {CODE} en http://localhost:3000")


if __name__ == "__main__":
    main()
