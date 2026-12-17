"use client";

import { LockOpen } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";
import { journeyState, newlyUnlocked, STEP_BY_ID, type JourneyState, type StepId } from "@/lib/journey";
import { sectionColor } from "@/lib/section";
import { useTeam } from "@/lib/team";

/** Fired on `window` when steps unlock while the hub is open; the hub plays the animation (005 FR-07). */
export const UNLOCK_EVENT = "gtmlab:step-unlocked";

/**
 * 005 FR-07: compare the journey with the last one stored for this team in localStorage. A step that went
 * from locked to current is announced once: on the hub as an animation, anywhere else as a toast linking
 * to the hub. The first time a browser sees a team the state is stored without announcing anything.
 */
export function useStepUnlocks() {
  const { session, journey } = useTeam();
  const path = usePathname();
  const router = useRouter();
  const teamId = session?.team_id;
  useEffect(() => {
    if (!teamId || !journey) return;
    const key = `gtmlab.journey.${teamId}`;
    let prev: JourneyState | null = null;
    try {
      const raw = localStorage.getItem(key);
      prev = raw ? (JSON.parse(raw) as JourneyState) : null;
    } catch {
      return; /* private mode: no announcements rather than repeated ones */
    }
    const fresh = newlyUnlocked(prev, journey);
    try {
      localStorage.setItem(key, JSON.stringify(journeyState(journey)));
    } catch {
      /* ignore */
    }
    if (fresh.length === 0) return;
    if (path === "/equipo") {
      window.dispatchEvent(new CustomEvent<StepId[]>(UNLOCK_EVENT, { detail: fresh }));
      return;
    }
    for (const id of fresh)
      toast(`Se desbloqueó ${STEP_BY_ID[id].title} →`, {
        icon: <LockOpen className="size-4" style={{ color: sectionColor(id) }} />,
        action: { label: "Ver", onClick: () => router.push("/equipo") },
      });
  }, [teamId, journey, path, router]);
}
