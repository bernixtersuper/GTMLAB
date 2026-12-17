"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Chips, Field, Load, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { dateTime, timeLeft } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { Checkpoint, Launch } from "@/lib/types";

const TONE: Record<string, "neutral" | "accent" | "success" | "warning" | "danger"> = {
  pendiente: "accent",
  entregado: "neutral",
  aprobado: "success",
  "a mejorar": "warning",
  rechazado: "danger",
};

function SubmitForm({ cp, launches, onDone }: { cp: Checkpoint; launches: Launch[]; onDone: () => void }) {
  const { refresh } = useTeam();
  const [v, setV] = useState<Record<string, string>>({});
  const [ev, setEv] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const ok = cp.deliverables.filter((d) => d.required).every((d) => (v[d.key] ?? "").trim().length > 0);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const deliverables = Object.fromEntries(Object.entries(v).filter(([, t]) => t.trim()));
      await post("/submissions", { checkpoint_id: cp.id, deliverables, evidence: ev.map((n) => ({ type: "launch", id: n })) });
      toast.success("Entrega enviada. El jurado la va a revisar.");
      await refresh();
      onDone();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo enviar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-5 space-y-5 border-t pt-5">
      {cp.deliverables.map((d) => (
        <Field key={d.key} label={`${d.label_es}${d.required ? "" : " (opcional)"}`} htmlFor={`d-${cp.id}-${d.key}`}>
          <Textarea id={`d-${cp.id}-${d.key}`} rows={3} value={v[d.key] ?? ""} onChange={(e) => setV({ ...v, [d.key]: e.target.value })} />
        </Field>
      ))}
      {launches.length > 0 && (
        <Field label="Evidencia">
          <Chips options={launches.map((l) => String(l.launch_no))} value={ev} onChange={setEv} render={(n) => `Lanzamiento ${n}`} />
        </Field>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!ok || busy}>
          {busy ? "Enviando…" : "Enviar entrega"}
        </Button>
        {cp.minutes_left < 0 && <p className="text-sm text-warning">El plazo pasó: se envía marcada como tarde.</p>}
      </div>
    </form>
  );
}

function CheckpointCard({ cp, launches, reload }: { cp: Checkpoint; launches: Launch[]; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const canSubmit = cp.status === "pendiente" || cp.status === "a mejorar";
  return (
    <Panel className="border-t-2 border-t-section">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={TONE[cp.status] ?? "neutral"}>{cp.status[0].toUpperCase() + cp.status.slice(1)}</Pill>
        {cp.late && <Pill tone="warning">Tarde</Pill>}
        <span className="num text-sm text-muted-foreground">
          {cp.status === "pendiente" ? `${timeLeft(cp.minutes_left)}, ` : ""}vence {dateTime(cp.due_at)}
        </span>
      </div>
      <p className="mt-2 font-heading text-lg">{cp.title}</p>
      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-muted-foreground">
        {cp.deliverables.map((d) => (
          <li key={d.key}>
            {d.label_es}
            {!d.required && " (opcional)"}
          </li>
        ))}
      </ul>
      {cp.juror_comment && (
        <div className="mt-4 rounded-lg bg-muted px-4 py-3">
          <p className="text-sm text-muted-foreground">Comentario del jurado</p>
          <p>{cp.juror_comment}</p>
        </div>
      )}
      {canSubmit && !open && (
        <Button variant={cp.status === "pendiente" ? "default" : "outline"} className="mt-4" onClick={() => setOpen(true)}>
          {cp.status === "pendiente" ? "Preparar entrega" : "Volver a entregar"}
        </Button>
      )}
      {open && (
        <SubmitForm
          cp={cp}
          launches={launches}
          onDone={() => {
            setOpen(false);
            reload();
          }}
        />
      )}
    </Panel>
  );
}

export default function Entregas() {
  const state = useApi<Checkpoint[]>("/checkpoints");
  const launches = useApi<Launch[]>("/launches");
  return (
    <div className="space-y-5">
      <p className="max-w-prose text-muted-foreground">
        Tres checkpoints durante la noche. Un jurado humano revisa cada entrega y te deja un comentario. El jurado decide quién lo hizo mejor: tu tracción en el lab es evidencia que mira, no es el puntaje.
      </p>
      <Load state={state}>
        {(cps) => (
          <div className="space-y-4">
            {cps.map((cp) => (
              <CheckpointCard key={cp.id} cp={cp} launches={launches.data ?? []} reload={state.reload} />
            ))}
          </div>
        )}
      </Load>
    </div>
  );
}
