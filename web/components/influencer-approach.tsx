"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Field, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, post } from "@/lib/api";
import { usd } from "@/lib/format";
import type { ApproachOptions, ApproachReply } from "@/lib/types";

/**
 * Spec 002 FR-14: approach an influencer with one of four offers and an optional pitch. The reply
 * comes from fit rules on the server, never an LLM (ADR-0001); the price is the published formula
 * times the offer's factor. An accepted deal prices the influencer in the next launch.
 */

const TONE = { accept: "success", counter: "warning", decline: "danger" } as const;
const LABEL = { accept: "Aceptó", counter: "Contraoferta", decline: "Rechazó" } as const;

export function ApproachDialog({
  influencerId,
  name,
  options,
  last,
  onChanged,
}: {
  influencerId: string;
  name: string;
  options: ApproachOptions;
  /** The latest reply from this influencer, if any. */
  last: ApproachReply | null;
  onChanged: () => void;
}) {
  const [approach, setApproach] = useState(options.approaches[0]?.id ?? "");
  const [pitch, setPitch] = useState("");
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<ApproachReply | null>(null);
  const [error, setError] = useState<string | null>(null);
  const prices = options.influencers.find((i) => i.id === influencerId)?.prices ?? {};
  const label = (id: string) => options.approaches.find((a) => a.id === id)?.label_es ?? id;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const r = await post<ApproachReply>("/influencers/approaches", { influencer_id: influencerId, approach, pitch: pitch.trim() || undefined });
      setReply(r);
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "No se pudo enviar.");
    } finally {
      setBusy(false);
    }
  }

  async function takeCounter(id: number) {
    setBusy(true);
    setError(null);
    try {
      const r = await post<ApproachReply>(`/influencers/approaches/${id}/accept`, {});
      setReply(r);
      toast.success("Trato hecho: queda para tu próximo lanzamiento.");
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "No se pudo aceptar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog onOpenChange={(open) => !open && setReply(null)}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          {last ? "Escribirle de nuevo" : "Acercarte"}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{name}</DialogTitle>
          <DialogDescription>Elegí cómo proponerle trabajar juntos. El precio sale de la fórmula y no se negocia: puede aceptar, rechazar o proponerte otra forma.</DialogDescription>
        </DialogHeader>
        {reply ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <Pill tone={TONE[reply.decision]}>{LABEL[reply.decision]}</Pill>
              {reply.price_usd != null && (
                <span className="num text-sm font-medium">
                  {label(reply.offered_approach)}, {usd(reply.price_usd)}
                </span>
              )}
            </div>
            <p className="rounded-lg border bg-muted/40 p-4 text-sm" aria-live="polite">
              {reply.wording}
            </p>
            {reply.decision === "counter" && !reply.counter_of && (
              <Button onClick={() => takeCounter(reply.id)} disabled={busy}>
                Aceptar por {usd(reply.price_usd ?? 0)}
              </Button>
            )}
            {reply.decision !== "decline" && (reply.counter_of || reply.decision === "accept") && (
              <p className="text-sm text-muted-foreground">Se cobra cuando lances, no ahora. Lo vas a ver ya elegido en Lanzar.</p>
            )}
            {error && <p className="text-sm text-danger">{error}</p>}
          </div>
        ) : (
          <div className="space-y-4">
            <Field label="Forma de trabajo" htmlFor="ap-approach">
              <Select value={approach} onValueChange={setApproach}>
                <SelectTrigger id="ap-approach" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {options.approaches.map((a) => (
                    <SelectItem key={a.id} value={a.id}>
                      {a.label_es}, {usd(prices[a.id] ?? 0)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Tu mensaje (opcional)" htmlFor="ap-pitch" hint={`Hasta ${options.pitch_max_chars} letras. Le gusta que le hables de su comunidad y de lo que gana.`}>
              <Textarea id="ap-pitch" rows={3} maxLength={options.pitch_max_chars} value={pitch} onChange={(e) => setPitch(e.target.value)} />
            </Field>
            {error && <p className="text-sm text-danger">{error}</p>}
            <Button onClick={send} disabled={busy}>
              {busy ? "Enviando…" : "Enviar propuesta"}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
