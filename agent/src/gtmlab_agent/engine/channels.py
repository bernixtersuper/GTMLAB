"""Channels: what a launch budget buys, who it reaches and who clicks (spec 003 design §2.4,
FR-17, NFR-04).

Two-step funnel (propuesta § "Calibración con datos reales"): a channel decides who **sees** the
product (`reached`) and, among them, who **clicks** (`clicked`); affinity then decides who of the
clickers buys (`launch.py`). Every number is in `channel_buys` of config/market.yaml.

- Ads buy real-world media: `clicks_real = budget / cpc`, `impressions_real = clicks_real / ctr`.
  The market is a panel where one persona stands for `people_per_persona` (K) real people, and
  each reached person sees the ad `ad_frequency` times, so
  `reached = impressions_real / (ad_frequency × K)` personas (capped by the channel's users in
  the served zones) and `clicked = reached × ctr × ad_frequency` (= `clicks_real / K`).
- Influencers: `reached = followers × reach_rate[tier]` personas with the influencer's interest,
  `clicked = reached × influencer_click_rate`.
- University events: fixed `reach` personas aged 18–25 in the event zone,
  `clicked = reached × event_engage_rate` (people who stop at the stand).

Pure and deterministic. Every pick is a sort by `hash01(team_id, launch_no, channel id,
persona id)` (clickers: channel id + "/click"), so the same personas, form and budget always
reach and click the same ids, in the same order. Spend is the list price of each buy; the 50 %
alliance split (FR-16) is applied by the launch service, which gets `shared_with` passed through
untouched.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, cast

import yaml

from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona, hash01
from gtmlab_agent.engine.types import ClassifiedForm

__all__ = [
    "AdChannel",
    "Budget",
    "ChannelConfig",
    "ChannelConfigError",
    "ChannelReach",
    "Event",
    "EventBuy",
    "Funnel",
    "Influencer",
    "InfluencerBuy",
    "ReachResult",
    "load",
    "parse",
    "reach",
]

SECTION = "channel_buys"
EVENT_AGE_MIN, EVENT_AGE_MAX = 18, 25
EVENT_CHANNEL = "university_events"
Tier = Literal["nano", "micro"]
TIER_FOLLOWERS: dict[str, tuple[int, int]] = {"nano": (1_000, 9_999), "micro": (10_000, 50_000)}
ChannelKind = Literal["ads", "influencer", "event"]


class ChannelConfigError(ValueError):
    pass


# ---- config ----


@dataclass(frozen=True)
class AdChannel:
    id: str
    label_es: str
    cpc_usd: float
    ctr: float
    uses_channel: str  # market channel id a persona must use


@dataclass(frozen=True)
class Influencer:
    id: str
    name: str
    interest: str
    followers: int
    tier: Tier
    zones: tuple[str, ...] | None  # None = every zone


@dataclass(frozen=True)
class Event:
    id: str
    label_es: str
    zone: str
    cost_usd: float
    reach: int


@dataclass(frozen=True)
class Funnel:
    """Scale and click rates of the two-step funnel (module docstring)."""

    people_per_persona: float = 40  # K: real people one persona stands for (ads only)
    ad_frequency: float = 2.5  # impressions per reached person
    influencer_click_rate: float = 0.06  # share of an influencer's reach that clicks
    event_engage_rate: float = 0.15  # share of an event's reach that stops at the stand
    interest_click_weight: float = 3  # odds of clicking, product interest vs none


@dataclass(frozen=True)
class ChannelConfig:
    ads: tuple[AdChannel, ...]
    influencers: tuple[Influencer, ...]
    events: tuple[Event, ...]
    cost_per_k_usd: float
    reach_rate: dict[str, float]  # tier -> share of followers reached
    funnel: Funnel = field(default_factory=Funnel)

    def influencer_cost(self, i: Influencer) -> float:
        return round(i.followers / 1000 * self.cost_per_k_usd, 2)

    def influencer_reach(self, i: Influencer) -> int:
        """Reach before capping by the available audience."""
        return round(i.followers * self.reach_rate[i.tier])

    def ad_reach(self, ad: AdChannel, usd: float) -> int:
        """Personas an ad budget reaches before capping by the channel's users."""
        impressions = _exact_div(usd, ad.cpc_usd) / ad.ctr
        return round(impressions / (self.funnel.ad_frequency * self.funnel.people_per_persona))

    def ad_impressions(self, ad: AdChannel, usd: float) -> int:
        """Real-world impressions the budget buys (reported, not used to pick personas)."""
        return round(_exact_div(usd, ad.cpc_usd) / ad.ctr)


def parse(section: dict[str, Any], market: MarketConfig) -> ChannelConfig:
    """`channel_buys` section → `ChannelConfig`, checked against the market's ids."""
    try:
        return _parse(section, market)
    except (KeyError, TypeError) as e:
        raise ChannelConfigError(f"{SECTION}: missing or malformed {e}") from e


def _parse(doc: dict[str, Any], market: MarketConfig) -> ChannelConfig:
    zones = {z.id for z in market.zones}
    market_channels = {c.id for c in market.channels}
    interests = {i.id for i in market.interests}
    seen: set[str] = set()

    def unique(cid: str) -> str:
        if cid in seen:
            raise ChannelConfigError(f"{SECTION}: id {cid} duplicated")
        seen.add(cid)
        return cid

    ads = []
    for a in doc["ads"]:
        ad = AdChannel(
            unique(str(a["id"])),
            str(a["label_es"]),
            float(a["cpc_usd"]),
            float(a["ctr"]),
            str(a["uses_channel"]),
        )
        if ad.cpc_usd <= 0 or not 0 < ad.ctr <= 1:
            raise ChannelConfigError(f"ad {ad.id}: cpc must be > 0 and ctr in (0, 1]")
        if ad.uses_channel not in market_channels:
            raise ChannelConfigError(f"ad {ad.id}: unknown channel {ad.uses_channel}")
        if f"{ad.id}_usd" not in Budget.__dataclass_fields__:
            raise ChannelConfigError(f"ad {ad.id}: Budget has no {ad.id}_usd field")
        ads.append(ad)

    rates = doc["influencer_rates"]
    reach_rate = {str(k): float(v) for k, v in rates["reach_rate"].items()}
    if set(reach_rate) != set(TIER_FOLLOWERS) or not all(0 < v <= 1 for v in reach_rate.values()):
        raise ChannelConfigError(f"influencer reach_rate needs {sorted(TIER_FOLLOWERS)} in (0, 1]")
    cost_per_k = float(rates["cost_per_k_usd"])
    if cost_per_k <= 0:
        raise ChannelConfigError("influencer cost_per_k_usd must be > 0")

    influencers = []
    for i in doc["influencers"]:
        iid = unique(str(i["id"]))
        tier = str(i["tier"])
        if tier not in TIER_FOLLOWERS:
            raise ChannelConfigError(f"influencer {iid}: unknown tier {tier}")
        followers = int(i["followers"])
        lo, hi = TIER_FOLLOWERS[tier]
        if not lo <= followers <= hi:
            raise ChannelConfigError(f"influencer {iid}: {followers} followers is not {tier}")
        if str(i["interest"]) not in interests:
            raise ChannelConfigError(f"influencer {iid}: unknown interest {i['interest']}")
        raw = i["zones"]
        inf_zones = None if raw == "all" else tuple(str(z) for z in raw)
        if inf_zones is not None and (not inf_zones or not set(inf_zones) <= zones):
            raise ChannelConfigError(f"influencer {iid}: zones must be 'all' or known zone ids")
        influencers.append(
            Influencer(
                iid, str(i["name"]), str(i["interest"]), followers, cast(Tier, tier), inf_zones
            )
        )

    events = []
    for e in doc["events"]:
        ev = Event(
            unique(str(e["id"])),
            str(e["label_es"]),
            str(e["zone"]),
            float(e["cost_usd"]),
            int(e["reach"]),
        )
        if ev.zone not in zones:
            raise ChannelConfigError(f"event {ev.id}: unknown zone {ev.zone}")
        if ev.cost_usd < 0 or ev.reach < 0:
            raise ChannelConfigError(f"event {ev.id}: cost and reach must be >= 0")
        events.append(ev)

    funnel = Funnel()
    if "funnel" in doc:
        raw = doc["funnel"]
        if not isinstance(raw, dict) or set(raw) - set(Funnel.__dataclass_fields__):
            raise ChannelConfigError(
                f"{SECTION}.funnel: expected {sorted(Funnel.__dataclass_fields__)}"
            )
        funnel = Funnel(**{k: float(v) for k, v in raw.items()})
        rates_ok = all(
            0 < getattr(funnel, k) <= 1 for k in ("influencer_click_rate", "event_engage_rate")
        )
        if (
            funnel.people_per_persona <= 0
            or funnel.ad_frequency < 1
            or funnel.interest_click_weight < 1
            or not rates_ok
        ):
            raise ChannelConfigError(
                f"{SECTION}.funnel: people_per_persona > 0, ad_frequency >= 1,"
                " interest_click_weight >= 1, rates in (0, 1]"
            )
    if any(a.ctr * funnel.ad_frequency > 1 for a in ads):
        raise ChannelConfigError(f"{SECTION}: ctr × ad_frequency must be <= 1")

    return ChannelConfig(
        tuple(ads), tuple(influencers), tuple(events), cost_per_k, reach_rate, funnel
    )


def load(path: Path, market: MarketConfig) -> ChannelConfig:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get(SECTION), dict):
        raise ChannelConfigError(f"{path}: no {SECTION} section")
    return parse(doc[SECTION], market)


# ---- budget and result ----


@dataclass(frozen=True)
class InfluencerBuy:
    id: str
    shared_with: str | None = None  # ally team id (FR-16); the cash split happens later


@dataclass(frozen=True)
class EventBuy:
    id: str
    shared_with: str | None = None


@dataclass(frozen=True)
class Budget:
    instagram_usd: float = 0.0
    tiktok_usd: float = 0.0
    influencers: Sequence[InfluencerBuy] = field(default_factory=tuple)
    events: Sequence[EventBuy] = field(default_factory=tuple)

    def ad_usd(self, ad_id: str) -> float:
        return float(getattr(self, f"{ad_id}_usd", 0.0))


@dataclass(frozen=True)
class ChannelReach:
    id: str  # ad id, influencer id or event id (unique across the config)
    kind: ChannelKind
    label_es: str
    spend_usd: float  # list price, before any alliance split
    reached: tuple[str, ...]  # persona ids who saw it, in pick order
    clicked: tuple[str, ...] = ()  # subset of `reached` who clicked / engaged, in click order
    impressions: int | None = None  # ads only: real-world impressions bought, reported
    shared_with: str | None = None

    @property
    def clicks(self) -> int:
        return len(self.clicked)


@dataclass(frozen=True)
class ReachResult:
    channels: tuple[ChannelReach, ...]  # fixed order: ads, influencers, events (budget order)
    reached: tuple[str, ...]  # union, in first-touch order
    first_touch: dict[str, str]  # persona id -> first channel id that reached them
    warnings: tuple[str, ...] = ()
    clicked: tuple[str, ...] = ()  # union of every channel's clickers, in first-click order
    first_click: dict[str, str] = field(default_factory=dict)  # persona id -> channel id

    @property
    def spend_usd(self) -> float:
        return round(sum(c.spend_usd for c in self.channels), 2)


# ---- reach ----


def _ranked(
    people: Iterable[Persona], team_id: str, launch_no: int, channel_id: str
) -> list[Persona]:
    return sorted(people, key=lambda p: (hash01(team_id, launch_no, channel_id, p.id), p.id))


def _exact_div(amount: float, price: float) -> float:
    """amount / price on the decimal values as written (1.2 / 0.4 is 3, not 2.9999…)."""
    return float(Decimal(str(amount)) / Decimal(str(price)))


def _clickers(
    reached: Sequence[Persona],
    rate: float,
    cf: ClassifiedForm,
    weight: float,
    team_id: str,
    launch_no: int,
    channel_id: str,
) -> tuple[str, ...]:
    """`round(len(reached) × rate)` of the reached: who clicks.

    Weighted sampling without replacement (Efraimidis–Spirakis, key `u ** (1 / w)`, largest
    first) on `u = hash01(team, launch, channel/click, persona)`: a persona with one of the
    product's interests is `weight` times as likely to click as one without. Deterministic.
    """
    n = round(len(reached) * rate)
    if n <= 0:
        return ()
    key = f"{channel_id}/click"

    def order(p: Persona) -> tuple[float, str]:
        w = weight if p.interests & cf.interests else 1.0
        return (-(hash01(team_id, launch_no, key, p.id) ** (1 / w)), p.id)

    return tuple(p.id for p in sorted(reached, key=order)[:n])


def reach(
    personas: Sequence[Persona],
    cf: ClassifiedForm,
    budget: Budget,
    *,
    team_id: str,
    launch_no: int,
    cfg: ChannelConfig,
) -> ReachResult:
    """Who each buy in `budget` reaches. A persona can be reached by several channels.

    Raises `ValueError` for an unknown influencer or event id, a repeated buy or a negative
    ad budget.
    """
    influencers = {i.id: i for i in cfg.influencers}
    events = {e.id: e for e in cfg.events}
    for kind, buys, known in (
        ("influencer", budget.influencers, influencers),
        ("evento", budget.events, events),
    ):
        ids = [b.id for b in buys]
        if unknown := [x for x in ids if x not in known]:
            raise ValueError(f"{kind} desconocido: {', '.join(unknown)}")
        if len(set(ids)) != len(ids):
            raise ValueError(f"{kind} repetido en el presupuesto")
    for ad in cfg.ads:
        if budget.ad_usd(ad.id) < 0:
            raise ValueError(f"el presupuesto de {ad.label_es} no puede ser negativo")

    served = [p for p in personas if p.zone in cf.zones]

    def rank(people: Iterable[Persona], channel_id: str) -> list[Persona]:
        return _ranked(people, team_id, launch_no, channel_id)

    def click(picked: Sequence[Persona], rate: float, channel_id: str) -> tuple[str, ...]:
        w = cfg.funnel.interest_click_weight
        return _clickers(picked, rate, cf, w, team_id, launch_no, channel_id)

    out: list[ChannelReach] = []
    warnings: list[str] = []
    if not cf.zones:
        warnings.append("No elegiste zonas de venta: ningún canal llega a nadie.")

    fn = cfg.funnel
    for ad in cfg.ads:
        usd = budget.ad_usd(ad.id)
        if usd <= 0:
            continue
        want = cfg.ad_reach(ad, usd)
        users = [p for p in served if ad.uses_channel in p.channels]
        targeted = [p for p in users if _targeted(p, cf)]
        rest = [p for p in users if not _targeted(p, cf)]
        picked = (rank(targeted, ad.id) + rank(rest, ad.id))[:want]
        if cf.zones and len(picked) < want:
            warnings.append(
                f"{ad.label_es}: tu presupuesto alcanzaba para {want} personas pero en tus zonas"
                f" hay {len(picked)} que usan el canal."
            )
        out.append(
            ChannelReach(
                ad.id,
                "ads",
                ad.label_es,
                round(usd, 2),
                tuple(p.id for p in picked),
                clicked=click(picked, ad.ctr * fn.ad_frequency, ad.id),
                impressions=cfg.ad_impressions(ad, usd),
            )
        )

    for ib in budget.influencers:
        inf = influencers[ib.id]
        zones = cf.zones if inf.zones is None else cf.zones & set(inf.zones)
        if cf.zones and not zones:
            warnings.append(
                f"{inf.name} tiene su comunidad en {', '.join(inf.zones or ())}, donde no vendés:"
                " no llega a nadie."
            )
        audience = [p for p in served if p.zone in zones and inf.interest in p.interests]
        picked = rank(audience, inf.id)[: cfg.influencer_reach(inf)]
        out.append(
            ChannelReach(
                inf.id,
                "influencer",
                inf.name,
                cfg.influencer_cost(inf),
                tuple(p.id for p in picked),
                clicked=click(picked, fn.influencer_click_rate, inf.id),
                shared_with=ib.shared_with,
            )
        )

    for eb in budget.events:
        ev = events[eb.id]
        audience = []
        if ev.zone in cf.zones:
            audience = [
                p
                for p in served
                if p.zone == ev.zone
                and EVENT_AGE_MIN <= p.age <= EVENT_AGE_MAX
                and EVENT_CHANNEL in p.channels
            ]
        elif cf.zones:
            warnings.append(f"{ev.label_es}: es en {ev.zone}, donde no vendés. No llega a nadie.")
        picked = rank(audience, ev.id)[: ev.reach]
        out.append(
            ChannelReach(
                ev.id,
                "event",
                ev.label_es,
                ev.cost_usd,
                tuple(p.id for p in picked),
                clicked=click(picked, fn.event_engage_rate, ev.id),
                shared_with=eb.shared_with,
            )
        )

    first_touch: dict[str, str] = {}
    first_click: dict[str, str] = {}
    for c in out:
        for pid in c.reached:
            first_touch.setdefault(pid, c.id)
        for pid in c.clicked:
            first_click.setdefault(pid, c.id)
    return ReachResult(
        tuple(out),
        tuple(first_touch),
        first_touch,
        tuple(warnings),
        clicked=tuple(first_click),
        first_click=first_click,
    )


def _targeted(p: Persona, cf: ClassifiedForm) -> bool:
    return bool(p.interests & cf.interests) and cf.target_age_min <= p.age <= cf.target_age_max
