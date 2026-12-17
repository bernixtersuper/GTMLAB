"use client";

import { Check, ChevronDown, CircleAlert, LoaderCircle, Lock, NotebookPen } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Failed } from "@/components/kit";
import { Textarea } from "@/components/ui/textarea";
import { num } from "@/lib/format";
import {
  SCORES,
  scoredCount,
  weightedTotal,
  type MyScore,
  type MyScores,
  type Rubric,
  type RubricCriterion,
} from "@/lib/jury";
import { isFilled, keyScore } from "@/lib/score-scale";
import { cn } from "@/lib/utils";

/** Notes save this long after the juror stops typing; scores save on click. */
const NOTE_DEBOUNCE_MS = 700;

type Save =
  | { state: "saving" }
  | { state: "saved" }
  | { state: "error"; message: string; score: number; note: string | null };

export type SaveScore = (criterion: string, score: number, note: string | null) => Promise<MyScore>;

const cleanNote = (s: string) => (s.trim() ? s : null);

function SaveStatus({ save, needsScore, onRetry }: { save: Save | undefined; needsScore: boolean; onRetry: () => void }) {
  if (needsScore) return <span className="text-sm text-warning">Elegí un puntaje para guardar la nota</span>;
  if (!save) return null;
  if (save.state === "saving")
    return (
      <span className="flex items-center gap-1 text-sm text-muted-foreground">
        <LoaderCircle className="size-3.5 animate-spin" /> Guardando…
      </span>
    );
  if (save.state === "saved")
    return (
      <span className="flex items-center gap-1 text-sm text-success">
        <Check className="size-3.5" /> Guardado
      </span>
    );
  return (
    <span className="flex items-center gap-1.5 text-sm text-danger" title={save.message}>
      <CircleAlert className="size-3.5" /> No se guardó
      <button onClick={onRetry} className="font-medium underline underline-offset-4">
        Reintentar
      </button>
    </span>
  );
}

function CriterionRow({
  index,
  criterion,
  value,
  note,
  locked,
  save,
  onScore,
  onNote,
  onNoteBlur,
  onRetry,
  footer,
  active,
}: {
  index: number;
  criterion: RubricCriterion;
  value: MyScore | undefined;
  note: string;
  locked: boolean;
  save: Save | undefined;
  onScore: (score: number) => void;
  onNote: (note: string) => void;
  onNoteBlur: () => void;
  onRetry: () => void;
  footer?: React.ReactNode;
  active: boolean;
}) {
  const [preview, setPreview] = useState<number | null>(null);
  const [anchorsOpen, setAnchorsOpen] = useState(false);
  const [noteOpen, setNoteOpen] = useState(false);
  const shown = preview ?? value?.score ?? null;
  const anchor = shown != null ? criterion.anchors[String(shown)] : null;
  const showNote = noteOpen || !!note;
  const needsScore = !value && !!note.trim() && !locked;
  const labelId = `crit-${criterion.id}`;

  return (
    <li className={cn("rounded-xl border bg-surface p-3.5 transition-colors", active && "border-ring")} data-criterion={criterion.id}>
      <div className="flex items-start justify-between gap-2">
        <p id={labelId} className="min-w-0 font-medium">
          <span className="num mr-1.5 text-faint">{index + 1}.</span>
          {criterion.title_es}
        </p>
        <span className="shrink-0 pt-0.5">
          <SaveStatus save={save} needsScore={needsScore} onRetry={onRetry} />
        </span>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">{criterion.question_es}</p>

      <div
        role="radiogroup"
        aria-labelledby={labelId}
        className="mt-3 grid grid-cols-5 gap-1.5"
        onPointerLeave={() => setPreview(null)}
        onKeyDown={(e) => {
          const next = keyScore(e.key, preview ?? value?.score);
          if (next == null) return;
          e.preventDefault();
          if (locked) return;
          if (next !== value?.score) onScore(next);
          setPreview(next);
          e.currentTarget.querySelector<HTMLElement>(`[data-score="${next}"]`)?.focus();
        }}
      >
        {SCORES.map((n) => {
          const on = value?.score === n;
          // Range fill: every step up to the shown one (hover preview, else the saved score)
          const filled = isFilled(n, shown);
          const stop = value?.score ?? 1; // only one step is in the tab order (roving tabindex)
          return (
            <button
              key={n}
              type="button"
              role="radio"
              data-score={n}
              data-filled={filled || undefined}
              aria-checked={on}
              aria-disabled={locked || undefined}
              tabIndex={n === stop ? 0 : -1}
              aria-label={`${n}: ${criterion.anchors[String(n)] ?? ""}`}
              title={criterion.anchors[String(n)]}
              onPointerEnter={(e) => e.pointerType === "mouse" && !locked && setPreview(n)}
              onFocus={() => setPreview(n)}
              onBlur={() => setPreview(null)}
              onClick={() => !locked && !on && onScore(n)}
              className={cn(
                "num h-10 rounded-lg border text-base font-semibold transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                filled ? "border-section/60 bg-section/20 text-section" : "bg-background/40 text-muted-foreground",
                on && "border-section bg-section text-background",
                locked && "cursor-default",
                locked && !filled && "opacity-60",
                !locked && !filled && "hover:bg-muted hover:text-foreground",
              )}
            >
              {n}
            </button>
          );
        })}
      </div>
      <p className={cn("mt-2 min-h-10 text-sm", anchor ? "text-foreground/90" : "text-faint")} aria-live="polite">
        {anchor ? (
          <>
            <span className="num mr-1.5 text-muted-foreground">{shown}</span>
            {anchor}
          </>
        ) : (
          "Pasá el mouse por un número o abrí las anclas para ver qué significa."
        )}
      </p>

      {anchorsOpen && (
        <ol className="mt-1 space-y-0.5 rounded-lg border bg-background/40 p-1.5">
          {SCORES.map((n) => (
            <li key={n}>
              <button
                type="button"
                aria-disabled={locked || undefined}
                onClick={() => !locked && value?.score !== n && onScore(n)}
                className={cn(
                  "flex w-full gap-2 rounded-md px-2 py-1.5 text-left text-sm",
                  value?.score === n ? "bg-section/10 text-section" : "text-muted-foreground",
                  !locked && "hover:bg-muted hover:text-foreground",
                  locked && "cursor-default",
                )}
              >
                <span className="num w-3 shrink-0 font-semibold">{n}</span>
                <span>{criterion.anchors[String(n)]}</span>
              </button>
            </li>
          ))}
        </ol>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
        <button
          type="button"
          onClick={() => setAnchorsOpen((o) => !o)}
          aria-expanded={anchorsOpen}
          className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ChevronDown className={cn("size-3.5 transition-transform", anchorsOpen && "rotate-180")} />
          {anchorsOpen ? "Ocultar anclas" : "Ver anclas"}
        </button>
        {!showNote && !locked && (
          <button
            type="button"
            onClick={() => setNoteOpen(true)}
            className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
          >
            <NotebookPen className="size-3.5" /> Agregar nota
          </button>
        )}
        {footer}
      </div>

      {showNote && (
        <Textarea
          value={note}
          onChange={(e) => onNote(e.target.value)}
          onBlur={onNoteBlur}
          readOnly={locked}
          autoFocus={noteOpen && !note}
          maxLength={2000}
          placeholder="Nota para vos (opcional)"
          aria-label={`Nota sobre ${criterion.title_es}`}
          className="mt-2 min-h-14 text-sm md:text-sm"
        />
      )}
    </li>
  );
}

/**
 * The juror's rubric sheet for one team (spec 003 FR-02, NFR-01): six criteria, 1–5 chips with
 * anchors, optional note, autosave. Mount it with `key={team.id}` so drafts never leak across teams.
 */
export function ScoreSheet({
  rubric,
  rubricError,
  onRetryRubric,
  sheet,
  sheetError,
  onRetrySheet,
  canScore,
  closed,
  onSave,
  criterionFooter,
  active,
}: {
  rubric: Rubric | null;
  rubricError: string | null;
  onRetryRubric: () => void;
  sheet: MyScores | undefined;
  sheetError: string | null;
  onRetrySheet: () => void;
  canScore: boolean;
  closed: boolean;
  onSave: SaveScore;
  criterionFooter?: (c: RubricCriterion) => React.ReactNode;
  /** Criterion whose evidence is open, outlined so the juror keeps their place. */
  active?: string | null;
}) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saves, setSaves] = useState<Record<string, Save>>({});
  const pending = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const latest = useRef({ sheet, drafts, onSave });
  useEffect(() => {
    latest.current = { sheet, drafts, onSave };
  });

  const locked = closed || !canScore || !sheet;
  const noteOf = (id: string) => drafts[id] ?? sheet?.[id]?.note ?? "";

  const write = useCallback((criterion: string, score: number, note: string | null) => {
    setSaves((s) => ({ ...s, [criterion]: { state: "saving" } }));
    latest.current.onSave(criterion, score, note).then(
      () => setSaves((s) => ({ ...s, [criterion]: { state: "saved" } })),
      (e: unknown) =>
        setSaves((s) => ({
          ...s,
          [criterion]: { state: "error", message: e instanceof Error ? e.message : "No se guardó.", score, note },
        })),
    );
  }, []);

  const cancelNote = (criterion: string) => {
    const t = pending.current.get(criterion);
    if (t) clearTimeout(t);
    pending.current.delete(criterion);
  };

  const flushNote = useCallback(
    (criterion: string) => {
      const t = pending.current.get(criterion);
      if (!t) return;
      clearTimeout(t);
      pending.current.delete(criterion);
      const { sheet, drafts } = latest.current;
      const score = sheet?.[criterion]?.score;
      const note = drafts[criterion];
      if (score != null && note != null) write(criterion, score, cleanNote(note));
    },
    [write],
  );

  // Switching team or tab unmounts the sheet: save a note still waiting on its debounce
  useEffect(() => {
    const timers = pending.current;
    return () => {
      for (const criterion of [...timers.keys()]) flushNote(criterion);
    };
  }, [flushNote]);

  if (rubricError) return <Failed message={rubricError} retry={onRetryRubric} />;
  if (!rubric)
    return (
      <div className="space-y-2.5" aria-busy="true">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="h-36 animate-pulse rounded-xl bg-surface-2" />
        ))}
      </div>
    );

  const count = scoredCount(rubric, sheet);
  const { total, max } = weightedTotal(rubric, sheet);
  const complete = count === rubric.criteria.length;

  return (
    <div className="space-y-3">
      {closed ? (
        <div className="flex gap-2.5 rounded-xl border border-warning/30 bg-warning-soft px-3.5 py-3">
          <Lock className="mt-0.5 size-4 shrink-0 text-warning" />
          <div>
            <p className="font-medium text-warning">Puntaje cerrado</p>
            <p className="text-sm text-muted-foreground">
              La organización cerró la puntuación. Podés ver lo que pusiste, pero ya no cambiarlo.
            </p>
          </div>
        </div>
      ) : (
        !canScore && (
          <p className="rounded-xl border border-dashed px-3.5 py-3 text-sm text-muted-foreground">
            Solo los jurados puntúan. Acá ves la rúbrica con sus anclas.
          </p>
        )
      )}

      {canScore && (
        <p className="px-1 text-sm text-faint">
          {complete
            ? "Tu planilla cuenta para el tablero. Podés cambiar un puntaje hasta que cierre la puntuación."
            : "Tu planilla cuenta para el tablero cuando completes todos los criterios. Se guarda sola."}
        </p>
      )}

      {sheetError && <Failed message={sheetError} retry={onRetrySheet} />}

      <ol className="space-y-2.5">
        {rubric.criteria.map((c, i) => (
          <CriterionRow
            key={c.id}
            index={i}
            criterion={c}
            value={sheet?.[c.id]}
            note={noteOf(c.id)}
            locked={locked}
            save={saves[c.id]}
            onScore={(score) => {
              cancelNote(c.id);
              write(c.id, score, cleanNote(noteOf(c.id)));
            }}
            onNote={(note) => {
              setDrafts((d) => ({ ...d, [c.id]: note }));
              cancelNote(c.id);
              if (sheet?.[c.id] == null) return; // no score yet: the note goes with the first one
              pending.current.set(
                c.id,
                setTimeout(() => flushNote(c.id), NOTE_DEBOUNCE_MS),
              );
            }}
            onNoteBlur={() => flushNote(c.id)}
            onRetry={() => {
              const s = saves[c.id];
              if (s?.state === "error") write(c.id, s.score, s.note);
            }}
            footer={criterionFooter?.(c)}
            active={active === c.id}
          />
        ))}
      </ol>

      <p className="px-1 text-sm text-faint">
        El puntaje final lo ponés vos. La tracción del lab y la IA son evidencia y sugerencia. Los logros y los posteos del equipo son color, no puntaje: no entran en la rúbrica.
      </p>

      {canScore && (
        <section
          className="sticky -bottom-5 z-10 -mx-5 -mb-5 border-t bg-surface px-5 py-3 shadow-[0_-8px_16px_-12px_rgba(0,0,0,0.6)]"
          aria-label="Tu total"
        >
          <div className="flex items-baseline gap-2">
            <span className="text-sm font-medium text-muted-foreground">Total</span>
            <span className="num font-heading text-2xl font-semibold text-section" aria-live="polite">
              {num(total)}
            </span>
            <span className="num text-muted-foreground">/ {num(max)}</span>
            <span className="ml-auto text-sm text-muted-foreground">
              {complete ? (
                <span className="flex items-center gap-1 text-success">
                  <Check className="size-3.5" /> Completo
                </span>
              ) : (
                `${count} de ${rubric.criteria.length} criterios`
              )}
            </span>
          </div>
          <div className="mt-2 h-1 overflow-hidden rounded-full bg-muted">
            <div
              className="h-full bg-section transition-[width]"
              style={{ width: `${(count / Math.max(1, rubric.criteria.length)) * 100}%` }}
            />
          </div>
        </section>
      )}
    </div>
  );
}
