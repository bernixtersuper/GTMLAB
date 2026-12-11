"use client";

import { Check, Lock } from "lucide-react";
import { NamedIcon } from "@/components/vertical-card";
import { dateTime } from "@/lib/format";
import type { AchievementBranch, AchievementNode, AchievementTree as Tree } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 004 FR-08: the achievements tree, one column per branch (stacked on mobile). Inside a branch
 * nodes are ordered by their `requires` depth and joined by a vertical line; the line lights up
 * once the node below it is reachable.
 */
export function AchievementTree({ tree }: { tree: Tree }) {
  const byId = new Map(tree.nodes.map((n) => [n.id, n]));
  return (
    <div className="grid gap-8 md:grid-cols-2 md:gap-5 xl:grid-cols-4">
      {tree.branches.map((b) => (
        <BranchColumn
          key={b.id}
          branch={b}
          nodes={ordered(tree.nodes.filter((n) => n.branch === b.id), byId)}
          byId={byId}
          special={tree.specialization === b.id}
        />
      ))}
    </div>
  );
}

/** Depth = longest chain of `requires` behind a node; ties keep config order. */
function ordered(nodes: AchievementNode[], byId: Map<string, AchievementNode>): AchievementNode[] {
  const memo = new Map<string, number>();
  const depth = (id: string, seen: Set<string>): number => {
    if (memo.has(id)) return memo.get(id)!;
    const n = byId.get(id);
    if (!n || seen.has(id)) return 0;
    seen.add(id);
    const d = n.requires.length ? 1 + Math.max(...n.requires.map((r) => depth(r, seen))) : 0;
    memo.set(id, d);
    return d;
  };
  return nodes
    .map((n, i) => ({ n, i, d: depth(n.id, new Set()) }))
    .sort((a, b) => a.d - b.d || a.i - b.i)
    .map((x) => x.n);
}

function BranchColumn({
  branch,
  nodes,
  byId,
  special,
}: {
  branch: AchievementBranch;
  nodes: AchievementNode[];
  byId: Map<string, AchievementNode>;
  special: boolean;
}) {
  const done = nodes.filter((n) => n.state === "unlocked").length;
  return (
    <section aria-labelledby={`branch-${branch.id}`} className="min-w-0">
      <div className={cn("rounded-xl border bg-surface p-4", special && "border-foreground/25")}>
        <div className="flex items-center gap-3">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border bg-surface-2">
            <NamedIcon name={branch.icon} className="size-5" strokeWidth={1.75} />
          </span>
          <div className="min-w-0 flex-1">
            <h3 id={`branch-${branch.id}`} className="truncate">
              {branch.title_es}
            </h3>
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <span className="num">
                {done}/{nodes.length}
              </span>
              {special && (
                <span className="flex items-center gap-1.5 rounded-full bg-primary-soft px-2 py-px font-medium text-foreground">
                  <span className="size-1.5 rounded-full bg-brand" aria-hidden />
                  Tu fuerte
                </span>
              )}
            </p>
          </div>
        </div>
        {branch.description_es && <p className="mt-2 text-sm text-muted-foreground">{branch.description_es}</p>}
      </div>

      <ol className="mt-3">
        {nodes.map((n, i) => (
          <li key={n.id}>
            {i > 0 && (
              <span
                aria-hidden
                className={cn("mx-auto block h-5 w-px", n.state === "locked" ? "bg-border" : "bg-foreground/40")}
              />
            )}
            <Node node={n} byId={byId} />
          </li>
        ))}
        {nodes.length === 0 && <li className="py-4 text-center text-sm text-muted-foreground">Sin logros todavía.</li>}
      </ol>
    </section>
  );
}

function Node({ node: n, byId }: { node: AchievementNode; byId: Map<string, AchievementNode> }) {
  const missing = n.requires.filter((r) => byId.get(r)?.state !== "unlocked").map((r) => byId.get(r)?.title_es ?? r);
  const pct = n.progress && n.progress.target > 0 ? Math.min(100, (n.progress.current / n.progress.target) * 100) : null;
  return (
    <div
      className={cn(
        "rounded-xl border p-4 transition-colors",
        n.state === "unlocked" && "animate-unlock border-foreground/25 bg-surface-2",
        n.state === "available" && "bg-surface",
        n.state === "locked" && "border-dashed bg-background",
      )}
    >
      <div className="flex items-start gap-3">
        <StateMark state={n.state} />
        <div className="min-w-0 flex-1">
          <p className={cn("font-medium leading-snug", n.state === "locked" && "text-muted-foreground")}>{n.title_es}</p>
          {n.kind === "staff" && (
            <span className="mt-1.5 inline-flex h-6 items-center rounded-full bg-muted px-2.5 text-sm text-muted-foreground">
              Lo otorga la organización
            </span>
          )}
        </div>
      </div>

      {n.state !== "locked" && n.description_es && (
        <p className="mt-2 text-sm text-muted-foreground">{n.description_es}</p>
      )}

      {n.state === "available" && (
        <>
          <p className="mt-2 text-sm">
            <span className="text-muted-foreground">Cómo: </span>
            {n.how_es}
          </p>
          {n.progress && pct != null && (
            <div className="mt-3">
              <div
                className="h-1 overflow-hidden rounded-full bg-muted"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={n.progress.target}
                aria-valuenow={n.progress.current}
                aria-label={`Progreso de ${n.title_es}`}
              >
                <div className="animate-fill h-full rounded-full bg-foreground" style={{ width: `${pct}%` }} />
              </div>
              <p className="num mt-1 text-sm text-muted-foreground">
                {Math.min(n.progress.current, n.progress.target)}/{n.progress.target}
              </p>
            </div>
          )}
        </>
      )}

      {n.state === "locked" && (
        <p className="mt-2 text-sm text-muted-foreground">
          {missing.length ? `Necesitás: ${missing.join(", ")}` : n.how_es}
        </p>
      )}

      {n.state === "unlocked" && (n.note || n.unlocked_at) && (
        <div className="mt-2 space-y-1 text-sm text-muted-foreground">
          {n.note && <p className="text-foreground/85">“{n.note}”</p>}
          {n.unlocked_at && <p className="num">{dateTime(n.unlocked_at)}</p>}
        </div>
      )}
    </div>
  );
}

function StateMark({ state }: { state: AchievementNode["state"] }) {
  if (state === "unlocked")
    return (
      <span
        className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-foreground text-background"
        aria-label="Desbloqueado"
      >
        <Check className="size-3.5" strokeWidth={3} />
      </span>
    );
  if (state === "locked")
    return (
      <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full border text-faint" aria-label="Bloqueado">
        <Lock className="size-3" />
      </span>
    );
  return <span className="mt-0.5 size-6 shrink-0 rounded-full border-2 border-input" aria-label="Disponible" />;
}
