"use client";

import { Check } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { type AgendaRow, agenda, DESCRIPTIONS, shortTitle } from "@/lib/agenda";
import { time } from "@/lib/format";
import { clock, useNow } from "@/lib/team";
import type { Schedule } from "@/lib/types";
import { cn } from "@/lib/utils";

/** The line under a title: the curated description, else whatever follows the colon in the title. */
function describe(row: AgendaRow): string | null {
  const own = DESCRIPTIONS[row.item.id];
  if (own) return own;
  const tail = row.item.title_es.split(":").slice(1).join(":").trim();
  return tail ? tail[0].toUpperCase() + tail.slice(1) : null;
}

/**
 * The night as a vertical agenda (FR-31, BR-12), with the stations of the hub route: done is filled
 * and checked, now is highlighted, next is emphasised with its countdown, later is plain. Past items
 * fold into one toggle. Built only from the event schedule, so organizer changes show up as they land.
 */
export function Agenda({ schedule, className }: { schedule: Schedule; className?: string }) {
  const now = useNow();
  const scroller = useRef<HTMLDivElement>(null);
  const [showPast, setShowPast] = useState(false);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const rows = now ? agenda(schedule, now.getTime()) : [];
  const past = rows.filter((r) => r.state === "done");
  const shown = showPast ? rows : rows.filter((r) => r.state !== "done");
  const anchorId = (rows.find((r) => r.state === "now") ?? rows.find((r) => r.state === "next"))?.item.id;
  const ready = now != null;

  // On open the current (or next) item sits at the top; unfolding the past shows it from its start.
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const target = anchorId ? el.querySelector<HTMLElement>(`[data-id="${anchorId}"]`) : null;
    el.scrollTop = showPast || !target ? 0 : Math.max(0, target.offsetTop - 8);
  }, [ready, anchorId, showPast]);

  const toggle = (id: string) =>
    setOpen((s) => {
      const n = new Set(s);
      if (!n.delete(id)) n.add(id);
      return n;
    });

  return (
    <div
      ref={scroller}
      tabIndex={-1}
      data-agenda-scroller
      className={cn("relative max-h-[min(34rem,var(--radix-popover-content-available-height,34rem))] overflow-y-auto overscroll-contain px-4 py-4 outline-hidden", className)}
    >
      <p className="text-sm text-muted-foreground">La organización puede mover los horarios.</p>
      {!ready ? (
        <div className="h-40" aria-busy="true" />
      ) : (
        <>
          {past.length > 0 && (
            <button
              type="button"
              onClick={() => setShowPast((v) => !v)}
              aria-expanded={showPast}
              className="mt-3 rounded-md py-1 text-sm font-medium text-muted-foreground outline-offset-2 hover:text-foreground"
            >
              Ya pasó ({past.length}) <span aria-hidden>{showPast ? "↑" : "↓"}</span>
            </button>
          )}
          {past.length === rows.length && <p className="mt-3 text-foreground">La noche terminó. Gracias por jugarla.</p>}
          <ol aria-label="Agenda de la noche" className="mt-2">
            {shown.map((row, i) => (
              <Item
                key={row.item.id}
                row={row}
                last={i === shown.length - 1}
                countdown={row.state === "next" ? clock(row.startMs - now.getTime()) : null}
                expanded={open.has(row.item.id)}
                onToggle={() => toggle(row.item.id)}
              />
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

function Item({
  row,
  last,
  countdown,
  expanded,
  onToggle,
}: {
  row: AgendaRow;
  last: boolean;
  countdown: string | null;
  expanded: boolean;
  onToggle: () => void;
}) {
  const { item, state, kind } = row;
  const done = state === "done";
  const live = state === "now";
  const next = state === "next";
  const desc = describe(row);
  const always = live || next;
  const body = (
    <>
      <span className="flex flex-wrap items-baseline gap-x-2">
        <span className={cn("font-heading leading-snug", live || next ? "font-semibold text-foreground" : done ? "text-muted-foreground" : "text-foreground/90")}>{shortTitle(item)}</span>
        <span className="text-sm text-faint">{kind}</span>
      </span>
      {live && <span className="block text-sm text-brand">Ahora</span>}
      {next && countdown && (
        <span className="block text-sm text-foreground">
          Empieza en <span className="num font-semibold">{countdown}</span>
        </span>
      )}
      {desc && (always || expanded) && <span className="mt-1 block text-sm leading-snug text-muted-foreground">{desc}</span>}
    </>
  );
  return (
    <li data-id={item.id} aria-current={live ? "step" : undefined} className="flex gap-3">
      <span className={cn("num w-12 shrink-0 pt-0.5 text-sm", next || live ? "font-semibold text-foreground" : done ? "text-faint" : "text-muted-foreground")}>{time(item.starts_at)}</span>
      <span className="flex w-5 shrink-0 flex-col items-center" aria-hidden>
        <span
          className={cn(
            "route-node mt-1 flex size-5 shrink-0 items-center justify-center rounded-full border-2",
            live && "route-now",
            done && "border-faint bg-faint text-background",
            live && "border-brand bg-brand/20",
            next && "border-foreground bg-background",
            state === "later" && "border-border bg-background",
          )}
          style={{ "--vc": "var(--brand)" } as React.CSSProperties}
        >
          {done && <Check className="size-3" strokeWidth={3} />}
        </span>
        {!last && <span className={cn("min-h-3 w-0.5 flex-1 rounded-full", done ? "bg-faint/60" : "bg-border")} />}
      </span>
      {desc && !always ? (
        <button type="button" onClick={onToggle} aria-expanded={expanded} className="-mt-0.5 mb-3 min-w-0 flex-1 rounded-md py-0.5 text-left outline-offset-2 hover:bg-white/[0.04]">
          {body}
        </button>
      ) : (
        <div className="mb-3 min-w-0 flex-1 py-0.5">{body}</div>
      )}
    </li>
  );
}
