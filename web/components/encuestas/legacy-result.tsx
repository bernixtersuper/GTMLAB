"use client";

import { Panel, Pill } from "@/components/kit";
import { dateTime, num } from "@/lib/format";
import type { LegacySurvey, LegacySurveyKind, SurveyBucket } from "@/lib/types";

/** Surveys from before #78 (one yes/no question over an interest). Kept so they still render. */

export const LEGACY_KIND_LABEL: Record<LegacySurveyKind, string> = {
  behaviour: "Lo que ya hacen",
  hypothetical: "¿Lo comprarías?",
  interest: "Interés",
  attribute: "Un dato de la persona",
};

const NSE_ES: Record<string, string> = {
  bajo: "Bajo",
  "medio-bajo": "Medio bajo",
  medio: "Medio",
  "medio-alto": "Medio alto",
  alto: "Alto",
};

const pctOf = (yes: number, n: number) => (n ? (yes / n) * 100 : 0);

function Bars({ title, rows, label = (id) => id }: { title: string; rows: SurveyBucket[]; label?: (id: string) => string }) {
  const shown = rows.filter((r) => r.n > 0);
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-muted-foreground">{title}</p>
      {shown.length === 0 && <p className="text-sm text-muted-foreground">Nadie de la muestra.</p>}
      {shown.map((r) => {
        const p = pctOf(r.yes, r.n);
        return (
          <div key={r.id}>
            <div className="flex justify-between gap-3 text-sm">
              <span className="truncate">{label(r.id)}</span>
              <span className="num shrink-0 text-muted-foreground">
                {r.yes}/{r.n}, <span className="text-foreground">{num(p)}%</span>
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-muted">
              <div className="h-1.5 rounded-full bg-primary/70" style={{ width: `${p}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function LegacyResult({ s, targetLabel }: { s: LegacySurvey; targetLabel: string | null }) {
  return (
    <Panel className="space-y-5">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Pill>Encuesta anterior</Pill>
          <Pill tone="accent">{LEGACY_KIND_LABEL[s.question_kind] ?? s.question_kind}</Pill>
          {targetLabel && <Pill>{targetLabel}</Pill>}
          <span className="num ml-auto text-sm text-muted-foreground">{dateTime(s.created_at)}</span>
        </div>
        <p className="text-lg font-medium">{s.wording}</p>
      </div>

      {s.repeated && (
        <p className="rounded-lg border bg-surface-2 px-3 py-2 text-sm">Ya habías preguntado esto: misma muestra, misma respuesta.</p>
      )}

      {s.gap ? (
        <p className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
          El mercado todavía no tiene ese dato; la organización lo va a investigar.
        </p>
      ) : (
        <>
          <div className="flex items-end gap-4">
            <p className="num font-heading text-5xl">{num(s.share * 100)}%</p>
            <p className="pb-1.5 text-muted-foreground">
              dijo que sí: <span className="num text-foreground">{s.yes}</span> de <span className="num">{s.sample_size}</span> personas
            </p>
          </div>
          {s.question_kind === "hypothetical" && (
            <p className="text-sm text-muted-foreground">Es una pregunta hipotética: este número viene inflado. Comparalo con lo que ya hacen.</p>
          )}
          <div className="grid gap-5 sm:grid-cols-3">
            <Bars title="Por zona" rows={s.by_zone} />
            <Bars title="Por edad" rows={s.by_age} label={(id) => `${id} años`} />
            <Bars title="Por nivel socioeconómico" rows={s.by_nse} label={(id) => NSE_ES[id] ?? id} />
          </div>
        </>
      )}
    </Panel>
  );
}
