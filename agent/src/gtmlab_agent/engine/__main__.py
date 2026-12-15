"""Engine CLI, no database (spec 003 design §2.1, §2.9).

Usage:
    python -m gtmlab_agent.engine market --summary [--config PATH] [--seed N] [-n N]
    python -m gtmlab_agent.engine run CANVAS.yaml --budget BUDGET.yaml
        [--team-id X] [--launch-no N] [--vertical V] [--budget-factor F] [--json]

`run` is plan B (NFR-05): keyword classifier, generated market, one launch, no database.
"""

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

from gtmlab_agent.engine import channels as ch
from gtmlab_agent.engine import config as market_config
from gtmlab_agent.engine.affinity import load_affinity_config
from gtmlab_agent.engine.launch import run_launch
from gtmlab_agent.engine.market import Persona, dataset_hash, generate

DEFAULT_CONFIG = Path(__file__).parents[4] / "config" / "market.yaml"


def _table(title: str, rows: list[tuple[str, float, float]]) -> list[str]:
    out = [f"\n{title}", f"  {'':<26}{'objetivo':>10}{'real':>10}"]
    out += [f"  {k:<26}{t * 100:>9.1f}%{o * 100:>9.1f}%" for k, t, o in rows]
    return out


def summary(
    cfg: market_config.MarketConfig, personas: Sequence[Persona], seed: int, secs: float
) -> str:
    n = len(personas)
    zones = Counter(p.zone for p in personas)
    bands = Counter(cfg.band_of(p.age).id for p in personas)
    nse = Counter(p.nse for p in personas)
    adopters = Counter(p.adopter for p in personas)
    interests = Counter(i for p in personas for i in p.interests)
    band_w = {b.id: b.weight for b in cfg.age_bands}
    lines = [
        f"Mercado sintético: {n} personas, seed {seed}, generado en {secs:.2f} s",
        f"config_hash  {cfg.config_hash}",
        f"dataset_hash {dataset_hash(personas)}",
    ]
    lines += _table("Zonas", [(z.id, z.weight, zones[z.id] / n) for z in cfg.zones])
    lines += _table("Edades", [(b.id, b.weight, bands[b.id] / n) for b in cfg.age_bands])
    nse_target = {x.id: sum(z.weight * z.nse_weights[x.id] for z in cfg.zones) for x in cfg.nse}
    lines += _table("NSE", [(x.id, nse_target[x.id], nse[x.id] / n) for x in cfg.nse])
    lines.append("\nPresupuesto mensual por NSE (USD)")
    for x in cfg.nse:
        budgets = [p.budget_usd for p in personas if p.nse == x.id]
        avg = mean(budgets) if budgets else 0.0
        lines.append(
            f"  {x.id:<26}{x.budget_min:>8.0f} a {x.budget_max:<6.0f} promedio {avg:>7.2f}"
        )
    lines += _table(
        "Adoptantes (Rogers)", [(a.id, a.share, adopters[a.id] / n) for a in cfg.adopters]
    )
    lines.append("\nUso de canales por edad (real)")
    lines.append("  " + " " * 20 + "".join(f"{b.id:>8}" for b in cfg.age_bands))
    for c in cfg.channels:
        cells = []
        for b in cfg.age_bands:
            in_band = [p for p in personas if b.min <= p.age <= b.max]
            share = sum(c.id in p.channels for p in in_band) / (len(in_band) or 1)
            cells.append(f"{share * 100:>7.1f}%")
        lines.append(f"  {c.id:<20}" + "".join(cells))
    for vid, items in cfg.verticals.items():
        rows = [
            (i.id, sum(band_w[b] * p for b, p in i.by_band.items()), interests[i.id] / n)
            for i in items
        ]
        lines += _table(f"Intereses vertical {vid}", rows)
    return "\n".join(lines)


def _yaml(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(doc, dict):
        raise SystemExit(f"{path}: tiene que ser un mapa YAML")
    return doc


def _buys(raw: Any, kind: type[ch.InfluencerBuy] | type[ch.EventBuy]) -> tuple[Any, ...]:
    out = []
    for item in raw or []:
        if isinstance(item, dict):
            out.append(kind(str(item["id"]), item.get("shared_with")))
        else:
            out.append(kind(str(item)))
    return tuple(out)


def budget_from_yaml(doc: dict[str, Any]) -> ch.Budget:
    """`{instagram_usd, tiktok_usd, influencers: [id | {id, shared_with}], events: [...]}`."""
    return ch.Budget(
        instagram_usd=float(doc.get("instagram_usd") or 0),
        tiktok_usd=float(doc.get("tiktok_usd") or 0),
        influencers=_buys(doc.get("influencers"), ch.InfluencerBuy),
        events=_buys(doc.get("events"), ch.EventBuy),
    )


def _money(v: float | None) -> str:
    return "s/d" if v is None else f"USD {v:,.2f}"


def traction_sheet(t: dict[str, Any], warnings: Sequence[str] = ()) -> str:
    """The traction sheet as plain text, Spanish labels (plan B, design §2.9)."""
    cac = _money(t["cac"]) if t.get("cac_defined", True) else "s/d (sin compradores)"
    ltv_cac = "s/d" if t.get("ltv_cac") is None else f"{t['ltv_cac']:.2f}"
    lines = [
        "Hoja de tracción",
        f"  {'Alcance':<24}{t['reach']:>12,}",
        f"  {'Clics':<24}{t['clicks']:>12,}",
        f"  {'Compradores':<24}{t['buyers']:>12,}",
        f"  {'Conversión':<24}{t['conversion']:>11.2f}%",
        f"  {'Gasto':<24}{_money(t['spend_usd']):>12}",
        f"  {'CAC':<24}{cac:>12}",
        f"  {'Ingresos del mes':<24}{_money(t['revenue_usd']):>12}",
        f"  {'LTV (precio × 12)':<24}{_money(t['ltv_usd']):>12}",
        f"  {'LTV/CAC':<24}{ltv_cac:>12}",
        f"  {'PMF (afinidad ≥ 85)':<24}{t['pmf_pct']:>11}%",
        f"  {'Referidos':<24}{t['referrals']['referred']:>12,}"
        f"  ({t['referrals']['buyers']} compraron)",
        "\nPor zona",
        f"  {'':<14}{'alcance':>10}{'compran':>10}{'conv.':>9}",
    ]
    lines += [
        f"  {z['zone']:<14}{z['reached']:>10,}{z['buyers']:>10,}{z['conversion']:>8.2f}%"
        for z in t["by_zone"]
    ] or ["  (no llegaste a nadie)"]
    lines += ["\nPor canal", f"  {'':<40}{'gasto':>12}{'alcance':>9}{'compran':>9}{'CAC':>12}"]
    lines += [
        f"  {c['channel'][:39]:<40}{_money(c['spend_usd']):>12}{c['reached']:>9,}"
        f"{c['buyers']:>9,}{_money(c['cac'] if c['buyers'] else None):>12}"
        for c in t["by_channel"]
    ] or ["  (no compraste ningún canal)"]
    lines.append("\nPor qué no compraron")
    lines += [f"  {r['count']:>7,}  {r['label_es']}" for r in t["reasons"]] or ["  (nadie)"]
    if warnings:
        lines.append("\nOjo")
        lines += [f"  - {w}" for w in warnings]
    lines.append(f"\nmotor {t['engine_version']}, inputs_hash {t['inputs_hash']}")
    return "\n".join(lines)


def run(args: argparse.Namespace) -> int:
    from gtmlab_agent.classify import canvas_input, classify_keywords, load_config

    market = market_config.load(args.config)
    canvas = _yaml(args.canvas)
    vertical = args.vertical or canvas.get("vertical")
    cf = classify_keywords(canvas_input(canvas, vertical), load_config(args.config))
    try:
        result = run_launch(
            generate(market),
            cf,
            budget_from_yaml(_yaml(args.budget)),
            team_id=args.team_id,
            launch_no=args.launch_no,
            market_cfg=market,
            affinity_cfg=load_affinity_config(args.config),
            channel_cfg=ch.load(args.config, market),
            budget_factor=args.budget_factor,
        )
    except ValueError as e:
        print(f"No se pudo lanzar: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result.traction, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(traction_sheet(result.traction, result.warnings))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gtmlab_agent.engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("market", help="generate the market and print its distributions")
    m.add_argument("--summary", action="store_true", help="print distributions vs config")
    m.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    m.add_argument("--seed", type=int, default=None)
    m.add_argument("-n", type=int, default=None)
    r = sub.add_parser("run", help="run one launch from a canvas file (plan B, no database)")
    r.add_argument("canvas", type=Path, help="canvas YAML (Lab fields, optional vertical)")
    r.add_argument("--budget", type=Path, required=True, help="budget YAML")
    r.add_argument("--team-id", default="plan-b")
    r.add_argument("--launch-no", type=int, default=1)
    r.add_argument("--vertical", default=None, help="a | b | c (overrides the canvas file)")
    r.add_argument("--budget-factor", type=float, default=1.0, help="market event factor")
    r.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    r.add_argument("--json", action="store_true", help="print the traction JSON")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        return run(args)

    cfg = market_config.load(args.config)
    seed = cfg.seed if args.seed is None else args.seed
    n = cfg.n if args.n is None else args.n
    t0 = time.perf_counter()
    personas = generate(cfg, seed=seed, n=n)
    secs = time.perf_counter() - t0
    if args.summary:
        print(summary(cfg, personas, seed, secs))
    else:
        print(f"{len(personas)} personas, seed {seed}, dataset_hash {dataset_hash(personas)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
