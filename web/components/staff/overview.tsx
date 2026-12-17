"use client";

import { Trophy } from "lucide-react";
import { useMemo } from "react";
import { BranchIcon, RecognitionLabel } from "@/components/jury/achievements";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { branchTitle } from "@/lib/jury";
import type { AchievementsOverview } from "@/lib/staff";
import { cn } from "@/lib/utils";

/** Every team by branch (FR-09), for recognition at the closing. */
export function AchievementsOverviewView({ data, onOpen }: { data: AchievementsOverview; onOpen: (teamId: string) => void }) {
  const { counts, totals, max, leaders } = useMemo(() => {
    const branchOf = Object.fromEntries(data.achievements.map((a) => [a.id, a.branch]));
    const totals = Object.fromEntries(data.branches.map((b) => [b.id, data.achievements.filter((a) => a.branch === b.id).length]));
    const counts: Record<string, Record<string, number>> = {};
    for (const t of data.teams) {
      counts[t.team_id] = Object.fromEntries(data.branches.map((b) => [b.id, 0]));
      for (const id of t.unlocked) {
        const b = branchOf[id];
        if (b) counts[t.team_id][b] = (counts[t.team_id][b] ?? 0) + 1;
      }
    }
    const max = Object.fromEntries(data.branches.map((b) => [b.id, Math.max(0, ...data.teams.map((t) => counts[t.team_id][b.id]))]));
    const leaders = Object.fromEntries(
      data.branches.map((b) => [
        b.id,
        data.teams
          .map((t) => ({ t, n: counts[t.team_id][b.id] }))
          .filter((x) => x.n > 0)
          .sort((a, z) => z.n - a.n || a.t.name.localeCompare(z.t.name))
          .slice(0, 3),
      ]),
    );
    return { counts, totals, max, leaders };
  }, [data]);

  return (
    <div className="space-y-8">
      <RecognitionLabel />

      <section>
        <h3 className="mb-1">Más nodos por rama</h3>
        <p className="mb-3 text-sm text-faint">Referencia, no resultado: el jurado decide quién lo hizo mejor.</p>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {data.branches.map((b) => (
            <div key={b.id} className="rounded-xl border bg-surface p-4">
              <p className="flex items-center gap-2 font-medium">
                <BranchIcon name={b.icon} className="size-4 text-muted-foreground" />
                {b.title_es}
              </p>
              {leaders[b.id].length ? (
                <ol className="mt-3 space-y-1.5">
                  {leaders[b.id].map(({ t, n }, i) => (
                    <li key={t.team_id}>
                      <button onClick={() => onOpen(t.team_id)} className="flex w-full items-center gap-2 rounded-md text-left hover:text-foreground">
                        <span className="num w-4 text-sm text-faint">{i + 1}</span>
                        {n === max[b.id] && <Trophy className="size-3.5 text-muted-foreground" aria-label="Más nodos en la rama" />}
                        <span className="min-w-0 flex-1 truncate">{t.name}</span>
                        <span className="num text-sm text-muted-foreground">
                          {n}/{totals[b.id]}
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="mt-3 text-sm text-muted-foreground">Nadie desbloqueó nodos todavía.</p>
              )}
            </div>
          ))}
        </div>
      </section>

      <section>
        <h3 className="mb-3">Equipos por rama</h3>
        <div className="rounded-xl border bg-surface">
          <Table className="text-base">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-4">Equipo</TableHead>
                {data.branches.map((b) => (
                  <TableHead key={b.id} className="text-right">
                    {b.title_es}
                    <span className="num ml-1 text-faint">/{totals[b.id]}</span>
                  </TableHead>
                ))}
                <TableHead className="text-right">Total</TableHead>
                <TableHead className="pr-4">Especialización</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.teams.map((t) => (
                <TableRow key={t.team_id} className="cursor-pointer" onClick={() => onOpen(t.team_id)}>
                  <TableCell className="pl-4 font-medium">{t.name}</TableCell>
                  {data.branches.map((b) => {
                    const n = counts[t.team_id][b.id];
                    const top = n > 0 && n === max[b.id];
                    return (
                      <TableCell key={b.id} className="text-right">
                        <span
                          className={cn(
                            "num inline-flex min-w-8 justify-end rounded-md px-1.5",
                            n === 0 && "text-faint",
                            top && "bg-surface-2 font-semibold text-foreground",
                          )}
                        >
                          {n}
                        </span>
                      </TableCell>
                    );
                  })}
                  <TableCell className="num text-right font-semibold">{t.unlocked_count}</TableCell>
                  <TableCell className="pr-4">{branchTitle(data.branches, t.specialization) ?? <span className="text-faint">-</span>}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>
    </div>
  );
}
