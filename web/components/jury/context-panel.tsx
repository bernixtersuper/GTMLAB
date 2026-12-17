"use client";

import { ExternalLink, FileText, LoaderCircle, PauseCircle, RefreshCw, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { DecisionTree } from "@/components/decision-tree";
import { Failed } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { dateTime, time } from "@/lib/format";
import type { Case, Decision, Launch } from "@/lib/types";
import {
  describeRow,
  openDeck,
  timelineKey,
  useResource,
  type AchievementBranch,
  type AchievementTree,
  type Brief,
  type JuryTeam,
  type TeamCompany,
  type TimelineRow,
  type Vertical,
} from "@/lib/jury";
import { cn } from "@/lib/utils";
import { AchievementsView } from "./achievements";
import { CaseRulings } from "./case-rulings";
import { AiNote } from "./ai-note";
import { Markdown } from "./markdown";
import { TeamPosts } from "./team-posts";

export type PanelTab = "resumen" | "puntaje" | "logros" | "equipo";

const path = (id: string, rest: string) => `/jury/teams/${encodeURIComponent(id)}/${rest}`;

function Skeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2.5" aria-busy="true">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-surface-2" style={{ width: `${90 - ((i * 17) % 35)}%` }} />
      ))}
    </div>
  );
}

function BriefTab({ teamId, onCite }: { teamId: string; onCite: (ref: string) => void }) {
  const r = useResource<Brief>(path(teamId, "brief"));
  if (r.error) return <Failed message={r.error.message} retry={r.reload} />;
  if (!r.data)
    return (
      <div className="space-y-4">
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle className="size-4 animate-spin" />
          Preparando el resumen del equipo…
        </p>
        <Skeleton rows={7} />
      </div>
    );
  if (r.data.available === false)
    return (
      <div className="rounded-xl border border-dashed px-4 py-4">
        <p className="flex items-center gap-2 font-medium">
          <PauseCircle className="size-4 text-warning" />
          Resumen no disponible
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          {r.data.note} Los logros y la línea de tiempo siguen disponibles en las otras pestañas.
        </p>
        <Button variant="outline" size="sm" className="mt-3" onClick={r.reload}>
          <RefreshCw /> Reintentar
        </Button>
      </div>
    );
  return (
    <div>
      <AiNote className="mb-3" />
      <Markdown text={r.data.body_md} onCite={onCite} className="text-[0.9375rem]" />
      <p className="mt-5 flex flex-wrap items-center gap-x-2 border-t pt-3 text-sm text-faint">
        <span>Generado {dateTime(r.data.generated_at)}</span>
        <span>{r.data.citations.length} citas</span>
        <span>Tocá una cita para verla en la línea de tiempo</span>
      </p>
    </div>
  );
}

function AchievementsTab({ teamId, onBranches }: { teamId: string; onBranches: (b: AchievementBranch[]) => void }) {
  const r = useResource<AchievementTree>(path(teamId, "achievements"));
  const branches = r.data?.branches;
  useEffect(() => {
    if (branches) onBranches(branches);
  }, [branches, onBranches]);
  if (r.error) return <Failed message={r.error.message} retry={r.reload} />;
  if (!r.data) return <Skeleton rows={6} />;
  return (
    <>
      <AchievementsView tree={r.data} />
      <p className="mt-5 border-t pt-3 text-sm text-faint">Los logros son color, no puntaje: no entran en la rúbrica.</p>
    </>
  );
}

function TeamTab({
  team,
  vertical,
  highlight,
}: {
  team: JuryTeam;
  vertical: Vertical | null;
  highlight: string | null;
}) {
  const company = useResource<TeamCompany>(path(team.id, "company"));
  const timeline = useResource<TimelineRow[]>(path(team.id, "timeline"));
  const decisions = useResource<Decision[]>(path(team.id, "decisions"));
  const [opening, setOpening] = useState(false);
  const list = useRef<HTMLOListElement>(null);
  const fields = (company.data?.workspace?.fields ?? {}) as Record<string, unknown>;
  const str = (k: string) => (typeof fields[k] === "string" && fields[k] ? String(fields[k]) : null);
  const formFields = (company.data?.form?.fields ?? {}) as Record<string, unknown>;
  const valueProp = typeof formFields.value_prop === "string" && formFields.value_prop.trim() ? formFields.value_prop : null;
  const headline = str("tagline");
  const body = str("description") ?? (headline ? null : valueProp);
  const landing = str("landing_url");
  const hasDeck = company.data?.workspace?.has_deck;

  useEffect(() => {
    if (!highlight || !timeline.data) return;
    const sel = `[data-key="${CSS.escape(highlight)}"], [data-ref="${CSS.escape(highlight)}"]`;
    list.current?.querySelector<HTMLElement>(sel)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [highlight, timeline.data]);

  return (
    <div className="space-y-6">
      <section className="rounded-xl border bg-surface p-4">
        {vertical ? (
          <>
            <p className="mt-1 flex items-center gap-2 font-heading text-lg font-semibold">
              <span className="size-2.5 rounded-full" style={{ background: vertical.accent }} aria-hidden />
              {vertical.name_es}
            </p>
            {vertical.tagline_es && <p className="mt-0.5 text-sm text-muted-foreground">{vertical.tagline_es}</p>}
          </>
        ) : (
          <p className="mt-1 text-muted-foreground">Todavía no eligió vertical.</p>
        )}
      </section>

      <section>
        <p className="mb-2 text-sm font-medium text-muted-foreground">Startup</p>
        {company.error ? (
          <p className="text-sm text-muted-foreground">{company.error.message}</p>
        ) : !company.data ? (
          <Skeleton rows={2} />
        ) : (
          <div className="space-y-3">
            {headline && <p className="font-medium">{headline}</p>}
            {body && <p className="line-clamp-6 text-sm text-muted-foreground">{body}</p>}
            {!headline && !body && <p className="text-sm text-muted-foreground">Sin descripción cargada.</p>}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!hasDeck || opening}
                onClick={async () => {
                  setOpening(true);
                  try {
                    await openDeck(team.id);
                  } catch (e) {
                    toast.error(e instanceof Error ? e.message : "No pudimos abrir el deck.");
                  } finally {
                    setOpening(false);
                  }
                }}
              >
                {opening ? <LoaderCircle className="animate-spin" /> : <FileText />}
                {hasDeck ? "Ver deck" : "Sin deck"}
              </Button>
              {landing && /^https?:\/\//.test(landing) && (
                <Button variant="outline" size="sm" asChild>
                  <a href={landing} target="_blank" rel="noreferrer noopener">
                    <ExternalLink /> Landing
                  </a>
                </Button>
              )}
            </div>
          </div>
        )}
      </section>

      <CaseRulings
        cases={company.data?.cases as Case[] | undefined}
        loading={!company.data && !company.error}
        onRuled={company.reload}
      />

      <section>
        <p className="mb-2 text-sm font-medium text-muted-foreground">Árbol de decisiones</p>
        {decisions.error ? (
          <Failed message={decisions.error.message} retry={decisions.reload} />
        ) : !decisions.data || (!company.data && !company.error) ? (
          <Skeleton rows={4} />
        ) : (
          <DecisionTree
            decisions={decisions.data}
            cases={(company.data?.cases as Case[] | undefined) ?? []}
            launches={(company.data?.launches as Launch[] | undefined) ?? []}
          />
        )}
      </section>

      <TeamPosts teamId={team.id} vertical={vertical} />

      <section>
        <div className="mb-2 flex items-baseline justify-between">
          <p className="text-sm font-medium text-muted-foreground">Línea de tiempo</p>
          {timeline.data && <span className="num text-sm text-faint">{timeline.data.length}</span>}
        </div>
        {timeline.error ? (
          <Failed message={timeline.error.message} retry={timeline.reload} />
        ) : !timeline.data ? (
          <Skeleton rows={6} />
        ) : !timeline.data.length ? (
          <p className="text-sm text-muted-foreground">Todavía no registró nada.</p>
        ) : (
          <ol ref={list} className="relative space-y-0.5 border-l border-border pl-0">
            {timeline.data.map((row) => {
              const d = describeRow(row);
              // Brief citations highlight by ref; evidence links by kind:ref (spec 003 FR-03)
              const key = timelineKey(row.kind, row.ref);
              const on = highlight != null && (row.ref === highlight || key === highlight);
              return (
                <li
                  key={key}
                  data-ref={row.ref}
                  data-key={key}
                  className={cn("relative -ml-px rounded-r-lg border-l py-1.5 pr-2 pl-3 transition-colors", on ? "border-foreground bg-surface-2" : "border-transparent")}
                >
                  <div className="flex items-baseline gap-2">
                    <span className="num shrink-0 text-sm text-faint">{time(row.at)}</span>
                    <span className="min-w-0 text-sm font-medium">{d.title}</span>
                  </div>
                  {d.detail && <p className="line-clamp-2 pl-[3.25rem] text-sm text-muted-foreground">{d.detail}</p>}
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </div>
  );
}

export function ContextPanel({
  team,
  vertical,
  tab,
  onTab,
  highlight,
  onCite,
  onBranches,
  onClose,
  scoring,
  overlay,
}: {
  team: JuryTeam;
  vertical: Vertical | null;
  tab: PanelTab;
  onTab: (t: PanelTab) => void;
  highlight: string | null;
  onCite: (ref: string) => void;
  onBranches: (b: AchievementBranch[]) => void;
  onClose: () => void;
  /** The juror's rubric sheet for this team (spec 003 FR-02). */
  scoring: React.ReactNode;
  /** Rendered inside the panel's tree (not a tab), e.g. the evidence drawer, so it survives tab switches. */
  overlay?: React.ReactNode;
}) {
  return (
    <Tabs value={tab} onValueChange={(v) => onTab(v as PanelTab)} className="flex h-full min-h-0 flex-col gap-0">
      <div className="flex h-14 shrink-0 items-center gap-2 border-b px-5 max-sm:px-3">
        <TabsList className="h-9 flex-1 max-sm:min-w-0 max-sm:justify-start max-sm:overflow-x-auto max-sm:scroll-hint">
          <TabsTrigger value="resumen">Resumen</TabsTrigger>
          <TabsTrigger value="puntaje">Puntaje</TabsTrigger>
          <TabsTrigger value="logros">Logros</TabsTrigger>
          <TabsTrigger value="equipo">Equipo</TabsTrigger>
        </TabsList>
        <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Cerrar el panel del equipo">
          <X />
        </Button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-5">
        <p className="mb-4 truncate font-heading font-semibold">{team.name}</p>
        <TabsContent value="resumen">
          <BriefTab teamId={team.id} onCite={onCite} />
        </TabsContent>
        <TabsContent value="puntaje">{scoring}</TabsContent>
        <TabsContent value="logros">
          <AchievementsTab teamId={team.id} onBranches={onBranches} />
        </TabsContent>
        <TabsContent value="equipo">
          <TeamTab team={team} vertical={vertical} highlight={highlight} />
        </TabsContent>
      </div>
      {overlay}
    </Tabs>
  );
}
