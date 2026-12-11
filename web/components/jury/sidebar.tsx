"use client";

import { Award, Check, LogOut, PanelLeftClose, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { branchTitle, type AchievementBranch, type JuryTeam, type Vertical } from "@/lib/jury";
import { cn } from "@/lib/utils";

export function VerticalChip({ vertical, className }: { vertical: Vertical | null | undefined; className?: string }) {
  if (!vertical) return null;
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground", className)}>
      <span className="size-2 shrink-0 rounded-full" style={{ background: vertical.accent }} aria-hidden />
      <span className="truncate">{vertical.name_es}</span>
    </span>
  );
}

function ScoreProgress({ done, total }: { done: number; total: number }) {
  const label = done === total ? "Puntaje completo" : `Puntuaste ${done} de ${total} criterios`;
  if (done === total)
    return (
      <span className="flex items-center gap-1 px-1.5 text-sm text-success" title={label}>
        <Check className="size-3.5" aria-hidden />
        <span className="sr-only">{label}</span>
        <span className="num" aria-hidden>
          {done}/{total}
        </span>
      </span>
    );
  return (
    <span className={cn("num px-1.5 text-sm", done ? "text-warning" : "text-faint")} title={label} aria-label={label}>
      {done}/{total}
    </span>
  );
}

export function JurySidebar({
  name,
  teams,
  teamsError,
  verticals,
  branches,
  selected,
  streaming,
  progress,
  criteriaCount,
  onSelect,
  onCollapse,
  onLogout,
}: {
  name: string;
  teams: JuryTeam[] | null;
  teamsError: string | null;
  verticals: Record<string, Vertical>;
  branches: AchievementBranch[] | null;
  selected: string | null;
  streaming: Record<string, boolean>;
  /** Criteria the juror scored per team (spec 003 FR-02); null when not scoring or not loaded. */
  progress: Record<string, number> | null;
  criteriaCount: number;
  onSelect: (id: string) => void;
  onCollapse?: () => void;
  onLogout: () => void;
}) {
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!teams) return [];
    if (!needle) return teams;
    return teams.filter((t) => {
      const v = t.vertical_id ? verticals[t.vertical_id]?.name_es : "";
      return [t.name, t.id, v].some((x) => x?.toLowerCase().includes(needle));
    });
  }, [q, teams, verticals]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-surface">
      <div className="flex h-14 shrink-0 items-center gap-2 px-4">
        <div className="min-w-0 flex-1 leading-tight">
          <p className="flex items-center gap-2">
            <span className="num text-sm font-semibold tracking-widest text-brand">GTM LAB</span>
            <span className="font-heading font-semibold">Jurado</span>
          </p>
          <p className="truncate text-sm text-muted-foreground">{name}</p>
        </div>
        {onCollapse && (
          <Button variant="ghost" size="icon-sm" onClick={onCollapse} aria-label="Ocultar la lista de equipos">
            <PanelLeftClose />
          </Button>
        )}
      </div>

      <div className="px-3 pb-2">
        <label className="flex h-9 items-center gap-2 rounded-lg border border-input bg-background/60 px-2.5 text-muted-foreground focus-within:border-ring">
          <Search className="size-4 shrink-0" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Buscar equipo"
            aria-label="Buscar equipo"
            className="min-w-0 flex-1 bg-transparent text-base text-foreground outline-none placeholder:text-muted-foreground"
          />
        </label>
      </div>

      <div className="flex items-baseline justify-between gap-2 px-4 pt-2 pb-1.5">
        <p className="eyebrow">Equipos{teams ? ` · ${teams.length}` : ""}</p>
        {teams && progress && criteriaCount > 0 && (
          <p className="text-sm text-muted-foreground" title="Equipos con los criterios completos en tu planilla">
            Puntuaste <span className="num">{teams.filter((t) => progress[t.id] === criteriaCount).length}/{teams.length}</span>
          </p>
        )}
      </div>
      <nav className="min-h-0 flex-1 overflow-y-auto px-2 pb-3" aria-label="Equipos">
        {teamsError && <p className="px-2 py-3 text-sm text-danger">{teamsError}</p>}
        {!teams && !teamsError && (
          <div className="space-y-1.5 px-1" aria-busy="true">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="h-14 animate-pulse rounded-lg bg-surface-2" />
            ))}
          </div>
        )}
        {teams && !shown.length && <p className="px-2 py-3 text-sm text-muted-foreground">Ningún equipo coincide.</p>}
        <ul className="space-y-0.5">
          {shown.map((t) => {
            const on = t.id === selected;
            const v = t.vertical_id ? verticals[t.vertical_id] : null;
            const spec = branchTitle(branches, t.specialization);
            return (
              <li key={t.id}>
                <button
                  onClick={() => onSelect(t.id)}
                  aria-current={on ? "page" : undefined}
                  className={cn(
                    "group flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left transition-colors",
                    on ? "bg-surface-2 text-foreground" : "text-foreground/85 hover:bg-white/[0.03]",
                  )}
                >
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className="truncate font-medium">{t.name}</span>
                      {streaming[t.id] && <span className="size-1.5 shrink-0 animate-pulse rounded-full bg-foreground" aria-label="Respondiendo" />}
                    </span>
                    <span className="mt-0.5 flex min-w-0 items-center gap-2 text-sm text-muted-foreground">
                      {v ? <VerticalChip vertical={v} /> : <span className="text-faint">Sin vertical</span>}
                      {spec && (
                        <>
                          <span className="text-faint">·</span>
                          <span className="truncate">{spec}</span>
                        </>
                      )}
                    </span>
                  </span>
                  <span className="mt-0.5 flex shrink-0 flex-col items-end gap-0.5">
                    {progress && criteriaCount > 0 && progress[t.id] != null && <ScoreProgress done={progress[t.id]} total={criteriaCount} />}
                    {t.unlocked_count != null && (
                      <span
                        className={cn(
                          "num flex items-center gap-1 rounded-md px-1.5 text-sm",
                          on ? "bg-background/60 text-foreground" : "text-muted-foreground",
                        )}
                        title={`${t.unlocked_count} logros desbloqueados`}
                      >
                        <Award className="size-3.5" aria-hidden />
                        {t.unlocked_count}
                      </span>
                    )}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="shrink-0 border-t p-2">
        <button
          onClick={onLogout}
          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-muted-foreground transition-colors hover:bg-white/[0.03] hover:text-foreground"
        >
          <LogOut className="size-4" />
          Salir
        </button>
      </div>
    </div>
  );
}
