"use client";

import { Info } from "lucide-react";
import { useState } from "react";
import { ArchetypeCards } from "@/components/encuestas/archetype-cards";
import { LEGACY_KIND_LABEL, LegacyResult } from "@/components/encuestas/legacy-result";
import { PollBuilder } from "@/components/encuestas/poll-builder";
import { PollResult } from "@/components/encuestas/poll-result";
import { Empty, Failed, Loading, Panel, Section } from "@/components/kit";
import { useApi } from "@/lib/api";
import { dateTime, num } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { Archetypes, Survey, SurveyOptions } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Spec 003 FR-13 (#78): encuestas al mercado. The team writes the question and its options; an LLM
 * only reads the option text, the answers come from persona data (ADR-0001). Surveys from before
 * #78 still render, marked as "anteriores".
 */

export default function Encuestas() {
  const { schedule } = useTeam();
  const closes = schedule?.items.filter((i) => i.kind === "launch_close").length ?? 3;
  const windowLabel = (n: number) => (n > closes ? "Después del último lanzamiento" : `Antes del lanzamiento ${n}`);
  const options = useApi<SurveyOptions>("/surveys/options");
  const history = useApi<Survey[]>("/surveys");
  const archetypes = useApi<Archetypes>("/surveys/archetypes");
  const [shown, setShown] = useState<Survey | null>(null);

  const interestLabel = (id: string) => options.data?.interests.find((i) => i.id === id)?.label_es ?? id;
  const current = shown ?? history.data?.[0] ?? null;
  const topOf = (s: Survey) => (s.legacy ? (s.gap ? null : s.share * 100) : Math.max(0, ...s.options.map((o) => o.pct)));

  return (
    <div className="space-y-10">
      <div className="max-w-3xl">
        <h1 className="text-3xl">Encuestas al mercado</h1>
        <p className="mt-2 text-muted-foreground">
          Escribís una pregunta y tus propias opciones, y las contestan {options.data?.sample_size ?? 100} personas al azar de todo el
          mercado, no solo tu ICP. Mismo equipo y misma encuesta, mismo resultado.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Section title="Nueva encuesta" className="min-w-0">
          <p className="flex items-start gap-2.5 rounded-xl border bg-surface-2 px-4 py-3 text-sm">
            <Info className="mt-0.5 size-4 shrink-0 text-brand" />
            <span>
              <strong className="font-semibold">The Mom Test:</strong> las opciones sobre lo que la gente ya hace salen fieles. Las que
              dicen «lo compraría» salen infladas. Armá de las dos y compará.
            </span>
          </p>
          {options.data ? (
            <PollBuilder
              o={options.data}
              onDone={(s) => {
                setShown(s);
                history.reload();
                options.reload();
              }}
            />
          ) : options.error ? (
            <Failed message={options.error} retry={options.reload} />
          ) : (
            <Loading />
          )}
        </Section>

        <Section title="Resultado" className="min-w-0">
          {current && options.data ? (
            current.legacy ? (
              <LegacyResult s={current} targetLabel={current.target == null ? (current.question_kind === "hypothetical" ? "Tu producto" : null) : interestLabel(current.target)} />
            ) : (
              <PollResult s={current} categories={options.data.categories} />
            )
          ) : history.error ? (
            <Failed message={history.error} retry={history.reload} />
          ) : history.loading || (current && !options.data) ? (
            <Loading />
          ) : (
            <Empty title="Todavía no hiciste encuestas">Armá tu primera pregunta con sus opciones y mirá qué contesta el mercado.</Empty>
          )}
        </Section>
      </div>

      <Section
        title="Quiénes son los grupos"
        description="El mercado de tu vertical tiene grupos fijos y cada persona está en uno solo. Son los mismos para todos los equipos: fijate cuál contesta mejor y si es el que tenés en el ICP."
      >
        {archetypes.data ? (
          archetypes.data.archetypes.length > 0 ? (
            <ArchetypeCards cards={archetypes.data.archetypes} />
          ) : (
            <Empty title="Todavía no tenés vertical">Elegí tu vertical y acá ves los grupos del mercado.</Empty>
          )
        ) : archetypes.error ? (
          <Failed message={archetypes.error} retry={archetypes.reload} />
        ) : (
          <Loading />
        )}
      </Section>

      {history.data && history.data.length > 0 && (
        <Section title="Historial" description="Todas las encuestas del equipo, la más nueva arriba. Tocá una para ver el detalle.">
          <Panel className="divide-y p-0">
            {history.data.map((s) => {
              const on = current?.id === s.id;
              const top = topOf(s);
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setShown(s)}
                  aria-current={on ? "true" : undefined}
                  className={cn("flex w-full items-start gap-4 px-5 py-3 text-left transition-colors hover:bg-white/[0.03]", on && "bg-surface-2")}
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate">{s.wording}</p>
                    <p className="text-sm text-muted-foreground">
                      {s.legacy ? `Anterior, ${LEGACY_KIND_LABEL[s.question_kind] ?? s.question_kind}` : `${s.options.length} opciones`}, {windowLabel(s.launch_window)},{" "}
                      {dateTime(s.created_at)}
                    </p>
                  </div>
                  <p className={cn("num shrink-0 font-medium", top == null && "text-warning")}>{top == null ? "Sin dato" : `${num(top)}%`}</p>
                </button>
              );
            })}
          </Panel>
        </Section>
      )}
    </div>
  );
}
