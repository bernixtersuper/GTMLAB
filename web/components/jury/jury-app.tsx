"use client";

import { ClipboardCheck, FileSearch, Images, Menu, PanelLeft } from "lucide-react";
import { GALLERY_ENABLED } from "@/lib/features";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, getSession, setSession } from "@/lib/api";
import {
  branchTitle,
  evidenceTarget,
  scoredCount,
  useResource,
  type AchievementBranch,
  type AchievementTree,
  type JuryTeam,
  type Rubric,
  type Vertical,
} from "@/lib/jury";
import { cn } from "@/lib/utils";
import { AchievementsTab, BriefTab, CasesView, DecisionsView, PostsView, StartupView, TimelineView } from "./context-panel";
import { Conversation } from "./conversation";
import { EvidenceDrawer, PITCH_ONLY_ES, type EvidenceJump } from "./evidence-drawer";
import { ScoreSheet } from "./score-sheet";
import { JurySidebar, VerticalChip } from "./sidebar";
import { useJuryChat } from "./use-chat";
import { useMyScores } from "./use-scores";

function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => {
      const m = window.matchMedia(query);
      m.addEventListener("change", cb);
      return () => m.removeEventListener("change", cb);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

/** Tabs of a team's workspace in the middle of `/jurado`. `puntaje` is a tab only on screens too
 * narrow for the fixed score column. */
type WorkTab = "resumen" | "startup" | "casos" | "decisiones" | "timeline" | "social" | "logros" | "ia" | "puntaje";
const WORK_TABS: { id: WorkTab; label: string }[] = [
  { id: "resumen", label: "Resumen" },
  { id: "startup", label: "Startup" },
  { id: "casos", label: "Casos" },
  { id: "decisiones", label: "Decisiones" },
  { id: "timeline", label: "Línea de tiempo" },
  { id: "social", label: "Social" },
  { id: "logros", label: "Logros" },
  { id: "ia", label: "Preguntar a la IA" },
];

/** `/jurado` (FR-11): teams on the left, the team's workspace in tabs in the middle, and the
 * score sheet fixed on the right (wide screens), so the juror scores while reading. */
export function JuryApp() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [session] = useState(() => getSession());
  const isMd = useMedia("(min-width: 768px)");
  const isLg = useMedia("(min-width: 1024px)");
  const isXl = useMedia("(min-width: 1280px)");

  const teams = useResource<JuryTeam[]>("/jury/teams");
  const verticalsRes = useResource<{ verticals: Vertical[] }>("/verticals");
  const verticals = useMemo(
    () => Object.fromEntries((verticalsRes.data?.verticals ?? []).map((v) => [v.id, v])),
    [verticalsRes.data],
  );
  const [branches, setBranches] = useState<AchievementBranch[] | null>(null);

  // Rubric sheet (spec 003 FR-02): only jurors score; organizers see the rubric read-only
  const isJuror = session?.role === "juror";
  const rubric = useResource<Rubric>("/jury/rubric");
  const teamIds = useMemo(() => teams.data?.map((t) => t.id) ?? null, [teams.data]);
  const scores = useMyScores(teamIds, isJuror);
  const closed = !!rubric.data?.closed || scores.closed;
  const reloadRubric = rubric.reload;
  useEffect(() => {
    if (scores.closed) reloadRubric();
  }, [scores.closed, reloadRubric]);
  const progress = useMemo(() => {
    if (!isJuror || !rubric.data || !teamIds) return null;
    return Object.fromEntries(
      teamIds.filter((id) => scores.sheets[id]).map((id) => [id, scoredCount(rubric.data, scores.sheets[id])]),
    );
  }, [isJuror, rubric.data, teamIds, scores.sheets]);

  const selectedId = params.get("team");
  const team = teams.data?.find((t) => t.id === selectedId) ?? null;

  const { chat, chats, send, stop, dismiss } = useJuryChat(team?.id ?? null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileTeams, setMobileTeams] = useState(false);
  // An evidence link opened as a URL (`/jurado?team=…&tab=timeline#decision-…`, spec 003 FR-03)
  // lands on the team's timeline with that row marked
  const [deepLink] = useState(() =>
    typeof window !== "undefined" ? evidenceTarget(window.location.pathname + window.location.search + window.location.hash) : null,
  );
  const [tab, setTab] = useState<WorkTab>(deepLink ? "timeline" : "resumen");
  // the score column is fixed on wide screens; narrower ones get it as one more tab
  const shown: WorkTab = isXl && tab === "puntaje" ? "resumen" : tab;
  const [highlight, setHighlight] = useState<string | null>(deepLink?.highlight ?? null);
  const [evidence, setEvidence] = useState<{ team: string; criterion: string } | null>(null);

  const select = useCallback(
    (id: string) => {
      setMobileTeams(false);
      setHighlight(null);
      setEvidence(null);
      router.replace(`${pathname}?team=${encodeURIComponent(id)}`, { scroll: false });
    },
    [router, pathname],
  );

  // No team in the URL (or an unknown one): open the first team so the screen is never blank
  useEffect(() => {
    if (!teams.data?.length) return;
    if (!selectedId || !teams.data.some((t) => t.id === selectedId))
      router.replace(`${pathname}?team=${encodeURIComponent(teams.data[0].id)}`, { scroll: false });
  }, [teams.data, selectedId, router, pathname]);

  // Drop the deep link's tab and fragment once read, so the URL stays `?team=` like the rest
  const tabParam = params.get("tab");
  useEffect(() => {
    if (tabParam && selectedId) router.replace(`${pathname}?team=${encodeURIComponent(selectedId)}`, { scroll: false });
  }, [tabParam, selectedId, router, pathname]);

  // Branch titles for the sidebar's specialisation labels: any team's tree carries them
  const firstId = teams.data?.[0]?.id;
  useEffect(() => {
    if (!firstId || branches) return;
    api<AchievementTree>(`/jury/teams/${encodeURIComponent(firstId)}/achievements`).then(
      (t) => setBranches(t.branches),
      () => {},
    );
  }, [firstId, branches]);
  const onBranches = useCallback((b: AchievementBranch[]) => setBranches((cur) => cur ?? b), []);

  const cite = useCallback((ref: string) => {
    setHighlight(ref);
    setTab("timeline");
  }, []);

  const jump = useCallback(
    (t: EvidenceJump) => {
      if (t.team !== selectedId) select(t.team);
      else if (!isLg) setEvidence(null); // narrow screens: the drawer would cover the timeline
      setHighlight(t.highlight);
      setTab("timeline");
    },
    [selectedId, select, isLg],
  );

  const logout = () => {
    setSession(null);
    router.replace("/");
  };

  const streaming = useMemo(
    () => Object.fromEntries(Object.entries(chats).map(([id, c]) => [id, c.streaming])),
    [chats],
  );
  const vertical = team?.vertical_id ? (verticals[team.vertical_id] ?? null) : null;

  const sidebar = (collapsible: boolean) => (
    <JurySidebar
      name={session?.name ?? ""}
      teams={teams.data}
      teamsError={teams.error?.message ?? null}
      verticals={verticals}
      branches={branches}
      selected={team?.id ?? null}
      streaming={streaming}
      progress={progress}
      criteriaCount={rubric.data?.criteria.length ?? 0}
      onSelect={select}
      onCollapse={collapsible ? () => setSidebarOpen(false) : undefined}
      onLogout={logout}
    />
  );

  const openCriterion =
    (team && evidence?.team === team.id && rubric.data?.criteria.find((c) => c.id === evidence.criterion)) || null;

  const scoring = team && (
    <ScoreSheet
      key={team.id}
      rubric={rubric.data}
      rubricError={rubric.error?.message ?? null}
      onRetryRubric={rubric.reload}
      sheet={isJuror ? scores.sheets[team.id] : undefined}
      sheetError={isJuror ? (scores.errors[team.id] ?? null) : null}
      onRetrySheet={() => scores.load(team.id)}
      canScore={isJuror}
      closed={closed}
      onSave={(criterion, score, note) => scores.save(team.id, criterion, score, note)}
      active={openCriterion?.id ?? null}
      criterionFooter={(c) =>
        c.evidence.length ? (
          <button
            type="button"
            onClick={() => setEvidence({ team: team.id, criterion: c.id })}
            aria-pressed={openCriterion?.id === c.id}
            className="ml-auto flex items-center gap-1 text-sm font-medium text-foreground/90 hover:text-foreground"
          >
            <FileSearch className="size-3.5" /> Ver evidencia
          </button>
        ) : (
          <span className="w-full text-sm text-faint">{PITCH_ONLY_ES}</span>
        )
      }
    />
  );
  const evidenceDrawer = team && (
    <EvidenceDrawer
      teamId={team.id}
      teamName={team.name}
      criterion={openCriterion}
      docked={isXl}
      onClose={() => setEvidence(null)}
      onJump={jump}
    />
  );
  const teamProgress = team && progress ? progress[team.id] : undefined;
  const criteriaCount = rubric.data?.criteria.length ?? 0;

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      {isMd ? (
        <aside
          className={cn(
            "shrink-0 overflow-hidden border-r transition-[width] duration-200 ease-out",
            sidebarOpen ? "w-72" : "w-0 border-r-0",
          )}
          aria-hidden={!sidebarOpen}
        >
          <div className="h-full w-72">{sidebar(true)}</div>
        </aside>
      ) : (
        <Sheet open={mobileTeams} onOpenChange={setMobileTeams}>
          <SheetContent side="left" className="w-80 gap-0 p-0" showCloseButton={false}>
            <SheetTitle className="sr-only">Equipos</SheetTitle>
            <SheetDescription className="sr-only">Elegí un equipo para conversar sobre él.</SheetDescription>
            {sidebar(false)}
          </SheetContent>
        </Sheet>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3 max-lg:h-[calc(3.5rem+env(safe-area-inset-top))] max-lg:pt-[env(safe-area-inset-top)]">
          {(!isMd || !sidebarOpen) && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => (isMd ? setSidebarOpen(true) : setMobileTeams(true))}
              aria-label="Mostrar la lista de equipos"
            >
              {isMd ? <PanelLeft /> : <Menu />}
            </Button>
          )}
          <div className="flex min-w-0 flex-1 items-center gap-3">
            {team ? (
              <>
                <span className="truncate font-heading font-semibold">{team.name}</span>
                <VerticalChip vertical={vertical} className="hidden sm:inline-flex" />
                {team.specialization && (
                  <span className="hidden truncate text-sm text-muted-foreground lg:inline">
                    {branchTitle(branches, team.specialization)}
                  </span>
                )}
              </>
            ) : (
              <span className="text-muted-foreground">Jurado</span>
            )}
          </div>
          {team && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => !isXl && setTab("puntaje")}
              aria-label="Puntuar al equipo"
              title={teamProgress != null ? `Puntuaste ${teamProgress} de ${criteriaCount} criterios` : "Puntuar al equipo"}
            >
              <ClipboardCheck />
              <span className="hidden sm:inline">Puntaje</span>
              {teamProgress != null && criteriaCount > 0 && (
                <span className={cn("num text-sm", teamProgress === criteriaCount ? "text-success" : "text-muted-foreground")}>
                  {teamProgress}/{criteriaCount}
                </span>
              )}
            </Button>
          )}
          {GALLERY_ENABLED && (
            <Button variant="ghost" size="sm" className="min-w-11" asChild>
              <Link href="/galeria" aria-label="Abrir la galería">
                <Images />
                <span className="hidden sm:inline">Galería</span>
              </Link>
            </Button>
          )}
        </header>

        {team ? (
          <Tabs key={team.id} value={shown} onValueChange={(v) => setTab(v as WorkTab)} className="flex min-h-0 flex-1 flex-col gap-0">
            <div className="shrink-0 border-b px-3 py-2">
              <TabsList className="h-9 max-w-full justify-start overflow-x-auto">
                {WORK_TABS.map((t) => (
                  <TabsTrigger key={t.id} value={t.id}>
                    {t.label}
                  </TabsTrigger>
                ))}
                {!isXl && <TabsTrigger value="puntaje">Puntaje</TabsTrigger>}
              </TabsList>
            </div>
            <TabsContent value="ia" className="flex min-h-0 flex-1 flex-col">
              <Conversation
                team={team}
                vertical={vertical}
                specialization={branchTitle(branches, team.specialization)}
                chat={chat}
                draft={drafts[team.id] ?? ""}
                onDraft={(v) => setDrafts((d) => ({ ...d, [team.id]: v }))}
                onSend={(q) => {
                  setDrafts((d) => ({ ...d, [team.id]: "" }));
                  send(team.id, q);
                }}
                onStop={() => stop(team.id)}
                onDismiss={() => dismiss(team.id)}
                onCite={cite}
                onOpenTimeline={() => setTab("timeline")}
              />
            </TabsContent>
            {shown !== "ia" && (
              <div className="min-h-0 flex-1 overflow-y-auto">
                <div className="mx-auto max-w-4xl p-6 max-sm:p-4">
                  <TabsContent value="resumen">
                    <BriefTab teamId={team.id} onCite={cite} />
                  </TabsContent>
                  <TabsContent value="startup">
                    <StartupView team={team} vertical={vertical} />
                  </TabsContent>
                  <TabsContent value="casos">
                    <CasesView team={team} />
                  </TabsContent>
                  <TabsContent value="decisiones">
                    <DecisionsView team={team} />
                  </TabsContent>
                  <TabsContent value="timeline">
                    <TimelineView team={team} highlight={highlight} />
                  </TabsContent>
                  <TabsContent value="social">
                    <PostsView team={team} vertical={vertical} />
                  </TabsContent>
                  <TabsContent value="logros">
                    <AchievementsTab teamId={team.id} onBranches={onBranches} />
                  </TabsContent>
                  {!isXl && <TabsContent value="puntaje">{scoring}</TabsContent>}
                </div>
              </div>
            )}
          </Tabs>
        ) : (
          <div className="flex flex-1 items-center justify-center px-6 text-center text-muted-foreground">
            {teams.error ? teams.error.message : teams.data && !teams.data.length ? "No hay equipos cargados." : "Cargando equipos…"}
          </div>
        )}
      </main>

      {team && isXl && (
        <aside className="flex w-[440px] shrink-0 flex-col border-l bg-surface/40" aria-label="Puntaje del equipo">
          <div className="flex h-14 shrink-0 items-center gap-2 border-b px-5">
            <ClipboardCheck className="size-4 text-muted-foreground" aria-hidden />
            <span className="font-heading font-semibold">Puntaje</span>
            <span className="truncate text-sm text-muted-foreground">{team.name}</span>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-5">{scoring}</div>
        </aside>
      )}
      {evidenceDrawer}
    </div>
  );
}
