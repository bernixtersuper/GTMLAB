import { Check } from "lucide-react";
import { num, pct, time, usd } from "@/lib/format";
import type { Case, Decision, Launch } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Decision tree (spec 002 FR-16, FR-20): case → options considered → chosen action → form
 * version → next launch result. A decision that replaces another hangs off the one it replaces.
 * Read-only: the decision log is append-only, so the tree only draws what was written.
 */

const KIND_ES: Record<string, string> = {
  case: "Caso",
  hypothesis: "Hipótesis",
  hypothesis_dropped: "Hipótesis descartada",
  product: "Producto",
  expansion: "Expansión",
  pivot: "Pivot",
  price: "Precio",
  channel: "Canal",
  icp: "Cliente ideal",
  other: "Decisión",
};

type Node = {
  d: Decision;
  c?: Case;
  chosen: string;
  options: string[];
  formVersion: number | null;
  launch?: Launch;
  children: Node[];
};

/** The first launch that ran on the form version a resolution produced, or a later one. */
function nextLaunch(v: number | null, launches: Launch[]): Launch | undefined {
  return v == null ? undefined : launches.find((l) => l.form_version >= v);
}

export function buildDecisionTree(decisions: Decision[], cases: Case[], launches: Launch[]): Node[] {
  const nodes = new Map<string, Node>();
  for (const d of decisions) {
    const c = cases.find((x) => x.id === d.evidence.find((e) => e.type === "case")?.id);
    const r = d.kind === "case" ? c?.resolution : null;
    const chosen = r?.chosen ?? (d.kind === "case" ? d.summary.split(": ").slice(1).join(": ") || d.summary : d.summary);
    const others = r ? r.options.map((o) => o.label).filter((x) => x !== r.chosen) : d.alternatives;
    const v = r?.form_version ?? null;
    nodes.set(d.id, { d, c, chosen, options: others, formVersion: v, launch: nextLaunch(v, launches), children: [] });
  }
  const roots: Node[] = [];
  for (const n of nodes.values()) {
    const parent = n.d.supersedes ? nodes.get(n.d.supersedes) : undefined;
    (parent ? parent.children : roots).push(n);
  }
  roots.reverse(); // newest first, like the journal
  return roots;
}

function Branch({ n, depth }: { n: Node; depth: number }) {
  const { d, c } = n;
  const title = d.kind === "case" ? `Caso «${c?.title ?? "sin título"}»` : (KIND_ES[d.kind] ?? "Decisión");
  const replaced = n.children.length > 0;
  return (
    <li className={cn(depth > 0 && "relative ml-4 border-l pl-4 sm:ml-6 sm:pl-6")}>
      <div className={cn("rounded-xl border bg-surface p-4", replaced && "opacity-70")} data-testid="decision-node">
        <p className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm text-muted-foreground">
          <span>{title}</span>
          <span className="num text-faint">{time(d.created_at)}</span>
        </p>
        {d.kind !== "case" && n.options.length === 0 && <p className="mt-1 whitespace-pre-line">{d.summary}</p>}

        {(d.kind === "case" || n.options.length > 0) && (
          <ul className="mt-3 space-y-1.5" aria-label="Opciones consideradas">
            <li className="flex items-start gap-2 rounded-md bg-surface-2 px-2.5 py-1.5" data-testid="chosen-branch">
              <Check className="mt-1 size-4 shrink-0 text-success" aria-hidden />
              <span className="min-w-0">
                <span className="sr-only">Elegida: </span>
                {n.chosen}
              </span>
            </li>
            {n.options.map((o) => (
              <li key={o} className="flex items-start gap-2 px-2.5 py-1 text-muted-foreground">
                <span className="mt-2 size-1.5 shrink-0 rounded-full bg-faint" aria-hidden />
                <span className="min-w-0">
                  <span className="sr-only">Descartada: </span>
                  {o}
                </span>
              </li>
            ))}
          </ul>
        )}

        {(n.formVersion != null || n.launch) && (
          <ol className="mt-3 space-y-1.5 border-l pl-3 text-sm" aria-label="Qué produjo">
            {n.formVersion != null && (
              <li className="num text-foreground">→ producto v{n.formVersion}</li>
            )}
            {n.launch && (
              <li className="num text-muted-foreground">
                → lanzamiento {n.launch.launch_no}: {num(n.launch.traction.buyers)} compradores, {pct(n.launch.traction.conversion)}, CAC{" "}
                {usd(n.launch.traction.cac)}
              </li>
            )}
          </ol>
        )}

        {d.rationale && d.rationale.trim() !== d.summary.trim() && (
          <p className="mt-3 line-clamp-3 text-sm whitespace-pre-line text-muted-foreground">{d.rationale}</p>
        )}
        {replaced && <p className="mt-2 text-sm text-faint">Reemplazada después</p>}
      </div>
      {replaced && (
        <ul className="mt-3 space-y-3" aria-label="Lo que la reemplazó">
          {n.children.map((ch) => (
            <Branch key={ch.d.id} n={ch} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function DecisionTree({ decisions, cases, launches }: { decisions: Decision[]; cases: Case[]; launches: Launch[] }) {
  const roots = buildDecisionTree(decisions, cases, launches);
  if (!roots.length) return <p className="py-6 text-muted-foreground">Todavía no hay decisiones para armar el árbol.</p>;
  return (
    <ul className="space-y-3" aria-label="Árbol de decisiones">
      {roots.map((n) => (
        <Branch key={n.d.id} n={n} depth={0} />
      ))}
    </ul>
  );
}
