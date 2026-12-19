"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { CHANNEL_SUGGESTIONS } from "@/components/form-fields";
import { EditableText, InlineList, InlineValue } from "@/components/canvas";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { post, useApi } from "@/lib/api";
import { num, pct, senderOf, time, usd } from "@/lib/format";
import { clock, useNow, useTeam } from "@/lib/team";
import type { FormFields, FormState, Hypothesis, Launch, Workspace } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The Lab (FR-29 rev 3, design §9.5b): the startup as a page the team writes.
 * The values the engine needs live inline in sentences. Not a score (BR-13).
 */

const has = (v: unknown) => (Array.isArray(v) ? v.length > 0 : v != null && String(v).trim() !== "");

const PARTS: { key: keyof FormFields | "price"; label: string }[] = [
  { key: "name", label: "nombre" },
  { key: "problem", label: "problema" },
  { key: "icp", label: "para quién" },
  { key: "value_prop", label: "por qué te eligen" },
  { key: "price", label: "precio" },
  { key: "zones", label: "zonas" },
  { key: "channels", label: "canales" },
];

function Block({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-1 py-5 sm:grid-cols-[9rem_1fr] sm:gap-6">
      <h3 className="pt-1.5 text-sm font-medium text-section">{label}</h3>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function Canvas({ form, reload }: { form: FormState; reload: () => void }) {
  const { refresh, cash } = useTeam();
  const ws = useApi<Workspace>("/workspace");
  const [saving, setSaving] = useState(false);
  // Zones picked but not paid for yet. Nothing is saved or charged until the team confirms.
  const [staged, setStaged] = useState<string[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const f = form.fields;

  async function save(changes: FormFields, note?: string) {
    setSaving(true);
    try {
      const r = await post<{ version: number }>("/form", { fields: changes });
      setSavedAt(new Date().toISOString());
      if (note) toast(note);
      else if (r.version === 1) toast("Arrancó tu startup: producto v1.");
      await refresh();
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setSaving(false);
    }
  }

  const total = staged.length * form.expansion_cost_usd;
  const cashNow = cash?.balance_usd ?? null;
  const afford = cashNow == null || cashNow >= total;

  async function confirmZones() {
    await save({ zones: [...(f.zones ?? []), ...staged] }, `Sumaste ${staged.join(", ")}: −${usd(total)} de la caja.`);
    setStaged([]);
    setConfirming(false);
  }

  async function saveNotes(notes: string) {
    try {
      await post("/workspace", { notes });
      setSavedAt(new Date().toISOString());
      ws.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudieron guardar las notas.");
    }
  }

  const numOrUndef = (v: string) => (v === "" ? undefined : Number(v.replace(",", ".")));
  const done = PARTS.filter((p) => (p.key === "price" ? has(f.price_usd) : has(f[p.key]))).length;
  const missing = PARTS.filter((p) => !(p.key === "price" ? has(f.price_usd) : has(f[p.key])));

  return (
    <article className="min-w-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-sm font-medium text-muted-foreground">{form.version ? `Producto v${form.version}` : "Sin guardar todavía"}</span>
        <span className="text-sm text-faint">
          {saving ? "Guardando…" : savedAt ? `Guardado ${time(savedAt)}` : "Se guarda solo al salir de cada parte"}
        </span>
      </div>

      <EditableText
        singleLine
        ariaLabel="Nombre de la startup"
        value={f.name ?? ""}
        placeholder="Nombre de tu startup"
        onSave={(v) => save({ name: v })}
        className="mt-3 text-4xl font-semibold tracking-tight"
      />

      <div className="mt-4 flex items-center gap-3">
        <div className="flex flex-1 gap-1" aria-hidden>
          {PARTS.map((p, i) => (
            <span key={p.key} className={cn("h-1 flex-1 rounded-full transition-colors duration-300", i < done ? "bg-section" : "bg-surface-2")} />
          ))}
        </div>
        <span className="num shrink-0 text-sm text-muted-foreground">
          {done}/{PARTS.length}
        </span>
      </div>
      <p className="mt-2 text-sm text-muted-foreground">
        {missing.length ? `Falta: ${missing.map((p) => p.label).join(", ")}.` : "Tu startup está escrita. Lo que cambies desde ahora entra en el próximo lanzamiento."}
      </p>

      <div className="mt-4 divide-y">
        <Block label="El problema">
          <EditableText
            ariaLabel="El problema"
            value={f.problem ?? ""}
            placeholder="¿Qué le duele a quién? Contalo como se lo contarías a alguien en un bar."
            onSave={(v) => save({ problem: v })}
            className="text-lg leading-relaxed"
          />
        </Block>
        <Block label="Para quién">
          <EditableText
            ariaLabel="Para quién"
            value={f.icp ?? ""}
            placeholder="La primera persona que te compraría: edad, dónde vive, qué hace hoy en vez de usarte."
            onSave={(v) => save({ icp: v })}
            className="text-lg leading-relaxed"
          />
        </Block>
        <Block label="Por qué te eligen">
          <EditableText
            ariaLabel="Por qué te eligen"
            value={f.value_prop ?? ""}
            placeholder="En una frase: qué le das que hoy no tiene."
            onSave={(v) => save({ value_prop: v })}
            className="text-lg leading-relaxed"
          />
        </Block>
        <Block label="Cómo cobrás">
          <p className="text-lg leading-loose">
            Cobramos{" "}
            <InlineValue
              type="number"
              ariaLabel="Precio en USD"
              value={f.price_usd != null ? String(f.price_usd) : ""}
              display={usd(f.price_usd, true)}
              placeholder="USD ?"
              onSave={(v) => save({ price_usd: numOrUndef(v) })}
            />{" "}
            por{" "}
            <InlineValue
              ariaLabel="Modelo de precio"
              value={f.pricing_model ?? ""}
              placeholder="venta, mes, clase…"
              width="12ch"
              onSave={(v) => save({ pricing_model: v })}
            />
            .
          </p>
        </Block>
        <Block label="Dónde y cómo">
          <p className="text-lg leading-loose">
            Vendemos en{" "}
            <InlineList
              values={[...(f.zones ?? []), ...staged]}
              options={form.zones}
              addLabel="zona"
              hint={
                f.zones?.length
                  ? `Cada zona nueva cuesta ${usd(form.expansion_cost_usd)} de la caja. Elegís y confirmás al final.`
                  : "Donde arrancás es gratis. Las zonas que sumes después cuestan caja."
              }
              onChange={async (v) => {
                const saved = f.zones ?? [];
                if (!saved.length) return save({ zones: v });
                const kept = v.filter((z) => saved.includes(z));
                setStaged(v.filter((z) => !saved.includes(z)));
                if (kept.length !== saved.length) await save({ zones: kept });
              }}
            />{" "}
            y la gente nos conoce por{" "}
            <InlineList free values={f.channels ?? []} options={CHANNEL_SUGGESTIONS} addLabel="canal" onChange={(v) => save({ channels: v })} />
            .
          </p>
        </Block>
        {staged.length > 0 && (
          <section className="py-5">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-section/40 bg-surface-2 p-4">
              <p className="text-sm">
                Zonas por confirmar: <span className="font-medium">{staged.join(", ")}</span>. Todavía no se gastó nada.
              </p>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={() => setStaged([])}>
                  Descartar
                </Button>
                <Button size="sm" onClick={() => setConfirming(true)}>
                  Confirmar zonas ({usd(total)})
                </Button>
              </div>
            </div>
          </section>
        )}
        <Dialog open={confirming} onOpenChange={(o) => !saving && setConfirming(o)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Confirmá la expansión</DialogTitle>
              <DialogDescription>Gasta caja ahora y no se devuelve.</DialogDescription>
            </DialogHeader>
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-muted-foreground">Zonas nuevas</dt>
                <dd className="font-medium">{staged.join(", ")}</dd>
              </div>
              <div className="num grid grid-cols-3 gap-3 rounded-lg border p-3">
                <div>
                  <dt className="text-muted-foreground">Caja hoy</dt>
                  <dd className="font-medium">{cashNow == null ? "-" : usd(cashNow)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Total</dt>
                  <dd className="font-medium">−{usd(total)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Caja después</dt>
                  <dd className="font-medium">{cashNow == null ? "-" : usd(cashNow - total)}</dd>
                </div>
              </div>
            </dl>
            {!afford && <p className="text-sm text-destructive">No te alcanza la caja. Sacá una zona.</p>}
            <DialogFooter>
              <Button variant="outline" onClick={() => setConfirming(false)} disabled={saving}>
                Volver
              </Button>
              <Button onClick={confirmZones} disabled={!afford || saving}>
                {saving ? "Guardando…" : `OK, gastar ${usd(total)}`}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
        <Block label="Notas">
          {ws.data ? (
            <EditableText
              ariaLabel="Notas del equipo"
              value={ws.data.fields.notes ?? ""}
              placeholder="Lo que quieras: ideas, dudas, lo que dijo el mentor. No cambia tu producto."
              onSave={saveNotes}
              className="leading-relaxed text-muted-foreground focus:text-foreground"
            />
          ) : (
            <p className="text-faint">…</p>
          )}
        </Block>
      </div>
    </article>
  );
}

function Pending({ hyps }: { hyps: Hypothesis[] | null }) {
  const { cases, checkpoints } = useTeam();
  const now = useNow();
  const open = (cases ?? []).filter((c) => c.status === "open").sort((a, b) => (a.due_at ?? "9").localeCompare(b.due_at ?? "9"));
  const cp = checkpoints?.find((c) => c.status === "pendiente" || c.status === "a mejorar");
  const bet = hyps?.find((h) => h.riskiest);
  return (
    <div className="divide-y rounded-xl border">
      <section className="p-4">
        <div className="flex items-baseline justify-between">
          <h3 className="text-sm font-medium text-section">Te escribieron</h3>
          <Link href="/equipo/casos" className="text-sm text-muted-foreground hover:text-foreground">
            {open.length ? `${open.length} sin responder` : "Ver casos"}
          </Link>
        </div>
        {open.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">Nada por ahora.</p>
        ) : (
          <ul className="mt-2 -mx-2">
            {open.slice(0, 3).map((c) => {
              const ms = c.due_at && now ? Date.parse(c.due_at) - now.getTime() : null;
              return (
                <li key={c.id}>
                  <Link href={`/equipo/casos?c=${c.id}`} className="flex items-baseline gap-3 rounded-md px-2 py-1.5 hover:bg-white/[0.04]">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm">{c.title}</span>
                      <span className="block truncate text-sm text-muted-foreground">{senderOf(c).name_es}</span>
                    </span>
                    {ms != null && <span className="num shrink-0 text-sm text-muted-foreground">{ms > 0 ? clock(ms) : "vencido"}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {cp && (
        <section className="p-4">
          <h3 className="text-sm font-medium text-section">Próxima entrega</h3>
          <p className="mt-1.5 text-sm font-medium">{cp.title.replace(/^Checkpoint \d+: /, "")}</p>
          <ul className="mt-2 space-y-1">
            {cp.deliverables.map((d) => {
              const ok = d.key === "riskiest_hypothesis" ? !!bet : false;
              return (
                <li key={d.key} className={cn("flex gap-2 text-sm", ok ? "text-faint line-through" : "text-muted-foreground")}>
                  <span aria-hidden>{ok ? "✓" : "-"}</span>
                  {d.label_es}
                </li>
              );
            })}
          </ul>
          <Link href="/equipo/entregas" className="mt-3 inline-block text-sm font-medium hover:underline">
            Preparar entrega →
          </Link>
        </section>
      )}
      <section className="p-4">
        <h3 className="text-sm font-medium text-section">Apuesta principal</h3>
        {bet ? (
          <p className="mt-1.5 text-sm">{bet.statement}</p>
        ) : (
          <p className="mt-1.5 text-sm text-muted-foreground">
            Todavía no elegiste la hipótesis de la que más depende tu negocio.{" "}
            <Link href="/equipo/decisiones" className="text-foreground hover:underline">
              Elegila
            </Link>
          </p>
        )}
      </section>
    </div>
  );
}

function Launches({ launches }: { launches: Launch[] | null }) {
  if (!launches?.length) return null;
  const max = Math.max(...launches.map((l) => l.traction.buyers), 1);
  const last = launches[launches.length - 1];
  return (
    <section className="rounded-xl border p-4">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-medium text-section">Compradores por lanzamiento</h3>
        <Link href="/equipo/metricas" className="text-sm text-muted-foreground hover:text-foreground">
          Mercado →
        </Link>
      </div>
      <div className="mt-4 flex h-20 items-end gap-2">
        {Array.from({ length: Math.max(3, last.launch_no) }, (_, k) => k + 1).map((n) => {
          const l = launches.find((x) => x.launch_no === n);
          return (
            <div key={n} className="flex flex-1 flex-col items-center gap-1">
              <span className="num text-sm text-muted-foreground">{l ? num(l.traction.buyers) : ""}</span>
              <div
                className={cn("w-full rounded-sm", l ? (l === last ? "bg-section" : "bg-section/40") : "border border-dashed")}
                style={{ height: l ? `${Math.max(4, (l.traction.buyers / max) * 52)}px` : "4px" }}
              />
              <span className="num text-sm text-faint">L{n}</span>
            </div>
          );
        })}
      </div>
      <p className="mt-3 text-sm text-muted-foreground">
        Último: <span className="num text-foreground">{pct(last.traction.conversion)}</span> conversión, CAC{" "}
        <span className="num text-foreground">{usd(last.traction.cac)}</span>
      </p>
    </section>
  );
}

export default function Lab() {
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  const hyps = useApi<Hypothesis[]>("/hypotheses");
  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1fr)_19rem]">
        {form.data ? <Canvas form={form.data} reload={form.reload} /> : <div className="h-96" aria-busy="true" />}
        <aside className="space-y-4">
          <Pending hyps={hyps.data} />
          <Launches launches={launches.data} />
        </aside>
      </div>
    </div>
  );
}
