"use client";

import {
  Briefcase,
  ClipboardList,
  FileText,
  GitBranch,
  ListChecks,
  Mic,
  RefreshCw,
  Rocket,
  Send,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import { Failed } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { dateTime } from "@/lib/format";
import { evidenceTarget, useResource, type EvidenceItem, type EvidenceRef, type RubricCriterion } from "@/lib/jury";
import { cn } from "@/lib/utils";

export type EvidenceJump = { team: string; highlight: string };

const TYPE: Record<string, { label: string; icon: LucideIcon }> = {
  decision: { label: "Decisión", icon: GitBranch },
  case_resolution: { label: "Caso resuelto", icon: Briefcase },
  case: { label: "Caso", icon: Briefcase },
  launch: { label: "Lanzamiento", icon: Rocket },
  cash: { label: "Caja", icon: Wallet },
  form: { label: "Formulario", icon: ClipboardList },
  survey: { label: "Encuesta", icon: ListChecks },
  submission: { label: "Entrega", icon: Send },
};
const typeOf = (t: string) => TYPE[t] ?? { label: "Registro", icon: FileText };

export const PITCH_ONLY_ES = "Se juzga en el pitch: no hay evidencia en la plataforma.";

function RefChip({ r, onJump }: { r: EvidenceRef; onJump: (t: EvidenceJump) => void }) {
  const target = evidenceTarget(r.link);
  const Icon = typeOf(r.type).icon;
  const body = (
    <>
      <Icon className="size-3.5 shrink-0" aria-hidden />
      <span className="truncate">{r.title_es}</span>
    </>
  );
  const cls = "inline-flex h-7 max-w-full items-center gap-1.5 rounded-full border px-2.5 text-sm";
  if (!target) return <span className={cn(cls, "text-muted-foreground")}>{body}</span>;
  return (
    <button
      type="button"
      onClick={() => onJump(target)}
      title="Ver en la línea de tiempo"
      className={cn(cls, "bg-surface-2 text-foreground transition-colors hover:border-ring")}
    >
      {body}
    </button>
  );
}

function Item({ item, onJump }: { item: EvidenceItem; onJump: (t: EvidenceJump) => void }) {
  const { label, icon: Icon } = typeOf(item.type);
  const target = evidenceTarget(item.link);
  return (
    <li className="relative pb-4 pl-9 last:pb-0">
      <span className="absolute top-0 left-0 flex size-7 items-center justify-center rounded-full border bg-surface text-muted-foreground">
        <Icon className="size-3.5" aria-hidden />
      </span>
      <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-faint">
        <span>{label}</span>
        <time dateTime={item.at} className="num">
          {dateTime(item.at)}
        </time>
      </p>
      <p className="mt-0.5 font-medium">{item.title_es}</p>
      {item.summary_es && <p className="mt-1 text-sm whitespace-pre-line text-muted-foreground">{item.summary_es}</p>}
      {item.refs.length > 0 && (
        <div className="mt-2">
          <p className="mb-1 text-sm text-faint">Citó</p>
          <div className="flex flex-wrap gap-1.5">
            {item.refs.map((r) => (
              <RefChip key={`${r.type}:${r.id}`} r={r} onJump={onJump} />
            ))}
          </div>
        </div>
      )}
      {target && (
        <button
          type="button"
          onClick={() => onJump(target)}
          className="mt-2 text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          Ver en la línea de tiempo
        </button>
      )}
    </li>
  );
}

function EvidenceList({
  teamId,
  criterion,
  onJump,
}: {
  teamId: string;
  criterion: RubricCriterion;
  onJump: (t: EvidenceJump) => void;
}) {
  const r = useResource<EvidenceItem[]>(
    `/jury/teams/${encodeURIComponent(teamId)}/evidence?criterion=${encodeURIComponent(criterion.id)}`,
  );
  if (r.error) return <Failed message={r.error.message} retry={r.reload} />;
  if (!r.data)
    return (
      <div className="space-y-3" aria-busy="true">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="h-16 animate-pulse rounded-lg bg-surface-2" />
        ))}
      </div>
    );
  if (!r.data.length)
    return (
      <p className="rounded-xl border border-dashed px-4 py-4 text-sm text-muted-foreground">
        El equipo todavía no registró nada en la plataforma para este criterio.
      </p>
    );
  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-faint">
          <span className="num">{r.data.length}</span> {r.data.length === 1 ? "registro" : "registros"}, del más viejo al más
          nuevo
        </p>
        <Button variant="ghost" size="icon-sm" onClick={r.reload} aria-label="Actualizar la evidencia">
          <RefreshCw />
        </Button>
      </div>
      <ol className="relative before:absolute before:top-2 before:bottom-2 before:left-3.5 before:w-px before:bg-border">
        {r.data.map((item) => (
          <Item key={`${item.type}:${item.id}`} item={item} onJump={onJump} />
        ))}
      </ol>
    </>
  );
}

/**
 * The platform data a criterion is judged from, per team (spec 003 FR-03, BR-04). Docked next to
 * the score panel (wide screens) it opens on the left without a modal, so the juror can read and
 * score at the same time; on narrower screens it stacks over the panel as a regular sheet.
 */
export function EvidenceDrawer({
  teamId,
  teamName,
  criterion,
  docked,
  onClose,
  onJump,
}: {
  teamId: string;
  teamName: string;
  criterion: RubricCriterion | null;
  docked: boolean;
  onClose: () => void;
  onJump: (t: EvidenceJump) => void;
}) {
  return (
    <Sheet open={criterion != null} onOpenChange={(o) => !o && onClose()} modal={!docked}>
      <SheetContent
        side="left"
        className="w-full gap-0 p-0 sm:max-w-md"
        onInteractOutside={docked ? (e) => e.preventDefault() : undefined}
        onOpenAutoFocus={docked ? (e) => e.preventDefault() : undefined}
      >
        {criterion && (
          <>
            <SheetHeader className="border-b pr-12">
              <SheetTitle className="text-lg font-semibold">{criterion.title_es}</SheetTitle>
              <SheetDescription>{teamName}: {criterion.question_es}</SheetDescription>
              <p className="text-sm text-faint">Evidencia del lab para que juzgues vos, no es el puntaje.</p>
            </SheetHeader>
            <div className="min-h-0 flex-1 overflow-y-auto p-4">
              {criterion.evidence.length ? (
                <EvidenceList key={`${teamId}:${criterion.id}`} teamId={teamId} criterion={criterion} onJump={onJump} />
              ) : (
                <p className="flex items-start gap-2 rounded-xl border border-dashed px-4 py-4 text-muted-foreground">
                  <Mic className="mt-0.5 size-4 shrink-0" aria-hidden />
                  {PITCH_ONLY_ES}
                </p>
              )}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
