"use client";

import {
  ArrowRight,
  BookOpenText,
  FlaskConical,
  Check,
  Lock,
  LockOpen,
  type LucideIcon,
  Presentation,
  Repeat,
  Rocket,
  Scale,
  Search,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useLayoutEffect, useRef } from "react";
import { sectionColor } from "@/lib/section";
import { RECURRING, revisitRound, SIDE_QUESTS, STEP_BY_ID, STEPS, unlockHint, type JourneyStep, type StepId, type StepMeta } from "@/lib/journey";
import { useApi } from "@/lib/api";
import { GALLERY_ENABLED } from "@/lib/features";
import type { Cash, GalleryStatus, LaunchWindow } from "@/lib/types";
import { cn } from "@/lib/utils";

/** One colour and one icon per section, like the vertical cards (spec 005 NFR: same visual language as 004). */
export const STEP_LOOK: Record<StepId, { Icon: LucideIcon; accent: string }> = {
  rules: { Icon: BookOpenText, accent: sectionColor("rules") },
  lab: { Icon: FlaskConical, accent: sectionColor("lab") },
  validate: { Icon: Search, accent: sectionColor("validate") },
  launch: { Icon: Rocket, accent: sectionColor("launch") },
  cases: { Icon: Scale, accent: sectionColor("cases") },
  cash: { Icon: Wallet, accent: sectionColor("cash") },
  pitch: { Icon: Presentation, accent: sectionColor("pitch") },
};

/** Side quests carry no icon (owner feedback #2); the colour only tints the hover glow. */
const SIDE_ACCENT: Record<string, string> = {
  social: sectionColor("social"),
  alliances: sectionColor("alliances"),
  achievements: sectionColor("achievements"),
  decisions: sectionColor("decisions"),
  gallery: sectionColor("gallery"),
};

const RECURRING_ES = "Se repite en cada lanzamiento";

const STATUS_ES = { done: "Listo", current: "Para resolver", locked: "Cerrado" } as const;

/** Pointer position inside an element as CSS vars (--x, --y), written straight to it so moving never re-renders. */
function trackPointer(el: HTMLElement, e: React.PointerEvent, tiltDeg = 0) {
  const r = el.getBoundingClientRect();
  const px = (e.clientX - r.left) / r.width;
  const py = (e.clientY - r.top) / r.height;
  el.style.setProperty("--x", `${(px * 100).toFixed(1)}%`);
  el.style.setProperty("--y", `${(py * 100).toFixed(1)}%`);
  if (tiltDeg && e.pointerType === "mouse" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.style.setProperty("--ry", `${((px - 0.5) * 2 * tiltDeg).toFixed(2)}deg`);
    el.style.setProperty("--rx", `${(-(py - 0.5) * 2 * tiltDeg).toFixed(2)}deg`);
  }
}

function resetPointer(el: HTMLElement) {
  el.style.setProperty("--rx", "0deg");
  el.style.setProperty("--ry", "0deg");
  el.style.setProperty("--x", "50%");
  el.style.setProperty("--y", "0%");
}

const MAX_TILT_DEG = 6; // same as the vertical cards (004 NFR-02)

/**
 * "Lo que sigue ahora" (owner feedback #5): a solid card in the step's own route colour, near-black
 * text (AA on every accent). On hover a fine dot texture in a darker shade of the same colour shows only
 * in a soft circle around the pointer (owner feedback #8 pick D, #10); on press the
 * card dips and a ripple spreads from the press point (< 300 ms). Reduced motion: no texture.
 */
function Hero({ meta, step, extra, eyebrow, unlocking }: { meta: StepMeta; step: JourneyStep | undefined; extra?: React.ReactNode; eyebrow?: string; unlocking?: boolean }) {
  const { accent } = STEP_LOOK[meta.id];
  const ref = useRef<HTMLAnchorElement>(null);
  function press(e: React.PointerEvent<HTMLAnchorElement>) {
    const el = ref.current;
    if (!el) return;
    trackPointer(el, e);
    // Restart the ripple: drop the attribute, force a reflow, set it again.
    el.removeAttribute("data-pressed");
    void el.offsetWidth;
    el.setAttribute("data-pressed", "");
  }
  return (
    <Link
      ref={ref}
      href={meta.href}
      onPointerMove={(e) => ref.current && trackPointer(ref.current, e)}
      onPointerDown={press}
      onAnimationEnd={(e) => e.animationName === "hero-ripple" && ref.current?.removeAttribute("data-pressed")}
      style={{ "--vc": accent } as React.CSSProperties}
      data-unlocking={unlocking ? "" : undefined}
      className="hero-card group animate-unlock flex flex-col gap-6 rounded-3xl p-6 outline-offset-4 focus-visible:outline-2 focus-visible:outline-foreground sm:flex-row sm:items-center sm:gap-10 sm:p-9"
    >
      <span className="hero-texture" aria-hidden />
      <span className="hero-ripple" aria-hidden />
      <span className="relative block flex-1">
        <span className="hero-muted block text-xs font-semibold tracking-[0.14em] uppercase">{eyebrow ?? STATUS_ES.current}</span>
        <span className="mt-2 block font-heading text-4xl font-semibold tracking-tight sm:text-5xl">{meta.title}</span>
        <span className="hero-rule mt-5 grid gap-3 border-t pt-5 sm:grid-cols-2 sm:gap-8">
          <span className="block">
            <span className="hero-muted block text-sm font-medium">Qué resolvés</span>
            <span className="mt-1 block leading-snug">{meta.goal}</span>
          </span>
          {step?.needs_es && (
            <span className="block">
              <span className="hero-muted block text-sm font-medium">Para avanzar</span>
              <span className="mt-1 block leading-snug">{step.needs_es}</span>
            </span>
          )}
        </span>
        {extra}
        {step?.override && <span className="mt-3 block text-sm font-medium">Te lo abrió la organización.</span>}
      </span>
      <span
        className="hero-arrow relative ml-auto flex size-12 shrink-0 items-center justify-center rounded-full border sm:ml-0"
        aria-hidden
      >
        <ArrowRight className="size-5" />
      </span>
    </Link>
  );
}

function Station({
  meta,
  step,
  journey,
  n,
  firstLocked,
  unlocking,
  round,
}: {
  meta: StepMeta;
  step: JourneyStep | undefined;
  journey: JourneyStep[];
  n: number;
  /** Only the next locked station spells out the hint; later ones carry it as a tooltip. */
  firstLocked: boolean;
  /** 005 FR-07: this step just unlocked; play the slow animation. */
  unlocking: boolean;
  /** 005 FR-08: the launch round the team goes back for, once the next window is open. */
  round: { n: number; of: number } | null;
}) {
  const status = step?.status ?? "locked";
  const { Icon, accent } = STEP_LOOK[meta.id];
  const done = status === "done";
  const current = status === "current";
  const locked = status === "locked";
  const recurring = RECURRING.includes(meta.id);
  const node = (
    <span
      data-unlocking={unlocking ? "" : undefined}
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
      {/* Done keeps the section icon (owner feedback on #134): the solid fill says "listo", the body text spells it out */}
      {locked ? <Lock className="size-4" /> : <Icon className={done ? "size-5" : "size-6"} />}
      {unlocking && <LockOpen className="unlock-lock absolute size-5" />}
      {done && (
        // Done: a small check on the bottom-right corner, same style as the repeat badge (owner feedback on #134)
        <span
          title={STATUS_ES.done}
          className="absolute -right-1 -bottom-1 flex size-4 items-center justify-center rounded-full ring-2 ring-background"
          style={{ background: "var(--success)", color: "var(--background)" }}
        >
          <Check className="size-2.5" strokeWidth={3.5} />
        </span>
      )}
      {recurring && (
        // 005 FR-08: a corner badge on the station, like a notification dot; the meaning is in the body's sr-only text
        <span
          title={RECURRING_ES}
          className="absolute -top-1 -right-1 flex size-4 items-center justify-center rounded-full ring-2 ring-background"
          style={{
            background: locked ? "var(--surface-2)" : accent,
            color: locked ? "var(--muted-foreground)" : "var(--background)",
          }}
        >
          <Repeat className="size-2.5" strokeWidth={3} />
        </span>
      )}
    </span>
  );
  const hint = locked && step ? unlockHint(step, journey) : undefined;
  const body = (
    <span className="block min-w-0">
      <span className="num block text-sm text-faint" aria-hidden>
        {String(n).padStart(2, "0")}
      </span>
      <span className={cn("block font-heading leading-tight", current ? "text-xl font-semibold" : "text-lg", locked && "text-muted-foreground", !locked && "route-title")} style={{ "--vc": accent } as React.CSSProperties}>
        {meta.title}
        {recurring && <span className="sr-only">. {RECURRING_ES}</span>}
      </span>
      <span className={cn("mt-0.5 block text-sm", current ? "text-foreground" : "text-muted-foreground", done && "sr-only")}>{STATUS_ES[status]}</span>
      {done && recurring && round && (
        <span className="mt-1 block text-sm leading-snug" style={{ color: accent }}>
          Ronda {round.n}/{round.of}
        </span>
      )}
      {hint && <span className={firstLocked ? "mt-1 block text-sm leading-snug text-muted-foreground" : "sr-only"}>{hint}</span>}
      {step?.override && <span className="mt-1 block text-sm text-warning">Te lo abrió la organización.</span>}
    </span>
  );
  // The ring in the page background makes the route line visibly pass behind the station.
  const rail = (
    <span className="relative z-10 flex w-14 shrink-0 flex-col items-center" aria-hidden>
      <span className="flex size-14 shrink-0 items-center justify-center">
        <span data-route-node className="rounded-full bg-background p-1">
          {node}
        </span>
      </span>
    </span>
  );
  const cls = "group relative z-10 flex gap-3 pb-2 lg:flex-col lg:gap-3 lg:pb-0 animate-unlock";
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

/**
 * Measures the station centres and writes the line geometry as CSS vars on the route:
 * --rl-x/--rl-y (start), --rl-len (first to last station), --rl-prog (first to the furthest open
 * station) and --rl-seg (the last stretch of progress, which the unlock animation draws).
 */
function useRouteLine(ref: React.RefObject<HTMLOListElement | null>, open: number, dep: string) {
  useLayoutEffect(() => {
    const ol = ref.current;
    if (!ol) return;
    const measure = () => {
      const nodes = Array.from(ol.querySelectorAll<HTMLElement>("[data-route-node]"));
      if (nodes.length < 2) return;
      const base = ol.getBoundingClientRect();
      const horizontal = window.matchMedia("(min-width: 1024px)").matches;
      const pts = nodes.map((n) => {
        const r = n.getBoundingClientRect();
        return horizontal ? r.left + r.width / 2 - base.left : r.top + r.height / 2 - base.top;
      });
      const first = nodes[0].getBoundingClientRect();
      const fixed = horizontal ? first.top + first.height / 2 - base.top : first.left + first.width / 2 - base.left;
      const k = Math.min(Math.max(open - 1, 0), pts.length - 1);
      const set = (n: string, v: string) => ol.style.setProperty(n, v);
      set("--rl-x", `${horizontal ? pts[0] : fixed}px`);
      set("--rl-y", `${horizontal ? fixed : pts[0]}px`);
      set("--rl-len", `${pts[pts.length - 1] - pts[0]}px`);
      set("--rl-prog", `${pts[k] - pts[0]}px`);
      set("--rl-seg", `${k > 0 ? pts[k] - pts[k - 1] : 0}px`);
      ol.dataset.measured = "";
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(ol);
    return () => ro.disconnect();
  }, [ref, open, dep]);
}

/** The main quest as a route: stations on one continuous line, vertical below lg. */
export function Route({ journey, unlocking = [], window }: { journey: JourneyStep[] | null; unlocking?: StepId[]; window?: LaunchWindow | null }) {
  const round = revisitRound(window ?? null);
  const status = (id: StepId) => journey?.find((j) => j.id === id)?.status ?? "locked";
  const firstLocked = STEPS.find((m) => status(m.id) === "locked")?.id;
  // Progress runs up to the furthest station that is not locked.
  const open = STEPS.reduce((n, m, i) => (status(m.id) === "locked" ? n : i + 1), 0);
  const ref = useRef<HTMLOListElement>(null);
  useRouteLine(ref, open, STEPS.map((m) => status(m.id)).join());
  return (
    <ol ref={ref} aria-label="Camino principal" className="route relative flex flex-col lg:grid lg:grid-cols-7">
      <li aria-hidden className="route-line" role="presentation">
        <span className="route-line-progress" data-drawing={unlocking.length ? "" : undefined} />
      </li>
      {STEPS.map((m, i) => (
        <Station
          key={m.id}
          meta={m}
          step={journey?.find((j) => j.id === m.id)}
          journey={journey ?? []}
          n={i + 1}
          firstLocked={m.id === firstLocked}
          unlocking={unlocking.includes(m.id)}
          round={round}
        />
      ))}
    </ol>
  );
}

export function CurrentHero({ journey, cash, window, unlocking = [] }: { journey: JourneyStep[] | null; cash: Cash | null; window?: LaunchWindow | null; unlocking?: StepId[] }) {
  const cur = journey?.find((j) => j.status === "current");
  const meta = STEPS.find((m) => m.id === cur?.id);
  // 005 FR-08: a new launch window sends the team back to the Lab (pivot or persevere) before it relaunches.
  const round = revisitRound(window ?? null);
  const revisit = round && journey?.find((j) => j.id === "lab")?.status === "done" ? round : null;
  // Nothing pending: the revisit is the next thing to do, so it takes the hero.
  if (revisit && !meta) {
    return (
      <Hero
        meta={STEP_BY_ID.lab}
        step={undefined}
        eyebrow={`Lanzamiento ${revisit.n} de ${revisit.of}`}
        extra={
          <span className="mt-4 block leading-snug">
            <span className="font-semibold">Lanzamiento {revisit.n}: revisá tu Lab y relanzá.</span> Mirá qué aprendiste, decidí si pivotás o
            seguís, y volvé a Validar o Lanzar si lo necesitás.
          </span>
        }
      />
    );
  }
  if (!meta) return null;
  // On Caja the team's own balance is the one figure worth showing up front.
  const extra = (
    <>
      {meta.id === "cash" && cash && (
        <span className="num mt-4 block text-2xl">USD {Math.round(cash.balance_usd).toLocaleString("es-AR")}</span>
      )}
      {revisit && (
        <span className="hero-rule mt-4 block border-t pt-3 text-sm leading-snug">
          <span className="font-semibold">Lanzamiento {revisit.n}: revisá tu Lab y relanzá.</span> Después volvé a Validar o Lanzar si lo
          necesitás.
        </span>
      )}
    </>
  );
  return <Hero meta={meta} step={cur} extra={extra} unlocking={unlocking.includes(meta.id)} />;
}

/*
 * One side quest: the vertical-card treatment (tilt and pointer glow), no icon, no arrow (owner feedback #5).
 *
 * Reload darkening (owner follow-up to #8): no staggered entry animation and no 3D transform at rest.
 * Each card used to be its own composited layer (perspective transform + rounded overflow clip +
 * masked children) that also ran an opacity entry animation; a card caught mid-fade or in a stale
 * layer on first paint looked darker than its neighbours. Flat at rest, 3D only while hovered.
 */
function QuestCard({ quest }: { quest: (typeof SIDE_QUESTS)[number] }) {
  const ref = useRef<HTMLAnchorElement>(null);
  const accent = SIDE_ACCENT[quest.id] ?? "var(--foreground)";
  return (
    <Link
      ref={ref}
      href={quest.href}
      onPointerMove={(e) => ref.current && trackPointer(ref.current, e, MAX_TILT_DEG)}
      onPointerDown={(e) => ref.current && trackPointer(ref.current, e, MAX_TILT_DEG)}
      onPointerLeave={() => ref.current && resetPointer(ref.current)}
      onBlur={() => ref.current && resetPointer(ref.current)}
      style={{ "--vc": accent } as React.CSSProperties}
      className="vcard vcard-flat flex w-64 shrink-0 snap-start flex-col rounded-2xl border bg-surface p-6 sm:w-auto"
    >
      <span className="vcard-rest" aria-hidden />
      <span className="vcard-shine" aria-hidden />
      <span className="vcard-edge" aria-hidden />
      <span className="block font-heading text-xl font-semibold tracking-tight">{quest.title}</span>
      <span className="mt-2 block leading-snug text-muted-foreground">{quest.goal}</span>
    </Link>
  );
}

/** Side quests: cards that swipe on phones, four up from lg. */
export function SideQuests() {
  const gallery = useApi<GalleryStatus>(GALLERY_ENABLED ? "/gallery/status" : null);
  const quests = SIDE_QUESTS.filter((q) => q.gated !== "gallery" || gallery.data?.open);
  // Not .vgrid: its "step back" dims the other cards whenever the pointer rests on one, which on load
  // (cursor already there) or after a tap (sticky hover) read as some cards rendering darker.
  return (
    <div className={"-mx-4 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pt-2 pb-4 sm:mx-0 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 "+(quests.length > 4 ? "lg:grid-cols-5" : "lg:grid-cols-4")}>
      {quests.map((q) => (
        <QuestCard key={q.id} quest={q} />
      ))}
    </div>
  );
}

/** 005 FR-07: "Se desbloqueó: <paso>", read out politely and shown for a few seconds. The region stays mounted. */
export function UnlockAnnouncer({ ids }: { ids: StepId[] }) {
  const text = ids.length ? `Se desbloqueó: ${ids.map((id) => STEP_BY_ID[id].title).join(", ")}` : "";
  return (
    <div aria-live="polite" role="status" className="min-h-0">
      {text && (
        <p
          className="unlock-banner flex items-center gap-2 rounded-xl border bg-surface px-4 py-3 font-medium"
          style={{ borderColor: `color-mix(in srgb, ${STEP_LOOK[ids[0]].accent} 45%, var(--border))` }}
        >
          <LockOpen className="size-4 shrink-0" style={{ color: STEP_LOOK[ids[0]].accent }} aria-hidden />
          {text}
        </p>
      )}
    </div>
  );
}
