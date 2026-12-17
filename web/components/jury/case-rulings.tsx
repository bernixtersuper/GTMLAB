"use client";

import { Check, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, getSession, post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Case, CaseRuling } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CaseAssessmentNote } from "./case-assessment";

const VERDICTS: { id: CaseRuling["verdict"]; label: string; tone: string }[] = [
  { id: "approved", label: "Aprobada", tone: "text-success" },
  { id: "needs_work", label: "Hay que mejorarla", tone: "text-warning" },
  { id: "rejected", label: "Rechazada", tone: "text-danger" },
];

const verdictOf = (id: CaseRuling["verdict"]) => VERDICTS.find((v) => v.id === id) ?? VERDICTS[0];

/** Spec 002 FR-10: a juror rules on the resolution a team gave to a case. Append-only: a new ruling never edits the old ones. */
function RulingForm({ resolutionId, onRuled }: { resolutionId: string; onRuled: () => void }) {
  const [verdict, setVerdict] = useState<CaseRuling["verdict"] | null>(null);
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState(false);

  async function save() {
    if (!verdict) return;
    setSaving(true);
    try {
      await post(`/jury/case-resolutions/${encodeURIComponent(resolutionId)}/ruling`, {
        verdict,
        comment: comment.trim() || null,
      });
      toast.success("Guardamos tu fallo.");
      setVerdict(null);
      setComment("");
      onRuled();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "No pudimos guardar el fallo.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-3 space-y-2 border-t pt-3">
      <div role="radiogroup" aria-label="Fallo sobre la resolución" className="grid grid-cols-3 gap-1.5">
        {VERDICTS.map((v) => (
          <button
            key={v.id}
            type="button"
            role="radio"
            aria-checked={verdict === v.id}
            onClick={() => setVerdict(v.id)}
            className={cn(
              "min-h-11 rounded-lg border px-2 py-1.5 text-sm font-medium transition-colors",
              verdict === v.id ? cn("border-foreground bg-surface-2", v.tone) : "text-muted-foreground hover:bg-surface-2",
            )}
          >
            {v.label}
          </button>
        ))}
      </div>
      <Textarea
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        maxLength={2000}
        placeholder="Comentario para el equipo (opcional)"
        aria-label="Comentario del fallo"
        className="min-h-20"
      />
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-faint">El equipo lo ve cuando termina el evento.</p>
        <Button size="sm" disabled={!verdict || saving} onClick={save}>
          {saving ? <LoaderCircle className="animate-spin" /> : <Check />}
          Guardar fallo
        </Button>
      </div>
    </div>
  );
}

export function CaseRulings({
  cases,
  loading,
  onRuled,
}: {
  cases: Case[] | undefined;
  loading: boolean;
  onRuled: () => void;
}) {
  const role = getSession()?.role;
  const canRule = role === "juror" || role === "organizer";
  const resolved = (cases ?? []).filter((c) => c.resolution);

  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between">
        <p className="text-sm font-medium text-muted-foreground">Casos resueltos</p>
        {!loading && <span className="num text-sm text-faint">{resolved.length}</span>}
      </div>
      {loading ? (
        <div className="h-16 animate-pulse rounded-xl bg-surface-2" aria-busy="true" />
      ) : !resolved.length ? (
        <p className="text-sm text-muted-foreground">Todavía no resolvió ningún caso.</p>
      ) : (
        <ul className="space-y-3">
          {resolved.map((c) => {
            const r = c.resolution!;
            return (
              <li key={c.id} className="rounded-xl border bg-surface p-3">
                <p className="font-medium">{c.title}</p>
                <p className="mt-1 text-sm">
                  <span className="text-muted-foreground">Eligió: </span>
                  {r.chosen}
                  {r.late && <span className="ml-2 text-warning">Fuera de término</span>}
                </p>
                <p className="mt-1 line-clamp-4 text-sm text-muted-foreground">{r.rationale}</p>
                {!!r.rulings?.length && (
                  <ul className="mt-3 space-y-2 border-t pt-3">
                    {r.rulings.map((x) => (
                      <li key={x.id} className="text-sm">
                        <p className="flex flex-wrap items-baseline gap-x-2">
                          <span className={cn("font-medium", verdictOf(x.verdict).tone)}>{verdictOf(x.verdict).label}</span>
                          <span className="text-faint">
                            {x.juror_id ? `${x.juror_id}, ` : ""}
                            {dateTime(x.created_at)}
                          </span>
                        </p>
                        {x.comment && <p className="mt-0.5 text-muted-foreground">{x.comment}</p>}
                      </li>
                    ))}
                  </ul>
                )}
                {canRule && <CaseAssessmentNote resolutionId={r.id} />}
                {canRule && <RulingForm resolutionId={r.id} onRuled={onRuled} />}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
