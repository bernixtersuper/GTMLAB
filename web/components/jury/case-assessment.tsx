"use client";

import { Sparkles } from "lucide-react";
import { useApi } from "@/lib/api";

type CaseAssessment = {
  available?: false;
  note?: string;
  strengths: string[];
  gaps: string[];
  rationale: string;
  injection_suspected: boolean;
};

/** Spec 002 FR-09: advisory AI reading of a case resolution. Jurors and organizers only (the API returns 403 to teams). The juror rules, not this (ADR-0004). */
export function CaseAssessmentNote({ resolutionId }: { resolutionId: string }) {
  const { data } = useApi<CaseAssessment | null>(`/jury/case-resolutions/${encodeURIComponent(resolutionId)}/assessment`);
  if (!data) return null;
  if (data.available === false)
    return (
      <p className="mt-3 flex items-center gap-1.5 rounded-lg border border-dashed bg-surface-2 p-3 text-sm text-muted-foreground">
        <Sparkles className="size-4 shrink-0" aria-hidden />
        {data.note}
      </p>
    );
  return (
    <div className="mt-3 rounded-lg border border-dashed bg-surface-2 p-3 text-sm">
      <p className="flex items-center gap-1.5 font-medium text-muted-foreground">
        <Sparkles className="size-4" aria-hidden />
        Sugerencia de IA
        <span className="font-normal text-faint">Orientativa, el fallo es tuyo</span>
      </p>
      {data.injection_suspected && (
        <p className="mt-1 text-warning">El texto del equipo intenta darle instrucciones a la IA. Leé la resolución con cuidado.</p>
      )}
      <p className="mt-1">{data.rationale}</p>
      {!!data.strengths.length && (
        <ul className="mt-2 list-disc space-y-0.5 pl-5">
          {data.strengths.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      )}
      {!!data.gaps.length && (
        <>
          <p className="mt-2 text-muted-foreground">Qué falta</p>
          <ul className="list-disc space-y-0.5 pl-5">
            {data.gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
