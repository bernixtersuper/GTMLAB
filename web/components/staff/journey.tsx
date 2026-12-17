"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError, post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { STEP_BY_ID, type JourneyStep } from "@/lib/journey";

type Unlock = { id: number; step: string; reason: string; created_by: string; created_at: string };
type View = { steps: JourneyStep[]; unlocks: Unlock[] };

const STATUS_ES = { done: "Listo", current: "Abierto", locked: "Cerrado" } as const;

/**
 * Spec 005 FR-05: where each team is on the guided path, and (organizers) a way to open a step or
 * all of them. The jury decides who performed best; this only unblocks the navigation.
 */
export function JourneyPanel({ teamId, teamName, canWrite }: { teamId: string; teamName: string; canWrite: boolean }) {
  const [view, setView] = useState<{ id: string; v: View } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [target, setTarget] = useState<{ step: string; label: string } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api<View>(`/organizer/teams/${encodeURIComponent(teamId)}/journey`).then(
      (v) => {
        if (!live) return;
        setView({ id: teamId, v });
        setError(null);
      },
      (e) => live && setError(e instanceof ApiError ? e.message : "No se pudo cargar el avance."),
    );
    return () => {
      live = false;
    };
  }, [teamId, tick]);

  async function submit() {
    if (!target || !reason.trim()) return;
    setBusy(true);
    try {
      await post(`/organizer/teams/${encodeURIComponent(teamId)}/journey/unlock`, { step: target.step, reason: reason.trim() });
      toast.success(`Abriste ${target.label} para ${teamName}.`);
      setTarget(null);
      setReason("");
      setTick((t) => t + 1);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo abrir.");
    } finally {
      setBusy(false);
    }
  }

  const v = view && view.id === teamId ? view.v : null;
  return (
    <section aria-labelledby="journey-title" className="mb-6 rounded-xl border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 id="journey-title" className="font-heading text-base">
          Avance en el camino
        </h3>
        {canWrite && (
          <Button size="xs" variant="outline" onClick={() => setTarget({ step: "*", label: "todos los pasos" })}>
            Abrir todo
          </Button>
        )}
      </div>
      {error ? (
        <p className="mt-3 text-sm text-danger">{error}</p>
      ) : !v ? (
        <p className="mt-3 text-sm text-muted-foreground">Cargando…</p>
      ) : (
        <ul className="mt-3 divide-y">
          {v.steps.map((s) => (
            <li key={s.id} className="flex items-center gap-3 py-2">
              <span className="min-w-0 flex-1">{STEP_BY_ID[s.id].title}</span>
              <span className="text-sm text-muted-foreground">
                {STATUS_ES[s.status]}
                {s.override && " (staff)"}
              </span>
              {canWrite && s.status === "locked" && (
                <Button size="xs" variant="ghost" onClick={() => setTarget({ step: s.id, label: STEP_BY_ID[s.id].title })}>
                  Abrir
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {v && v.unlocks.length > 0 && (
        <details className="mt-3 text-sm text-muted-foreground">
          <summary className="cursor-pointer">Aperturas registradas ({v.unlocks.length})</summary>
          <ul className="mt-2 space-y-1.5">
            {v.unlocks.map((u) => (
              <li key={u.id}>
                <span className="text-foreground">{u.step === "*" ? "Todos los pasos" : STEP_BY_ID[u.step as JourneyStep["id"]]?.title}</span>
                {" · "}
                {u.created_by} · <span className="num">{dateTime(u.created_at)}</span>
                <br />“{u.reason}”
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-3 text-sm text-muted-foreground">El jurado decide quién lo hizo mejor. Abrir un paso no suma ni resta puntos.</p>

      <Dialog open={!!target} onOpenChange={(o) => !o && setTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Abrir {target?.label}</DialogTitle>
            <DialogDescription>
              {teamName}. Queda registrado con tu nombre y el motivo. El equipo no pierde lo que ya hizo.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="journey-reason">Motivo</Label>
            <Textarea
              id="journey-reason"
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ej.: se les trabó el formulario y el tiempo corre"
            />
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setTarget(null)}>
              Cancelar
            </Button>
            <Button onClick={submit} disabled={!reason.trim() || busy}>
              {busy ? "Guardando…" : "Abrir"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
