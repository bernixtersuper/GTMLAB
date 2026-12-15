"use client";

import { AchievementTree } from "@/components/achievement-tree";
import { Failed, Loading } from "@/components/kit";
import { useTeam } from "@/lib/team";

/**
 * Logros (004 FR-08): the team's own achievements tree. Recognition only (BR-03): nothing here
 * moves cash, the market or the jury's score. Data comes from the shell's 10 s poll.
 */
export default function Logros() {
  const { achievements: tree, achievementsError, refresh } = useTeam();
  if (!tree) return achievementsError ? <Failed message={achievementsError} retry={refresh} /> : <Loading />;

  const special = tree.branches.find((b) => b.id === tree.specialization);
  const total = tree.nodes.length;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="min-w-0 max-w-2xl">
          <p className="eyebrow">Logros</p>
          <h2 className="mt-1">
            {special ? (
              <>
                Tu especialización: <span className="text-foreground">{special.title_es}</span>
              </>
            ) : (
              "Todavía no tenés una especialización"
            )}
          </h2>
          <p className="mt-2 text-muted-foreground">
            {special
              ? "Es la rama donde más logros desbloqueaste. Si empatás con otra, no se muestra ninguna."
              : `Se define por la rama donde más logros desbloquees. Elegí dónde poner el foco: ${new Intl.ListFormat("es", { type: "disjunction" }).format(tree.branches.map((b) => b.title_es.toLowerCase()))}.`}
          </p>
        </div>
        <div className="rounded-xl border bg-surface px-4 py-3">
          <p className="text-sm text-muted-foreground">Desbloqueados</p>
          <p className="num mt-0.5 font-heading text-2xl">
            {tree.unlocked_count}
            <span className="text-muted-foreground">/{total}</span>
          </p>
        </div>
      </div>

      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <span className="size-1.5 shrink-0 rounded-full bg-faint" aria-hidden />
        Es reconocimiento: no suma puntos con el jurado ni cambia tu caja o el mercado.
      </p>

      <AchievementTree tree={tree} />
    </div>
  );
}
