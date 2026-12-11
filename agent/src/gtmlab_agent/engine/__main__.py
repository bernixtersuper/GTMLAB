"""Engine CLI, no database (spec 003 design §2.1, §2.9).

Usage: python -m gtmlab_agent.engine market --summary [--config PATH] [--seed N] [-n N]
"""

import argparse
import sys
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from statistics import mean

from gtmlab_agent.engine import config as market_config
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
        f"Mercado sintético: {n} personas · seed {seed} · generado en {secs:.2f} s",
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
        lines.append(f"  {x.id:<26}{x.budget_min:>8.0f}–{x.budget_max:<6.0f} promedio {avg:>7.2f}")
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


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gtmlab_agent.engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("market", help="generate the market and print its distributions")
    m.add_argument("--summary", action="store_true", help="print distributions vs config")
    m.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    m.add_argument("--seed", type=int, default=None)
    m.add_argument("-n", type=int, default=None)
    args = ap.parse_args(argv)

    cfg = market_config.load(args.config)
    seed = cfg.seed if args.seed is None else args.seed
    n = cfg.n if args.n is None else args.n
    t0 = time.perf_counter()
    personas = generate(cfg, seed=seed, n=n)
    secs = time.perf_counter() - t0
    if args.summary:
        print(summary(cfg, personas, seed, secs))
    else:
        print(f"{len(personas)} personas · seed {seed} · dataset_hash {dataset_hash(personas)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
