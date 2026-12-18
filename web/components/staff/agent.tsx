"use client";

import { Power, RefreshCw, TrendingUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Failed, Panel, Stat } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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
  const [custom, setCustom] = useState("");
  const [reason, setReason] = useState("");
  const [raising, setRaising] = useState(false);
  const warned = useRef<string | null>(null);
  const { reload: refresh } = r;

  // The meter moves while the panel is open: refresh it, and toast once per cap at 95%.
  useEffect(() => {
    const t = setInterval(refresh, 30_000);
    return () => clearInterval(t);
  }, [refresh]);
  const critical = r.data?.critical && !r.data.over_cap ? r.data.cap_usd : null;
  useEffect(() => {
    if (critical && warned.current !== critical) {
      warned.current = critical;
      toast.warning(`El gasto de IA llegó al 95% del tope (USD ${Number(critical)}). Subí el tope para que la IA no se pause.`);
    }
  }, [critical]);

  async function raise(target: number) {
    if (!r.data) return;
    setRaising(true);
    try {
      await post("/organizer/agent/cap", { cap_usd: target, reason: reason.trim() });
      toast.success(`Subiste el tope a USD ${target}.${r.data.enabled ? "" : " Ahora podés prender la IA."}`);
      setCustom("");
      setReason("");
      r.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo subir el tope.");
    } finally {
      setRaising(false);
    }
  }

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
            {r.data.over_cap ? (
              <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-danger">
                El gasto llegó al tope (USD {Number(r.data.cap_usd)}) y la IA se pausó. El juego sigue. Subí el tope para volver a prenderla.
              </p>
            ) : r.data.critical ? (
              <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-danger">
                El gasto llegó al 95% del tope (USD {Number(r.data.cap_usd)}). Subí el tope ahora, si no la IA se pausa sola.
              </p>
            ) : r.data.warning ? (
              <p role="alert" className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
                El gasto llegó al 80% del tope (USD {Number(r.data.cap_usd)}). Al llegar al tope, la IA se pausa sola.
              </p>
            ) : null}
            <p className="text-muted-foreground">
              Pausada, el chat del jurado, los resúmenes nuevos, las sugerencias y el chat de mercado dejan de funcionar. El clasificador,
              las encuestas, los influencers y los casos usan su texto de siempre. El juego sigue.
            </p>
            <div className="space-y-3 rounded-lg border p-3" data-testid="raise-cap">
              <p className="flex items-center gap-1.5 font-medium">
                <TrendingUp className="size-4" aria-hidden />
                Subir tope
              </p>
              <p className="text-sm text-muted-foreground">
                Sin deploy, queda registrado. Máximo: USD {Number(r.data.max_cap_usd)}.
              </p>
              <Input
                aria-label="Motivo"
                placeholder="Motivo (obligatorio)"
                value={reason}
                maxLength={280}
                onChange={(e) => setReason(e.target.value)}
              />
              <div className="flex flex-wrap items-center gap-2">
                {[50, 100].map((n) => {
                  const target = Number(r.data!.cap_usd) + n;
                  return (
                    <Button
                      key={n}
                      variant="outline"
                      disabled={raising || reason.trim().length < 3 || target > Number(r.data!.max_cap_usd)}
                      onClick={() => raise(target)}
                    >
                      +{n}
                    </Button>
                  );
                })}
                <Input
                  aria-label="Tope nuevo en USD"
                  type="number"
                  inputMode="numeric"
                  min={Number(r.data.cap_usd) + 1}
                  max={Number(r.data.max_cap_usd)}
                  placeholder="USD"
                  className="w-28"
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                />
                <Button
                  disabled={
                    raising ||
                    reason.trim().length < 3 ||
                    !(Number(custom) > Number(r.data.cap_usd) && Number(custom) <= Number(r.data.max_cap_usd))
                  }
                  onClick={() => raise(Number(custom))}
                >
                  Subir a ese valor
                </Button>
              </div>
            </div>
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
