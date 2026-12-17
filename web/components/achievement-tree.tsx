"use client";

import { Check, Lock, X } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { NamedIcon } from "@/components/vertical-card";
import { dateTime } from "@/lib/format";
import type { AchievementNode, AchievementTree as Tree } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 004 FR-08: the achievements tree as a full-screen, pannable canvas. Each branch is a root tile on
 * the left; its nodes spread to the right, one column per `requires` depth, joined by curved lines.
 * Drag (mouse or touch), wheel and arrow keys pan. Tapping a node expands its details in a panel anchored to the tree (bottom sheet on phones,
 * side card on wide screens), not a modal. One at a time; tap again, Esc or tap outside closes.
 */

/** Tile sizes; phones get a compact set so the branch tile and its first column fit at 375 px. */
type Dims = { nodeW: number; nodeH: number; gapX: number; gapY: number; pad: number };
const WIDE: Dims = { nodeW: 208, nodeH: 72, gapX: 72, gapY: 20, pad: 48 };
const COMPACT: Dims = { nodeW: 156, nodeH: 68, gapX: 36, gapY: 14, pad: 16 };
const COMPACT_BELOW = 640;
const DRAG_THRESHOLD = 6;

type Placed = { id: string; x: number; y: number; node: AchievementNode | null; branch: string };
type Edge = { from: string; to: string; state: AchievementNode["state"] };
type Layout = { placed: Placed[]; edges: Edge[]; width: number; height: number; dims: Dims };

/**
 * Column = 1 + longest `requires` chain (the branch root is column 0). Rows come from the first
 * `requires` of each node: leaves take consecutive rows and a parent sits centred on its children.
 * Every other `requires` is still drawn as a line.
 */
export function layoutTree(tree: Tree, dims: Dims = WIDE): Layout {
  const { nodeW: NODE_W, nodeH: NODE_H, pad: PAD } = dims;
  const COL = dims.nodeW + dims.gapX;
  const ROW = dims.nodeH + dims.gapY;
  const byId = new Map(tree.nodes.map((n) => [n.id, n]));
  const depth = new Map<string, number>();
  const depthOf = (id: string, seen: Set<string>): number => {
    const known = depth.get(id);
    if (known !== undefined) return known;
    const n = byId.get(id);
    if (!n || seen.has(id)) return 0;
    seen.add(id);
    const d = 1 + Math.max(0, ...n.requires.filter((r) => byId.get(r)?.branch === n.branch).map((r) => depthOf(r, seen)));
    depth.set(id, d);
    return d;
  };
  tree.nodes.forEach((n) => depthOf(n.id, new Set()));

  const placed: Placed[] = [];
  const edges: Edge[] = [];
  let nextRow = 0;
  let maxCol = 0;

  for (const b of tree.branches) {
    const nodes = tree.nodes.filter((n) => n.branch === b.id);
    const rootId = `branch:${b.id}`;
    const parentOf = (n: AchievementNode) => n.requires.find((r) => byId.get(r)?.branch === n.branch) ?? rootId;
    const children = new Map<string, AchievementNode[]>();
    for (const n of nodes) children.set(parentOf(n), [...(children.get(parentOf(n)) ?? []), n]);

    const rows = new Map<string, number>();
    const place = (id: string): number => {
      const kids = children.get(id) ?? [];
      let row: number;
      if (kids.length === 0) row = nextRow++;
      else {
        const rs = kids.map((k) => place(k.id));
        row = (rs[0] + rs[rs.length - 1]) / 2;
      }
      rows.set(id, row);
      return row;
    };
    const startRow = nextRow;
    place(rootId);
    nextRow = Math.max(nextRow, startRow + 1) + 0.5; // breathing room between branches

    placed.push({ id: rootId, x: PAD, y: PAD + rows.get(rootId)! * ROW, node: null, branch: b.id });
    for (const n of nodes) {
      const col = depth.get(n.id) ?? 1;
      maxCol = Math.max(maxCol, col);
      placed.push({ id: n.id, x: PAD + col * COL, y: PAD + rows.get(n.id)! * ROW, node: n, branch: b.id });
      const reqs = n.requires.filter((r) => byId.has(r));
      if (reqs.length === 0) edges.push({ from: rootId, to: n.id, state: n.state });
      for (const r of reqs) edges.push({ from: r, to: n.id, state: n.state });
    }
  }

  const height = placed.reduce((m, p) => Math.max(m, p.y + NODE_H), 0) + PAD;
  return { placed, edges, width: PAD * 2 + maxCol * COL + NODE_W, height, dims };
}

export function AchievementTree({ tree }: { tree: Tree }) {
  const viewport = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const compact = size.w > 0 && size.w < COMPACT_BELOW;
  const layout = useMemo(() => layoutTree(tree, compact ? COMPACT : WIDE), [tree, compact]);
  const { nodeW: NODE_W, nodeH: NODE_H } = layout.dims;
  const pos = useMemo(() => new Map(layout.placed.map((p) => [p.id, p])), [layout]);
  const byId = useMemo(() => new Map(tree.nodes.map((n) => [n.id, n])), [tree]);
  const counts = useMemo(
    () =>
      new Map(
        tree.branches.map((b) => {
          const ns = tree.nodes.filter((n) => n.branch === b.id);
          return [b.id, { done: ns.filter((n) => n.state === "unlocked").length, total: ns.length }];
        }),
      ),
    [tree],
  );

  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const drag = useRef<{ id: number; sx: number; sy: number; ox: number; oy: number; moved: boolean } | null>(null);
  const placedOnce = useRef(false);

  const clamp = useCallback(
    (x: number, y: number, s = size) => {
      const fit = (view: number, content: number, v: number) =>
        content <= view ? (view - content) / 2 : Math.min(0, Math.max(view - content, v));
      return { x: fit(s.w, layout.width, x), y: fit(s.h, layout.height, y) };
    },
    [layout.width, layout.height, size],
  );

  useLayoutEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // First paint: start at the root, vertically at the top (or centred if everything fits)
  useEffect(() => {
    if (size.w === 0) return;
    setPan((p) => (placedOnce.current ? clamp(p.x, p.y) : clamp(0, 0)));
    placedOnce.current = true;
  }, [size, clamp]);

  const onPointerDown = (e: React.PointerEvent) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    drag.current = { id: e.pointerId, sx: e.clientX, sy: e.clientY, ox: pan.x, oy: pan.y, moved: false };
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    const dx = e.clientX - d.sx;
    const dy = e.clientY - d.sy;
    if (!d.moved) {
      if (Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
      d.moved = true;
      setDragging(true);
      viewport.current?.setPointerCapture(e.pointerId);
    }
    setPan(clamp(d.ox + dx, d.oy + dy));
  };
  const endDrag = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    drag.current = null;
    setDragging(false);
    if (!d.moved && e.type === "pointerup" && !(e.target as HTMLElement).closest("button")) setOpenId(null);
    if (viewport.current?.hasPointerCapture(e.pointerId)) viewport.current.releasePointerCapture(e.pointerId);
  };
  const onWheel = (e: React.WheelEvent) => {
    const dx = e.shiftKey && e.deltaX === 0 ? e.deltaY : e.deltaX;
    const dy = e.shiftKey && e.deltaX === 0 ? 0 : e.deltaY;
    setPan((p) => clamp(p.x - dx, p.y - dy));
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.target !== e.currentTarget) return;
    const step = 120;
    const delta = { ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
    if (!delta) return;
    e.preventDefault();
    setPan((p) => clamp(p.x + delta[0], p.y + delta[1]));
  };
  const open = (id: string) => {
    // a drag that ends over a node must not open it
    if (drag.current?.moved) return;
    setOpenId((cur) => (cur === id ? null : id));
    // keep the node visible next to the panel (bottom sheet on phones, side card otherwise)
    const p = pos.get(id);
    if (!p || size.w === 0) return;
    setPan((cur) => {
      let { x, y } = cur;
      if (compact) {
        const limit = size.h * 0.4 - NODE_H;
        if (p.y + y > limit) y = limit - p.y;
        if (p.y + y < 8) y = 8 - p.y;
      } else {
        const limit = size.w - 400 - NODE_W;
        if (p.x + x > limit) x = limit - p.x;
      }
      return clamp(x, y);
    });
  };
  const close = useCallback(() => {
    setOpenId((cur) => {
      if (cur) requestAnimationFrame(() => viewport.current?.querySelector<HTMLElement>(`[data-node-id="${cur}"]`)?.focus());
      return null;
    });
  }, []);

  useEffect(() => {
    if (!openId) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openId, close]);

  const opened = openId ? byId.get(openId) : undefined;

  return (
    <div className="absolute inset-0">
      <div
        ref={viewport}
        tabIndex={0}
        role="group"
        aria-label="Árbol de logros. Arrastrá para moverte, tocá un logro para ver el detalle."
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onWheel={onWheel}
        onKeyDown={onKeyDown}
        className={cn(
          "absolute inset-0 touch-none overflow-hidden bg-background outline-none select-none focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:ring-inset",
          "bg-[radial-gradient(circle,var(--color-border)_1px,transparent_1px)] [background-size:24px_24px]",
          dragging ? "cursor-grabbing" : "cursor-grab",
        )}
      >
        <div
          className="absolute top-0 left-0 will-change-transform"
          style={{ width: layout.width, height: layout.height, transform: `translate3d(${pan.x}px, ${pan.y}px, 0)` }}
        >
          <svg className="pointer-events-none absolute inset-0" width={layout.width} height={layout.height} aria-hidden>
            {layout.edges.map((e) => {
              const a = pos.get(e.from)!;
              const b = pos.get(e.to)!;
              const x1 = a.x + NODE_W;
              const y1 = a.y + NODE_H / 2;
              const x2 = b.x;
              const y2 = b.y + NODE_H / 2;
              const mx = (x1 + x2) / 2;
              return (
                <path
                  key={`${e.from}>${e.to}`}
                  d={`M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`}
                  fill="none"
                  strokeWidth={e.state === "unlocked" ? 2.5 : 1.5}
                  strokeDasharray={e.state === "locked" ? "4 5" : undefined}
                  className={cn(e.state === "unlocked" ? "stroke-success" : e.state === "available" ? "stroke-foreground/35" : "stroke-border")}
                />
              );
            })}
          </svg>

          {layout.placed.map((p) =>
            p.node ? (
              <NodeTile
                key={p.id}
                node={p.node}
                x={p.x}
                y={p.y}
                w={NODE_W}
                h={NODE_H}
                expanded={openId === p.id}
                onOpen={() => open(p.id)}
              />
            ) : (
              <BranchTile
                key={p.id}
                x={p.x}
                y={p.y}
                w={NODE_W}
                h={NODE_H}
                compact={compact}
                branch={tree.branches.find((b) => b.id === p.branch)!}
                done={counts.get(p.branch)?.done ?? 0}
                total={counts.get(p.branch)?.total ?? 0}
                special={tree.specialization === p.branch}
              />
            ),
          )}
        </div>
      </div>

      {opened && <NodeDetail key={opened.id} node={opened} byId={byId} branches={tree.branches} nodes={tree.nodes} onClose={close} />}
    </div>
  );
}

function BranchTile({
  x,
  y,
  w,
  h,
  compact,
  branch,
  done,
  total,
  special,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  compact: boolean;
  branch: Tree["branches"][number];
  done: number;
  total: number;
  special: boolean;
}) {
  return (
    <div
      className={cn("absolute flex items-center gap-3 rounded-xl border bg-surface px-3", special && "border-foreground/40")}
      style={{ left: x, top: y, width: w, height: h }}
    >
      {!compact && (
        <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border bg-surface-2">
          <NamedIcon name={branch.icon} className="size-5" strokeWidth={1.75} />
        </span>
      )}
      <div className="min-w-0">
        <h3 className={cn(compact ? "line-clamp-2 text-base leading-tight" : "truncate")}>{branch.title_es}</h3>
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <span className="num">
            {done}/{total}
          </span>
          {special && <span className="truncate font-medium text-foreground">Tu fuerte</span>}
        </p>
      </div>
    </div>
  );
}

function NodeTile({
  node: n,
  x,
  y,
  w,
  h,
  expanded,
  onOpen,
}: {
  node: AchievementNode;
  x: number;
  y: number;
  w: number;
  h: number;
  expanded: boolean;
  onOpen: () => void;
}) {
  const label = { unlocked: "Desbloqueado", available: "Disponible", locked: "Bloqueado" }[n.state];
  return (
    <button
      type="button"
      onClick={onOpen}
      data-node-id={n.id}
      aria-expanded={expanded}
      aria-label={`${n.title_es}, ${label.toLowerCase()}`}
      className={cn(
        "absolute flex cursor-pointer items-center gap-3 rounded-xl border px-3 text-left transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring/60",
        expanded && (n.state === "unlocked" ? "border-success ring-2 ring-success/30" : "border-foreground ring-2 ring-foreground/30"),
        n.state === "unlocked" && "border-success/60 bg-success-soft hover:border-success",
        n.state === "available" && "border-input bg-surface hover:border-foreground/50",
        n.state === "locked" && "border-dashed bg-background opacity-70 hover:opacity-100",
      )}
      style={{ left: x, top: y, width: w, height: h }}
    >
      <StateMark state={n.state} />
      <span className="min-w-0">
        <span className={cn("line-clamp-2 font-medium leading-snug", n.state === "locked" && "text-muted-foreground")}>{n.title_es}</span>
      </span>
    </button>
  );
}

function NodeDetail({
  node: n,
  byId,
  branches,
  nodes,
  onClose,
}: {
  node: AchievementNode;
  byId: Map<string, AchievementNode>;
  branches: Tree["branches"];
  nodes: AchievementNode[];
  onClose: () => void;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => ref.current?.focus({ preventScroll: true }), []);
  const branch = branches.find((b) => b.id === n.branch);
  const missing = n.requires.filter((r) => byId.get(r)?.state !== "unlocked").map((r) => byId.get(r)?.title_es ?? r);
  const needs = n.requires.map((r) => byId.get(r)?.title_es ?? r);
  const unlocks = nodes.filter((o) => o.requires.includes(n.id)).map((o) => o.title_es);
  const pct = n.progress && n.progress.target > 0 ? Math.min(100, (n.progress.current / n.progress.target) * 100) : null;
  const label = { unlocked: "Desbloqueado", available: "En camino", locked: "Bloqueado" }[n.state];
  return (
    <aside
      ref={ref}
      tabIndex={-1}
      aria-label={`Detalle: ${n.title_es}`}
      onPointerDown={(e) => e.stopPropagation()}
      className={cn(
        "animate-unlock absolute z-10 overflow-y-auto border bg-surface p-4 shadow-lg outline-none",
        n.state === "unlocked" && "border-success/50",
        "inset-x-0 bottom-0 max-h-[60%] rounded-t-2xl border-b-0 max-sm:pb-[calc(1rem+env(safe-area-inset-bottom))]",
        "sm:inset-x-auto sm:top-4 sm:right-4 sm:bottom-auto sm:max-h-[calc(100%-2rem)] sm:w-96 sm:rounded-2xl sm:border-b",
      )}
    >
      <div className="flex items-start gap-3">
        <StateMark state={n.state} />
        <div className="min-w-0 flex-1">
          <h3 className="leading-snug">{n.title_es}</h3>
          <p className="text-sm text-muted-foreground">
            {branch?.title_es} · <span className={cn(n.state === "unlocked" && "font-medium text-success")}>{label}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Cerrar detalle"
          className="-m-1 flex size-8 shrink-0 items-center justify-center rounded-md text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
        >
          <X className="size-4" />
        </button>
      </div>

      <div className="mt-3 space-y-3">
        <p>{n.description_es}</p>
        <div>
          <p className="text-sm text-muted-foreground">Cómo se desbloquea</p>
          <p>{n.how_es}</p>
          {n.kind === "staff" && <p className="text-muted-foreground">Lo otorga la organización.</p>}
        </div>
        {n.state === "available" && n.progress && pct != null && (
          <div>
            <div
              className="h-1.5 overflow-hidden rounded-full bg-muted"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={n.progress.target}
              aria-valuenow={n.progress.current}
              aria-label={`Progreso de ${n.title_es}`}
            >
              <div className="animate-fill h-full rounded-full bg-foreground" style={{ width: `${pct}%` }} />
            </div>
            <p className="num mt-1 text-muted-foreground">
              Llevan {Math.min(n.progress.current, n.progress.target)} de {n.progress.target}
            </p>
          </div>
        )}
        {n.state === "locked" && missing.length > 0 && (
          <div>
            <p className="text-sm text-muted-foreground">Antes necesitás</p>
            <p>{missing.join(", ")}</p>
          </div>
        )}
        {n.state !== "locked" && needs.length > 0 && (
          <div>
            <p className="text-sm text-muted-foreground">Viene de</p>
            <p>{needs.join(", ")}</p>
          </div>
        )}
        {unlocks.length > 0 && (
          <div>
            <p className="text-sm text-muted-foreground">Te abre</p>
            <p>{unlocks.join(", ")}</p>
          </div>
        )}
        {n.state === "unlocked" && (
          <div>
            {n.unlocked_at ? (
              <p className="num">
                <span className="font-sans text-success">Desbloqueado: </span>
                {dateTime(n.unlocked_at)}
              </p>
            ) : (
              <p className="text-success">Desbloqueado</p>
            )}
            {n.note && <p className="mt-1 text-foreground/85">“{n.note}”</p>}
          </div>
        )}
      </div>
    </aside>
  );
}

function StateMark({ state }: { state: AchievementNode["state"] }) {
  if (state === "unlocked")
    return (
      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-success text-background" aria-hidden>
        <Check className="size-4" strokeWidth={3} />
      </span>
    );
  if (state === "locked")
    return (
      <span className="flex size-7 shrink-0 items-center justify-center rounded-full border border-dashed text-faint" aria-hidden>
        <Lock className="size-3.5" />
      </span>
    );
  return <span className="size-7 shrink-0 rounded-full border-2 border-foreground/60" aria-hidden />;
}
