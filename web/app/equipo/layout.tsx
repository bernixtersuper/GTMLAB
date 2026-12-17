"use client";

import { ArrowLeft, Bell, Lock, Rocket, Trophy, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useLaunchOpen } from "@/components/market-nav";
import { AgendaSummary } from "@/components/agenda";
import { SectionScope } from "@/components/section-scope";
import { Button } from "@/components/ui/button";
import { Popover, PopoverAnchor, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { dateTime } from "@/lib/format";
import { lockedFor, STEP_BY_ID, stepsForPath, unlockHint } from "@/lib/journey";
import { sectionForPath } from "@/lib/section";
import { clock, nextDeadline, TeamProvider, useNow, useTeam } from "@/lib/team";
import type { AchievementTree, StaffMessage } from "@/lib/types";
import { cn } from "@/lib/utils";

const URGENT_SOON_MS = 15 * 60_000; // FR-31: emphasis in the last 15 minutes

function useSeen(teamId: string | null | undefined) {
  const key = `gtmlab.seen.${teamId ?? "-"}`;
  const [seen, setSeen] = useState<string[]>([]);
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from localStorage
      setSeen(JSON.parse(localStorage.getItem(key) ?? "[]"));
    } catch {
      /* private mode: nothing remembered */
    }
  }, [key]);
  const mark = (ids: string[]) => {
    const next = [...new Set([...seen, ...ids])].slice(-200);
    setSeen(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  };
  return { seen, mark };
}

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
            <span className="text-sm whitespace-nowrap text-muted-foreground sm:hidden">{due ? "Cierre" : "Sin entregas"}</span>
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

function MessagesPanel({ messages, onClose }: { messages: StaffMessage[]; onClose: () => void }) {
  return (
    <SheetContent side="right" className="w-full gap-0 border-l bg-background p-0 sm:max-w-md">
      <div className="border-b px-5 py-4">
        <SheetTitle className="text-lg font-semibold">Mensajes del staff</SheetTitle>
        <SheetDescription>Avisos de la organización, mentores y jurado.</SheetDescription>
      </div>
      <div className="flex-1 space-y-2 overflow-y-auto p-4">
        {messages.length === 0 && <p className="py-8 text-center text-muted-foreground">Todavía no hay mensajes.</p>}
        {messages.map((m) => (
          <div key={m.id} className={cn("rounded-xl border p-4", m.level === "urgent" ? "border-input bg-surface-2" : "bg-surface")}>
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium text-muted-foreground">{{ organizer: "Organización", mentor: "Mentores", juror: "Jurado" }[m.from_role]}</span>
              {m.level === "urgent" && <span className="text-sm font-medium text-foreground">Urgente</span>}
              <span className="num ml-auto text-sm text-muted-foreground">{dateTime(m.created_at)}</span>
            </div>
            <p className="mt-1.5">{m.body}</p>
            {m.link && (
              <Link href={m.link.startsWith("case:") ? "/equipo/casos" : m.link} onClick={onClose} className="mt-2 inline-block text-sm font-medium hover:underline">
                Ir →
              </Link>
            )}
          </div>
        ))}
      </div>
    </SheetContent>
  );
}

function EventBar() {
  const { session, cash, messages, achievements, launchWindow, journey } = useTeam();
  const path = usePathname();
  // 005: Lanzar shows only while its step is open, so a locked path never offers a way around it
  const launchStep = journey?.find((j) => j.id === "launch");
  const launchOpen = useLaunchOpen() && path !== "/equipo/lanzar" && launchStep?.status !== "locked";
  const [panel, setPanel] = useState<"none" | "messages">("none");
  const { seen, mark } = useSeen(session?.team_id);
  useUnlockToasts(session?.team_id, achievements);
  const unseen = (messages ?? []).filter((m) => !seen.includes(m.id));
  const urgent = unseen.find((m) => m.level === "urgent");
  const low = cash?.runway_launches != null && cash.runway_launches < 1.5;

  return (
    <>
      <header className="sticky top-0 z-30 border-b bg-background">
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
          {/* spec 003 FR-17: the launch builder, one tap away while the window is open */}
          {launchOpen && (
            <Button size="sm" className="shrink-0" asChild>
              <Link href="/equipo/lanzar" aria-label={`Lanzar (lanzamiento ${launchWindow?.next_launch_no ?? ""})`}>
                <Rocket />
                <span className="hidden sm:inline">Lanzar</span>
              </Link>
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon"
            className="relative shrink-0"
            aria-label={`Mensajes${unseen.length ? `, ${unseen.length} sin leer` : ""}`}
            onClick={() => {
              setPanel("messages");
              mark((messages ?? []).map((m) => m.id));
            }}
          >
            <Bell />
            {unseen.length > 0 && (
              <span className="absolute top-2 right-2 size-2 rounded-full bg-foreground" />
            )}
          </Button>
        </div>
        {urgent && (
          <div className="border-t bg-surface">
            <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-2.5 lg:px-6">
              <span className="size-1.5 shrink-0 rounded-full bg-brand" />
              <p className="min-w-0 flex-1">{urgent.body}</p>
              <button aria-label="Cerrar aviso" onClick={() => mark([urgent.id])} className="rounded p-1 text-muted-foreground hover:bg-white/[0.06] hover:text-foreground">
                <X className="size-4" />
              </button>
            </div>
          </div>
        )}
      </header>

      <Sheet open={panel === "messages"} onOpenChange={(o) => setPanel(o ? "messages" : "none")}>
        <MessagesPanel messages={messages ?? []} onClose={() => setPanel("none")} />
      </Sheet>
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
