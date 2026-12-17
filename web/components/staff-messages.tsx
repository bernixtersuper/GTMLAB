"use client";

import { Bell, TriangleAlert, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { dateTime } from "@/lib/format";
import { messageLink } from "@/lib/message-link";
import { useTeam } from "@/lib/team";
import type { StaffMessage } from "@/lib/types";
import { cn } from "@/lib/utils";

const FROM = { organizer: "Organización", mentor: "Mentores", juror: "Jurado" } as const;
const INFO_MS = 8_000;

function useStored(key: string) {
  const [ids, setIds] = useState<string[]>([]);
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from localStorage
      setIds(JSON.parse(localStorage.getItem(key) ?? "[]"));
    } catch {
      /* private mode: nothing remembered */
    }
  }, [key]);
  const add = (more: string[]) => {
    const next = [...new Set([...ids, ...more])].slice(-200);
    setIds(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  };
  return { ids, add };
}

const toastId = (m: StaffMessage) => `staff-msg-${m.id}`;

function MessageToast({ m, onOpen }: { m: StaffMessage; onOpen: () => void }) {
  const urgent = m.level === "urgent";
  const link = messageLink(m.link);
  const router = useRouter();
  return (
    <div
      role={urgent ? "alert" : "status"}
      aria-live={urgent ? "assertive" : "polite"}
      className={cn(
        "relative flex w-[min(24rem,calc(100vw-2rem))] gap-3 rounded-xl border p-4 pr-10 shadow-lg max-sm:pr-12",
        urgent ? "border-danger bg-[color-mix(in_srgb,var(--destructive)_16%,var(--popover))]" : "border-section/50 bg-popover",
      )}
    >
      {urgent && <TriangleAlert className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden />}
      <div className="min-w-0">
        <p className={cn("text-sm font-semibold", urgent ? "text-danger" : "text-section")}>
          {urgent && "Urgente · "}
          {FROM[m.from_role]}
        </p>
        <p className="mt-1 text-foreground">{m.body}</p>
        {link && (
          <button
            className="mt-2 text-sm font-medium text-foreground underline underline-offset-4"
            onClick={() => {
              onOpen();
              toast.dismiss(toastId(m));
              router.push(link.href);
            }}
          >
            {link.label}
          </button>
        )}
      </div>
      <button
        aria-label="Cerrar aviso"
        onClick={() => toast.dismiss(toastId(m))}
        className="absolute top-2 right-2 rounded p-1.5 text-muted-foreground hover:bg-white/[0.08] hover:text-foreground"
      >
        <X className="size-4" />
      </button>
    </div>
  );
}

function Panel({ messages, newIds, onClose }: { messages: StaffMessage[]; newIds: string[]; onClose: () => void }) {
  const sorted = [...messages].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <SheetContent side="right" className="w-full gap-0 border-l bg-background p-0 max-sm:data-[side=right]:w-full! sm:max-w-md">
      <div className="border-b px-5 py-4">
        <SheetTitle className="text-lg font-semibold">Mensajes del staff</SheetTitle>
        <SheetDescription>Avisos de la organización, mentores y jurado.</SheetDescription>
      </div>
      <div className="flex-1 space-y-2 overflow-y-auto p-4">
        {sorted.length === 0 && <p className="py-8 text-center text-muted-foreground">Todavía no hay mensajes.</p>}
        {sorted.map((m) => {
          const urgent = m.level === "urgent";
          const unread = newIds.includes(m.id);
          const link = messageLink(m.link);
          return (
            <div
              key={m.id}
              data-unread={unread || undefined}
              className={cn(
                "rounded-xl border p-4",
                urgent ? "border-l-4 border-danger/40 border-l-danger bg-danger-soft" : "bg-surface",
                !urgent && unread && "border-section/50 bg-surface-2",
                !unread && "opacity-80",
              )}
            >
              <div className="flex items-center gap-2 max-sm:flex-wrap">
                <span className="text-sm font-medium text-muted-foreground">{FROM[m.from_role]}</span>
                {urgent && <span className="text-sm font-semibold text-danger">Urgente</span>}
                {unread && <span className="rounded-full bg-foreground px-1.5 text-xs font-medium text-background">Nuevo</span>}
                <span className="num ml-auto text-sm whitespace-nowrap text-muted-foreground">{dateTime(m.created_at)}</span>
              </div>
              <p className="mt-1.5">{m.body}</p>
              {link && (
                <Link href={link.href} onClick={onClose} className="mt-2 inline-block text-sm font-medium underline-offset-4 hover:underline">
                  {link.label}
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </SheetContent>
  );
}

/**
 * #130: staff messages in the team shell. Toast on arrival (urgent ones stay until closed), the
 * bell with the unread count (turns red while an urgent one is unread) and the side panel.
 */
export function StaffMessages() {
  const { session, messages } = useTeam();
  const teamId = session?.team_id;
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState<string[]>([]); // unread when the panel opened
  const read = useStored(`gtmlab.seen.${teamId ?? "-"}`);
  const toasted = `gtmlab.toasted.${teamId ?? "-"}`;

  // Toast only what arrives after the page opened. First sight of a team stores the backlog silently.
  const markRead = useRef(read.add);
  useEffect(() => {
    markRead.current = read.add;
  });
  useEffect(() => {
    if (!teamId || !messages) return;
    let stored: string[] | null = null;
    try {
      const raw = localStorage.getItem(toasted);
      stored = raw ? (JSON.parse(raw) as string[]) : null;
    } catch {
      return;
    }
    const fresh = stored ? messages.filter((m) => !stored.includes(m.id) && !read.ids.includes(m.id)) : [];
    for (const m of [...fresh].reverse())
      toast.custom(() => <MessageToast m={m} onOpen={() => markRead.current([m.id])} />, {
        id: toastId(m),
        duration: m.level === "urgent" ? Infinity : INFO_MS,
      });
    if (stored && fresh.length === 0) return;
    try {
      localStorage.setItem(toasted, JSON.stringify([...new Set([...(stored ?? []), ...messages.map((m) => m.id)])].slice(-300)));
    } catch {
      /* ignore */
    }
  }, [teamId, messages, toasted, read.ids]);

  const all = messages ?? [];
  const unread = all.filter((m) => !read.ids.includes(m.id));
  const urgent = unread.some((m) => m.level === "urgent");

  // Tab title: "(2) GTM Lab"; for an urgent one it flashes while the tab is hidden.
  useEffect(() => {
    const base = document.title.replace(/^\(\d+\)\s/, "");
    const counted = unread.length ? `(${unread.length}) ${base}` : base;
    document.title = counted;
    if (!urgent) return;
    let on = false;
    const t = setInterval(() => {
      on = document.visibilityState === "hidden" && !on;
      document.title = on ? "⚠ Mensaje urgente" : counted;
    }, 1_000);
    return () => {
      clearInterval(t);
      document.title = base;
    };
  }, [unread.length, urgent]);

  function openPanel() {
    setHighlight(unread.map((m) => m.id));
    setOpen(true);
    read.add(all.map((m) => m.id));
    for (const m of all) toast.dismiss(toastId(m));
  }

  return (
    <>
      <Button
        variant="ghost"
        size="icon"
        className={cn(
          "relative shrink-0",
          urgent && "bg-destructive text-background hover:bg-destructive/90 hover:text-background",
        )}
        aria-label={`Mensajes${unread.length ? `, ${unread.length} sin leer${urgent ? ", hay uno urgente" : ""}` : ""}`}
        onClick={openPanel}
      >
        <Bell />
        {unread.length > 0 && (
          <span
            aria-hidden
            className={cn(
              "num absolute -top-0.5 -right-0.5 grid min-w-5 place-items-center rounded-full px-1 text-xs leading-5 font-semibold",
              urgent ? "bg-background text-danger ring-1 ring-danger" : "bg-section text-background",
            )}
          >
            {unread.length > 9 ? "9+" : unread.length}
          </span>
        )}
      </Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <Panel messages={all} newIds={highlight} onClose={() => setOpen(false)} />
      </Sheet>
    </>
  );
}
