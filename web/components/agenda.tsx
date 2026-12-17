"use client";

import Link from "next/link";
import { StationNode } from "@/components/agenda-node";
import { PopoverClose } from "@/components/ui/popover";
import { type AgendaRow, accentOf, shortTitle, summary, tierOf } from "@/lib/agenda";
import { time } from "@/lib/format";
import { clock, useNow } from "@/lib/team";
import type { Schedule } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The dropdown under the countdown: only where the night is and what comes next. Everything else
 * lives on /equipo/agenda. Built from the event schedule (BR-12), so organizer moves show up as they land.
 */
export function AgendaSummary({ schedule }: { schedule: Schedule }) {
  const now = useNow();
  if (!now) return <div className="h-40" aria-busy="true" />;
  const t = now.getTime();
  const s = summary(schedule, t);
  return (
    <div className="px-4 pt-4 pb-3">
      <section aria-labelledby="agenda-now">
        <h3 id="agenda-now" className="text-xs font-medium tracking-[0.14em] text-muted-foreground uppercase">
          Ahora
        </h3>
        {s.phase === "after" ? (
          <p className="mt-2 font-heading text-xl font-semibold">La noche terminó.</p>
        ) : s.phase === "before" ? (
          <>
            <p className="mt-2 font-heading text-xl font-semibold">Todavía no empezó</p>
            <p className="mt-0.5 text-muted-foreground">
              Arranca a las <span className="num text-foreground">{time(new Date(s.firstMs ?? t).toISOString())}</span>, en{" "}
              <span className="num text-foreground">{clock((s.firstMs ?? t) - t)}</span>.
            </p>
          </>
        ) : s.current ? (
          <div className="mt-2 flex gap-3">
            <span className="mt-1.5">
              <StationNode state="now" size="lg" />
            </span>
            <div className="min-w-0">
              <p className="font-heading text-xl leading-tight font-semibold">{shortTitle(s.current.item)}</p>
              {s.currentEndMs != null && s.currentEndMs > s.current.startMs && (
                <p className="mt-0.5 text-muted-foreground">
                  Termina en <span className="num text-foreground">{clock(s.currentEndMs - t)}</span>
                </p>
              )}
            </div>
          </div>
        ) : (
          <p className="mt-2 font-heading text-xl font-semibold">Entre etapas</p>
        )}
      </section>

      {s.next.length > 0 && (
        <section aria-labelledby="agenda-next" className="mt-5">
          <h3 id="agenda-next" className="text-xs font-medium tracking-[0.14em] text-muted-foreground uppercase">
            Lo próximo
          </h3>
          <ol className="mt-2 space-y-3">
            {s.next.map((r, i) => (
              <Next key={r.item.id} row={r} first={i === 0} ms={r.startMs - t} />
            ))}
          </ol>
        </section>
      )}
      {s.logistics && (
        <p className="mt-4 text-sm text-faint">
          Después, <span className="text-muted-foreground">{shortTitle(s.logistics.item).toLowerCase()}</span>, a las{" "}
          <span className="num">{time(s.logistics.item.starts_at)}</span>.
        </p>
      )}

      <div className="mt-5 border-t pt-3">
        <PopoverClose asChild>
          <Link href="/equipo/agenda" className="font-medium text-foreground outline-offset-4 hover:underline">
            Ver la noche completa →
          </Link>
        </PopoverClose>
      </div>
    </div>
  );
}

function Next({ row, first, ms }: { row: AgendaRow; first: boolean; ms: number }) {
  const hito = tierOf(row.item) === 1;
  const accent = accentOf(row.item);
  return (
    <li className="flex gap-3">
      <span className="mt-1">
        <StationNode state={first ? "next" : "later"} size="md" />
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn("leading-snug", hito || first ? "font-semibold text-foreground" : "text-foreground/90")}>{shortTitle(row.item)}</p>
        <p className="text-sm text-muted-foreground">
          <span className="num">{time(row.item.starts_at)}</span>
          <span className="text-faint"> · </span>
          <span style={hito && accent ? { color: accent } : undefined}>{row.kind}</span>
          <span className="text-faint"> · </span>
          en <span className={cn("num", first && "text-foreground")}>{clock(ms)}</span>
        </p>
      </div>
    </li>
  );
}
