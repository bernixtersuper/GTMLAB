"use client";

import { ArrowLeft, ClipboardCheck, Lock, Rocket, Trophy } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useLaunchOpen } from "@/components/market-nav";
import { AgendaSummary } from "@/components/agenda";
import { SectionScope } from "@/components/section-scope";
import { StaffMessages } from "@/components/staff-messages";
import { useStepUnlocks } from "@/components/step-unlock";
import { Button } from "@/components/ui/button";
import { Popover, PopoverAnchor, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { lockedFor, STEP_BY_ID, stepsForPath, unlockHint } from "@/lib/journey";
import { sectionForPath } from "@/lib/section";
import { isUnlock } from "@/lib/agenda";
import { clock, nextDeadline, TeamProvider, useNow, useTeam } from "@/lib/team";
import type { AchievementTree } from "@/lib/types";
import { cn } from "@/lib/utils";

const URGENT_SOON_MS = 15 * 60_000; // FR-31: emphasis in the last 15 minutes

/**
 * 004 FR-08: announce each newly unlocked achievement once, on any tab. Remembered per team in
 * localStorage. The first time a browser sees a team, current unlocks are stored without a toast.
 */
function useUnlockToasts(teamId: string | null | undefined, tree: AchievementTree | null) {
  const router = useRouter();
  useEffect(() => {
    if (!teamId || !tree) return;
    const key = `gtmlab.unlocked.${teamId}`;
    const unlocked = tree.nodes.filter((n) => n.state === "unlocked");
    let stored: string[] | null = null;
    try {
      const raw = localStorage.getItem(key);
      stored = raw ? (JSON.parse(raw) as string[]) : null;
    } catch {
      return; /* private mode: no announcements rather than repeated ones */
    }
    const fresh = stored ? unlocked.filter((n) => !stored.includes(n.id)) : [];
    if (stored && fresh.length === 0) return;
    const branch = (id: string) => tree.branches.find((b) => b.id === id)?.title_es ?? id;
    for (const n of fresh)
      toast(n.title_es, {
        description: `Logro desbloqueado: ${branch(n.branch)}`,
        icon: <Trophy className="size-4 text-brand" />,
        action: { label: "Ver", onClick: () => router.push("/equipo/logros") },
      });
    try {
      const next = [...new Set([...(stored ?? []), ...unlocked.map((n) => n.id)])].slice(-300);
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }, [teamId, tree, router]);
}

function Countdown() {
  const { schedule } = useTeam();
  const now = useNow();
  const due = nextDeadline(schedule, now);
  const soon = due != null && due.ms < URGENT_SOON_MS;
  // The agenda opens under the whole header (row, tabs or back bar), never over them
  const trigger = useRef<HTMLButtonElement>(null);
  const [header, setHeader] = useState<HTMLElement | null>(null);
  useEffect(() => {
    setHeader(trigger.current?.closest("header") ?? null);
  }, []);
  return (
    <Popover>
      {header && <PopoverAnchor virtualRef={{ current: header }} />}
      <PopoverTrigger asChild>
        <button
          ref={trigger}
          className={cn(
            "flex min-w-0 items-center gap-3 rounded-lg px-3 py-1.5 text-left transition-colors hover:bg-white/[0.04] data-[state=open]:bg-white/[0.06]",
            soon && "bg-white/[0.04]",
          )}
          aria-label="Ver el cronograma de la noche"
        >
          <span className="flex min-w-0 flex-col leading-tight">
            <span className="text-sm whitespace-nowrap text-muted-foreground sm:hidden">{due ? (isUnlock(due.item) ? "Desbloqueo" : "Cierre") : "Sin entregas"}</span>
            <span className="hidden text-sm text-muted-foreground sm:inline">{due ? due.item.title_es.split(":")[0] : "Sin entregas pendientes"}</span>
            <span className="flex items-center gap-2">
              {soon && <span className="size-1.5 rounded-full bg-brand" aria-label="Quedan menos de 15 minutos" />}
              <span className={cn("num text-lg whitespace-nowrap", soon ? "font-semibold text-foreground" : "text-foreground")}>{due ? clock(due.ms) : "-"}</span>
            </span>
          </span>
        </button>
      </PopoverTrigger>
      <PopoverContent
        sideOffset={0}
        className="w-[calc(100vw-1rem)] p-0 shadow-xl shadow-black/50 sm:w-[26rem]"
        aria-label="La noche"
      >
        {schedule ? <AgendaSummary schedule={schedule} /> : <div className="h-40" aria-busy="true" />}
      </PopoverContent>
    </Popover>
  );
}

function EventBar() {
  const { session, cash, achievements, launchWindow, journey, checkpoints } = useTeam();
  // checkpoints are hand-delivered in Entregas (spec 001 FR-06); a launch doesn't fill them
  const toDeliver = checkpoints?.filter((c) => c.status === "pendiente" || c.status === "a mejorar").length ?? 0;
  const path = usePathname();
  // 005: Lanzar shows only while its step is open, so a locked path never offers a way around it
  const launchStep = journey?.find((j) => j.id === "launch");
  const launchOpen = useLaunchOpen() && path !== "/equipo/lanzar" && launchStep?.status !== "locked";
  useUnlockToasts(session?.team_id, achievements);
  useStepUnlocks();
  const low = cash?.runway_launches != null && cash.runway_launches < 1.5;

  return (
    <>
      <header className="safe-top sticky top-0 z-30 border-b bg-background">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-3 lg:px-6">
          <Link href="/equipo" className="mr-1 hidden max-w-40 shrink-0 truncate font-medium sm:block">
            {session?.name ?? "\u00a0"}
          </Link>
          <div className="flex min-w-0 flex-1 sm:justify-center">
            <Countdown />
          </div>
          <Link
            href="/equipo/caja"
            className="flex shrink-0 flex-col items-end rounded-lg px-3 py-1.5 leading-tight hover:bg-white/[0.04]"
          >
            <span className={cn("num font-semibold", low ? "text-warning" : "text-foreground")}>
              <span className="sm:hidden">$</span>
              <span className="hidden sm:inline">USD </span>
              {cash ? Math.round(cash.balance_usd).toLocaleString("es-AR") : "-"}
            </span>
          </Link>
          <Button size="sm" variant={toDeliver > 0 ? "outline" : "ghost"} className="relative shrink-0" asChild>
            <Link
              href="/equipo/entregas"
              aria-label={toDeliver > 0 ? `Entregas: ${toDeliver} checkpoint${toDeliver === 1 ? "" : "s"} por entregar` : "Entregas"}
              title="Entregá tus checkpoints al jurado"
            >
              <ClipboardCheck />
              <span className="hidden sm:inline">Entregas</span>
              {toDeliver > 0 && (
                <span className="num ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-brand px-1 text-xs font-semibold text-primary-foreground">
                  {toDeliver}
                </span>
              )}
            </Link>
          </Button>
          {/* spec 003 FR-17: the launch builder, one tap away while the window is open */}
          {launchOpen && (
            <Button size="sm" className="shrink-0" asChild>
              <Link href="/equipo/lanzar" aria-label={`Lanzar (lanzamiento ${launchWindow?.next_launch_no ?? ""})`}>
                <Rocket />
                <span className="hidden sm:inline">Lanzar</span>
              </Link>
            </Button>
          )}
          <StaffMessages />
        </div>
      </header>
    </>
  );
}

/** 005 FR-01: inside a section the only extra chrome is the way back to the hub. */
function BackBar() {
  return (
    <div className="border-b">
      <div className="mx-auto flex h-11 max-w-6xl items-center px-2 lg:px-4">
        <Button variant="ghost" size="sm" asChild>
          <Link href="/equipo">
            <ArrowLeft /> Volver al inicio
          </Link>
        </Button>
      </div>
    </div>
  );
}

/** 005 FR-02: a locked section says what unlocks it. The write endpoints stay open (C-04). */
function Locked({ path }: { path: string }) {
  const { journey } = useTeam();
  const step = journey ? lockedFor(path, journey) : null;
  const owner = stepsForPath(path)[0];
  return (
    <div className="mx-auto max-w-xl rounded-2xl border bg-surface p-6 text-center sm:p-8">
      <Lock className="mx-auto size-6 text-muted-foreground" aria-hidden />
      <h1 className="mt-4 text-2xl">{owner ? STEP_BY_ID[owner].title : "Sección"} todavía está cerrado</h1>
      <p className="mt-2 text-muted-foreground">{step && journey ? unlockHint(step, journey) : "Terminá el paso anterior para abrirlo."}</p>
      <Button className="mt-5" asChild>
        <Link href="/equipo">Volver al inicio</Link>
      </Button>
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { journey } = useTeam();
  const hub = path === "/equipo";
  // #77: the achievements tree fills the viewport under the header, with no page padding
  const full = path === "/equipo/logros";
  const locked = lockedFor(path, journey) != null;
  return (
    <SectionScope id={sectionForPath(path)}>
    <div className={cn("flex flex-col", full ? "h-dvh" : "min-h-dvh")}>
      <EventBar />
      {!hub && <BackBar />}
      {full ? (
        <main className="relative min-h-0 w-full flex-1">{children}</main>
      ) : (
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 lg:px-6 lg:py-8">{locked ? <Locked path={path} /> : children}</main>
      )}
    </div>
    </SectionScope>
  );
}

/** 004 FR-02: nothing of the shell mounts (header, hub, onboarding) until the team has a vertical. */
function Gate({ children }: { children: React.ReactNode }) {
  const { ready } = useTeam();
  return ready ? children : null;
}

export default function TeamLayout({ children }: { children: React.ReactNode }) {
  return (
    <TeamProvider>
      <Gate>
        <Shell>{children}</Shell>
      </Gate>
    </TeamProvider>
  );
}
