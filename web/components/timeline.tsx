"use client";

import { Flag, Rocket, Trophy, Utensils } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";
import { time } from "@/lib/format";
import { clock, useNow } from "@/lib/team";
import type { Schedule, ScheduleItem } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The night as a horizontal strip (FR-31): stages as segments, moments as pins on the track,
 * a marker at the current time. Labels sit in two staggered rows so close moments don't collide.
 * Built only from the event schedule (BR-12).
 */
export function Timeline({ schedule }: { schedule: Schedule }) {
  const now = useNow();
  const scroller = useRef<HTMLDivElement>(null);
  const { start, end, segments, pins } = useMemo(
    () => layout(schedule.items),
    [schedule.items],
  );
  const span = end - start || 1;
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
  const rows = Math.max(...pins.map((p) => p.row)) + 1;

  return (
    <div ref={scroller} className="overflow-x-auto overscroll-x-contain">
      <div className={cn("relative mx-14 min-w-[880px] select-none", rows > 2 ? "h-[17rem]" : "h-44")}>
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
                title={`${s.item.title_es} · ${time(s.item.starts_at)}`}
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
            <div
              key={p.ids.join()}
              className="absolute top-[31px] flex -translate-x-1/2 flex-col items-center"
              style={{ left: `${p.at}%` }}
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
              <span className="w-px bg-border" style={{ height: 8 + p.row * 64 }} />
              <span
                className={cn(
                  "flex flex-col items-center text-center leading-tight",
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
            </div>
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

type Segment = { item: ScheduleItem; from: number; to: number };
type Pin = {
  ms: number;
  at: number;
  row: number;
  kind: ScheduleItem["kind"];
  label: string;
  ids: string[];
};

/** Minimum distance between labels on the same row, in % of the strip (strip is ≥ 880 px wide). */
const GAP = 14;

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
          ? `${short(i)} · ${same.label}`
          : `${same.label} · ${short(i)}`;
      if (i.kind === "launch_close") same.kind = "launch_close";
    } else
      pins.push({
        ms,
        at: 0,
        row: 0,
        kind: i.kind,
        label: short(i),
        ids: [i.id],
      });
  }
  // Position as % of the night; a pin drops to the second row when it's too close to the
  // previous pin on the first row, so close moments don't overlap
  const span = end - start || 1;
  // Up to three staggered rows; labels are ~112 px wide, so GAP % of 880 px clears them
  const last = [-100, -100, -100];
  for (const p of pins) {
    p.at = ((p.ms - start) / span) * 100;
    const free = last.findIndex((l) => p.at - l >= GAP);
    // No free row: take the one whose last label is furthest away
    p.row = free >= 0 ? free : last.indexOf(Math.min(...last));
    last[p.row] = p.at;
  }
  return { start, end, segments, pins };
}
