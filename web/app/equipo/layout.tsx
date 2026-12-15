"use client";

import { Bell, CircleHelp, LogOut, Rocket, Trophy, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useLaunchOpen } from "@/components/market-nav";
import { Timeline } from "@/components/timeline";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { setSession } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { clock, currentItem, nextDeadline, TeamProvider, useNow, useTeam } from "@/lib/team";
import type { AchievementTree, StaffMessage, Vertical } from "@/lib/types";
import { cn } from "@/lib/utils";

/** FR-15 rev 2 + 004 FR-08: horizontal tabs. Mercado and Pitch reuse the earlier pages until they're redone. */
const TABS = [
  { href: "/equipo/lab", label: "Lab" },
  { href: "/equipo/casos", label: "Casos" },
  { href: "/equipo/metricas", label: "Mercado", also: ["/equipo/mercado", "/equipo/canales", "/equipo/lanzar"] },
  // spec 003 team tabs
  { href: "/equipo/encuestas", label: "Encuestas" },
  { href: "/equipo/social", label: "Social" },
  { href: "/equipo/caja", label: "Caja" },
  { href: "/equipo/decisiones", label: "Decisiones" },
  { href: "/equipo/logros", label: "Logros" },
  { href: "/equipo/demo", label: "Pitch", also: ["/equipo/entregas", "/equipo/resumen"] },
] as const;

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
        description: `Logro desbloqueado · ${branch(n.branch)}`,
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

function VerticalChip({ vertical }: { vertical: Vertical | null }) {
  if (!vertical) return null;
  return (
    <span
      className="flex h-7 max-w-40 shrink-0 items-center gap-2 rounded-full border bg-surface px-2.5 text-sm text-muted-foreground"
      title={`Vertical: ${vertical.name_es}`}
      aria-label={`Vertical: ${vertical.name_es}`}
    >
      <span className="size-2 shrink-0 rounded-full" style={{ background: vertical.accent, boxShadow: `0 0 8px ${vertical.accent}` }} />
      <span className="hidden truncate md:inline">{vertical.name_es}</span>
    </span>
  );
}

function Countdown({ onOpen }: { onOpen: () => void }) {
  const { schedule } = useTeam();
  const now = useNow();
  const due = nextDeadline(schedule, now);
  const cur = currentItem(schedule, now);
  const soon = due != null && due.ms < URGENT_SOON_MS;
  return (
    <button
      onClick={onOpen}
      className={cn(
        "flex min-w-0 items-center gap-3 rounded-lg px-3 py-1.5 text-left transition-colors hover:bg-white/[0.04]",
        soon && "bg-white/[0.04]",
      )}
      aria-label="Ver el cronograma de la noche"
    >
      <span className="hidden min-w-0 flex-col leading-tight sm:flex">
        <span className="eyebrow">Ahora</span>
        <span className="max-w-56 truncate text-sm font-medium">{cur?.title_es ?? (schedule?.started ? "Entre etapas" : "Todavía no empezó")}</span>
      </span>
      <span className="hidden h-8 w-px bg-border sm:block" />
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="eyebrow whitespace-nowrap sm:hidden">{due ? "Cierre" : "Sin entregas"}</span>
        <span className="eyebrow hidden sm:inline">{due ? due.item.title_es.split(":")[0] : "Sin entregas pendientes"}</span>
        <span className="flex items-center gap-2">
          {soon && <span className="size-1.5 rounded-full bg-brand" aria-label="Quedan menos de 15 minutos" />}
          <span className={cn("num text-lg whitespace-nowrap", soon ? "font-semibold text-foreground" : "text-foreground")}>{due ? clock(due.ms) : "—"}</span>
        </span>
      </span>
    </button>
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
              <span className="eyebrow">{{ organizer: "Organización", mentor: "Mentores", juror: "Jurado" }[m.from_role]}</span>
              {m.level === "urgent" && <span className="eyebrow text-foreground">Urgente</span>}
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
  const { session, cash, schedule, messages, vertical, achievements, launchWindow } = useTeam();
  const router = useRouter();
  const path = usePathname();
  const launchOpen = useLaunchOpen() && path !== "/equipo/lanzar";
  const [panel, setPanel] = useState<"none" | "messages" | "schedule">("none");
  const { seen, mark } = useSeen(session?.team_id);
  useUnlockToasts(session?.team_id, achievements);
  const unseen = (messages ?? []).filter((m) => !seen.includes(m.id));
  const urgent = unseen.find((m) => m.level === "urgent");
  const low = cash?.runway_launches != null && cash.runway_launches < 1.5;

  return (
    <>
      <header className="sticky top-0 z-30 border-b bg-background">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-3 lg:px-6">
          <Link href="/equipo/lab" className="mr-1 hidden shrink-0 flex-col leading-none sm:flex">
            <span className="num text-sm font-semibold tracking-widest text-brand">GTM LAB</span>
            <span className="mt-1 max-w-32 truncate text-sm text-muted-foreground">{session?.name ?? "\u00a0"}</span>
          </Link>
          <VerticalChip vertical={vertical} />
          <div className="flex min-w-0 flex-1 sm:justify-center">
            <Countdown onOpen={() => setPanel("schedule")} />
          </div>
          <Link
            href="/equipo/caja"
            className="flex shrink-0 flex-col items-end rounded-lg px-3 py-1.5 leading-tight hover:bg-white/[0.04]"
          >
            <span className="eyebrow hidden sm:block">Caja</span>
            <span className={cn("num font-semibold", low ? "text-warning" : "text-foreground")}>
              <span className="sm:hidden">$</span>
              <span className="hidden sm:inline">USD </span>
              {cash ? Math.round(cash.balance_usd).toLocaleString("es-AR") : "—"}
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
          {/* spec 003 FR-07: the consigna, one tap away from every tab */}
          <Button variant="ghost" size="icon" className="shrink-0" asChild>
            <Link href="/equipo/consigna" aria-label="Cómo se juega" title="Cómo se juega">
              <CircleHelp />
            </Link>
          </Button>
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
          <Button
            variant="ghost"
            size="icon"
            aria-label="Salir"
            title="Salir"
            className="hidden shrink-0 lg:inline-flex"
            onClick={() => {
              setSession(null);
              router.replace("/");
            }}
          >
            <LogOut />
          </Button>
        </div>
        <Tabs />
        {urgent && (
          <div className="border-t bg-surface">
            <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-2.5 lg:px-6">
              <span className="size-1.5 shrink-0 rounded-full bg-brand" />
              <span className="eyebrow shrink-0 text-foreground">Aviso</span>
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
      <Sheet open={panel === "schedule"} onOpenChange={(o) => setPanel(o ? "schedule" : "none")}>
        <SheetContent side="top" className="gap-0 border-b bg-background p-0">
          <div className="mx-auto w-full max-w-6xl px-4 pt-5 pb-2 lg:px-6">
            <SheetTitle className="text-lg font-semibold">La noche</SheetTitle>
            <SheetDescription>Etapas, entregas y momentos del evento. La organización puede moverlos.</SheetDescription>
            {schedule && (
              <div className="overflow-x-auto pt-4">
                <div className="min-w-[48rem] px-14">
                  <Timeline schedule={schedule} />
                </div>
              </div>
            )}
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}

function Tabs() {
  const path = usePathname();
  const { cases } = useTeam();
  const open = cases?.filter((c) => c.status === "open").length ?? 0;
  const nav = useRef<HTMLElement>(null);
  // On a phone the tab strip scrolls: keep the current tab in view when the page changes
  useEffect(() => {
    const el = nav.current;
    const cur = el?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!el || !cur) return;
    el.scrollLeft = Math.max(0, cur.offsetLeft - (el.clientWidth - cur.offsetWidth) / 2);
  }, [path]);
  return (
    <nav ref={nav} className="relative mx-auto flex max-w-6xl gap-1 overflow-x-auto px-2 lg:px-4" aria-label="Secciones">
      {TABS.map((t) => {
        const active = path === t.href || ("also" in t && (t.also as readonly string[]).includes(path));
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 font-medium transition-colors",
              active ? "border-foreground text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
            {t.label === "Casos" && open > 0 && (
              <span className="num text-sm text-muted-foreground">{open}</span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

export default function TeamLayout({ children }: { children: React.ReactNode }) {
  return (
    <TeamProvider>
      <div className="flex min-h-dvh flex-col">
        <EventBar />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 lg:px-6 lg:py-8">{children}</main>
      </div>
    </TeamProvider>
  );
}
