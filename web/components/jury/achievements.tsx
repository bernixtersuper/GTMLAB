"use client";

import {
  Award,
  BarChart3,
  Calculator,
  Check,
  Circle,
  FlaskConical,
  Lock,
  Megaphone,
  Mic,
  Presentation,
  Search,
  Sparkles,
  Target,
  type LucideIcon,
} from "lucide-react";
import { createElement, type ReactNode } from "react";
import { dateTime } from "@/lib/format";
import type { AchievementNode, AchievementTree } from "@/lib/jury";
import { cn } from "@/lib/utils";

const ICONS: Record<string, LucideIcon> = {
  megaphone: Megaphone,
  presentation: Presentation,
  mic: Mic,
  calculator: Calculator,
  "bar-chart": BarChart3,
  "bar-chart-3": BarChart3,
  "chart-bar": BarChart3,
  search: Search,
  "flask-conical": FlaskConical,
  target: Target,
  sparkles: Sparkles,
};
export function BranchIcon({ name, className }: { name: string | undefined; className?: string }) {
  return createElement((name && ICONS[name]) || Award, { className, "aria-hidden": true });
}

/** The "reconocimiento, no puntaje" label FR-09 asks for. */
export function RecognitionLabel({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1.5 rounded-full border border-dashed px-2.5 text-sm text-muted-foreground",
        className,
      )}
    >
      <Award className="size-3.5" />
      Reconocimiento, no puntaje
    </span>
  );
}

function NodeRow({ n, action }: { n: AchievementNode; action?: ReactNode }) {
  const on = n.state === "unlocked";
  return (
    <li className={cn("flex gap-3 rounded-lg px-3 py-2.5", on ? "bg-surface-2" : "opacity-80")}>
      <span
        className={cn(
          "mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border",
          on ? "border-foreground bg-foreground text-background" : "text-faint",
        )}
        aria-label={on ? "Desbloqueado" : n.state === "available" ? "Disponible" : "Bloqueado"}
      >
        {on ? <Check className="size-3" /> : n.state === "locked" ? <Lock className="size-2.5" /> : <Circle className="size-2" />}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className={cn("font-medium", !on && "text-muted-foreground")}>{n.title_es}</span>
          {n.kind === "staff" && <span className="text-sm text-muted-foreground">staff</span>}
          {!on && n.progress && (
            <span className="num text-sm text-muted-foreground">
              {n.progress.current}/{n.progress.target}
            </span>
          )}
        </div>
        <p className="text-sm text-muted-foreground">{on ? n.description_es : n.how_es || n.description_es}</p>
        {on && (n.awarded_by || n.unlocked_at || n.note) && (
          <p className="mt-0.5 text-sm text-faint">
            {[n.awarded_by && `Otorgado por ${n.awarded_by}`, n.unlocked_at && dateTime(n.unlocked_at)].filter(Boolean).join(", ")}
            {n.note && <span className="block italic">“{n.note}”</span>}
          </p>
        )}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </li>
  );
}

/**
 * A team's tree grouped by branch. `mode="unlocked"` (jury) lists only what the team earned;
 * `mode="all"` (staff) lists every node with its state, and `action` adds per-node buttons.
 */
export function AchievementsView({
  tree,
  mode = "unlocked",
  action,
}: {
  tree: AchievementTree;
  mode?: "unlocked" | "all";
  action?: (n: AchievementNode) => ReactNode;
}) {
  const spec = tree.branches.find((b) => b.id === tree.specialization);
  return (
    <div className="space-y-5">
      <div className="rounded-xl border bg-surface p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-medium text-muted-foreground">Especialización</p>
            <p className="mt-1 flex items-center gap-2 font-heading text-lg font-semibold">
              {spec ? (
                <>
                  <BranchIcon name={spec.icon} className="size-4 text-muted-foreground" />
                  {spec.title_es}
                </>
              ) : (
                <span className="text-muted-foreground">Sin especialización clara</span>
              )}
            </p>
          </div>
          <div className="text-right">
            <p className="text-sm font-medium text-muted-foreground">Logros</p>
            <p className="num mt-1 text-lg font-semibold">
              {tree.unlocked_count}
              <span className="text-muted-foreground">/{tree.nodes.length}</span>
            </p>
          </div>
        </div>
        <RecognitionLabel className="mt-3" />
      </div>

      {tree.branches.map((b) => {
        const all = tree.nodes.filter((n) => n.branch === b.id);
        const got = all.filter((n) => n.state === "unlocked");
        const shown = mode === "all" ? all : got;
        return (
          <section key={b.id}>
            <div className="mb-2 flex items-center gap-2">
              <BranchIcon name={b.icon} className="size-4 text-muted-foreground" />
              <h3 className="text-base">{b.title_es}</h3>
              {b.id === tree.specialization && <span className="size-1.5 rounded-full bg-foreground" aria-label="Especialización" />}
              <span className="num ml-auto text-sm text-muted-foreground">
                {got.length}/{all.length}
              </span>
            </div>
            <div className="mb-2 h-1 overflow-hidden rounded-full bg-surface-2">
              <div className="h-full rounded-full bg-foreground/70 animate-fill" style={{ width: `${all.length ? (got.length / all.length) * 100 : 0}%` }} />
            </div>
            {shown.length ? (
              <ul className="space-y-1">
                {shown.map((n) => (
                  <NodeRow key={n.id} n={n} action={action?.(n)} />
                ))}
              </ul>
            ) : (
              <p className="px-1 text-sm text-muted-foreground">Todavía nada en esta rama.</p>
            )}
          </section>
        );
      })}
    </div>
  );
}
