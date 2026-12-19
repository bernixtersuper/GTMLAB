"use client";

import { Info, RotateCcw } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ArchetypeCards } from "@/components/encuestas/archetype-cards";
import { LEGACY_KIND_LABEL, LegacyResult } from "@/components/encuestas/legacy-result";
import { PollBuilder } from "@/components/encuestas/poll-builder";
import { PollResult } from "@/components/encuestas/poll-result";
import { Empty, Failed, Loading, Panel, Section } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { ApiError, post, useApi } from "@/lib/api";
import { dateTime, num } from "@/lib/format";
import { isRecalculable, isReplaced, needsRedo, redoBody } from "@/lib/survey-redo";
import { useTeam } from "@/lib/team";
import type { Archetypes, Survey, SurveyOptions } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Spec 003 FR-13 (#78): encuestas al mercado. The team writes the question and its options; an LLM
 * only reads the option text, the answers come from persona data (ADR-0001). Surveys from before
 * #78 still render, marked as "anteriores".
 */

const TABS = [
  { id: "armar", label: "Armar" },
  { id: "resultados", label: "Resultados" },
] as const;
type TabId = (typeof TABS)[number]["id"];

function Encuestas() {
  const { schedule } = useTeam();
  const router = useRouter();
  const params = useSearchParams();
  const tab: TabId = params.get("tab") === "resultados" ? "resultados" : "armar";
  const picked = Number(params.get("id")) || null;
  const closes = schedule?.items.filter((i) => i.kind === "launch_close").length ?? 3;
  const windowLabel = (n: number) => (n > closes ? "Después del último lanzamiento" : `Antes del lanzamiento ${n}`);
  const options = useApi<SurveyOptions>("/surveys/options");
  const history = useApi<Survey[]>("/surveys");
  const archetypes = useApi<Archetypes>("/surveys/archetypes");
  const [fresh, setFresh] = useState<Survey | null>(null);
  const [redoing, setRedoing] = useState(false);
  const [redoError, setRedoError] = useState<string | null>(null);

  // Deep links: /equipo/encuestas?tab=resultados&id=12
  const go = (t: TabId, id?: number | null) => {
    const q = new URLSearchParams();
    if (t !== "armar") q.set("tab", t);
    if (id) q.set("id", String(id));
    router.replace(`/equipo/encuestas${q.size ? `?${q}` : ""}`, { scroll: false });
  };

  const interestLabel = (id: string) => options.data?.interests.find((i) => i.id === id)?.label_es ?? id;
  const all = history.data ?? [];
  // a survey a fix changed and that was already recalculated: the recalculated one replaces it
  const list = all.filter((s) => !(isRecalculable(s) && isReplaced(s, all)));
  const current = (picked != null ? list.find((s) => s.id === picked) : null) ?? (fresh && list.some((s) => s.id === fresh.id) ? fresh : null) ?? list[0] ?? null;
  const done = (s: Survey) => {
    setFresh(s);
    history.reload();
    options.reload();
    go("resultados", s.id);
  };
  async function redo(s: Survey) {
    setRedoing(true);
    setRedoError(null);
    try {
      done(await post<Survey>("/surveys", redoBody(s)));
    } catch (err) {
      setRedoError(err instanceof ApiError || err instanceof Error ? err.message : "No pudimos recalcular la encuesta.");
    } finally {
      setRedoing(false);
    }
  }
  const topOf = (s: Survey) => (s.legacy ? (s.gap ? null : s.share * 100) : Math.max(0, ...s.options.map((o) => o.pct)));

  return (
    <div className="space-y-8">
      <div className="max-w-3xl">
        <h1 className="text-3xl">Encuestas al mercado</h1>
        <p className="mt-2 text-muted-foreground">
          Escribís una pregunta y tus propias opciones, y las contestan {options.data?.sample_size ?? 100} personas al azar de todo el
          mercado, no solo tu ICP. Mismo equipo y misma encuesta, mismo resultado.
        </p>
      </div>

      <div role="tablist" aria-label="Encuestas" className="flex gap-2 border-b">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            onClick={() => go(t.id, t.id === "resultados" ? current?.id : null)}
            className={cn(
              "-mb-px h-11 border-b-2 px-4 font-medium transition-colors",
              tab === t.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
            {t.id === "resultados" && list.length > 0 && <span className="num ml-2 text-sm text-muted-foreground">{list.length}</span>}
          </button>
        ))}
      </div>

      {tab === "armar" ? (
        <div role="tabpanel" id="panel-armar" aria-labelledby="tab-armar" className="max-w-2xl space-y-4">
          <p className="flex items-start gap-2.5 rounded-xl border bg-surface-2 px-4 py-3 text-sm">
            <Info className="mt-0.5 size-4 shrink-0 text-brand" />
            <span>
              <strong className="font-semibold">The Mom Test:</strong> las opciones sobre lo que la gente ya hace salen fieles. Las que
              dicen «lo compraría» salen infladas. Armá de las dos y compará.
            </span>
          </p>
          {options.data ? (
            <PollBuilder o={options.data} onDone={done} />
          ) : options.error ? (
            <Failed message={options.error} retry={options.reload} />
          ) : (
            <Loading />
          )}
        </div>
      ) : (
        <div role="tabpanel" id="panel-resultados" aria-labelledby="tab-resultados" className="space-y-10">
          {history.error ? (
            <Failed message={history.error} retry={history.reload} />
          ) : history.loading && !history.data ? (
            <Loading />
          ) : list.length === 0 ? (
            <Empty title="Todavía no hiciste encuestas">
              Armá tu primera pregunta con sus opciones y mirá qué contesta el mercado.
              <div className="mt-3">
                <Button onClick={() => go("armar")}>Armar una encuesta</Button>
              </div>
            </Empty>
          ) : (
            <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2.2fr)]">
              <Section title="Tus encuestas" className="min-w-0">
                <Panel className="divide-y p-0">
                  {list.map((s) => {
                    const on = current?.id === s.id;
                    const top = topOf(s);
                    return (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => go("resultados", s.id)}
                        aria-current={on ? "true" : undefined}
                        className={cn("flex w-full items-start gap-4 px-5 py-3 text-left transition-colors hover:bg-white/[0.03]", on && "bg-surface-2")}
                      >
                        <div className="min-w-0 flex-1">
                          <p className="line-clamp-2">{s.wording}</p>
                          <p className="text-sm text-muted-foreground">
                            {s.legacy ? `Anterior, ${LEGACY_KIND_LABEL[s.question_kind] ?? s.question_kind}` : `${s.options.length} opciones`}, {windowLabel(s.launch_window)},{" "}
                            {dateTime(s.created_at)}
                          </p>
                        </div>
                        {needsRedo(s, all) ? (
                          <p className="shrink-0 text-sm font-medium text-warning">Para recalcular</p>
                        ) : (
                          <p className={cn("num shrink-0 font-medium", top == null && "text-warning")} title="Porcentaje de la opción más elegida">
                            {top == null ? "Sin dato" : `${num(top)}%`}
                          </p>
                        )}
                      </button>
                    );
                  })}
                </Panel>
              </Section>

              <Section title="Resultado" className="min-w-0">
                {current && needsRedo(current, all) && (
                  <div role="status" className="mb-4 space-y-3 rounded-xl border border-warning/30 bg-warning-soft px-4 py-3 text-sm">
                    <p>
                      <strong className="font-semibold">Esta encuesta salió con un error nuestro.</strong> Algunas opciones quedaron mal
                      calculadas (porcentajes repetidos o en 0%) y ya lo corregimos. Recalculala: es la misma encuesta, no usa tu cupo y
                      no cuesta nada.
                    </p>
                    <Button size="sm" onClick={() => redo(current)} disabled={redoing}>
                      <RotateCcw className="size-4" />
                      {redoing ? "Recalculando…" : "Recalcular encuesta"}
                    </Button>
                    {redoError && (
                      <p className="text-danger" role="alert">
                        {redoError}
                      </p>
                    )}
                  </div>
                )}
                {current && options.data ? (
                  current.legacy ? (
                    <LegacyResult s={current} targetLabel={current.target == null ? (current.question_kind === "hypothetical" ? "Tu producto" : null) : interestLabel(current.target)} />
                  ) : (
                    <PollResult s={current.id === fresh?.id ? { ...current, repeated: fresh.repeated } : current} categories={options.data.categories} />
                  )
                ) : (
                  <Loading />
                )}
              </Section>
            </div>
          )}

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
        </div>
      )}
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Encuestas />
    </Suspense>
  );
}
