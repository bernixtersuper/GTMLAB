"use client";

import { useState } from "react";
import { Panel, Pill } from "@/components/kit";
import { dateTime, num } from "@/lib/format";
import type { PollDimension, PollOption, PollSegment, PollSurvey, SurveyOptions } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 003 FR-13 (#78): percentages per option, per archetype, and per one dimension at a time. */

const NSE_ES: Record<string, string> = {
  bajo: "Bajo",
  "medio-bajo": "Medio bajo",
  medio: "Medio",
  "medio-alto": "Medio alto",
  alto: "Alto",
};

const DIMENSIONS: { id: Exclude<PollDimension, "by_archetype">; label: string; name: (id: string) => string }[] = [
  { id: "by_zone", label: "Zona", name: (id) => id },
  { id: "by_age", label: "Edad", name: (id) => `${id} años` },
  { id: "by_nse", label: "Nivel socioeconómico", name: (id) => NSE_ES[id] ?? id },
];

type Col = { key: string; text: string; hypothetical: boolean; segments: PollSegment[] };

/** One row per segment, one column per option; the cell is the % of that segment who chose it. */
function Matrix({ cols, rows, name }: { cols: Col[]; rows: { id: string; n: number }[]; name: (id: string) => string }) {
  const shown = rows.filter((r) => r.n > 0);
  return (
    <div className="overflow-x-auto rounded-xl border">
      <table className="w-full min-w-[34rem] border-collapse text-sm">
        <thead>
          <tr className="border-b bg-surface-2 text-left">
            <th scope="col" className="sticky left-0 z-10 bg-surface-2 px-3 py-2 font-medium">
              Grupo
            </th>
            {cols.map((c) => (
              <th key={c.key} scope="col" className="max-w-40 px-3 py-2 align-bottom font-medium">
                <span className="line-clamp-3">{c.text}</span>
                {c.hypothetical && <span className="block text-xs font-normal text-warning">hipotética</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.id} className="border-b last:border-0">
              <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-2 text-left font-medium">
                {name(r.id)}
                <span className="num block text-xs font-normal text-muted-foreground">{r.n} personas</span>
              </th>
              {cols.map((c) => {
                const seg = c.segments.find((s) => s.id === r.id);
                const p = seg?.pct ?? 0;
                return (
                  <td key={c.key} className="px-3 py-2">
                    <div className="num font-medium">{num(p)}%</div>
                    <div className="mt-1 h-1.5 rounded-full bg-muted">
                      <div className="h-1.5 rounded-full bg-primary/70" style={{ width: `${p}%` }} />
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OptionRow({ o, categoryLabel }: { o: PollOption; categoryLabel: string }) {
  return (
    <li>
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0">{o.text}</span>
        <span className="num shrink-0 font-heading text-2xl">{num(o.pct)}%</span>
      </div>
      <div className="mt-1 h-2 rounded-full bg-muted">
        <div className={cn("h-2 rounded-full", o.hypothetical ? "bg-warning/70" : "bg-primary/70")} style={{ width: `${o.pct}%` }} />
      </div>
      <p className="mt-1 text-sm text-muted-foreground">
        La leímos como: <span className="text-foreground">{categoryLabel}</span>
        {o.hypothetical ? ". Es hipotética: viene inflada, mirala como techo." : ""}
      </p>
    </li>
  );
}

export function PollResult({ s, categories }: { s: PollSurvey; categories: SurveyOptions["categories"] }) {
  const [dim, setDim] = useState<(typeof DIMENSIONS)[number]["id"]>("by_zone");
  const label = (id: string) => categories.find((c) => c.id === id)?.label_es ?? id;
  const archetypeName = (id: string) => s.archetypes.find((a) => a.id === id)?.label_es ?? id;
  const cols = (d: PollDimension): Col[] => [
    ...s.options.map((o) => ({ key: String(o.index), text: o.text, hypothetical: o.hypothetical, segments: o[d] })),
    ...(s.none ? [{ key: "none", text: s.none.text, hypothetical: false, segments: s.none[d] }] : []),
  ];
  const d = DIMENSIONS.find((x) => x.id === dim)!;
  const rowsOf = (key: PollDimension) => cols(key)[0].segments;

  return (
    <Panel className="space-y-6">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="accent">{s.answer_mode === "single" ? "Una sola opción" : "Varias opciones"}</Pill>
          {s.classified_by === "keywords" && <Pill>Categorías por palabras clave</Pill>}
          <span className="num ml-auto text-sm text-muted-foreground">{dateTime(s.created_at)}</span>
        </div>
        <p className="text-lg font-medium">{s.wording}</p>
        <p className="text-sm text-muted-foreground">
          Respondieron <span className="num text-foreground">{s.sample_size}</span> personas al azar de todo el mercado.
        </p>
      </div>

      {s.repeated && (
        <p className="rounded-lg border bg-surface-2 px-3 py-2 text-sm">Ya habías hecho esta encuesta: misma muestra, misma respuesta.</p>
      )}

      <ul className="space-y-4">
        {s.options.map((o) => (
          <OptionRow key={o.index} o={o} categoryLabel={label(o.category)} />
        ))}
        {s.none && (
          <li className="flex items-baseline justify-between gap-3 text-muted-foreground">
            <span>{s.none.text}</span>
            <span className="num">{num(s.none.pct)}%</span>
          </li>
        )}
      </ul>

      <section className="space-y-2">
        <h4 className="font-heading text-lg">Por tipo de usuario</h4>
        <p className="text-sm text-muted-foreground">Cada persona del mercado está en un solo grupo, así que podés comparar con otros equipos.</p>
        <Matrix cols={cols("by_archetype")} rows={rowsOf("by_archetype")} name={archetypeName} />
      </section>

      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="font-heading text-lg">Cortar por</h4>
          <div role="group" aria-label="Cortar por" className="flex flex-wrap gap-2">
            {DIMENSIONS.map((x) => (
              <button
                key={x.id}
                type="button"
                aria-pressed={dim === x.id}
                onClick={() => setDim(x.id)}
                className={cn(
                  "h-9 rounded-full border px-3.5 text-sm font-medium transition-colors",
                  dim === x.id ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                {x.label}
              </button>
            ))}
          </div>
        </div>
        <Matrix cols={cols(dim)} rows={rowsOf(dim)} name={d.name} />
      </section>
    </Panel>
  );
}
