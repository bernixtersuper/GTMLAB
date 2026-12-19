"""Launches through the market engine (spec 003 FR-17, NFR-03, design §2.5, §2.8).

Launches stack: by window `n` (which ends at `cierre-l{n}` from the saved schedule) a team may
have launched up to `n` times, and at most three in all. A team that missed window 1 can launch
twice in window 2; launch numbers stay sequential per team. The window of a launch is stored on its row. `book` writes one engine result in the caller's
transaction: a negative `cash_entry` per spend line, the `launch` row and the revenue entry. The
caller holds the per-team advisory lock (`company.lock_team`), so the launch count it checked
can't change underneath it; the `(team_id, launch_no)` primary key backs that up.

Seams for later tickets: `budget_factor` (broadcast market events, T-11) and
`shared_cost_factor` (alliances, T-16).
"""

import json
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from gtmlab_agent import alliances, company, engine_store, schedule
from gtmlab_agent.company import Conn, Game
from gtmlab_agent.engine import events
from gtmlab_agent.engine.channels import Budget, ChannelConfig
from gtmlab_agent.engine.launch import ENGINE_VERSION, LaunchResult, budget_record

MAX_LAUNCHES = 3
BUENOS_AIRES = timezone(timedelta(hours=-3))  # Argentina has no DST


# ---- window (design §2.8) ----


@dataclass(frozen=True)
class Window:
    """Where a team stands in the launch windows at one instant.

    Window `n` runs from the close of window `n-1` (or the start of the night) to
    `cierre-l{n}`. Unused launches stack: inside window `n` the team may launch while it has
    done fewer than `n` launches, so a missed window's launch carries over to the later ones.
    `extra` launches an organizer granted (`launch_grant`, 038) add to both bars: fewer than
    `n + extra` in window `n`, `MAX_LAUNCHES + extra` in total. Nothing after the last close."""

    launches_done: int
    window_no: int | None  # the window `now` is in; None after the last close or with no schedule
    closes_at: datetime | None  # close of that window
    launched_in_window: bool  # no launch left for this window: `launches_done >= window_no`
    next_opens_at: datetime | None  # when the following window opens (= `closes_at`), if any
    next_launch_no: int | None  # None once the three launches are done
    last_close: datetime | None = None  # close of the last window, for the message after it
    extra: int = 0  # launches an organizer granted on top of the three

    @property
    def max_launches(self) -> int:
        return MAX_LAUNCHES + self.extra

    @property
    def available(self) -> int:
        """Launches the team can run now, in this window."""
        if self.window_no is None or self.next_launch_no is None:
            return 0
        return max(0, min(self.window_no + self.extra, self.max_launches) - self.launches_done)

    @property
    def open(self) -> bool:
        return self.window_no is not None

    @property
    def can_launch(self) -> bool:
        return self.refusal() is None

    def refusal(self) -> str | None:
        """Why the team can't launch now, or None when it can."""
        if self.next_launch_no is None:
            return f"Ya hiciste los {self.max_launches} lanzamientos."
        if self.window_no is None or self.closes_at is None:
            if self.last_close is None:
                return "El cronograma no tiene cierres de lanzamiento. Avisale a la organización."
            at = self.last_close.astimezone(BUENOS_AIRES).strftime("%H:%M")
            return f"La última ventana de lanzamiento cerró a las {at}."
        if self.launched_in_window:
            at = self.closes_at.astimezone(BUENOS_AIRES).strftime("%H:%M")
            if self.next_opens_at is None:
                return "Ya lanzaste en esta ventana. No quedan más ventanas."
            return f"Ya lanzaste en esta ventana. La próxima ventana abre a las {at}."
        return None


def window_of(closes: list[datetime], at: datetime) -> int | None:
    """The window `at` falls in (1-based), or None after the last close."""
    n = 1 + sum(1 for c in closes if c <= at)
    return n if n <= min(len(closes), MAX_LAUNCHES) else None


def window(
    closes: list[datetime],
    windows_used: Collection[int],
    now: datetime,
    done: int | None = None,
    extra: int = 0,
) -> Window:
    """Pure: the team's position at `now`, given the close times (sorted), the windows its
    launches ran in and the launches an organizer granted."""
    closes = sorted(closes)[:MAX_LAUNCHES]
    done = len(windows_used) if done is None else done
    w = window_of(closes, now)
    nxt = None if done >= MAX_LAUNCHES + extra else done + 1
    if w is None:
        return Window(done, None, None, False, None, nxt, closes[-1] if closes else None, extra)
    opens = closes[w - 1] if w < len(closes) else None  # window w+1 starts when w closes
    # stacked launches: window w allows up to w (+ granted) launches in total
    return Window(done, w, closes[w - 1], done >= w + extra, opens, nxt, closes[-1], extra)


async def closes_list(conn: Conn, game: Game) -> list[datetime]:
    """The launch close times in order (cierre-l1, l2, l3), from the saved schedule (002 FR-30)
    or the YAML default."""
    _, items = await schedule.current(conn, game.schedule_default)
    saved = sorted(
        (i.launch_no, i.starts_at) for i in items if i.kind == "launch_close" and i.launch_no
    )
    if saved:
        return [at for _, at in saved]
    return sorted(game.launch_closes)


async def launch_windows(conn: Conn, team_id: str, closes: list[datetime]) -> list[int]:
    """The window each of the team's launches ran in. Stored on the row (`window_no`, 023);
    rows from before it fall back to the window their `ran_at` is in."""
    rows = await (
        await conn.execute("select window_no, ran_at from launch where team_id = %s", (team_id,))
    ).fetchall()
    return [r["window_no"] or schedule.launch_window(closes, r["ran_at"]) for r in rows]


async def launches_done(conn: Conn, team_id: str) -> int:
    row = await (
        await conn.execute("select count(*)::int as n from launch where team_id = %s", (team_id,))
    ).fetchone()
    return int(row["n"]) if row else 0


async def granted(conn: Conn, team_id: str) -> int:
    """Extra launches organizers granted the team (038)."""
    row = await (
        await conn.execute(
            "select coalesce(sum(extra), 0)::int as n from launch_grant where team_id = %s",
            (team_id,),
        )
    ).fetchone()
    return int(row["n"]) if row else 0


async def team_window(conn: Conn, team_id: str, game: Game, now: datetime) -> Window:
    closes = await closes_list(conn, game)
    used = await launch_windows(conn, team_id, closes)
    return window(closes, used, now, extra=await granted(conn, team_id))


# ---- seams ----


async def budget_factor(conn: Conn, at: datetime) -> float:
    """Product of the broadcast market events in force at `at` (design §2.6, FR-14, BR-11).

    `market_event` is staff-only under RLS and the caller's transaction is usually a team's, so
    the read runs as `system` and the caller's role is put back before returning. Only the
    factor leaves this function."""
    prev = await (await conn.execute("select current_setting('app.role', true) as r")).fetchone()
    await conn.execute("select set_config('app.role', 'system', true)")
    rows = await (
        await conn.execute("select * from market_event where published_at <= %s", (at,))
    ).fetchall()
    # a failed read aborts the whole transaction, so the role only needs restoring on success
    await conn.execute("select set_config('app.role', %s, true)", (prev["r"] if prev else "",))
    return events.budget_factor_at((engine_store.event_from_row(r) for r in rows), at)


async def shared_cost_factor(conn: Conn, team_id: str, ally: str) -> float | None:
    """Share of a shared buy's list price this team pays, or None when `ally` isn't its
    active ally (design §2.4, FR-16). Each team pays its half when it launches."""
    current = await alliances.active_ally(conn, team_id)
    return alliances.SHARE if current is not None and current["id"] == ally else None


# ---- budget checks ----


def check_budget(budget: Budget, cfg: ChannelConfig) -> None:
    """Raises `ValueError` (Spanish) for an unknown or repeated buy, or a budget with no spend."""
    for kind, buys, known in (
        ("influencer", budget.influencers, {i.id for i in cfg.influencers}),
        ("evento", budget.events, {e.id for e in cfg.events}),
    ):
        ids = [b.id for b in buys]
        if unknown := [x for x in ids if x not in known]:
            raise ValueError(f"No existe ese {kind}: {', '.join(unknown)}.")
        if len(set(ids)) != len(ids):
            raise ValueError(f"Elegiste el mismo {kind} dos veces.")
    if not (any(budget.ad_usd(a.id) > 0 for a in cfg.ads) or budget.influencers or budget.events):
        raise ValueError("Poné presupuesto en al menos un canal.")


def shared_allies(budget: Budget) -> dict[str, str]:
    """channel id -> ally team id, for every shared buy."""
    out = {b.id: b.shared_with for b in budget.influencers if b.shared_with}
    out.update({b.id: b.shared_with for b in budget.events if b.shared_with})
    return out


# ---- booking ----


async def _ally_names(conn: Conn, budget: Budget, discounted: set[str]) -> dict[str, str]:
    """channel id -> ally team name, for the shared buys the team paid less than list for."""
    by_channel = {c: t for c, t in shared_allies(budget).items() if c in discounted}
    if not by_channel:
        return {}
    rows = await (
        await conn.execute(
            "select id, name from team where id = any(%s)", (list(set(by_channel.values())),)
        )
    ).fetchall()
    names = {r["id"]: r["name"] for r in rows}
    return {c: names.get(t, t) for c, t in by_channel.items()}


async def book(
    conn: Conn,
    team_id: str,
    launch_no: int,
    window_no: int,
    result: LaunchResult,
    *,
    budget: Budget,
    form_version: int,
    classification_hash: str | None,
    ran_at: datetime,
) -> dict[str, Any]:
    """Charge the spend, insert the launch and book the revenue, in the caller's transaction.

    Each spend line is charged at what the team pays (`paid_usd`, already split by the engine
    for alliances, FR-16), so the ledger and the traction sheet agree; shared lines name the
    ally in the ledger reason.
    Raises `company.InsufficientCash` before writing anything when the cash can't cover the
    whole launch, so a refused launch leaves the ledger untouched.
    """
    await company.lock_team(conn, team_id)
    labels = {c.id: c.label_es for c in result.reach.channels}
    cent = Decimal("0.01")
    lines = [(s, Decimal(str(s.paid_usd)).quantize(cent)) for s in result.spend]
    total = sum((amount for _, amount in lines), Decimal(0))
    bal = await company.balance(conn, team_id)
    if total > bal:
        raise company.InsufficientCash(bal, total)
    discounted = {s.ref for s in result.spend if s.paid_usd != s.amount_usd}
    allies = await _ally_names(conn, budget, discounted)
    ref = f"launch:{launch_no}"
    for s, amount in lines:
        if amount > 0:
            reason = f"Lanzamiento {launch_no}: {labels.get(s.ref, s.ref)}"
            if s.ref in allies:
                reason += f" (compartido con {allies[s.ref]})"
            await company.charge(conn, team_id, amount, s.category, reason, ref)
    row = await (
        await conn.execute(
            "insert into launch (team_id, launch_no, form_version, budget_usd, ran_at, traction,"
            " budget, classification_hash, engine_version, window_no)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " returning launch_no, form_version, budget_usd, ran_at, traction, budget",
            (
                team_id,
                launch_no,
                form_version,
                total,
                ran_at,
                json.dumps(result.traction, ensure_ascii=False),
                json.dumps(budget_record(budget), ensure_ascii=False),
                classification_hash,
                ENGINE_VERSION,
                window_no,
            ),
        )
    ).fetchone()
    assert row is not None
    if result.revenue_usd > 0:
        await conn.execute(
            "insert into cash_entry (team_id, amount_usd, category, reason, ref)"
            " values (%s, %s, 'revenue', %s, %s)",
            (
                team_id,
                Decimal(str(result.revenue_usd)),
                f"Ingresos del lanzamiento {launch_no}",
                ref,
            ),
        )
    return company.launch_view(row)
