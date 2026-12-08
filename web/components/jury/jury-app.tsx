"use client";

import { Menu, PanelLeft, PanelRight } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { api, getSession, setSession } from "@/lib/api";
import {
  branchTitle,
  useResource,
  type AchievementBranch,
  type AchievementTree,
  type JuryTeam,
  type Vertical,
} from "@/lib/jury";
import { cn } from "@/lib/utils";
import { ContextPanel, type PanelTab } from "./context-panel";
import { Conversation } from "./conversation";
import { JurySidebar, VerticalChip } from "./sidebar";
import { useJuryChat } from "./use-chat";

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

/** `/jurado` (FR-11): teams on the left, the juror × team conversation in the middle, context on the right. */
export function JuryApp() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [session] = useState(() => getSession());
  const isMd = useMedia("(min-width: 768px)");
  const isXl = useMedia("(min-width: 1280px)");

  const teams = useResource<JuryTeam[]>("/jury/teams");
  const verticalsRes = useResource<{ verticals: Vertical[] }>("/verticals");
  const verticals = useMemo(
    () => Object.fromEntries((verticalsRes.data?.verticals ?? []).map((v) => [v.id, v])),
    [verticalsRes.data],
  );
  const [branches, setBranches] = useState<AchievementBranch[] | null>(null);

  const selectedId = params.get("team");
  const team = teams.data?.find((t) => t.id === selectedId) ?? null;

  const { chat, chats, send, stop, dismiss } = useJuryChat(team?.id ?? null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileTeams, setMobileTeams] = useState(false);
  const [panelOpen, setPanelOpen] = useState(
    () => typeof window !== "undefined" && window.matchMedia("(min-width: 1280px)").matches,
  );
  const [tab, setTab] = useState<PanelTab>("resumen");
  const [highlight, setHighlight] = useState<string | null>(null);

  const select = useCallback(
    (id: string) => {
      setMobileTeams(false);
      setHighlight(null);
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
    setTab("equipo");
    setPanelOpen(true);
  }, []);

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
      onSelect={select}
      onCollapse={collapsible ? () => setSidebarOpen(false) : undefined}
      onLogout={logout}
    />
  );

  const panel = team && (
    <ContextPanel
      team={team}
      vertical={vertical}
      tab={tab}
      onTab={setTab}
      highlight={highlight}
      onCite={cite}
      onBranches={onBranches}
      onClose={() => setPanelOpen(false)}
    />
  );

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
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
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
                    · {branchTitle(branches, team.specialization)}
                  </span>
                )}
              </>
            ) : (
              <span className="text-muted-foreground">Jurado</span>
            )}
          </div>
          {team && (
            <Button
              variant={panelOpen ? "secondary" : "ghost"}
              size="sm"
              onClick={() => setPanelOpen((o) => !o)}
              aria-pressed={panelOpen}
              aria-label={panelOpen ? "Ocultar el panel del equipo" : "Mostrar el panel del equipo"}
            >
              <PanelRight />
              <span className="hidden sm:inline">Equipo</span>
            </Button>
          )}
        </header>

        {team ? (
          <Conversation
            key={team.id}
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
            onOpenTimeline={() => {
              setTab("equipo");
              setPanelOpen(true);
            }}
          />
        ) : (
          <div className="flex flex-1 items-center justify-center px-6 text-center text-muted-foreground">
            {teams.error ? teams.error.message : teams.data && !teams.data.length ? "No hay equipos cargados." : "Cargando equipos…"}
          </div>
        )}
      </main>

      {team &&
        (isXl ? (
          <aside
            className={cn(
              "shrink-0 overflow-hidden border-l bg-surface/40 transition-[width] duration-200 ease-out",
              panelOpen ? "w-[400px]" : "w-0 border-l-0",
            )}
            aria-hidden={!panelOpen}
          >
            <div className="h-full w-[400px]">{panelOpen && panel}</div>
          </aside>
        ) : (
          <Sheet open={panelOpen} onOpenChange={setPanelOpen}>
            <SheetContent side="right" className="w-full gap-0 p-0 sm:max-w-md" showCloseButton={false}>
              <SheetTitle className="sr-only">Panel del equipo</SheetTitle>
              <SheetDescription className="sr-only">Resumen, logros y línea de tiempo del equipo.</SheetDescription>
              {panel}
            </SheetContent>
          </Sheet>
        ))}
    </div>
  );
}
