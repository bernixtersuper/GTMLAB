"use client";

import { Pencil, Plus, Wallet } from "lucide-react";
import { Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateTime, usd } from "@/lib/format";
import { branchTitle, type AchievementBranch, type Vertical } from "@/lib/jury";
import type { StaffTeam } from "@/lib/staff";

function ago(iso: string | null, now: number): string {
  if (!iso) return "Sin actividad";
  const min = Math.round((now - new Date(iso).getTime()) / 60000);
  if (min < 1) return "Recién";
  if (min < 60) return `Hace ${min} min`;
  if (min < 24 * 60) return `Hace ${Math.floor(min / 60)} h`;
  return dateTime(iso);
}

function Checkpoints({ cps }: { cps: NonNullable<StaffTeam["checkpoints"]> }) {
  if (!cps.length) return <span className="text-faint">-</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {cps.map((c) => (
        <span
          key={c.id}
          title={`${c.id}: ${c.status}${c.late ? " (tarde)" : ""}`}
          className="num inline-flex h-6 items-center rounded-md border px-1.5 text-sm text-muted-foreground"
        >
          {c.id}
          <span className={c.late ? "ml-1.5 font-sans text-warning" : "ml-1.5 font-sans text-faint"}>{c.status}</span>
        </span>
      ))}
    </span>
  );
}

export function TeamsTable({
  teams,
  verticals,
  branches,
  canWrite,
  now,
  onOpen,
  onVertical,
  onGrant,
  onCash,
}: {
  teams: StaffTeam[];
  verticals: Record<string, Vertical>;
  branches: AchievementBranch[] | null;
  canWrite: boolean;
  now: number;
  onOpen: (t: StaffTeam) => void;
  onVertical: (t: StaffTeam) => void;
  onGrant?: (t: StaffTeam) => void;
  onCash?: (t: StaffTeam) => void;
}) {
  const has = (k: keyof StaffTeam) => teams.some((t) => t[k] != null);
  return (
    <div className="rounded-xl border bg-surface">
      <Table className="text-base">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-4">Equipo</TableHead>
            <TableHead>Vertical</TableHead>
            <TableHead className="text-right">Logros</TableHead>
            <TableHead>Especialización</TableHead>
            {has("open_cases") && <TableHead className="text-right">Casos abiertos</TableHead>}
            {has("launches_done") && <TableHead className="text-right">Lanzamientos</TableHead>}
            {has("cash_usd") && <TableHead className="text-right">Caja</TableHead>}
            {has("checkpoints") && <TableHead>Checkpoints</TableHead>}
            {has("open_flags") && <TableHead className="text-right">Avisos</TableHead>}
            {has("spent_usd") && <TableHead className="text-right">Gasto LLM</TableHead>}
            {has("last_activity") && <TableHead className="pr-4">Última actividad</TableHead>}
          </TableRow>
        </TableHeader>
        <TableBody>
          {teams.map((t) => {
            const v = t.vertical_id ? verticals[t.vertical_id] : null;
            return (
              <TableRow
                key={t.id}
                onClick={() => onOpen(t)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onOpen(t);
                  }
                }}
                tabIndex={0}
                className="cursor-pointer focus-visible:bg-muted/50 focus-visible:outline-none"
              >
                <TableCell className="pl-4">
                  <span className="block font-medium">{t.name}</span>
                  <span className="num text-sm text-faint">{t.id}</span>
                </TableCell>
                <TableCell>
                  <span className="flex items-center gap-1">
                    {v ? (
                      <span className="inline-flex items-center gap-1.5">
                        <span className="size-2 rounded-full" style={{ background: v.accent }} aria-hidden />
                        {v.name_es}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">{t.vertical_id ?? "Sin elegir"}</span>
                    )}
                    {canWrite && (
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Cambiar la vertical de ${t.name}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onVertical(t);
                        }}
                      >
                        <Pencil />
                      </Button>
                    )}
                  </span>
                </TableCell>
                <TableCell className="num text-right">{t.unlocked_count ?? "-"}</TableCell>
                <TableCell>{branchTitle(branches, t.specialization) ?? <span className="text-faint">-</span>}</TableCell>
                {has("open_cases") && <TableCell className="num text-right">{t.open_cases ?? "-"}</TableCell>}
                {has("launches_done") && (
                  <TableCell className="text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      <span className="num" title={t.extra_launches ? `${t.extra_launches} chance(s) extra de la organización` : undefined}>
                        {t.launches_done ?? 0}/{3 + (t.extra_launches ?? 0)}
                      </span>
                      {canWrite && onGrant && (
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          aria-label={`Dar chances de lanzamiento a ${t.name}`}
                          title="Dar chances de lanzamiento"
                          onClick={(e) => {
                            e.stopPropagation();
                            onGrant(t);
                          }}
                        >
                          <Plus />
                        </Button>
                      )}
                    </span>
                  </TableCell>
                )}
                {has("cash_usd") && (
                  <TableCell className="text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      <span className="num">{usd(t.cash_usd ?? 0)}</span>
                      {canWrite && onCash && (
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          aria-label={`Ajustar la caja de ${t.name}`}
                          title="Ajustar la caja"
                          onClick={(e) => {
                            e.stopPropagation();
                            onCash(t);
                          }}
                        >
                          <Wallet />
                        </Button>
                      )}
                    </span>
                  </TableCell>
                )}
                {has("checkpoints") && (
                  <TableCell>
                    <Checkpoints cps={t.checkpoints ?? []} />
                  </TableCell>
                )}
                {has("open_flags") && (
                  <TableCell className="text-right">
                    {t.open_flags ? <Pill tone="warning">{t.open_flags}</Pill> : <span className="num text-faint">0</span>}
                  </TableCell>
                )}
                {has("spent_usd") && <TableCell className="num text-right">{usd(Number(t.spent_usd ?? 0), true)}</TableCell>}
                {has("last_activity") && <TableCell className="pr-4 text-muted-foreground">{ago(t.last_activity, now)}</TableCell>}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
