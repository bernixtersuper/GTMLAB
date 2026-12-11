"""One launch: purchase, one referral round and the traction sheet (spec 003 design §2.5,
FR-17, NFR-02, NFR-03; roadmap C3, C4).

Pure and deterministic: no I/O, no randomness, no LLM (ADR-0001). The steps:

1. `channels.reach` picks who each buy in the budget reaches (sees it) and, of those, who
   clicks (two-step funnel, NFR-04): the channel decides who sees and who clicks.
2. A persona who clicked buys if `reachable` and `buys(affinity)`. Reached but not clicked
   never buys; the traction sheet counts them under `no_click` when affinity would have said yes.
3. Referral round: in first-click order, every paid buyer that `refers` names up to 2 personas
   in the same zone who share one of the referrer's interests and nobody reached yet, ranked by
   `hash01(team_id, launch_no, 'ref', referrer id, persona id)`. A referred persona buys if
   `buys(affinity)`. Referred personas don't refer again (one round).
4. The traction sheet, in the `launch.traction` JSON shape the web reads (web/lib/types.ts
   `Launch`) plus `ltv_cac`, `cac_defined`, `referrals`, `spend_usd`, `engine_version` and
   `inputs_hash`.

Referred personas count as reached: they show up in `reach`, in `by_zone` and in the
"Boca a boca" row of `by_channel` (spend 0), so `buyers <= reach` and conversion stays
`buyers / reach`. Spend lines carry list prices; the launch service applies the alliance split
(FR-16) and books them as negative cash entries.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any, NamedTuple

from gtmlab_agent.engine.affinity import REASONS, AffinityConfig, affinity, buys, reachable, refers
from gtmlab_agent.engine.channels import Budget, ChannelConfig, ChannelKind, ReachResult, reach
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.market import Persona, hash01
from gtmlab_agent.engine.types import Affinity, ClassifiedForm, Reason

__all__ = [
    "ENGINE_VERSION",
    "LTV_MONTHS",
    "NOT_REACHED",
    "NO_CLICK",
    "PMF_THRESHOLD",
    "REFERRALS_PER_BUYER",
    "WORD_OF_MOUTH_LABEL",
    "LaunchResult",
    "SpendLine",
    "budget_record",
    "inputs_hash",
    "run_launch",
]

ENGINE_VERSION = "003-launch-2"  # bump when a change to the engine can change a traction sheet
LTV_MONTHS = 12  # propuesta: LTV = price × 12, no churn
PMF_THRESHOLD = 85  # Sean Ellis proxy: share of buyers who'd be "very disappointed" without it
REFERRALS_PER_BUYER = 2  # roadmap C3
WORD_OF_MOUTH_LABEL = "Boca a boca"
NOT_REACHED = Reason("not_reached", "No se enteró por ningún canal")
NO_CLICK = Reason("no_click", "Lo vio pero no hizo clic")
_REASON_ORDER = {code: i for i, code in enumerate([*REASONS, NO_CLICK.code, NOT_REACHED.code])}

# cash_entry.category (migration 006) per channel kind
SPEND_CATEGORY: dict[ChannelKind, str] = {
    "ads": "launch",
    "event": "launch",
    "influencer": "influencer",
}


class SpendLine(NamedTuple):
    category: str  # cash_entry category: launch (ads, events) | influencer
    amount_usd: float  # list price, positive; before the alliance split
    ref: str  # channel id (ad id, influencer id or event id)


@dataclass(frozen=True)
class LaunchResult:
    traction: dict[str, Any]  # launch.traction JSON, ready for json.dumps
    spend: list[SpendLine]  # in budget order: ads, influencers, events; zero-cost buys omitted
    revenue_usd: float  # buyers × price for this launch (one month)
    reach: ReachResult  # paid reach, per channel
    referrals: dict[str, tuple[str, ...]]  # referrer id -> referred ids, in pick order
    buyer_ids: tuple[str, ...]  # paid buyers in first-touch order, then referral buyers
    warnings: tuple[str, ...]  # Spanish copy for the team (from channels.reach)


def budget_record(b: Budget) -> dict[str, Any]:
    """The budget as JSON (hashed into `inputs_hash`, stored in `launch.budget`)."""
    return {
        "instagram_usd": float(b.instagram_usd),
        "tiktok_usd": float(b.tiktok_usd),
        "influencers": [asdict(i) for i in b.influencers],
        "events": [asdict(e) for e in b.events],
    }


def _form_record(cf: ClassifiedForm) -> dict[str, Any]:
    d = asdict(cf)
    for k in ("interests", "nse", "zones"):
        d[k] = sorted(d[k])
    return d


def inputs_hash(
    cf: ClassifiedForm,
    budget: Budget,
    *,
    team_id: str,
    launch_no: int,
    budget_factor: float,
    market_cfg: MarketConfig,
) -> str:
    """SHA-256 over everything that decides a traction sheet besides the personas.

    Covers the whole classified form (so two classifications of one canvas don't collide), the
    budget, team, launch number, event factor, engine version and the market config hash (which
    also covers the `affinity` and `channel_buys` sections of market.yaml).
    """
    doc = {
        "engine_version": ENGINE_VERSION,
        "market_config_hash": market_cfg.config_hash,
        "form": _form_record(cf),
        "budget": budget_record(budget),
        "team_id": team_id,
        "launch_no": launch_no,
        "budget_factor": float(budget_factor),
    }
    canonical = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _pct(part: int, whole: int) -> float:
    return round(part / whole * 100, 2) if whole else 0.0


def _cac(spend: float, buyers: int) -> float:
    return round(spend / buyers, 2) if buyers else 0.0


def run_launch(
    personas: Sequence[Persona],
    cf: ClassifiedForm,
    budget: Budget,
    *,
    team_id: str,
    launch_no: int,
    market_cfg: MarketConfig,
    affinity_cfg: AffinityConfig,
    channel_cfg: ChannelConfig,
    budget_factor: float = 1.0,
) -> LaunchResult:
    """Run one launch over `personas`. Same arguments, same result, byte for byte.

    `budget_factor` is the product of the broadcast market events in force (design §2.6).
    Raises `ValueError` from `channels.reach` for an unknown or repeated buy or a negative ad
    budget.
    """
    by_id = {p.id: p for p in personas}
    paid = reach(personas, cf, budget, team_id=team_id, launch_no=launch_no, cfg=channel_cfg)

    scores: dict[str, Affinity] = {}

    def score(p: Persona) -> Affinity:
        a = scores.get(p.id)
        if a is None:
            a = scores[p.id] = affinity(p, cf, budget_factor=budget_factor, cfg=affinity_cfg)
        return a

    def bought(p: Persona) -> bool:
        return reachable(p, cf) and buys(score(p).score, affinity_cfg)

    paid_buyers = [pid for pid in paid.clicked if bought(by_id[pid])]

    # ---- referral round ----
    reached: set[str] = set(paid.reached)
    index: dict[tuple[str, str], list[Persona]] = defaultdict(list)
    if any(refers(score(by_id[pid]).score, affinity_cfg) for pid in paid_buyers):
        for p in personas:
            if reachable(p, cf):
                for i in p.interests:
                    index[(p.zone, i)].append(p)
    referrals: dict[str, tuple[str, ...]] = {}
    for rid in paid_buyers:
        referrer = by_id[rid]
        if not refers(score(referrer).score, affinity_cfg):
            continue
        candidates = {
            p.id
            for i in referrer.interests
            for p in index.get((referrer.zone, i), ())
            if p.id not in reached
        }
        picked = sorted(
            candidates, key=lambda pid: (hash01(team_id, launch_no, "ref", rid, pid), pid)
        )
        picked = picked[:REFERRALS_PER_BUYER]
        if picked:
            referrals[rid] = tuple(picked)
            reached.update(picked)
    referred = [pid for pids in referrals.values() for pid in pids]
    referral_buyers = [pid for pid in referred if bought(by_id[pid])]

    buyer_ids = (*paid_buyers, *referral_buyers)
    buyer_set = set(buyer_ids)
    all_reached = [*paid.reached, *referred]
    n_reach, n_buyers = len(all_reached), len(buyer_ids)

    # ---- money ----
    spend = [
        SpendLine(SPEND_CATEGORY[c.kind], round(c.spend_usd, 2), c.id)
        for c in paid.channels
        if c.spend_usd > 0
    ]
    spend_usd = round(sum(s.amount_usd for s in spend), 2)
    price = float(cf.price_usd)
    revenue = round(n_buyers * price, 2)
    ltv = round(price * LTV_MONTHS, 2)
    cac = _cac(spend_usd, n_buyers)

    # ---- breakdowns ----
    zone_reached: dict[str, int] = defaultdict(int)
    zone_buyers: dict[str, int] = defaultdict(int)
    for pid in all_reached:
        z = by_id[pid].zone
        zone_reached[z] += 1
        zone_buyers[z] += pid in buyer_set
    by_zone = [
        {
            "zone": z.id,
            "reached": zone_reached[z.id],
            "buyers": zone_buyers[z.id],
            "conversion": _pct(zone_buyers[z.id], zone_reached[z.id]),
        }
        for z in market_cfg.zones
        if zone_reached[z.id] > 0
    ]

    channel_buyers: dict[str, int] = defaultdict(int)
    for pid in paid_buyers:
        channel_buyers[paid.first_click[pid]] += 1
    by_channel: list[dict[str, Any]] = [
        {
            "channel": c.label_es,
            "spend_usd": round(c.spend_usd, 2),
            "reached": len(c.reached),
            "buyers": channel_buyers[c.id],
            "cac": _cac(c.spend_usd, channel_buyers[c.id]),
        }
        for c in paid.channels
    ]
    if referred:
        by_channel.append(
            {
                "channel": WORD_OF_MOUTH_LABEL,
                "spend_usd": 0.0,
                "reached": len(referred),
                "buyers": len(referral_buyers),
                "cac": 0.0,
            }
        )

    counts: dict[str, int] = defaultdict(int)
    for pid in all_reached:
        if pid in buyer_set:
            continue
        a = score(by_id[pid])
        if buys(a.score, affinity_cfg):  # would have bought: the channel lost them
            counts[NO_CLICK.code] += 1
        else:
            for r in a.reasons:
                counts[r.code] += 1
    not_reached = sum(
        p.id not in reached
        and reachable(p, cf)
        and bool(p.interests & cf.interests)
        and cf.target_age_min <= p.age <= cf.target_age_max
        for p in personas
    )
    if not_reached:
        counts[NOT_REACHED.code] = not_reached
    labels = {
        **{c: r.label_es for c, r in REASONS.items()},
        NO_CLICK.code: NO_CLICK.label_es,
        NOT_REACHED.code: NOT_REACHED.label_es,
    }
    reasons = [
        {"code": code, "label_es": labels.get(code, code), "count": n}
        for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], _REASON_ORDER.get(kv[0], 99)))
    ]

    pmf = (
        round(100 * sum(score(by_id[pid]).score >= PMF_THRESHOLD for pid in buyer_ids) / n_buyers)
        if n_buyers
        else 0
    )

    traction: dict[str, Any] = {
        "reach": n_reach,
        "clicks": len(paid.clicked),  # unique personas who clicked (any paid channel)
        "buyers": n_buyers,
        "conversion": _pct(n_buyers, n_reach),
        "cac": cac,
        "cac_defined": n_buyers > 0,
        "revenue_usd": revenue,
        "ltv_usd": ltv,
        "ltv_cac": round(ltv / cac, 2) if cac > 0 else None,
        "pmf_pct": int(pmf),
        "spend_usd": spend_usd,
        "by_zone": by_zone,
        "by_channel": by_channel,
        "reasons": reasons,
        "referrals": {"buyers": len(referral_buyers), "referred": len(referred)},
        "engine_version": ENGINE_VERSION,
        "inputs_hash": inputs_hash(
            cf,
            budget,
            team_id=team_id,
            launch_no=launch_no,
            budget_factor=budget_factor,
            market_cfg=market_cfg,
        ),
    }
    return LaunchResult(
        traction=traction,
        spend=spend,
        revenue_usd=revenue,
        reach=paid,
        referrals=referrals,
        buyer_ids=buyer_ids,
        warnings=paid.warnings,
    )
