"use client";

import { Check, Lock, LogOut, Play } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Onboarding, seenKey } from "@/components/onboarding";
import { Button } from "@/components/ui/button";
import { setSession } from "@/lib/api";
import { SIDE_QUESTS, STEPS, unlockHint, type JourneyStep, type StepMeta } from "@/lib/journey";
import { useTeam } from "@/lib/team";
import { cn } from "@/lib/utils";

const STATUS_ES = { done: "Listo", current: "Para resolver", locked: "Cerrado" } as const;

function Tile({ meta, step, journey, n }: { meta: StepMeta; step: JourneyStep | undefined; journey: JourneyStep[]; n: number }) {
  const status = step?.status ?? "locked";
  const locked = status === "locked";
  const body = (
    <>
      <div className="flex items-center justify-between gap-2">
        <span className="num text-sm text-faint" aria-hidden>
          {String(n).padStart(2, "0")}
        </span>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-sm",
            status === "current" && "border-foreground text-foreground",
            status === "done" && "border-success/40 text-success",
            locked && "text-muted-foreground",
          )}
        >
          {status === "done" && <Check className="size-3.5" />}
          {locked && <Lock className="size-3.5" />}
          {status === "current" && <Play className="size-3.5" />}
          {STATUS_ES[status]}
        </span>
      </div>
      <h3 className="mt-6 font-heading text-2xl">{meta.title}</h3>
      <p className="mt-2 text-muted-foreground">{locked && step ? unlockHint(step, journey) : meta.goal}</p>
      {step?.override && <p className="mt-3 text-sm text-warning">Te lo abrió la organización.</p>}
    </>
  );
  const base = "flex min-h-48 flex-col rounded-2xl border p-5 text-left transition-colors";
  if (locked)
    return (
      <div className={cn(base, "bg-background opacity-70")} aria-disabled="true">
        {body}
      </div>
    );
  return (
    <Link
      href={meta.href}
      className={cn(base, "bg-surface hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2", status === "current" && "border-foreground")}
    >
      {body}
    </Link>
  );
}

/** Spec 005 FR-01..FR-04, FR-06: the home screen of the team app. */
export default function Hub() {
  const router = useRouter();
  const { session, journey } = useTeam();
  const [intro, setIntro] = useState(false);
  const teamId = session?.team_id;

  useEffect(() => {
    if (!teamId) return;
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- first visit is read once from localStorage
      if (!localStorage.getItem(seenKey(teamId))) setIntro(true);
    } catch {
      /* private mode: no onboarding rather than one on every visit */
    }
  }, [teamId]);

  function closeIntro() {
    setIntro(false);
    try {
      localStorage.setItem(seenKey(teamId), "1");
    } catch {
      /* ignore */
    }
  }

  const done = journey?.filter((j) => j.status === "done").length ?? 0;
  return (
    <div className="space-y-10">
      <Onboarding open={intro} onClose={closeIntro} />
      <div>
        <h1 className="text-3xl sm:text-4xl">{session?.name ? `Hola, ${session.name}` : "Tu camino"}</h1>
        <p className="mt-3 max-w-2xl text-muted-foreground">
          Elegí un paso y entrá. Cada uno se abre cuando terminás el anterior.
          {journey && (
            <span className="num ml-2 text-foreground">
              {done} de {STEPS.length} listos
            </span>
          )}
        </p>
      </div>

      <section aria-label="Camino principal" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((m, i) => (
          <Tile key={m.id} meta={m} step={journey?.find((j) => j.id === m.id)} journey={journey ?? []} n={i + 1} />
        ))}
      </section>

      <section aria-labelledby="side-title" className="space-y-3">
        <div>
          <h2 id="side-title" className="text-xl">
            Misiones opcionales
          </h2>
          <p className="mt-1 text-muted-foreground">Siempre abiertas. No frenan tu camino.</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {SIDE_QUESTS.map((q) => (
            <Link key={q.id} href={q.href} className="rounded-2xl border bg-surface p-4 transition-colors hover:bg-surface-2">
              <h3 className="font-heading text-lg">{q.title}</h3>
              <p className="mt-1 text-muted-foreground">{q.goal}</p>
            </Link>
          ))}
        </div>
      </section>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t pt-6">
        <p className="max-w-2xl text-muted-foreground">
          El jurado decide quién lo hizo mejor. La IA y el lab te guían, pero nunca tienen la última palabra.
        </p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setIntro(true)}>
            Ver la introducción
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setSession(null);
              router.replace("/");
            }}
          >
            <LogOut /> Salir
          </Button>
        </div>
      </footer>
    </div>
  );
}
