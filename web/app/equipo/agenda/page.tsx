"use client";

import { NightView } from "@/components/agenda-night";
import { useTeam } from "@/lib/team";

/** The whole night, in detail. The header dropdown carries the summary and links here. */
export default function Agenda() {
  const { schedule } = useTeam();
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <div>
        <h1 className="text-3xl sm:text-4xl">La noche</h1>
        <p className="mt-3 max-w-2xl text-muted-foreground">Etapas, entregas y momentos del evento, en orden. Tocá cualquiera para ver el detalle. La organización puede mover los horarios.</p>
      </div>
      {schedule ? <NightView schedule={schedule} /> : <div className="h-96" aria-busy="true" />}
    </div>
  );
}
