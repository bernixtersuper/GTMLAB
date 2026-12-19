"use client";

import { ExternalLink, FileText, LoaderCircle, PauseCircle, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { DecisionTree } from "@/components/decision-tree";
import { Failed } from "@/components/kit";
import { Button } from "@/components/ui/button";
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

export function BriefTab({ teamId, onCite }: { teamId: string; onCite: (ref: string) => void }) {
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

export function AchievementsTab({ teamId, onBranches }: { teamId: string; onBranches: (b: AchievementBranch[]) => void }) {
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

function useTeamData(teamId: string) {
  return {
    company: useResource<TeamCompany>(path(teamId, "company")),
    timeline: useResource<TimelineRow[]>(path(teamId, "timeline")),
    decisions: useResource<Decision[]>(path(teamId, "decisions")),
  };
}

/** Vertical, what the startup does, deck and landing (jury workspace tab "Startup"). */
export function StartupView({ team, vertical }: { team: JuryTeam; vertical: Vertical | null }) {
  const { company } = useTeamData(team.id);
  const [opening, setOpening] = useState(false);
  const fields = (company.data?.workspace?.fields ?? {}) as Record<string, unknown>;
  const str = (k: string) => (typeof fields[k] === "string" && fields[k] ? String(fields[k]) : null);
  const form = (company.data?.form?.fields ?? {}) as Record<string, unknown>;
  const formStr = (k: string) => (typeof form[k] === "string" && String(form[k]).trim() ? String(form[k]) : null);
  const headline = str("tagline");
  const body = str("description");
  const landing = str("landing_url");
  const hasDeck = company.data?.workspace?.has_deck;
  const canvas: [string, string | null][] = [
    ["Problema", formStr("problem")],
    ["Para quién", formStr("icp")],
    ["Por qué te eligen", formStr("value_prop")],
    ["Cómo cobra", form.price_usd != null ? `USD ${form.price_usd}${formStr("pricing_model") ? `, ${formStr("pricing_model")}` : ""}` : formStr("pricing_model")],
  ];
  return (
    <div className="space-y-6">
      <section className="rounded-xl border bg-surface p-4">
        {vertical ? (
          <>
            <p className="flex items-center gap-2 font-heading text-lg font-semibold">
              <span className="size-2.5 rounded-full" style={{ background: vertical.accent }} aria-hidden />
              {vertical.name_es}
            </p>
            {vertical.tagline_es && <p className="mt-0.5 text-sm text-muted-foreground">{vertical.tagline_es}</p>}
          </>
        ) : (
          <p className="text-muted-foreground">Todavía no eligió vertical.</p>
        )}
      </section>
      {company.error ? (
        <Failed message={company.error.message} retry={company.reload} />
      ) : !company.data ? (
        <Skeleton rows={6} />
      ) : (
        <>
          <section className="space-y-3">
            {headline && <p className="font-heading text-lg font-medium">{headline}</p>}
            {body && <p className="whitespace-pre-line text-muted-foreground">{body}</p>}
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
          </section>
          <section>
            <p className="mb-2 text-sm font-medium text-muted-foreground">Canvas</p>
            <dl className="grid gap-3 sm:grid-cols-2">
              {canvas.map(([label, value]) => (
                <div key={label} className="rounded-xl border bg-surface p-3">
                  <dt className="text-sm text-muted-foreground">{label}</dt>
                  <dd className="mt-1 whitespace-pre-line">{value ?? <span className="text-faint">Sin cargar</span>}</dd>
                </div>
              ))}
            </dl>
          </section>
        </>
      )}
    </div>
  );
}

/** Cases the team resolved, with the juror's ruling (jury workspace tab "Casos"). */
export function CasesView({ team }: { team: JuryTeam }) {
  const { company } = useTeamData(team.id);
  return <CaseRulings cases={company.data?.cases as Case[] | undefined} loading={!company.data && !company.error} onRuled={company.reload} />;
}

/** The decision tree (jury workspace tab "Decisiones"). */
export function DecisionsView({ team }: { team: JuryTeam }) {
  const { company, decisions } = useTeamData(team.id);
  if (decisions.error) return <Failed message={decisions.error.message} retry={decisions.reload} />;
  if (!decisions.data || (!company.data && !company.error)) return <Skeleton rows={6} />;
  return (
    <DecisionTree
      decisions={decisions.data}
      cases={(company.data?.cases as Case[] | undefined) ?? []}
      launches={(company.data?.launches as Launch[] | undefined) ?? []}
    />
  );
}

/** The team's social posts (jury workspace tab "Social"). */
export function PostsView({ team, vertical }: { team: JuryTeam; vertical: Vertical | null }) {
  return <TeamPosts teamId={team.id} vertical={vertical} />;
}

/** Everything the team recorded, in order; citations and evidence jump here (tab "Línea de tiempo"). */
export function TimelineView({ team, highlight }: { team: JuryTeam; highlight: string | null }) {
  const { timeline } = useTeamData(team.id);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (!highlight || !timeline.data) return;
    const sel = `[data-key="${CSS.escape(highlight)}"], [data-ref="${CSS.escape(highlight)}"]`;
    list.current?.querySelector<HTMLElement>(sel)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [highlight, timeline.data]);
  if (timeline.error) return <Failed message={timeline.error.message} retry={timeline.reload} />;
  if (!timeline.data) return <Skeleton rows={8} />;
  if (!timeline.data.length) return <p className="text-muted-foreground">Todavía no registró nada.</p>;
  return (
    <>
      <p className="mb-3 text-sm text-faint">
        <span className="num">{timeline.data.length}</span> registros
      </p>
      <ol ref={list} className="relative space-y-0.5 border-l border-border pl-0">
        {timeline.data.map((row) => {
          const d = describeRow(row);
          const key = timelineKey(row.kind, row.ref);
          const on = highlight != null && (row.ref === highlight || key === highlight);
          return (
            <li
              key={key}
              data-ref={row.ref}
              data-key={key}
              className={cn("relative -ml-px rounded-r-lg border-l py-2 pr-2 pl-3 transition-colors", on ? "border-foreground bg-surface-2" : "border-transparent")}
            >
              <div className="flex items-baseline gap-2">
                <span className="num shrink-0 text-sm text-faint">{time(row.at)}</span>
                <span className="min-w-0 font-medium">{d.title}</span>
              </div>
              {d.detail && <p className="pl-[3.25rem] text-sm whitespace-pre-line text-muted-foreground">{d.detail}</p>}
            </li>
          );
        })}
      </ol>
    </>
  );
}
