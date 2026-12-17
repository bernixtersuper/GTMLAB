"use client";

import { useRouter } from "next/navigation";
import { createContext, startTransition, useCallback, useContext, useEffect, useState } from "react";
import { api, getSession, type Session } from "@/lib/api";
import type { JourneyStep } from "@/lib/journey";
import { homeFor } from "@/lib/session";
import { streamSSE } from "@/lib/sse";
import type {
  AchievementTree,
  Case,
  Cash,
  Checkpoint,
  LaunchWindow,
  Schedule,
  ScheduleItem,
  StaffMessage,
  Vertical,
  VerticalChoice,
} from "@/lib/types";

/** What the event bar shows on every tab (FR-15, FR-31, FR-32). */
type TeamShell = {
  /** Null during prerender and the first client render; children still render (Next instant nav). */
  session: Session | null;
  cash: Cash | null;
  cases: Case[] | null;
  checkpoints: Checkpoint[] | null;
  schedule: Schedule | null;
  messages: StaffMessage[] | null;
  /** The team's vertical (004 FR-03). Null until loaded; teams without one are sent to /vertical. */
  vertical: Vertical | null;
  /** False until the vertical is known to be set (or unreachable). Teams without one are redirected and never become ready. */
  ready: boolean;
  /** The team's achievements tree (004 FR-08), polled with the rest. */
  achievements: AchievementTree | null;
  /** Set when the achievements request failed and there is nothing to show yet. */
  achievementsError: string | null;
  /** The next launch and whether its window is open (spec 003 FR-17), polled with the rest. */
  launchWindow: LaunchWindow | null;
  /** The guided path (spec 005 FR-02), derived server-side, polled with the rest. */
  journey: JourneyStep[] | null;
  /** Server clock minus browser clock, so countdowns use the event clock (design §9.1). */
  skewMs: number;
  /** Call after any write that can move cash, cases or deadlines. */
  refresh: () => Promise<void>;
};

const Ctx = createContext<TeamShell | null>(null);

export function useTeam(): TeamShell {
  const v = useContext(Ctx);
  if (!v) throw new Error("useTeam outside TeamProvider");
  return v;
}

const POLL_MS = 10_000; // live cases, schedule changes and staff messages within 10 s (NFR-07)

export function TeamProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [cash, setCash] = useState<Cash | null>(null);
  const [cases, setCases] = useState<Case[] | null>(null);
  const [checkpoints, setCheckpoints] = useState<Checkpoint[] | null>(null);
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [messages, setMessages] = useState<StaffMessage[] | null>(null);
  const [vertical, setVertical] = useState<Vertical | null>(null);
  const [achievements, setAchievements] = useState<AchievementTree | null>(null);
  const [achievementsError, setAchievementsError] = useState<string | null>(null);
  const [launchWindow, setLaunchWindow] = useState<LaunchWindow | null>(null);
  const [journey, setJourney] = useState<JourneyStep[] | null>(null);
  const [skewMs, setSkew] = useState(0);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    const sent = Date.now();
    const [c, k, p, s, m, a, v, w, j] = await Promise.allSettled([
      api<Cash>("/cash"),
      api<Case[]>("/cases"),
      api<Checkpoint[]>("/checkpoints"),
      api<Schedule>("/schedule"),
      api<StaffMessage[]>("/messages"),
      api<AchievementTree>("/achievements"),
      api<VerticalChoice>("/vertical"),
      api<LaunchWindow>("/launches/window"),
      api<{ steps: JourneyStep[] }>("/journey"),
    ]);
    if (c.status === "fulfilled") setCash(c.value);
    if (k.status === "fulfilled") setCases(k.value);
    if (p.status === "fulfilled") setCheckpoints(p.value);
    if (s.status === "fulfilled") {
      setSchedule(s.value);
      setSkew(Date.parse(s.value.now) - (sent + Date.now()) / 2);
    }
    if (m.status === "fulfilled") setMessages(m.value);
    if (a.status === "fulfilled") {
      setAchievements(a.value);
      setAchievementsError(null);
    } else setAchievementsError(a.reason instanceof Error ? a.reason.message : "No se pudieron cargar los logros.");
    if (w.status === "fulfilled") setLaunchWindow(w.value);
    if (j.status === "fulfilled") setJourney(j.value.steps);
    // 004 FR-02: no tab before the vertical is chosen. Errors (e.g. service down) don't redirect.
    if (v.status === "fulfilled") {
      if (v.value.vertical) {
        setVertical(v.value.vertical);
        setReady(true);
      } else router.replace("/vertical");
    } else setReady(true);
  }, [router]);

  // #130: staff messages arrive live over SSE; the poll below stays as the fallback.
  const refreshMessages = useCallback(async () => {
    try {
      setMessages(await api<StaffMessage[]>("/messages"));
    } catch {
      /* the next poll or event retries */
    }
  }, []);

  useEffect(() => {
    if (!session) return;
    const ctl = new AbortController();
    let delay = 1_000;
    (async () => {
      while (!ctl.signal.aborted) {
        try {
          await refreshMessages(); // whatever was sent while the stream was down
          await streamSSE(
            "/messages/stream",
            undefined,
            (e) => {
              if (e.event !== "message") return;
              delay = 1_000;
              const m = e.data as StaffMessage;
              setMessages((cur) => (cur?.some((x) => x.id === m.id) ? cur : [m, ...(cur ?? [])]));
            },
            ctl.signal,
          );
        } catch {
          /* dropped: back off and reconnect */
        }
        if (ctl.signal.aborted) return;
        await new Promise((r) => setTimeout(r, delay));
        delay = Math.min(delay * 2, 30_000);
      }
    })();
    return () => ctl.abort();
  }, [session, refreshMessages]);

  // Coming back to the tab (or the network) shows anything missed, urgent toasts included.
  useEffect(() => {
    if (!session) return;
    const back = () => {
      if (document.visibilityState === "visible") refresh();
    };
    document.addEventListener("visibilitychange", back);
    window.addEventListener("focus", back);
    window.addEventListener("online", back);
    return () => {
      document.removeEventListener("visibilitychange", back);
      window.removeEventListener("focus", back);
      window.removeEventListener("online", back);
    };
  }, [session, refresh]);

  useEffect(() => {
    const s = getSession();
    if (!s || s.role !== "team") {
      router.replace(s ? homeFor(s.role) : "/");
      return;
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- session lives in sessionStorage, read once on mount
    setSession(s);
    refresh();
    const t = setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, POLL_MS);
    return () => clearInterval(t);
  }, [router, refresh]);

  return (
    <Ctx.Provider value={{ session, cash, cases, checkpoints, schedule, messages, vertical, ready, achievements, achievementsError, launchWindow, journey, skewMs, refresh }}>
      {children}
    </Ctx.Provider>
  );
}

/**
 * The event clock, ticking every second (FR-31). Null on the server and the first client render:
 * Next can't prerender "now", so it's read in an effect (Next docs: blocking-prerender-current-time-client).
 */
export function useNow(): Date | null {
  const { skewMs } = useTeam();
  const [t, setT] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => startTransition(() => setT(Date.now()));
    tick();
    const i = setInterval(tick, 1000);
    return () => clearInterval(i);
  }, []);
  return t == null ? null : new Date(t + skewMs);
}

export type Deadline = { item: ScheduleItem; ms: number };

/** The next checkpoint or launch close on the schedule, from the live clock. */
export function nextDeadline(schedule: Schedule | null, now: Date | null): Deadline | null {
  if (!schedule || !now) return null;
  const next = schedule.items
    .filter((i) => (i.kind === "checkpoint" || i.kind === "launch_close") && Date.parse(i.starts_at) > now.getTime())
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0];
  return next ? { item: next, ms: Date.parse(next.starts_at) - now.getTime() } : null;
}

/** The stage or event happening now (later starts win, as on the server). */
export function currentItem(schedule: Schedule | null, now: Date | null): ScheduleItem | null {
  if (!schedule || !now) return null;
  const items = [...schedule.items].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  let cur: ScheduleItem | null = null;
  for (const i of items) {
    if (i.kind === "checkpoint" || i.kind === "launch_close") continue;
    const start = Date.parse(i.starts_at);
    if (start > now.getTime()) continue;
    const nextStart = items.find((x) => Date.parse(x.starts_at) > start)?.starts_at;
    const end = i.ends_at ? Date.parse(i.ends_at) : nextStart ? Date.parse(nextStart) : Infinity;
    if (now.getTime() < end) cur = i;
  }
  return cur;
}

/** A duration that can't be mistaken for a time of day: "1h 24m", "18m 05s", "42s". */
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (m) return `${m}m ${String(sec).padStart(2, "0")}s`;
  return `${sec}s`;
}
