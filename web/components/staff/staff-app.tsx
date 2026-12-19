"use client";

import { Images, LogOut, Printer, RefreshCw } from "lucide-react";
import { GALLERY_ENABLED } from "@/lib/features";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Failed, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, ApiError, getSession, setSession, type Session } from "@/lib/api";
import { useResource, type JuryTeam, type Vertical } from "@/lib/jury";
import { ROLE_ES, type AchievementsOverview, type StaffTeam } from "@/lib/staff";
import { AccountsPanel } from "./accounts";
import { AgentPanel } from "./agent";
import { AlliancesPanel } from "./alliances";
import { DiarioPanel } from "./diario";
import { CashDialog, LaunchGrantDialog, VerticalDialog } from "./dialogs";
import { MessagesPanel } from "./messages";
import { MarketPanel } from "./market";
import { AchievementsOverviewView } from "./overview";
import { ScoresPanel } from "./scores";
import { TeamSheet } from "./team-sheet";
import { TeamsTable } from "./teams-table";

const POLL_MS = 15_000;

/**
 * Teams with the organiser panel's extra fields. Mentors may not be allowed on `/organizer/teams`
 * yet, so a 403 falls back to the jury list (name, vertical, achievements).
 */
function useStaffTeams() {
  const [teams, setTeams] = useState<StaffTeam[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  // 0 until the first load (set together with `teams`), so nothing reads the clock at prerender
  const [now, setNow] = useState(0);
  useEffect(() => {
    let live = true;
    api<StaffTeam[]>("/organizer/teams")
      .catch((e) => {
        if (e instanceof ApiError && e.status === 403)
          return api<JuryTeam[]>("/jury/teams").then((ts) => ts.map<StaffTeam>((t) => ({ ...t, last_activity: null })));
        throw e;
      })
      .then(
        (ts) => {
          if (!live) return;
          setTeams(ts);
          setError(null);
          setNow(Date.now());
        },
        (e) => live && setError(e instanceof Error ? e.message : "No se pudo cargar."),
      );
    return () => {
      live = false;
    };
  }, [tick]);
  useEffect(() => {
    const t = setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), POLL_MS);
    return () => clearInterval(t);
  }, []);
  return { teams, error, now, reload: () => setTick((n) => n + 1) };
}

/** `/staff` (FR-13). Organisers write; mentors read and send messages. */
/** Tab targets: 44 px tall at least, roomy sides, and the section colour on the active one (#127). */
const STAFF_TAB =
  "min-h-11 px-4 text-sm font-medium hover:bg-section/10 data-active:bg-section/25 data-active:font-semibold data-active:text-foreground dark:data-active:bg-section/25 dark:data-active:text-foreground data-active:shadow-[inset_0_-2px_0_var(--section)]";

export function StaffApp() {
  const router = useRouter();
  // Read after mount: sessionStorage doesn't exist on the server render (hydration mismatch otherwise)
  const [session, setSessionState] = useState<Session | null>(null);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- session lives in sessionStorage, read once on mount
    setSessionState(getSession());
  }, []);
  const isOrganizer = session?.role === "organizer";
  const canWrite = isOrganizer;

  const { teams, error, now, reload } = useStaffTeams();
  const overview = useResource<AchievementsOverview>("/organizer/achievements");
  const verticalsRes = useResource<{ verticals: Vertical[] }>("/verticals");
  const verticalList = useMemo(() => verticalsRes.data?.verticals ?? [], [verticalsRes.data]);
  const verticals = useMemo(() => Object.fromEntries(verticalList.map((v) => [v.id, v])), [verticalList]);
  const branches = overview.data?.branches ?? null;
  const verticalNames = useMemo(() => Object.fromEntries(verticalList.map((v) => [v.id, v.name_es])), [verticalList]);
  const teamList = useMemo(() => (teams ?? []).map((t) => ({ id: t.id, name: t.name })), [teams]);
  const teamNames = useMemo(() => Object.fromEntries((teams ?? []).map((t) => [t.id, t.name])), [teams]);

  const [tab, setTab] = useState("equipos");
  const [openId, setOpenId] = useState<string | null>(null);
  const [verticalFor, setVerticalFor] = useState<StaffTeam | null>(null);
  const [grantFor, setGrantFor] = useState<StaffTeam | null>(null);
  const [cashFor, setCashFor] = useState<StaffTeam | null>(null);
  const open = teams?.find((t) => t.id === openId) ?? null;

  const refreshAll = () => {
    reload();
    overview.reload();
  };

  const logout = () => {
    setSession(null);
    router.replace("/");
  };

  return (
    <div className="min-h-dvh">
      <header className="safe-top sticky top-0 z-30 border-b bg-background">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 lg:px-6">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <span className="num text-sm font-semibold tracking-widest whitespace-nowrap text-brand">GTM LAB</span>
            <span className="font-heading font-semibold max-[359px]:hidden">Staff</span>
            <span className="hidden h-6 w-px bg-border sm:block" />
            <span className="hidden min-w-0 truncate text-muted-foreground sm:inline">{session?.name}</span>
            <Pill tone={isOrganizer ? "accent" : "neutral"}>{ROLE_ES[session?.role ?? ""] ?? session?.role}</Pill>
          </div>
          <Button variant="ghost" size="sm" onClick={logout}>
            <LogOut />
            Salir
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 lg:px-6">
        <Tabs value={tab} onValueChange={setTab} className="gap-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="scroll-hint max-w-full overflow-x-auto [--hint-bg:var(--background)]">
            <TabsList className="gap-1 border border-section/25 bg-section/10 group-data-horizontal/tabs:h-[3.25rem]">
              <TabsTrigger value="equipos" className={STAFF_TAB}>Equipos</TabsTrigger>
              <TabsTrigger value="puntajes" className={STAFF_TAB}>Puntajes</TabsTrigger>
              <TabsTrigger value="mercado" className={STAFF_TAB}>Mercado (consultor)</TabsTrigger>
              <TabsTrigger value="diario" className={STAFF_TAB}>Diario</TabsTrigger>
              <TabsTrigger value="alianzas" className={STAFF_TAB}>Alianzas</TabsTrigger>
              <TabsTrigger value="logros" className={STAFF_TAB}>Logros</TabsTrigger>
              <TabsTrigger value="mensajes" className={STAFF_TAB}>Mensajes</TabsTrigger>
              {isOrganizer && <TabsTrigger value="cuentas" className={STAFF_TAB}>Cuentas</TabsTrigger>}
              {isOrganizer && <TabsTrigger value="agente" className={STAFF_TAB}>Agente</TabsTrigger>}
            </TabsList>
            </div>
            {session && !canWrite && (
              <p className="text-sm text-muted-foreground">Vista de solo lectura: como mentor podés mandar mensajes y consultar el mercado.</p>
            )}
          </div>

          <TabsContent value="equipos" className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2>Equipos</h2>
                <p className="mt-1 text-muted-foreground">
                  Tocá un equipo para ver sus logros{canWrite ? " y otorgar los de staff" : ""}. Se actualiza solo cada 15 s.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {GALLERY_ENABLED && (
                  <Button variant="outline" size="sm" asChild>
                    <Link href="/galeria">
                      <Images /> Galería
                    </Link>
                  </Button>
                )}
                <Button variant="outline" size="sm" asChild>
                  <Link href="/staff/slide">
                    <Printer /> Slides sorpresa
                  </Link>
                </Button>
                <Button variant="outline" size="sm" onClick={refreshAll}>
                  <RefreshCw /> Actualizar
                </Button>
              </div>
            </div>
            {error && !teams ? (
              <Failed message={error} retry={reload} />
            ) : !teams ? (
              <p className="py-10 text-center text-muted-foreground">Cargando…</p>
            ) : (
              <TeamsTable
                teams={teams}
                verticals={verticals}
                branches={branches}
                canWrite={canWrite}
                now={now}
                onOpen={(t) => setOpenId(t.id)}
                onVertical={setVerticalFor}
                onGrant={setGrantFor}
                onCash={setCashFor}
              />
            )}
          </TabsContent>

          <TabsContent value="puntajes">
            <ScoresPanel canWrite={canWrite} />
          </TabsContent>

          <TabsContent value="mercado">
            <MarketPanel canWrite={canWrite} teamNames={teamNames} verticalNames={verticalNames} />
          </TabsContent>

          <TabsContent value="diario">
            <DiarioPanel canWrite={canWrite} teamCount={teams?.length ?? 0} />
          </TabsContent>

          <TabsContent value="alianzas">
            <AlliancesPanel canWrite={canWrite} teams={teamList} />
          </TabsContent>

          <TabsContent value="logros" className="space-y-4">
            <div>
              <h2>Logros</h2>
              <p className="mt-1 text-muted-foreground">Cuántos nodos desbloqueó cada equipo en cada rama, para el reconocimiento del cierre.</p>
            </div>
            {overview.error ? (
              <Failed message={overview.error.message} retry={overview.reload} />
            ) : !overview.data ? (
              <p className="py-10 text-center text-muted-foreground">Cargando…</p>
            ) : (
              <AchievementsOverviewView data={overview.data} onOpen={setOpenId} />
            )}
          </TabsContent>

          <TabsContent value="mensajes" className="space-y-4">
            <div>
              <h2>Mensajes</h2>
              <p className="mt-1 text-muted-foreground">Avisos que aparecen en la barra de los equipos.</p>
            </div>
            <MessagesPanel teams={teams ?? []} isOrganizer={isOrganizer} />
          </TabsContent>

          {isOrganizer && (
            <TabsContent value="cuentas">
              <AccountsPanel verticalNames={verticalNames} />
            </TabsContent>
          )}

          {isOrganizer && (
            <TabsContent value="agente" className="space-y-4">
              <h2>Agente y configuración</h2>
              <AgentPanel />
            </TabsContent>
          )}
        </Tabs>
      </main>

      <TeamSheet
        team={open}
        vertical={open?.vertical_id ? (verticals[open.vertical_id] ?? null) : null}
        canWrite={canWrite}
        onClose={() => setOpenId(null)}
        onChanged={refreshAll}
        onOverrideVertical={() => open && setVerticalFor(open)}
      />
      {canWrite && (
        <VerticalDialog
          key={verticalFor?.id ?? "none"}
          team={verticalFor}
          current={verticalFor?.vertical_id}
          verticals={verticalList}
          onClose={() => setVerticalFor(null)}
          onDone={refreshAll}
        />
      )}
      {canWrite && (
        <LaunchGrantDialog key={grantFor?.id ?? "none"} team={grantFor} onClose={() => setGrantFor(null)} onDone={refreshAll} />
      )}
      {canWrite && <CashDialog key={cashFor?.id ?? "none"} team={cashFor} onClose={() => setCashFor(null)} onDone={refreshAll} />}
    </div>
  );
}
