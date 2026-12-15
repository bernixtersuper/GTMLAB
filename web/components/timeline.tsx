"use client";

import { Flag, Rocket, Trophy, Utensils } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { time } from "@/lib/format";
import { clock, useNow } from "@/lib/team";
import type { Schedule, ScheduleItem } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The night as a horizontal strip (FR-31): stages as segments, moments as pins on the track,
 * a marker at the current time. Labels sit in as many staggered rows as a cluster of close
 * moments needs, so they never collide. Built only from the event schedule (BR-12).
 */
export function Timeline({ schedule }: { schedule: Schedule }) {
  const now = useNow();
  const scroller = useRef<HTMLDivElement>(null);
  const { start, end, segments, pins } = useMemo(
    () => layout(schedule.items),
    [schedule.items],
  );
  const span = end - start || 1;
  // The container only needs to grow past its usual height once a cluster needs a 3rd+ row.
  const maxRow = pins.reduce((m, p) => Math.max(m, p.row), 0);
  const trackHeight =
    Math.max(MIN_HEIGHT_PX, ROW_0_HEIGHT_PX + maxRow * ROW_HEIGHT_PX) +
    (maxRow > 0 ? LABEL_SLACK_PX : 0);
  const nowMs = now ? Math.floor(now.getTime() / 60000) * 60000 : null;
  // On narrow screens the strip scrolls sideways; start with "now" in view
  useEffect(() => {
    const el = scroller.current;
    if (nowMs == null || !el || el.scrollWidth <= el.clientWidth) return;
    const frac = Math.min(1, Math.max(0, (nowMs - start) / span));
    el.scrollLeft = frac * el.scrollWidth - el.clientWidth / 2;
  }, [nowMs, start, span]);
  if (!now) return <div className="h-44" aria-busy="true" />;
  const x = (t: number) =>
    `${Math.min(100, Math.max(0, ((t - start) / span) * 100))}%`;
  const t = now.getTime();
  const before = t < start;
  const live = !before && t <= end;
  const nextPin = pins.find((p) => p.ms > t);
  const placed = pins;

  return (
    <div ref={scroller} className="overflow-x-auto overscroll-x-contain">
      <div
        // isolate: the pins' zIndex stays inside the strip, under sheets and dialogs (z-50)
        className="relative isolate mx-14 min-w-[880px] select-none"
        style={{ height: trackHeight }}
      >
        {/* now bubble */}
        {live && (
          <div
            className="absolute top-0 -translate-x-1/2"
            style={{ left: x(t) }}
          >
            <span className="num block rounded-md bg-brand px-2 py-0.5 text-sm font-semibold whitespace-nowrap text-primary-foreground">
              Ahora {time(now.toISOString())}
            </span>
          </div>
        )}

        {/* track */}
        <div className="absolute inset-x-0 top-10 h-1.5 rounded-full bg-surface-2">
          {segments.map((s) => {
            const on = t >= s.from && t < s.to;
            const done = t >= s.to;
            return (
              <div
                key={s.item.id}
                title={`${s.item.title_es}, ${time(s.item.starts_at)}`}
                className={cn(
                  "absolute inset-y-0 border-r-2 border-background first:rounded-l-full",
                  // the night is the one place the brand colour carries meaning: time gone and now
                  on
                    ? "bg-brand"
                    : done
                      ? "bg-brand/40"
                      : s.item.kind === "event" || s.item.kind === "pitch"
                        ? "bg-chart-4"
                        : "bg-surface-2",
                )}
                style={{
                  left: x(s.from),
                  width: `calc(${x(s.to)} - ${x(s.from)})`,
                }}
              />
            );
          })}
          {live && (
            <div
              className="absolute -top-2 -bottom-2 w-0.5 rounded bg-foreground"
              style={{ left: x(t) }}
            />
          )}
        </div>

        {/* pins */}
        {placed.map((p) => {
          const done = t >= p.ms;
          const isNext = nextPin?.ids.join() === p.ids.join();
          const Icon =
            p.kind === "launch_close"
              ? Rocket
              : p.kind === "pitch"
                ? Trophy
                : p.kind === "event"
                  ? Utensils
                  : Flag;
          return (
            <PinDetail
              key={p.ids.join()}
              desc={p.desc}
              label={p.label}
              // Each pin is its own stacking context (translate), so the label's z-10 only works inside it:
              // shallower rows sit above deeper ones, so a deeper connector passes behind their labels
              style={{ left: `${p.at}%`, zIndex: 100 - p.row }}
            >
              <span
                className={cn(
                  "flex size-6 items-center justify-center rounded-full border",
                  done
                    ? "border-brand/40 bg-background text-brand/60"
                    : isNext
                      ? "border-brand bg-brand text-primary-foreground"
                      : "border-input bg-background text-muted-foreground",
                )}
              >
                <Icon className="size-3.5" strokeWidth={2.5} />
              </span>
              <span
                className="w-px bg-border"
                style={{ height: BASE_CONNECTOR_PX + p.row * ROW_HEIGHT_PX }}
              />
              <span
                className={cn(
                  // z-10 + bg: deeper pins' connector lines pass behind shallower labels
                  "relative z-10 flex flex-col items-center bg-background text-center leading-tight",
                  done
                    ? "text-faint"
                    : isNext
                      ? "text-foreground"
                      : "text-muted-foreground",
                )}
              >
                <span
                  className={cn(
                    "num text-sm",
                    isNext && "font-semibold text-brand",
                  )}
                >
                  {time(new Date(p.ms).toISOString())}
                </span>
                <span className="mt-0.5 max-w-28 text-sm">{p.label}</span>
              </span>
            </PinDetail>
          );
        })}

        {before && (
          <p className="absolute top-0 left-0 text-sm text-muted-foreground">
            Empieza en{" "}
            <span className="num text-foreground">{clock(start - t)}</span>
          </p>
        )}
      </div>
    </div>
  );
}

/**
 * The pin's details in a popover: tap or click toggles it (touch has no hover and ignores the
 * native `title`), a mouse hovering opens it too. A merged pin shows each description in order.
 */
function PinDetail({
  desc,
  label,
  style,
  children,
}: {
  desc: string;
  label: string;
  style: React.CSSProperties;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const wasMouse = useRef(false);
  const mouse = (e: React.PointerEvent) =>
    (wasMouse.current = e.pointerType === "mouse");
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`${label}: detalle`}
          className="absolute top-[31px] flex -translate-x-1/2 cursor-pointer flex-col items-center"
          style={style}
          onPointerDown={mouse}
          // a mouse already opened it on hover, so its click must not close it again
          onClick={(e) => wasMouse.current && e.preventDefault()}
          onPointerEnter={(e) => mouse(e) && setOpen(true)}
          onPointerLeave={(e) => mouse(e) && setOpen(false)}
        >
          {children}
        </button>
      </PopoverTrigger>
      <PopoverContent
        className="space-y-2"
        onOpenAutoFocus={(e) => e.preventDefault()}
      >
        {desc.split("\n").map((line) => (
          <p key={line}>{line}</p>
        ))}
      </PopoverContent>
    </Popover>
  );
}

type Segment = { item: ScheduleItem; from: number; to: number };
type Pin = {
  ms: number;
  at: number;
  row: number;
  kind: ScheduleItem["kind"];
  label: string;
  desc: string;
  ids: string[];
};

/**
 * One friendly, plain-language line per schedule item id (config/schedule.yaml) — what a
 * newcomer actually needs to know, not just the schedule's own title_es (which is written for
 * organizers skimming a run-of-show, not for a team meeting the dynamic for the first time).
 * Shown in a popover on hover or tap; ids not listed here fall back to title_es.
 */
const DESCRIPTIONS: Record<string, string> = {
  "cierre-l1":
    "Se cierra la ventana para lanzar por primera vez al mercado simulado.",
  cp1: "Primer checkpoint: el jurado mira tu ICP y tu beachhead.",
  cena: "Pausa para comer y cruzarte con mentores, sin dejar de laburar si querés.",
  "fuck-up-night":
    "Te sentás con los organizadores y contás, en 2 minutos, qué te salió mal hasta ahora. Sin vueltas.",
  consultor:
    "Desde acá podés pagar por un dato de mercado que el simulador no te da gratis. Es útil, pero no obligatorio.",
  "cierre-l2": "Se cierra la ventana para tu segundo lanzamiento.",
  cp2: "Segundo checkpoint: contás qué encuestaste y qué aprendiste.",
  diario:
    "Una noticia de mercado les llega a todos los equipos a la vez. Algo cambió, hay que reaccionar.",
  "cierre-l3":
    "Se cierra la ventana para tu tercer y último lanzamiento, y el Lab.",
  cp3: "Último checkpoint, el más importante: ¿pivoteás o perseverás?",
  pitches: "Pitch final: 4 minutos + 3 de preguntas frente al jurado.",
  "slide-sorpresa":
    "Antes de subir a pitchear te puede tocar una slide armada con tus propias decisiones de la noche. La tenés que meter en el pitch, en vivo.",
  premiacion: "El jurado delibera y se anuncia el equipo ganador.",
};

function describe(i: ScheduleItem): string {
  return DESCRIPTIONS[i.id] ?? i.title_es;
}

/**
 * Minimum distance between two pins sharing a row, in % of the strip's width. A label is
 * centred under its pin and capped at `max-w-28` (112px); the strip itself never gets
 * narrower than `min-w-[880px]`. So two full-width labels need at least 112px of centre-to-
 * centre distance to clear each other even at that narrowest width, plus a little breathing
 * room — derived from the component's own CSS rather than picked to make one repro look fine.
 */
const LABEL_MAX_PX = 112; // max-w-28
const STRIP_MIN_PX = 880; // min-w-[880px]
const LABEL_MARGIN_PX = 8;
const GAP = ((LABEL_MAX_PX + LABEL_MARGIN_PX) / STRIP_MIN_PX) * 100;

/**
 * Connector-line height per row, and the container height that follows from it. Row 0 is the
 * original `h-2` (8px), row 1 the original `h-16` (64px) — a 56px step — and further rows keep
 * that same step so a 3rd/4th pin in a tight cluster still reads as clearly separate. The
 * container height is calibrated off the same numbers: at 1 extra row it reproduces the
 * component's original fixed height (`h-44`, 176px), which is known to fit 2 rows without
 * clipping; it only grows past that once a cluster needs a 3rd row or more.
 */
const BASE_CONNECTOR_PX = 8; // h-2
const ROW_HEIGHT_PX = 64 - BASE_CONNECTOR_PX; // h-16 - h-2
const MIN_HEIGHT_PX = 176; // h-44
// Labels wrap to 2-3 lines (max-w-28), so the deepest one runs past the one-line estimate above;
// without this slack it is clipped and the scroller gains a vertical scrollbar.
const LABEL_SLACK_PX = 32;
const ROW_0_HEIGHT_PX = MIN_HEIGHT_PX - ROW_HEIGHT_PX; // so row 1 reproduces MIN_HEIGHT_PX exactly

const DEADLINE = new Set(["checkpoint", "launch_close"]);

function short(i: ScheduleItem): string {
  if (i.kind === "launch_close") return `Lanz. ${i.launch_no}`;
  if (i.kind === "checkpoint")
    return i.title_es.split(":")[0].replace("Checkpoint ", "CP ");
  return i.title_es.split(/:| y | ante /)[0];
}

function layout(items: ScheduleItem[]) {
  const sorted = [...items].sort((a, b) =>
    a.starts_at.localeCompare(b.starts_at),
  );
  const times = sorted.flatMap((i) => [
    Date.parse(i.starts_at),
    Date.parse(i.ends_at ?? i.starts_at),
  ]);
  const start = Math.min(...times);
  const end = Math.max(...times);
  const segments: Segment[] = [];
  for (const i of sorted) {
    if (DEADLINE.has(i.kind)) continue;
    const from = Date.parse(i.starts_at);
    const next = sorted.find(
      (n) => Date.parse(n.starts_at) > from && !DEADLINE.has(n.kind),
    );
    const to = i.ends_at
      ? Date.parse(i.ends_at)
      : next
        ? Date.parse(next.starts_at)
        : end;
    segments.push({ item: i, from, to });
  }
  // One pin per moment: a launch close and its checkpoint at the same time share it
  const pins: Pin[] = [];
  for (const i of sorted) {
    if (!DEADLINE.has(i.kind) && i.kind !== "pitch" && i.kind !== "event")
      continue;
    const ms = Date.parse(i.starts_at);
    const same = pins.find((p) => p.ms === ms);
    if (same) {
      same.ids.push(i.id);
      same.label =
        i.kind === "launch_close"
          ? `${short(i)}, ${same.label}`
          : `${same.label}, ${short(i)}`;
      same.desc =
        i.kind === "launch_close"
          ? `${describe(i)}\n${same.desc}`
          : `${same.desc}\n${describe(i)}`;
      if (i.kind === "launch_close") same.kind = "launch_close";
    } else
      pins.push({
        ms,
        at: 0,
        row: 0,
        kind: i.kind,
        label: short(i),
        desc: describe(i),
        ids: [i.id],
      });
  }
  // Position as % of the night, then shelf-pack: each pin goes in the first row whose most
  // recently placed pin already clears GAP, opening a new row only when none does. That keeps
  // every row's own pins at least GAP apart no matter how many moments land close together —
  // unlike a fixed two-row dodge, which only remembers the latest pin per row and falls back
  // to row 0 (colliding with it) once a 3rd pin lands too close to both rows at once.
  const span = end - start || 1;
  const rowEnds: number[] = []; // last pin's `at` placed in each row, indexed by row
  for (const p of pins) {
    p.at = ((p.ms - start) / span) * 100;
    const row = rowEnds.findIndex((at) => p.at - at >= GAP);
    p.row = row === -1 ? rowEnds.length : row;
    rowEnds[p.row] = p.at;
  }
  return { start, end, segments, pins };
}
