"use client";

import {
  ArrowRight,
  BookOpenText,
  Check,
  FlaskConical,
  Lock,
  type LucideIcon,
  Presentation,
  Rocket,
  Scale,
  Search,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useApi } from "@/lib/api";
import { SIDE_QUESTS, STEPS, unlockHint, type JourneyStep, type StepId, type StepMeta } from "@/lib/journey";
import { useTeam } from "@/lib/team";
import type { Cash, Decision, FeedPost } from "@/lib/types";
import { cn } from "@/lib/utils";

/** One colour and one icon per section, like the vertical cards (spec 005 NFR: same visual language as 004). */
export const STEP_LOOK: Record<StepId, { Icon: LucideIcon; accent: string }> = {
  rules: { Icon: BookOpenText, accent: "#94a3b8" },
  lab: { Icon: FlaskConical, accent: "#a78bfa" },
  validate: { Icon: Search, accent: "#38bdf8" },
  launch: { Icon: Rocket, accent: "#fb923c" },
  cases: { Icon: Scale, accent: "#f472b6" },
  cash: { Icon: Wallet, accent: "#34d399" },
  pitch: { Icon: Presentation, accent: "#facc15" },
};

/** Side quests carry no icon (owner feedback #2): colour and, where it exists, a live figure. */
const SIDE_ACCENT: Record<string, string> = {
  social: "#38bdf8",
  alliances: "#fb923c",
  achievements: "#facc15",
  decisions: "#a78bfa",
};

const STATUS_ES = { done: "Listo", current: "Para resolver", locked: "Cerrado" } as const;

/** Steps done out of the whole route, as a ring. Says where the team is, so it earns its place. */
function ProgressRing({ done, total, accent }: { done: number; total: number; accent: string }) {
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <span className="relative flex size-24 shrink-0 items-center justify-center" role="img" aria-label={`${done} de ${total} pasos listos`}>
      <svg viewBox="0 0 80 80" className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx="40" cy="40" r={r} fill="none" stroke="var(--border)" strokeWidth="5" />
        <circle
          className="ring-fill"
          cx="40"
          cy="40"
          r={r}
          fill="none"
          stroke={accent}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - done / total)}
          style={{ "--ring-c": c } as React.CSSProperties}
        />
      </svg>
      <span className="num text-xl" aria-hidden>
        {done}
        <span className="text-faint">/{total}</span>
      </span>
    </span>
  );
}

/** "Lo que sigue ahora": the current step as one big card. A slow light runs along its border; no tilt. */
function Hero({ meta, step, done, extra }: { meta: StepMeta; step: JourneyStep | undefined; done: number; extra?: React.ReactNode }) {
  const { accent } = STEP_LOOK[meta.id];
  return (
    <Link
      href={meta.href}
      style={{ "--vc": accent } as React.CSSProperties}
      className="hero-card group animate-unlock flex flex-col gap-6 rounded-3xl p-6 outline-offset-4 focus-visible:outline-2 sm:flex-row sm:items-center sm:gap-8 sm:p-9"
    >
      <span className="block flex-1">
        <span className="inline-flex items-center gap-2 text-sm" style={{ color: accent }}>
          <span className="size-2 rounded-full" style={{ background: accent }} aria-hidden />
          {STATUS_ES.current}
        </span>
        <span className="mt-2 block font-heading text-4xl font-semibold tracking-tight sm:text-5xl">{meta.title}</span>
        <span className="mt-3 block max-w-xl text-lg leading-snug text-foreground/85">{meta.goal}</span>
        {extra}
        {step?.override && <span className="mt-3 block text-sm text-warning">Te lo abrió la organización.</span>}
      </span>
      <span className="flex items-center justify-between gap-6 sm:flex-col sm:justify-center">
        <ProgressRing done={done} total={STEPS.length} accent={accent} />
        <span
          className="flex size-12 shrink-0 items-center justify-center rounded-full border transition-[transform,border-color,color] duration-200 group-hover:translate-x-1 group-hover:border-[var(--vc)] group-hover:text-[var(--vc)] group-focus-visible:translate-x-1"
          aria-hidden
        >
          <ArrowRight className="size-5" />
        </span>
      </span>
    </Link>
  );
}

function Station({
  meta,
  step,
  journey,
  n,
  last,
  firstLocked,
}: {
  meta: StepMeta;
  step: JourneyStep | undefined;
  journey: JourneyStep[];
  n: number;
  last: boolean;
  /** Only the next locked station spells out the hint; later ones carry it as a tooltip. */
  firstLocked: boolean;
}) {
  const status = step?.status ?? "locked";
  const { Icon, accent } = STEP_LOOK[meta.id];
  const done = status === "done";
  const current = status === "current";
  const locked = status === "locked";
  const node = (
    <span
      className={cn(
        "route-node relative flex shrink-0 items-center justify-center rounded-full border-2 transition-transform duration-200",
        current ? "route-now size-14" : "size-11",
        locked && "border-dashed",
      )}
      style={
        {
          "--vc": accent,
          borderColor: locked ? undefined : accent,
          background: done ? accent : current ? `color-mix(in srgb, ${accent} 18%, var(--background))` : "var(--background)",
          color: done ? "var(--background)" : locked ? "var(--faint)" : accent,
        } as React.CSSProperties
      }
      aria-hidden
    >
      {done ? <Check className="size-5" strokeWidth={3} /> : locked ? <Lock className="size-4" /> : <Icon className="size-6" />}
    </span>
  );
  const hint = locked && step ? unlockHint(step, journey) : undefined;
  const body = (
    <span className="block min-w-0">
      <span className="num block text-sm text-faint" aria-hidden>
        {String(n).padStart(2, "0")}
      </span>
      <span className={cn("block font-heading leading-tight", current ? "text-xl font-semibold" : "text-lg", locked && "text-muted-foreground")}>{meta.title}</span>
      <span className={cn("mt-0.5 block text-sm", done ? "text-success" : current ? "text-foreground" : "text-muted-foreground")}>{STATUS_ES[status]}</span>
      {hint && <span className={firstLocked ? "mt-1 block text-sm leading-snug text-muted-foreground" : "sr-only"}>{hint}</span>}
      {step?.override && <span className="mt-1 block text-sm text-warning">Te lo abrió la organización.</span>}
    </span>
  );
  const rail = (
    <span className="flex w-14 shrink-0 flex-col items-center lg:w-full lg:flex-row" aria-hidden>
      <span className="flex size-14 shrink-0 items-center justify-center">{node}</span>
      {!last && (
        <span
          className="min-h-4 w-0.5 flex-1 rounded-full transition-colors lg:mx-1 lg:h-0.5 lg:min-h-0 lg:w-auto"
          style={{ background: done ? accent : "var(--border)" }}
        />
      )}
    </span>
  );
  const cls = "group flex gap-3 pb-2 lg:flex-col lg:gap-3 lg:pb-0 animate-unlock";
  const delay = { animationDelay: `${n * 60}ms` } as React.CSSProperties;
  if (locked)
    return (
      <li className={cls} style={delay} title={hint}>
        <div className="contents" aria-disabled="true">
          {rail}
          <div className="pt-2 pb-4 opacity-80 lg:pt-0 lg:pb-0 lg:pr-3">{body}</div>
        </div>
      </li>
    );
  return (
    <li className={cls} style={delay}>
      <Link
        href={meta.href}
        aria-current={current ? "step" : undefined}
        className="contents"
      >
        {rail}
        <span className="self-start rounded-lg pt-2 pb-4 outline-offset-4 group-focus-within:outline-2 lg:pt-0 lg:pb-0 lg:pr-3">{body}</span>
      </Link>
    </li>
  );
}

/** The main quest as a route: stations joined by a line, vertical below lg. */
export function Route({ journey }: { journey: JourneyStep[] | null }) {
  const firstLocked = STEPS.find((m) => (journey?.find((j) => j.id === m.id)?.status ?? "locked") === "locked")?.id;
  return (
    <ol aria-label="Camino principal" className="route flex flex-col lg:grid lg:grid-cols-7">
      {STEPS.map((m, i) => (
        <Station key={m.id} meta={m} step={journey?.find((j) => j.id === m.id)} journey={journey ?? []} n={i + 1} last={i === STEPS.length - 1} firstLocked={m.id === firstLocked} />
      ))}
    </ol>
  );
}

export function CurrentHero({ journey, cash }: { journey: JourneyStep[] | null; cash: Cash | null }) {
  const cur = journey?.find((j) => j.status === "current");
  const meta = STEPS.find((m) => m.id === cur?.id);
  if (!meta) return null;
  const done = journey?.filter((j) => j.status === "done").length ?? 0;
  // On Caja the team's own balance is the one figure worth showing up front.
  const extra =
    meta.id === "cash" && cash ? (
      <span className="num mt-4 block text-2xl" style={{ color: STEP_LOOK.cash.accent }}>
        USD {Math.round(cash.balance_usd).toLocaleString("es-AR")}
      </span>
    ) : undefined;
  return <Hero meta={meta} step={cur} done={done} extra={extra} />;
}

/** One live figure per side quest, from data the team already has. Null when there is nothing honest to show. */
function useSideStats(): Record<string, string | null> {
  const { session, achievements } = useTeam();
  const feed = useApi<FeedPost[]>("/feed");
  const decisions = useApi<Decision[]>("/decisions");
  const mine = feed.data?.filter((p) => p.team.id === session?.team_id).length;
  return {
    social: mine == null ? null : mine === 1 ? "1 posteo tuyo" : `${mine} posteos tuyos`,
    alliances: null,
    achievements: achievements ? `${achievements.unlocked_count} de ${achievements.nodes.length}` : null,
    decisions: decisions.data ? (decisions.data.length === 1 ? "1 anotada" : `${decisions.data.length} anotadas`) : null,
  };
}

/** Side quests: a stacked list, each row lifts on hover. No icons, no tilt. */
export function SideQuests() {
  const stats = useSideStats();
  return (
    <ul className="overflow-hidden rounded-2xl border bg-surface">
      {SIDE_QUESTS.map((q, i) => {
        const accent = SIDE_ACCENT[q.id] ?? "var(--foreground)";
        const stat = stats[q.id];
        return (
          <li key={q.id} className="animate-unlock border-t first:border-t-0" style={{ animationDelay: `${i * 70}ms` }}>
            <Link
              href={q.href}
              style={{ "--vc": accent } as React.CSSProperties}
              className="quest-row group relative flex items-center gap-4 px-5 py-4 outline-none focus-visible:bg-surface-2 sm:gap-6 sm:px-6 sm:py-5"
            >
              <span className="quest-bar absolute inset-y-3 left-0 w-1 rounded-r-full" style={{ background: accent }} aria-hidden />
              <span className="block min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-6">
                <span className="block font-heading text-xl font-semibold tracking-tight sm:w-40 sm:shrink-0">{q.title}</span>
                <span className="mt-1 block leading-snug text-muted-foreground sm:mt-0">{q.goal}</span>
                {stat && (
                  <span className="num mt-2 block text-sm sm:hidden" style={{ color: accent }}>
                    {stat}
                  </span>
                )}
              </span>
              {stat && (
                <span className="num hidden shrink-0 text-sm sm:block" style={{ color: accent }}>
                  {stat}
                </span>
              )}
              <ArrowRight className="size-4 shrink-0 text-muted-foreground transition-[transform,color] duration-200 group-hover:translate-x-1 group-hover:text-[var(--vc)] group-focus-visible:translate-x-1" aria-hidden />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
