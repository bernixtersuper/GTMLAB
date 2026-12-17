"use client";

import { Power, RefreshCw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Failed, Panel, Stat } from "@/components/kit";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogConfirmFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { post } from "@/lib/api";
import { usd } from "@/lib/format";
import { useResource } from "@/lib/jury";
import type { AgentStatus } from "@/lib/staff";

/** Kill switch and spend (001/FR-17), plus config reloads. Organisers only. */
export function AgentPanel() {
  const r = useResource<AgentStatus>("/organizer/agent");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reloading, setReloading] = useState<string | null>(null);

  async function toggle() {
    if (!r.data) return;
    const next = !r.data.enabled;
    setBusy(true);
    try {
      await post("/organizer/agent", { enabled: next });
      toast.success(next ? "Prendiste el agente del jurado." : "Pausaste el agente del jurado.");
      r.reload();
      setConfirm(false);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo cambiar.");
    } finally {
      setBusy(false);
    }
  }

  async function reload(kind: "verticals" | "achievements" | "checkpoints" | "cases") {
    setReloading(kind);
    try {
      const res = await post<Record<string, unknown>>(`/organizer/${kind}/reload`, {});
      const v = Object.values(res ?? {})[0];
      const n = Array.isArray(v) ? v.length : typeof v === "number" ? v : null;
      toast.success(`Recargaste ${LABEL[kind]}${n != null ? ` (${n})` : ""}.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo recargar.");
    } finally {
      setReloading(null);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Panel className="space-y-4">
        <h3>Agente del jurado</h3>
        {r.error ? (
          <Failed message={r.error.message} retry={r.reload} />
        ) : !r.data ? (
          <p className="text-muted-foreground">Cargando…</p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Stat
                label="Estado"
                value={r.data.enabled ? "Prendido" : "Pausado"}
                tone={r.data.enabled ? "success" : "warning"}
              />
              <Stat
                label="Gasto LLM total"
                value={usd(Number(r.data.spent_usd), true)}
                hint={`Tope del evento: USD ${Number(r.data.cap_usd)}`}
                tone={r.data.warning ? "warning" : undefined}
              />
            </div>
            {r.data.warning && (
              <p role="alert" className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
                El gasto llegó al 80% del tope (USD {Number(r.data.cap_usd)}). Al llegar al tope, el agente se pausa solo.
              </p>
            )}
            <p className="text-muted-foreground">
              Pausado, el chat del jurado y los resúmenes nuevos dejan de funcionar. Los resúmenes ya generados, los logros y las
              líneas de tiempo siguen disponibles.
            </p>
            <Button variant={r.data.enabled ? "destructive" : "default"} onClick={() => setConfirm(true)}>
              <Power />
              {r.data.enabled ? "Pausar el agente" : "Prender el agente"}
            </Button>
          </>
        )}
      </Panel>

      <Panel className="space-y-4">
        <h3>Configuración</h3>
        <p className="text-muted-foreground">Volvé a leer los archivos de config sin reiniciar el servidor.</p>
        <div className="flex flex-wrap gap-2">
          {(["verticals", "achievements"] as const).map((k) => (
            <Button key={k} variant="outline" onClick={() => reload(k)} disabled={reloading != null}>
              <RefreshCw className={reloading === k ? "animate-spin" : undefined} />
              Recargar {LABEL[k]}
            </Button>
          ))}
        </div>
      </Panel>

      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{r.data?.enabled ? "¿Pausar el agente?" : "¿Prender el agente?"}</DialogTitle>
            <DialogDescription>
              {r.data?.enabled
                ? "El jurado no va a poder hacer preguntas hasta que lo vuelvas a prender."
                : "El jurado vuelve a poder hacer preguntas y generar resúmenes."}
            </DialogDescription>
          </DialogHeader>
          <DialogConfirmFooter
            cancelLabel="Cancelar"
            onCancel={() => setConfirm(false)}
            onConfirm={toggle}
            confirmDisabled={busy}
            confirmLabel={busy ? "Guardando…" : r.data?.enabled ? "Pausar" : "Prender"}
          />
        </DialogContent>
      </Dialog>
    </div>
  );
}

const LABEL: Record<string, string> = {
  verticals: "verticales",
  achievements: "logros",
  checkpoints: "checkpoints",
  cases: "casos",
};
