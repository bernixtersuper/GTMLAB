"use client";

import { useEffect, useId, useRef, useState } from "react";
import { StationNode } from "@/components/agenda-node";
import { type AgendaRow, accentOf, describe, isUnlock, type NightSection, night, shortTitle, tierOf } from "@/lib/agenda";
import { time } from "@/lib/format";
import { clock, useNow } from "@/lib/team";
import type { Schedule } from "@/lib/types";
import { cn } from "@/lib/utils";

const hm = (ms: number) => time(new Date(ms).toISOString());

/**
 * The whole night as one line (BR-12): stages are headed sections; inside them, deadlines are cards in
 * the colour of what they relate to, moments are rows, logistics are small chips. A marker sits on the
 * line at the current time. Every entry with a description opens in place.
 */
export function NightView({ schedule }: { schedule: Schedule }) {
  const now = useNow();
  const marker = useRef<HTMLLIElement>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const t = now?.getTime() ?? null;
  const n = t == null ? null : night(schedule, t);
  const live = n != null && n.markerBefore != null && n.rows.length > 0 && t != null && t >= n.rows[0].startMs;
  const ready = n != null;

  // Mid-night, open with the marker in view; before and after, the page starts at the top.
  useEffect(() => {
    if (ready && live) marker.current?.scrollIntoView({ block: "center" });
    // once, when the clock first arrives
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  if (!n || t == null) return <div className="h-96" aria-busy="true" />;
  const toggle = (id: string) =>
    setOpen((s) => {
      const x = new Set(s);
      if (!x.delete(id)) x.add(id);
      return x;
    });
  const mark = (id: string, inset = false) => (
    <li ref={n.markerBefore === id ? marker : undefined} className={cn("relative flex items-center gap-3 py-1", inset && "-ml-8")} aria-label={`Ahora, ${hm(t)}`}>
      <span className="num z-10 w-fit rounded-md bg-brand px-2 py-0.5 text-sm font-semibold text-primary-foreground">Ahora {hm(t)}</span>
      <span className="h-0.5 flex-1 rounded-full bg-brand" aria-hidden />
    </li>
  );

  return (
    <div className="space-y-10">
      {n.sections.map((s, i) => (
        <Section key={s.head.item.id} s={s} index={i} now={t} open={open} toggle={toggle} markerBefore={n.markerBefore} mark={mark} />
      ))}
      {n.markerBefore == null && <ol aria-label="Ahora">{mark("end")}</ol>}
    </div>
  );
}

function Section({
  s,
  index,
  now,
  open,
  toggle,
  markerBefore,
  mark,
}: {
  s: NightSection;
  index: number;
  now: number;
  open: Set<string>;
  toggle: (id: string) => void;
  markerBefore: string | null;
  mark: (id: string, inset?: boolean) => React.ReactNode;
}) {
  const { head } = s;
  const state = head.state;
  const hid = `sec-${head.item.id}`;
  const desc = describe(head.item);
  const expanded = open.has(head.item.id);
  const done = state === "done" && s.rows.every((r) => r.state === "done");
  return (
    <section aria-labelledby={hid} className={cn(done && "opacity-60")}>
      {markerBefore === `sec:${head.item.id}` && <ol className="mb-3">{mark(`sec:${head.item.id}`)}</ol>}
      <div className="flex items-baseline gap-3">
        <span className="num text-sm text-faint" aria-hidden>
          {String(index + 1).padStart(2, "0")}
        </span>
        <h2 id={hid} className="min-w-0 font-heading text-2xl leading-tight font-semibold">
          {desc ? (
            <button type="button" onClick={() => toggle(head.item.id)} aria-expanded={expanded} aria-controls={`${hid}-d`} className="rounded-md text-left outline-offset-4 hover:underline">
              {shortTitle(head.item)}
            </button>
          ) : (
            shortTitle(head.item)
          )}
        </h2>
      </div>
      <p className="mt-1 pl-8 text-sm text-muted-foreground">
        <span className="num">
          {hm(head.startMs)} a {hm(s.endMs)}
        </span>
        <span className="text-faint"> · </span>
        {state === "done" ? "Listo" : state === "now" ? <span className="text-brand">Ahora, termina en {clock(s.endMs - now)}</span> : `Empieza en ${clock(head.startMs - now)}`}
      </p>
      {desc && expanded && (
        <p id={`${hid}-d`} className="mt-2 max-w-prose pl-8 leading-snug text-muted-foreground">
          {desc}
        </p>
      )}
      {s.rows.length > 0 && (
        <ol className="relative mt-4 space-y-2 pl-8 before:absolute before:top-0 before:bottom-0 before:left-[11px] before:w-0.5 before:rounded-full before:bg-border">
          {s.rows.map((r) => (
            <Entry key={r.item.id} row={r} now={now} expanded={open.has(r.item.id)} toggle={() => toggle(r.item.id)} marker={markerBefore === r.item.id ? mark(r.item.id, true) : null} />
          ))}
        </ol>
      )}
    </section>
  );
}

function Entry({ row, now, expanded, toggle, marker }: { row: AgendaRow; now: number; expanded: boolean; toggle: () => void; marker: React.ReactNode }) {
  const { item, state } = row;
  const tier = tierOf(item);
  const accent = accentOf(item);
  const desc = describe(item);
  const id = useId();
  const done = state === "done";
  const rowState = state === "next" || state === "now" ? state : done ? "done" : "later";
  const verb = isUnlock(item) ? "Se desbloquea en" : item.kind === "launch_close" ? "Cierra en" : "Empieza en";
  const when = state === "next" ? `${verb} ${clock(row.startMs - now)}` : state === "now" ? "Ahora" : null;
  const head = (
    <>
      <span className="flex flex-wrap items-baseline gap-x-3">
        <span className={cn("num", tier === 1 ? "text-2xl font-semibold" : "text-base", done ? "text-faint" : "text-foreground")} style={tier === 1 && !done && accent ? { color: accent } : undefined}>
          {time(item.starts_at)}
        </span>
        <span className={cn("font-heading leading-tight", tier === 1 ? "text-xl font-semibold" : tier === 2 ? "text-lg" : "text-base", done ? "text-muted-foreground" : tier === 3 ? "text-muted-foreground" : "text-foreground")}>
          {shortTitle(item)}
        </span>
      </span>
      <span className="mt-0.5 block text-sm text-muted-foreground">
        <span style={tier === 1 && !done && accent ? { color: accent } : undefined}>{row.kind}</span>
        {when && (
          <>
            <span className="text-faint"> · </span>
            <span className={state === "now" ? "text-brand" : "num text-foreground"}>{when}</span>
          </>
        )}
      </span>
    </>
  );
  const inner = desc ? (
    <button type="button" onClick={toggle} aria-expanded={expanded} aria-controls={id} className="block w-full min-w-0 rounded-md text-left outline-offset-4">
      {head}
    </button>
  ) : (
    <div className="min-w-0">{head}</div>
  );
  const body = desc && expanded && (
    <p id={id} className="mt-2 max-w-prose text-sm leading-snug text-muted-foreground">
      {desc}
    </p>
  );
  return (
    <>
      {marker}
      <li className="relative list-none">
        <span className="absolute top-1.5 -left-8 flex w-6 justify-center bg-background py-0.5">
          <StationNode state={rowState} size={tier === 1 ? "lg" : tier === 2 ? "md" : "sm"} />
        </span>
        {tier === 1 ? (
          <div className="rounded-2xl border bg-surface p-4" style={!done && accent ? { borderColor: `color-mix(in srgb, ${accent} 50%, var(--border))` } : undefined}>
            {inner}
            {body}
          </div>
        ) : tier === 2 ? (
          <div className="py-1">
            {inner}
            {body}
          </div>
        ) : (
          <div className="py-0.5">
            <div className="inline-block max-w-full rounded-full border px-3 py-1">{inner}</div>
            {body}
          </div>
        )}
      </li>
    </>
  );
}
