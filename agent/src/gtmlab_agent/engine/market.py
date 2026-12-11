"""Synthetic market: deterministic persona generation (spec 003 design §2.1, NFR-02, A-03).

Only `random.Random.random()` is used, because Python guarantees that method's sequence for a
given seed across versions; `randint`, `choices` and friends are not covered by that promise.
"""

import hashlib
import json
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import accumulate
from random import Random

from gtmlab_agent.engine.config import DEFAULT_N, DEFAULT_SEED, MarketConfig

__all__ = ["DEFAULT_N", "DEFAULT_SEED", "Persona", "dataset_hash", "generate", "hash01"]


@dataclass(frozen=True)
class Persona:
    id: str
    zone: str
    age: int
    nse: str
    budget_usd: float  # monthly disposable, USD, 2 decimals
    adopter: str
    interests: frozenset[str]
    channels: frozenset[str]


def hash01(*parts: object) -> float:
    """Stable value in [0, 1) for the given parts: SHA-256 of their `str`s joined by U+001F,
    first 8 bytes as a big-endian integer over 2**64. Used for every deterministic pick."""
    digest = hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


class _Picker:
    """Weighted pick from one `random()` draw."""

    def __init__(self, items: dict[str, float]) -> None:
        self.keys = list(items)
        self.cum = list(accumulate(items.values()))

    def __call__(self, r: float) -> str:
        i = bisect_right(self.cum, r * self.cum[-1])
        return self.keys[min(i, len(self.keys) - 1)]


def generate(cfg: MarketConfig, seed: int = DEFAULT_SEED, n: int = DEFAULT_N) -> list[Persona]:
    """`n` personas from `cfg`. Same config, seed and n give the same list, always.

    Draw order per persona is fixed (zone, age band, age, NSE, budget, adopter, each channel, each
    interest in config order), and every draw happens even when its probability is 0 or 1, so
    adding a zero-probability item never shifts the rest of the stream.
    """
    rng = Random(seed)
    rand = rng.random
    zone = _Picker(cfg.zone_weights)
    nse_by_zone = {z.id: _Picker(z.nse_weights) for z in cfg.zones}
    band = _Picker({b.id: b.weight for b in cfg.age_bands})
    bands = {b.id: b for b in cfg.age_bands}
    nses = {x.id: x for x in cfg.nse}
    adopter = _Picker({a.id: a.share for a in cfg.adopters})
    channels = [(c.id, c.usage) for c in cfg.channels]
    interests = [(i.id, i.by_band) for i in cfg.interests]

    out: list[Persona] = []
    for k in range(1, n + 1):
        z = zone(rand())
        b = bands[band(rand())]
        age = b.min + min(int(rand() * (b.max - b.min + 1)), b.max - b.min)
        level = nses[nse_by_zone[z](rand())]
        budget = round(level.budget_min + rand() * (level.budget_max - level.budget_min), 2)
        a = adopter(rand())
        chans = frozenset(cid for cid, usage in channels if rand() < usage[b.id])
        ints = frozenset(iid for iid, by_band in interests if rand() < by_band[b.id])
        out.append(Persona(f"p{k:05d}", z, age, level.id, budget, a, ints, chans))
    return out


def persona_record(p: Persona) -> dict[str, object]:
    """Canonical plain form (sorted sets, budget as a 2-decimal string) for hashing and storage."""
    return {
        "id": p.id,
        "zone": p.zone,
        "age": p.age,
        "nse": p.nse,
        "budget_usd": f"{p.budget_usd:.2f}",
        "adopter": p.adopter,
        "interests": sorted(p.interests),
        "channels": sorted(p.channels),
    }


def dataset_hash(personas: Iterable[Persona]) -> str:
    """SHA-256 over the canonical records in id order: the market's identity (NFR-02)."""
    h = hashlib.sha256()
    for p in sorted(personas, key=lambda p: p.id):
        rec = json.dumps(persona_record(p), ensure_ascii=False, separators=(",", ":"))
        h.update(rec.encode())
        h.update(b"\n")
    return h.hexdigest()


def shares(values: Sequence[str]) -> dict[str, float]:
    """Observed share per value, for summaries."""
    total = len(values) or 1
    counts: dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return {k: c / total for k, c in counts.items()}
