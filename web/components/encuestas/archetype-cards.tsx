"use client";

import { Panel } from "@/components/kit";
import { num } from "@/lib/format";
import type { ArchetypeCard } from "@/lib/types";

/** Spec 003 FR-13 (#78): who each archetype is, over the whole market. Same for every team. */

const NSE_ES: Record<string, string> = {
  bajo: "bajo",
  "medio-bajo": "medio bajo",
  medio: "medio",
  "medio-alto": "medio alto",
  alto: "alto",
};

export function ArchetypeCards({ cards }: { cards: ArchetypeCard[] }) {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {cards.map((c) => (
        <li key={c.id}>
          <Panel className="h-full space-y-3">
            <div className="flex items-baseline justify-between gap-3">
              <h4 className="font-heading text-lg">{c.label_es}</h4>
              <span className="num shrink-0 font-heading text-xl">{num(c.share_pct)}%</span>
            </div>
            <p className="text-sm text-muted-foreground">{c.description_es}</p>
            <dl className="grid grid-cols-3 gap-2 text-sm">
              <div>
                <dt className="text-muted-foreground">Zona</dt>
                <dd className="font-medium">{c.zone ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Edad</dt>
                <dd className="num font-medium">{c.age_band ? `${c.age_band} años` : "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">NSE</dt>
                <dd className="font-medium">{c.nse ? (NSE_ES[c.nse] ?? c.nse) : "—"}</dd>
              </div>
            </dl>
            {c.top_interests.length > 0 && (
              <p className="text-sm">
                <span className="text-muted-foreground">Le interesa: </span>
                {c.top_interests.map((i) => i.label_es).join(", ")}
              </p>
            )}
          </Panel>
        </li>
      ))}
    </ul>
  );
}
