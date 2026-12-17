"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Onboarding, seenKey } from "@/components/onboarding";
import { Button } from "@/components/ui/button";
import { setSession } from "@/lib/api";
import { CurrentHero, Route, SideQuests } from "@/components/journey-hub";
import { STEPS } from "@/lib/journey";
import { useTeam } from "@/lib/team";

/** Spec 005 FR-01..FR-04, FR-06: the home screen of the team app. */
export default function Hub() {
  const router = useRouter();
  const { session, journey, cash } = useTeam();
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
        <div className="mt-3 flex flex-col gap-1 md:flex-row md:items-baseline md:justify-between md:gap-6">
          <p className="text-muted-foreground">Elegí un paso y entrá. Cada uno se abre cuando terminás el anterior.</p>
          <span className="num shrink-0 whitespace-nowrap text-foreground">
            {journey && (
              <>
                {done} de {STEPS.length} listos
                <span aria-hidden> · </span>
              </>
            )}
            <Link href="/equipo/agenda" className="underline underline-offset-4">
              Ver la noche
            </Link>
          </span>
        </div>
      </div>

      <CurrentHero journey={journey} cash={cash} />

      <section aria-label="Camino">
        <Route journey={journey} />
      </section>

      <section aria-labelledby="side-title" className="space-y-4">
        <div>
          <h2 id="side-title" className="text-xl">
            Misiones opcionales
          </h2>
          <p className="mt-1 text-muted-foreground">Siempre abiertas. No frenan tu camino.</p>
        </div>
        <SideQuests />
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
