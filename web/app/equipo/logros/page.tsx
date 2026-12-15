"use client";

import { AchievementTree } from "@/components/achievement-tree";
import { Failed, Loading } from "@/components/kit";
import { useTeam } from "@/lib/team";

/**
 * Logros (004 FR-08, #77): the team's own achievements tree, full screen. Recognition only (BR-03):
 * nothing here moves cash, the market or the jury's score. Data comes from the shell's 10 s poll.
 */
export default function Logros() {
  const { achievements: tree, achievementsError, refresh } = useTeam();
  if (!tree)
    return (
      <div className="p-4">
        {achievementsError ? <Failed message={achievementsError} retry={refresh} /> : <Loading />}
      </div>
    );

  const special = tree.branches.find((b) => b.id === tree.specialization);
  const total = tree.nodes.length;

  return (
    <div className="absolute inset-0 flex flex-col">
      <div className="border-b bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-baseline gap-x-4 gap-y-1 px-4 py-2.5 lg:px-6">
          <p className="num font-heading text-lg">
            {tree.unlocked_count}
            <span className="text-muted-foreground">/{total}</span>
            <span className="ml-2 font-sans text-base text-muted-foreground">desbloqueados</span>
          </p>
          <p className="text-sm text-muted-foreground">
            {special ? (
              <>
                Tu especialización: <span className="text-foreground">{special.title_es}</span>
              </>
            ) : (
              "Sin especialización todavía: se define por la rama donde más logros desbloquees."
            )}
          </p>
          <p className="hidden text-sm text-muted-foreground md:block">Es reconocimiento: no suma puntos con el jurado ni cambia tu caja.</p>
        </div>
      </div>
      <div className="relative min-h-0 flex-1">
        <AchievementTree tree={tree} />
      </div>
    </div>
  );
}
