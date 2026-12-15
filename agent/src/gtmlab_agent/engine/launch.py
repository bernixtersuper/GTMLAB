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
`buyers / reach`.

Money is what the team pays (FR-16, #45): `cost_factors` maps a channel id to the share of its
list price this team pays (0.5 for a buy shared with its ally; missing means 1.0). `spend_usd`,
`by_channel[].spend_usd`, `cac` and `ltv_cac` use the paid amounts. Each `SpendLine` keeps the
list price and the paid amount; the launch service books the paid amount as a negative cash
entry.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any, NamedTuple

from gtmlab_agent.engine.affinity import REASONS, AffinityConfig, affinity, buys, reachable, refers
from gtmlab_agent.engine.channels import Budget, ChannelConfig, ChannelKind, ReachResult, reach
from gtmlab_agent.engine.config import MarketConfig
from gtmlab_agent.engine.feedback import build_feedback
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

ENGINE_VERSION = "003-launch-3"  # bump when a change to the engine can change a traction sheet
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
    paid_usd: float  # what this team pays: list price × cost factor, to the cent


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


_CENT = Decimal("0.01")


def _cost_record(cost_factors: Mapping[str, float]) -> dict[str, float]:
    """The factors that change a price (≠ 1.0), as JSON. Empty for a non-allied launch."""
    return {k: float(v) for k, v in sorted(cost_factors.items()) if float(v) != 1.0}


def _paid(list_usd: float, factor: float) -> float:
    """List price × factor, to the cent (Decimal, so the ledger and the sheet agree)."""
    if factor == 1.0:
        return round(list_usd, 2)
    return float((Decimal(str(round(list_usd, 2))) * Decimal(str(factor))).quantize(_CENT))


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
    cost_factors: Mapping[str, float] | None = None,
) -> str:
    """SHA-256 over everything that decides a traction sheet besides the personas.

    Covers the whole classified form (so two classifications of one canvas don't collide), the
    budget, team, launch number, event factor, cost factors (alliances, only those ≠ 1.0 and only
    when there are any, so a non-allied launch hashes as before), engine version and the market
    config hash (which also covers the `affinity` and `channel_buys` sections of market.yaml).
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
    if costs := _cost_record(cost_factors or {}):
        doc["cost_factors"] = costs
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
    cost_factors: Mapping[str, float] | None = None,
) -> LaunchResult:
    """Run one launch over `personas`. Same arguments, same result, byte for byte.

    `budget_factor` is the product of the broadcast market events in force (design §2.6).
    `cost_factors` maps a channel id in the budget to the share of its list price this team
    pays (FR-16 alliances); empty means every buy at list price.
    Raises `ValueError` from `channels.reach` for an unknown or repeated buy or a negative ad
    budget, and for a cost factor outside [0, 1] or naming a channel not in the budget.
    """
    by_id = {p.id: p for p in personas}
    paid = reach(personas, cf, budget, team_id=team_id, launch_no=launch_no, cfg=channel_cfg)
    factors = dict(cost_factors or {})
    if unknown := sorted(set(factors) - {c.id for c in paid.channels}):
        raise ValueError(f"cost factor for a channel not in the budget: {', '.join(unknown)}")
    if bad := sorted(k for k, v in factors.items() if not 0.0 <= float(v) <= 1.0):
        raise ValueError(f"cost factor outside [0, 1]: {', '.join(bad)}")
    paid_usd = {c.id: _paid(c.spend_usd, float(factors.get(c.id, 1.0))) for c in paid.channels}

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
        SpendLine(SPEND_CATEGORY[c.kind], round(c.spend_usd, 2), c.id, paid_usd[c.id])
        for c in paid.channels
        if c.spend_usd > 0
    ]
    spend_usd = round(sum(s.paid_usd for s in spend), 2)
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
            "spend_usd": paid_usd[c.id],
            "reached": len(c.reached),
            "buyers": channel_buyers[c.id],
            "cac": _cac(paid_usd[c.id], channel_buyers[c.id]),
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
    persona_reasons: dict[str, list[str]] = {}  # non-buyer id -> every code that explains them
    for pid in all_reached:
        if pid in buyer_set:
            continue
        a = score(by_id[pid])
        if buys(a.score, affinity_cfg):  # would have bought: the channel lost them
            counts[NO_CLICK.code] += 1
            persona_reasons[pid] = [NO_CLICK.code]
        else:
            for r in a.reasons:
                counts[r.code] += 1
            persona_reasons[pid] = [r.code for r in a.reasons]
    not_reached_ids = [
        p.id
        for p in personas
        if p.id not in reached
        and reachable(p, cf)
        and bool(p.interests & cf.interests)
        and cf.target_age_min <= p.age <= cf.target_age_max
    ]
    if not_reached_ids:
        counts[NOT_REACHED.code] = len(not_reached_ids)
        for pid in not_reached_ids:
            persona_reasons[pid] = [NOT_REACHED.code]
    labels = {
        **{c: r.label_es for c, r in REASONS.items()},
        NO_CLICK.code: NO_CLICK.label_es,
        NOT_REACHED.code: NOT_REACHED.label_es,
    }
    reasons = [
        {"code": code, "label_es": labels.get(code, code), "count": n}
        for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], _REASON_ORDER.get(kv[0], 99)))
    ]

    # each non-buyer speaks for the most common of their reason codes
    complaints = {
        pid: min(codes, key=lambda c: (-counts[c], _REASON_ORDER.get(c, 99)))
        for pid, codes in persona_reasons.items()
        if codes
    }
    feedback = build_feedback(
        team_id=team_id,
        launch_no=launch_no,
        price_usd=price,
        pricing_model=cf.pricing_model,
        personas=by_id,
        buyers=buyer_ids,
        complaints=complaints,
        code_counts=counts,
    )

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
        "feedback": feedback,
        "referrals": {"buyers": len(referral_buyers), "referred": len(referred)},
        "engine_version": ENGINE_VERSION,
        "inputs_hash": inputs_hash(
            cf,
            budget,
            team_id=team_id,
            launch_no=launch_no,
            budget_factor=budget_factor,
            market_cfg=market_cfg,
            cost_factors=factors,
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
