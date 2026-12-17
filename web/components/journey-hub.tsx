"use client";

import {
  ArrowRight,
  BookOpenText,
  Check,
  FlaskConical,
  Handshake,
  Lock,
  type LucideIcon,
  MessagesSquare,
  NotebookPen,
  Presentation,
  Rocket,
  Scale,
  Search,
  Trophy,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useRef } from "react";
import { SIDE_QUESTS, STEPS, unlockHint, type JourneyStep, type StepId, type StepMeta } from "@/lib/journey";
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

const SIDE_LOOK: Record<string, { Icon: LucideIcon; accent: string }> = {
  social: { Icon: MessagesSquare, accent: "#38bdf8" },
  alliances: { Icon: Handshake, accent: "#fb923c" },
  achievements: { Icon: Trophy, accent: "#facc15" },
  decisions: { Icon: NotebookPen, accent: "#a78bfa" },
};

const STATUS_ES = { done: "Listo", current: "Para resolver", locked: "Cerrado" } as const;
const MAX_TILT_DEG = 6;

/** A link with the .vcard pointer glow: CSS vars written straight to the element (no re-render). */
function GlowLink({ className, style, children, ...props }: React.ComponentProps<typeof Link>) {
  const ref = useRef<HTMLAnchorElement>(null);
  function track(e: React.PointerEvent<HTMLAnchorElement>) {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width;
    const py = (e.clientY - r.top) / r.height;
    el.style.setProperty("--x", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--y", `${(py * 100).toFixed(1)}%`);
    if (e.pointerType === "mouse" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      el.style.setProperty("--ry", `${((px - 0.5) * 2 * MAX_TILT_DEG).toFixed(2)}deg`);
      el.style.setProperty("--rx", `${(-(py - 0.5) * 2 * MAX_TILT_DEG).toFixed(2)}deg`);
    }
  }
  function reset() {
    const el = ref.current;
    if (!el) return;
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
    el.style.setProperty("--x", "50%");
    el.style.setProperty("--y", "0%");
  }
  return (
    <Link ref={ref} onPointerMove={track} onPointerDown={track} onPointerLeave={reset} onBlur={reset} style={style} className={className} {...props}>
      {children}
    </Link>
  );
}

function Layers() {
  return (
    <>
      <span className="vcard-rest" aria-hidden />
      <span className="vcard-shine" aria-hidden />
      <span className="vcard-edge" aria-hidden />
    </>
  );
}

/** "Lo que sigue ahora": the current step as one big card. */
function Hero({ meta, step }: { meta: StepMeta; step: JourneyStep | undefined }) {
  const { Icon, accent } = STEP_LOOK[meta.id];
  return (
    <GlowLink
      href={meta.href}
      style={{ "--vc": accent } as React.CSSProperties}
      className="vcard group animate-unlock flex flex-col gap-6 rounded-3xl border bg-surface p-6 sm:flex-row sm:items-center sm:gap-8 sm:p-9"
    >
      <Layers />
      <span
        className="flex size-20 shrink-0 items-center justify-center rounded-2xl border sm:size-28"
        style={{ borderColor: `color-mix(in srgb, ${accent} 45%, transparent)`, background: `color-mix(in srgb, ${accent} 14%, transparent)`, color: accent }}
        aria-hidden
      >
        <Icon className="size-9 sm:size-12" strokeWidth={1.5} />
      </span>
      <span className="block flex-1">
        <span className="inline-flex items-center gap-2 text-sm" style={{ color: accent }}>
          <span className="size-2 rounded-full" style={{ background: accent }} aria-hidden />
          {STATUS_ES.current}
        </span>
        <span className="mt-2 block font-heading text-3xl font-semibold tracking-tight sm:text-4xl">{meta.title}</span>
        <span className="mt-2 block max-w-xl text-lg leading-snug text-foreground/85">{meta.goal}</span>
        {step?.override && <span className="mt-3 block text-sm text-warning">Te lo abrió la organización.</span>}
      </span>
      <span className="vcard-cta flex size-12 shrink-0 items-center justify-center self-end rounded-full border transition-transform duration-200 group-hover:translate-x-1 group-focus-visible:translate-x-1 sm:self-center">
        <ArrowRight className="size-5" />
        <span className="sr-only">Entrar a {meta.title}</span>
      </span>
    </GlowLink>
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

export function CurrentHero({ journey }: { journey: JourneyStep[] | null }) {
  const cur = journey?.find((j) => j.status === "current");
  const meta = STEPS.find((m) => m.id === cur?.id);
  return meta ? <Hero meta={meta} step={cur} /> : null;
}

function SideCard({ quest, i }: { quest: (typeof SIDE_QUESTS)[number]; i: number }) {
  const { Icon, accent } = SIDE_LOOK[quest.id] ?? SIDE_LOOK.social;
  return (
    <GlowLink
      href={quest.href}
      style={{ "--vc": accent, animationDelay: `${i * 70}ms` } as React.CSSProperties}
      className="vcard group animate-unlock flex w-64 shrink-0 snap-start flex-col gap-4 rounded-2xl border bg-surface p-5 sm:w-auto sm:shrink"
    >
      <Layers />
      <span className="flex items-center justify-between">
        <span
          className="flex size-11 items-center justify-center rounded-xl border"
          style={{ borderColor: `color-mix(in srgb, ${accent} 45%, transparent)`, background: `color-mix(in srgb, ${accent} 14%, transparent)`, color: accent }}
          aria-hidden
        >
          <Icon className="size-5" strokeWidth={1.75} />
        </span>
        <span className="vcard-cta flex size-8 items-center justify-center rounded-full border transition-transform duration-200 group-hover:translate-x-1 group-focus-visible:translate-x-1" aria-hidden>
          <ArrowRight className="size-4" />
        </span>
      </span>
      <span className="block">
        <span className="block font-heading text-xl font-semibold tracking-tight">{quest.title}</span>
        <span className="mt-1 block leading-snug text-muted-foreground">{quest.goal}</span>
      </span>
    </GlowLink>
  );
}

/** Side quests: a swipeable row on phones, a four-up row from sm. */
export function SideQuests() {
  return (
    <div className="vgrid -mx-4 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pb-3 sm:mx-0 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 sm:pb-0 lg:grid-cols-4">
      {SIDE_QUESTS.map((q, i) => (
        <SideCard key={q.id} quest={q} i={i} />
      ))}
    </div>
  );
}
