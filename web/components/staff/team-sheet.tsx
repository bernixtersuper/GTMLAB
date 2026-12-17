"use client";

import { Presentation } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AchievementsView } from "@/components/jury/achievements";
import { Failed } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { api, ApiError } from "@/lib/api";
import type { AchievementNode, AchievementTree, Vertical } from "@/lib/jury";
import type { StaffTeam } from "@/lib/staff";
import { AwardDialog } from "./dialogs";
import { JourneyPanel } from "./journey";

/** A team's whole tree; organisers award or revoke the `staff` nodes (FR-07, FR-13). */
export function TeamSheet({
  team,
  vertical,
  canWrite,
  onClose,
  onChanged,
  onOverrideVertical,
}: {
  team: StaffTeam | null;
  vertical: Vertical | null;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
  onOverrideVertical: () => void;
}) {
  const [tree, setTree] = useState<{ id: string; tree: AchievementTree } | null>(null);
  const [error, setError] = useState<{ id: string; message: string } | null>(null);
  const [tick, setTick] = useState(0);
  const [target, setTarget] = useState<{ node: AchievementNode; action: "award" | "revoke" } | null>(null);
  const id = team?.id ?? null;

  useEffect(() => {
    if (!id) return;
    let live = true;
    api<AchievementTree>(`/jury/teams/${encodeURIComponent(id)}/achievements`).then(
      (t) => {
        if (!live) return;
        setTree({ id, tree: t });
        setError(null);
      },
      (e) => live && setError({ id, message: e instanceof ApiError ? e.message : "No se pudo cargar." }),
    );
    return () => {
      live = false;
    };
  }, [id, tick]);

  const mine = tree && tree.id === id ? tree.tree : null;
  const err = error && error.id === id ? error.message : null;

  return (
    <Sheet open={!!team} onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full gap-0 sm:max-w-lg">
        <SheetHeader className="border-b">
          <SheetTitle className="font-heading text-lg">{team?.name}</SheetTitle>
          <SheetDescription className="flex flex-wrap items-center gap-2">
            <span className="num">{team?.id}</span>
            {vertical ? (
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2 rounded-full" style={{ background: vertical.accent }} aria-hidden />
                {vertical.name_es}
              </span>
            ) : (
              <span>Sin vertical</span>
            )}
            {canWrite && (
              <Button variant="link" size="xs" className="h-auto px-0" onClick={onOverrideVertical}>
                Cambiar
              </Button>
            )}
          </SheetDescription>
          {id && (
            <div>
              <Button variant="outline" size="sm" asChild>
                <Link href={`/staff/slide?team=${encodeURIComponent(id)}`}>
                  <Presentation /> Slide sorpresa
                </Link>
              </Button>
            </div>
          )}
        </SheetHeader>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {id && team && <JourneyPanel teamId={id} teamName={team.name} canWrite={canWrite} />}
          {err ? (
            <Failed message={err} retry={() => setTick((t) => t + 1)} />
          ) : !mine ? (
            <p className="py-10 text-center text-muted-foreground">Cargando logros…</p>
          ) : (
            <AchievementsView
              tree={mine}
              mode="all"
              action={(n) =>
                n.kind !== "staff" ? null : canWrite ? (
                  n.state === "unlocked" ? (
                    <Button size="xs" variant="ghost" onClick={() => setTarget({ node: n, action: "revoke" })}>
                      Revocar
                    </Button>
                  ) : (
                    <Button size="xs" variant="outline" onClick={() => setTarget({ node: n, action: "award" })}>
                      Otorgar
                    </Button>
                  )
                ) : null
              }
            />
          )}
          {!canWrite && mine && (
            <p className="mt-6 text-sm text-muted-foreground">Solo la organización otorga o revoca logros de staff.</p>
          )}
        </div>
        {id && (
          <AwardDialog
            teamId={id}
            target={target}
            onClose={() => setTarget(null)}
            onDone={(t) => {
              setTree({ id, tree: t });
              onChanged();
            }}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}
