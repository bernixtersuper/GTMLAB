"""Engine calibration over known ideas (spec 003 NFR-04, roadmap C5). No database, no network.

    make calibrate            # or: cd agent && uv run python scripts/calibrate.py [--ideas F]

Each idea in calibration_ideas.yaml is classified with the keyword classifier (plan B path,
NFR-05) and launched once through the engine on the generated market. The ideas are ranked by
CAC, lowest first (no buyers ranks last; ties by conversion): what it costs to win a customer is
what the market and the channels decide. LTV/CAC is printed but not ranked on, because the
engine's LTV is price × 12 with no churn, so raising the price always lifts LTV/CAC unless
buyers fall by more than the price rose (an overpriced idea would rank near the top). The run
exits 1 when:

- a `bad` idea ranks in the top 3;
- a `mid` idea converts outside CONVERSION_BAND (buyers / reach, %);
- a `good` or `mid` idea has no buyers or a CAC outside CAC_BAND (USD);
- an idea doesn't get a lower CAC than every idea it `beats` (targeting vs spray-and-pray);
- 3 launches with a good/mid idea's budget don't fit in the starting cash (config/cases.yaml).
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from gtmlab_agent.classify import canvas_input, classify_keywords, load_config
from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.__main__ import DEFAULT_CONFIG, budget_from_yaml
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.launch import run_launch
from gtmlab_agent.engine.market import generate

HERE = Path(__file__).parent
DEFAULT_IDEAS = HERE / "calibration_ideas.yaml"
CASES = DEFAULT_CONFIG.parent / "cases.yaml"
CONVERSION_BAND = (0.5, 5.0)  # % of reach; propuesta: "pocos puntos porcentuales"
CAC_BAND = (5.0, 60.0)  # USD, Argentine B2C
LAUNCHES = 3
TIERS = ("good", "mid", "bad")


@dataclass(frozen=True)
class Row:
    id: str
    tier: str
    interests: str
    market: str
    traction: dict[str, Any]
    spend: float
    beats: tuple[str, ...]

    @property
    def ltv_cac(self) -> float:
        return float(self.traction["ltv_cac"] or 0.0)

    @property
    def cac(self) -> float | None:
        return self.traction["cac"] if self.traction["buyers"] else None


def run_ideas(ideas_path: Path, config: Path) -> list[Row]:
    doc = yaml.safe_load(ideas_path.read_text(encoding="utf-8"))
    market = market_config.load(config)
    personas = generate(market)
    ccfg = load_config(config)
    acfg = load_affinity_config(config)
    chcfg = ch.load(config, market)
    rows = []
    for idea in doc["ideas"]:
        tier = idea["tier"]
        if tier not in TIERS:
            raise SystemExit(f"{idea['id']}: tier must be one of {TIERS}")
        canvas = idea["canvas"]
        cf = classify_keywords(canvas_input(canvas, canvas.get("vertical")), ccfg)
        result = run_launch(
            personas,
            cf,
            budget_from_yaml(idea["budget"]),
            team_id="calibracion",
            launch_no=1,
            market_cfg=market,
            affinity_cfg=acfg,
            channel_cfg=chcfg,
        )
        rows.append(
            Row(
                idea["id"],
                tier,
                ",".join(sorted(cf.interests)) or "-",
                cf.market,
                result.traction,
                result.traction["spend_usd"],
                tuple(idea.get("beats") or ()),
            )
        )
    return sorted(
        rows,
        key=lambda r: (r.cac is None, r.cac or 0.0, -r.traction["conversion"], r.id),
    )


def _money(v: float | None) -> str:
    return "s/d" if v is None else f"{v:,.2f}"


def table(rows: list[Row]) -> str:
    head = (
        f"{'#':>2} {'idea':<30}{'tier':<6}{'gasto':>9}{'alcance':>9}{'clics':>7}{'compran':>9}"
        f"{'conv%':>7}{'CAC':>9}{'LTV/CAC':>9}{'PMF%':>6}  intereses / mercado"
    )
    out = [head, "-" * len(head)]
    for i, r in enumerate(rows, 1):
        t = r.traction
        out.append(
            f"{i:>2} {r.id:<30}{r.tier:<6}{r.spend:>9,.0f}{t['reach']:>9,}{t['clicks']:>7,}"
            f"{t['buyers']:>9,}{t['conversion']:>7.2f}{_money(r.cac):>9}{r.ltv_cac:>9.2f}"
            f"{t['pmf_pct']:>6}  {r.interests} / {r.market}"
        )
    return "\n".join(out)


def check(rows: list[Row], starting_cash: float) -> list[str]:
    errors = []
    by_id = {r.id: r for r in rows}
    for i, r in enumerate(rows[:3], 1):
        if r.tier == "bad":
            errors.append(f"{r.id} es 'bad' y quedó #{i}")
    lo, hi = CONVERSION_BAND
    clo, chi = CAC_BAND
    for r in rows:
        t = r.traction
        if r.tier == "mid" and not lo <= t["conversion"] <= hi:
            errors.append(f"{r.id}: conversión {t['conversion']}% fuera de {lo} a {hi}%")
        if r.tier in ("good", "mid"):
            if r.cac is None:
                errors.append(f"{r.id}: '{r.tier}' sin compradores")
            elif not clo <= r.cac <= chi:
                errors.append(f"{r.id}: CAC USD {r.cac} fuera de USD {clo} a {chi}")
            if r.spend * LAUNCHES > starting_cash:
                errors.append(
                    f"{r.id}: {LAUNCHES} lanzamientos de USD {r.spend:,.0f} no entran en la caja"
                    f" inicial de USD {starting_cash:,.0f}"
                )
        for other in r.beats:
            o = by_id.get(other)
            if o is None:
                errors.append(f"{r.id}: beats {other}, que no existe")
            elif r.cac is None or (o.cac is not None and r.cac >= o.cac):
                errors.append(
                    f"{r.id} (CAC {_money(r.cac)}) no le gana a {other} ({_money(o.cac)})"
                )
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="calibrate")
    ap.add_argument("--ideas", type=Path, default=DEFAULT_IDEAS)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = ap.parse_args(argv)
    cash = float(yaml.safe_load(CASES.read_text(encoding="utf-8"))["game"]["starting_cash_usd"])
    rows = run_ideas(args.ideas, args.config)
    print(table(rows))
    by_tier = {
        tier: sorted(r.traction["conversion"] for r in rows if r.tier == tier) for tier in TIERS
    }
    print(
        "\nConversión mediana por tier: "
        + ", ".join(f"{t} {v[len(v) // 2]:.2f}%" for t, v in by_tier.items() if v)
    )
    errors = check(rows, cash)
    if errors:
        print("\nCalibración FALLÓ:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("\nCalibración OK (NFR-04).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
