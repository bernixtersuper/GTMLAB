"""config/market.yaml → validated dataclasses (spec 003 design §2.1, A-03)."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_SEED = 20261218
DEFAULT_N = 10_000


class MarketConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Zone:
    id: str
    weight: float
    nse_weights: dict[str, float]  # this zone's NSE mix (the global shares if not overridden)


@dataclass(frozen=True)
class AgeBand:
    id: str
    min: int
    max: int
    weight: float


@dataclass(frozen=True)
class NseLevel:
    id: str
    label_es: str
    share: float
    budget_min: float
    budget_max: float
    source: str


@dataclass(frozen=True)
class Adopter:
    id: str
    label_es: str
    share: float


@dataclass(frozen=True)
class Channel:
    id: str
    label_es: str
    usage: dict[str, float]  # age band id -> probability the persona uses it
    source: str


@dataclass(frozen=True)
class Interest:
    id: str
    vertical: str
    label_es: str
    prevalence: float
    age_skew: str
    source: str
    by_band: dict[str, float]  # age band id -> probability, after the normalised skew and clipping


@dataclass(frozen=True)
class MarketConfig:
    version: int
    seed: int
    n: int
    zones: list[Zone]
    age_bands: list[AgeBand]
    nse: list[NseLevel]
    adopters: list[Adopter]
    channels: list[Channel]
    verticals: dict[str, list[Interest]]
    config_hash: str  # SHA-256 of the canonical JSON of the parsed YAML (comments don't count)

    @property
    def interests(self) -> list[Interest]:
        return [i for v in self.verticals.values() for i in v]

    @property
    def zone_weights(self) -> dict[str, float]:
        return {z.id: z.weight for z in self.zones}

    def band_of(self, age: int) -> AgeBand:
        for b in self.age_bands:
            if b.min <= age <= b.max:
                return b
        raise ValueError(f"age {age} outside every band")


def _shares(what: str, items: dict[str, float]) -> None:
    if any(v < 0 for v in items.values()):
        raise MarketConfigError(f"{what}: negative share")
    if abs(sum(items.values()) - 1) > 1e-3:
        raise MarketConfigError(f"{what}: shares sum to {sum(items.values()):.4f}, not 1")


def _prob(what: str, v: Any) -> float:
    f = float(v)
    if not 0 <= f <= 1:
        raise MarketConfigError(f"{what}: {f} is not in [0, 1]")
    return f


def parse(doc: dict[str, Any]) -> MarketConfig:
    try:
        return _parse(doc)
    except (KeyError, TypeError) as e:
        raise MarketConfigError(f"market config: missing or malformed {e}") from e


def _parse(doc: dict[str, Any]) -> MarketConfig:
    nse = [
        NseLevel(
            id=str(n["id"]),
            label_es=str(n["label_es"]),
            share=float(n["share"]),
            budget_min=float(n["budget_usd"][0]),
            budget_max=float(n["budget_usd"][1]),
            source=str(n.get("source", "estimate")),
        )
        for n in doc["nse"]
    ]
    _shares("nse", {n.id: n.share for n in nse})
    for n in nse:
        if not 0 <= n.budget_min <= n.budget_max:
            raise MarketConfigError(f"nse {n.id}: bad budget range")
    nse_ids = [n.id for n in nse]

    zones = []
    for z in doc["zones"]:
        mix = {k: float(v) for k, v in (z.get("nse") or {n.id: n.share for n in nse}).items()}
        if set(mix) != set(nse_ids):
            raise MarketConfigError(f"zone {z['id']}: nse mix must list {nse_ids}")
        _shares(f"zone {z['id']} nse", mix)
        zones.append(Zone(str(z["id"]), float(z["weight"]), {k: mix[k] for k in nse_ids}))
    _shares("zones", {z.id: z.weight for z in zones})

    bands = [
        AgeBand(str(b["id"]), int(b["min"]), int(b["max"]), float(b["weight"]))
        for b in doc["age_bands"]
    ]
    _shares("age_bands", {b.id: b.weight for b in bands})
    for prev, nxt in zip(bands, bands[1:], strict=False):
        if nxt.min != prev.max + 1:
            raise MarketConfigError(f"age_bands: {prev.id} and {nxt.id} are not contiguous")
    band_ids = [b.id for b in bands]

    adopters = [
        Adopter(str(a["id"]), str(a["label_es"]), float(a["share"])) for a in doc["adopters"]
    ]
    _shares("adopters", {a.id: a.share for a in adopters})

    def by_band(what: str, m: dict[str, Any]) -> dict[str, float]:
        if set(m) != set(band_ids):
            raise MarketConfigError(f"{what}: needs exactly the age bands {band_ids}")
        return {b: float(m[b]) for b in band_ids}

    channels = []
    for c in doc["channels"]:
        usage = by_band(f"channel {c['id']}", c["usage"])
        for b, v in usage.items():
            _prob(f"channel {c['id']} {b}", v)
        channels.append(
            Channel(str(c["id"]), str(c["label_es"]), usage, str(c.get("source", "estimate")))
        )

    weights = {b.id: b.weight for b in bands}
    skews: dict[str, dict[str, float]] = {}
    for name, raw in doc["age_skews"].items():
        m = by_band(f"age_skew {name}", raw)
        mean = sum(weights[b] * m[b] for b in band_ids)
        if mean <= 0:
            raise MarketConfigError(f"age_skew {name}: all zero")
        skews[name] = {b: m[b] / mean for b in band_ids}

    verticals: dict[str, list[Interest]] = {}
    seen: set[str] = set()
    for vid, items in doc["verticals"].items():
        out = []
        for i in items:
            iid = str(i["id"])
            if iid in seen:
                raise MarketConfigError(f"interest {iid}: duplicated")
            seen.add(iid)
            skew = str(i.get("age_skew", "neutral"))
            if skew not in skews:
                raise MarketConfigError(f"interest {iid}: unknown age_skew {skew}")
            prevalence = _prob(f"interest {iid} prevalence", i["prevalence"])
            out.append(
                Interest(
                    id=iid,
                    vertical=str(vid),
                    label_es=str(i["label_es"]),
                    prevalence=prevalence,
                    age_skew=skew,
                    source=str(i.get("source") or "estimate"),
                    by_band={b: min(1.0, prevalence * skews[skew][b]) for b in band_ids},
                )
            )
        verticals[str(vid)] = out

    seed, size = int(doc.get("seed", DEFAULT_SEED)), int(doc.get("n", DEFAULT_N))
    if size < 1:
        raise MarketConfigError("n must be positive")
    canonical = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return MarketConfig(
        version=int(doc.get("version", 1)),
        seed=seed,
        n=size,
        zones=zones,
        age_bands=bands,
        nse=nse,
        adopters=adopters,
        channels=channels,
        verticals=verticals,
        config_hash=hashlib.sha256(canonical.encode()).hexdigest(),
    )


def load(path: Path) -> MarketConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise MarketConfigError(f"{path}: not a mapping")
    return parse(doc)
