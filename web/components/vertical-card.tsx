"use client";

import {
  ArrowRight,
  Award,
  Calculator,
  Coins,
  Cpu,
  GraduationCap,
  HeartPulse,
  Landmark,
  Leaf,
  Lock,
  type LucideIcon,
  Megaphone,
  Microscope,
  Presentation,
  Rocket,
  Search,
  ShoppingBag,
  Sparkles,
  Store,
  Trophy,
  Wallet,
  Zap,
} from "lucide-react";
import { createElement, useRef } from "react";
import type { Vertical } from "@/lib/types";

/** Config gives lucide names (design §3). Only a known few are bundled; anything else gets a fallback. */
const ICONS: Record<string, LucideIcon> = {
  award: Award,
  calculator: Calculator,
  coins: Coins,
  cpu: Cpu,
  "graduation-cap": GraduationCap,
  "heart-pulse": HeartPulse,
  landmark: Landmark,
  leaf: Leaf,
  megaphone: Megaphone,
  microscope: Microscope,
  presentation: Presentation,
  rocket: Rocket,
  search: Search,
  "shopping-bag": ShoppingBag,
  sparkles: Sparkles,
  store: Store,
  trophy: Trophy,
  wallet: Wallet,
  zap: Zap,
};

/** A lucide icon picked by its config name, with a fallback. */
export function NamedIcon({ name, ...props }: { name: string | null | undefined } & React.ComponentProps<LucideIcon>) {
  return createElement((name && ICONS[name]) || Sparkles, props);
}

const MAX_TILT_DEG = 6; // NFR-02

function reducedMotion() {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * One power-up card for the picker (004 FR-02). The glow follows the pointer through CSS vars
 * (--x, --y, --rx, --ry) written straight to the element, so moving the pointer never re-renders.
 * The look lives in globals.css (.vcard*).
 */
export function VerticalCard({
  vertical,
  index,
  unlocked,
  onChoose,
  disabled,
}: {
  vertical: Vertical;
  index: number;
  /** This card was just chosen: plays the unlock animation. */
  unlocked?: boolean;
  onChoose: (v: Vertical) => void;
  disabled?: boolean;
}) {
  const ref = useRef<HTMLButtonElement>(null);
  const off = disabled || vertical.full;

  function track(e: React.PointerEvent<HTMLButtonElement>) {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width;
    const py = (e.clientY - r.top) / r.height;
    el.style.setProperty("--x", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--y", `${(py * 100).toFixed(1)}%`);
    if (e.pointerType === "mouse" && !reducedMotion()) {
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
    <button
      ref={ref}
      type="button"
      disabled={off}
      onClick={() => onChoose(vertical)}
      onPointerMove={track}
      onPointerDown={track}
      onPointerLeave={reset}
      onBlur={reset}
      data-unlocked={unlocked || undefined}
      aria-label={`${vertical.name_es}: ${vertical.tagline_es}${vertical.full ? ". Sin lugar." : ""}`}
      style={{ "--vc": vertical.accent } as React.CSSProperties}
      className="vcard group flex h-full min-h-[26rem] w-full flex-col rounded-2xl border bg-surface p-6 text-left sm:p-7"
    >
      <span className="vcard-rest" aria-hidden />
      <span className="vcard-shine" aria-hidden />
      <span className="vcard-edge" aria-hidden />
      <span className="vcard-flash" aria-hidden />

      <span className="flex items-start justify-between gap-3">
        <span className="vcard-icon flex size-14 items-center justify-center rounded-xl border">
          <NamedIcon name={vertical.icon} className="size-7" strokeWidth={1.75} />
        </span>
        <span className="num text-sm text-faint">{String(index + 1).padStart(2, "0")}</span>
      </span>

      <span className="mt-8 block">
        <span className="eyebrow block">Vertical</span>
        <span className="mt-1 block font-heading text-3xl font-semibold tracking-tight text-foreground">{vertical.name_es}</span>
        <span className="mt-2 block text-lg leading-snug text-foreground/85">{vertical.tagline_es}</span>
      </span>

      <span className="mt-4 block flex-1 text-muted-foreground">{vertical.description_es}</span>

      <span className="mt-8 flex items-center justify-between gap-3 border-t pt-4">
        {vertical.full ? (
          <span className="flex items-center gap-2 text-muted-foreground">
            <Lock className="size-4" /> Sin lugar
          </span>
        ) : (
          <>
            <span className="font-medium text-foreground">Elegir esta</span>
            <span className="vcard-cta flex size-9 items-center justify-center rounded-full border transition-transform duration-200 group-hover:translate-x-1 group-focus-visible:translate-x-1">
              <ArrowRight className="size-4" />
            </span>
          </>
        )}
      </span>
    </button>
  );
}
