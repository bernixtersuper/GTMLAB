"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Empty, Field, Load, NotYet, Panel, Pill, Section, Stat } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ChannelChart, ZoneChart } from "@/components/exhibit";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { dateTime, num, pct, usd } from "@/lib/format";
import type { FormState, Launch, Retro } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Simple per-sale arithmetic. Traction itself always comes from the engine (ADR-0001). */
function margin(price: number, feePct: number, variable: number) {
  return price - (price * feePct) / 100 - variable;
}

function LaunchPicker({ launches, value, onChange }: { launches: Launch[]; value: number; onChange: (n: number) => void }) {
  return (
    <div className="flex gap-2">
      {launches.map((l) => (
        <button
          key={l.launch_no}
          onClick={() => onChange(l.launch_no)}
          aria-pressed={value === l.launch_no}
          className={cn(
            "h-9 rounded-full border px-4 text-sm font-medium transition-colors",
            value === l.launch_no ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted",
          )}
        >
          Lanzamiento {l.launch_no}
        </button>
      ))}
    </div>
  );
}

function Delta({ now, before, invert = false, unit = "" }: { now: number; before?: number; invert?: boolean; unit?: string }) {
  if (before == null || before === 0) return null;
  const d = ((now - before) / before) * 100;
  if (Math.abs(d) < 0.5) return <>igual que antes</>;
  const good = invert ? d < 0 : d > 0;
  return (
    <span className={good ? "text-success" : "text-danger"}>
      {d > 0 ? "+" : ""}
      {num(d)}% vs. anterior{unit}
    </span>
  );
}

function ChartCard({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <Panel className="space-y-1">
      <p className="font-medium">{title}</p>
      <p className="text-sm text-muted-foreground">{note}</p>
      <div className="h-60 pt-3">{children}</div>
    </Panel>
  );
}

function Traction({ l, prev }: { l: Launch; prev?: Launch }) {
  const t = l.traction;
  const p = prev?.traction;
  return (
    <div className="space-y-6">
      <p className="text-muted-foreground">
        Corrió el {dateTime(l.ran_at)} con la versión {l.form_version} del producto y un presupuesto de {usd(l.budget_usd)}.
      </p>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Alcance" value={num(t.reach)} hint={<Delta now={t.reach} before={p?.reach} />} />
        <Stat label="Compradores" value={num(t.buyers)} hint={<Delta now={t.buyers} before={p?.buyers} />} />
        <Stat label="Conversión" value={pct(t.conversion)} hint={<Delta now={t.conversion} before={p?.conversion} />} />
        <Stat label="Ingresos" value={usd(t.revenue_usd)} hint={<Delta now={t.revenue_usd} before={p?.revenue_usd} />} />
      </div>

      {((t.by_zone?.length ?? 0) > 0 || (t.by_channel?.length ?? 0) > 0) && (
        <div className="grid gap-4 lg:grid-cols-2">
          {t.by_zone && t.by_zone.length > 0 && (
            <ChartCard title="Conversión por zona" note="En rojo, las zonas que convierten menos de la mitad del total">
              <ZoneChart zones={t.by_zone} total={t.conversion} />
            </ChartCard>
          )}
          {t.by_channel && t.by_channel.length > 0 && (
            <ChartCard title="CAC por canal" note="Cuánto te costó cada comprador, según de dónde vino">
              <ChannelChart rows={t.by_channel} />
            </ChartCard>
          )}
        </div>
      )}

      {t.reasons && t.reasons.length > 0 && (
        <div className="space-y-2">
          <p className="font-medium">Por qué no compraron</p>
          <Panel className="space-y-3">
            {t.reasons.map((r) => {
              const max = Math.max(...t.reasons!.map((x) => x.count));
              return (
                <div key={r.code}>
                  <div className="flex justify-between gap-3">
                    <span>{r.label_es}</span>
                    <span className="num text-muted-foreground">{num(r.count)} personas</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-muted">
                    <div className="h-2 rounded-full bg-primary/70" style={{ width: `${(r.count / max) * 100}%` }} />
                  </div>
                </div>
              );
            })}
          </Panel>
        </div>
      )}
    </div>
  );
}

function UnitEconomics({ l, form }: { l: Launch; form: FormState | null }) {
  const f = form?.fields ?? {};
  const t = l.traction;
  const [price, setPrice] = useState(String(f.price_usd ?? ""));
  const [fee, setFee] = useState(String(f.card_fee_pct ?? 0));
  const [variable, setVariable] = useState(String(f.variable_cost_usd ?? 0));

  const base = margin(f.price_usd ?? 0, f.card_fee_pct ?? 0, f.variable_cost_usd ?? 0);
  const what = margin(Number(price) || 0, Number(fee) || 0, Number(variable) || 0);
  const ratio = t.ltv_usd && t.cac ? t.ltv_usd / t.cac : null;
  const payback = (m: number) => (m > 0 && t.cac ? Math.ceil(t.cac / m) : null);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="CAC" value={usd(t.cac, true)} hint="Gasto ÷ compradores" />
        <Stat label="LTV" value={usd(t.ltv_usd)} hint="Del simulador" />
        <Stat
          label="LTV / CAC"
          value={ratio ? `${num(ratio)}×` : "—"}
          tone={ratio == null ? undefined : ratio >= 3 ? "success" : ratio >= 1 ? "warning" : "danger"}
          hint={ratio == null ? undefined : ratio >= 3 ? "Sano" : ratio >= 1 ? "Justo" : "Perdés plata"}
        />
        <Stat
          label="Margen por venta"
          value={usd(base, true)}
          tone={base <= 0 ? "danger" : undefined}
          hint="Después de comisión y costo variable"
        />
      </div>
      <Panel className="space-y-4">
        <div>
          <p className="font-medium">¿Y si cambio el precio o la comisión?</p>
          <p className="text-muted-foreground">
            Calcula el margen por venta y cuántas ventas tarda un cliente en pagar lo que costó traerlo. No corre un lanzamiento.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Precio (USD)" htmlFor="w-price">
            <Input id="w-price" type="number" min={0} step="0.5" className="num" value={price} onChange={(e) => setPrice(e.target.value)} />
          </Field>
          <Field label="Comisión de tarjeta (%)" htmlFor="w-fee">
            <Input id="w-fee" type="number" min={0} max={30} step="0.5" className="num" value={fee} onChange={(e) => setFee(e.target.value)} />
          </Field>
          <Field label="Costo variable (USD)" htmlFor="w-var">
            <Input id="w-var" type="number" min={0} step="0.5" className="num" value={variable} onChange={(e) => setVariable(e.target.value)} />
          </Field>
        </div>
        <div className="grid gap-3 border-t pt-4 sm:grid-cols-2">
          <div>
            <p className="text-sm text-muted-foreground">Margen por venta</p>
            <p className={cn("num font-heading text-2xl", what <= 0 && "text-danger")}>
              {usd(what, true)}
              <span className="ml-2 text-base text-muted-foreground">hoy {usd(base, true)}</span>
            </p>
          </div>
          <div>
            <p className="text-sm text-muted-foreground">Ventas para recuperar el CAC</p>
            <p className="num font-heading text-2xl">
              {payback(what) ?? "Nunca"}
              <span className="ml-2 text-base text-muted-foreground">hoy {payback(base) ?? "nunca"}</span>
            </p>
          </div>
        </div>
      </Panel>
    </div>
  );
}

function RetroCard({ launchNo, retro, onSaved }: { launchNo: number; retro?: Retro; onSaved: () => void }) {
  const [v, setV] = useState({ expected: "", happened: "", change: "" });
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(!retro);
  const ok = v.expected.trim().length >= 3 && v.happened.trim().length >= 3 && v.change.trim().length >= 3;

  async function save() {
    setBusy(true);
    try {
      await post("/retros", { launch_no: launchNo, ...v });
      toast.success("Retro guardada.");
      setEditing(false);
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  if (retro && !editing)
    return (
      <Panel className="space-y-3">
        {(
          [
            ["Qué esperábamos", retro.expected],
            ["Qué pasó", retro.happened],
            ["Qué cambiamos", retro.change],
          ] as const
        ).map(([k, t]) => (
          <div key={k}>
            <p className="text-sm text-muted-foreground">{k}</p>
            <p>{t}</p>
          </div>
        ))}
        <Button
          variant="ghost"
          size="sm"
          className="-ml-3"
          onClick={() => {
            setV({ expected: retro.expected, happened: retro.happened, change: retro.change });
            setEditing(true);
          }}
        >
          Corregir
        </Button>
      </Panel>
    );

  return (
    <Panel className="space-y-4">
      <p className="text-muted-foreground">Tres respuestas cortas. Es opcional, pero el jurado la lee.</p>
      {(
        [
          ["expected", "Qué esperábamos"],
          ["happened", "Qué pasó"],
          ["change", "Qué cambiamos"],
        ] as const
      ).map(([k, label]) => (
        <Field key={k} label={label} htmlFor={`r-${k}`}>
          <Textarea id={`r-${k}`} rows={2} value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} />
        </Field>
      ))}
      <Button onClick={save} disabled={!ok || busy}>
        {busy ? "Guardando…" : "Guardar retro"}
      </Button>
    </Panel>
  );
}

export default function Metricas() {
  const state = useApi<Launch[]>("/launches");
  const form = useApi<FormState>("/form");
  const retros = useApi<Retro[]>("/retros");
  const [sel, setSel] = useState<number | null>(null);

  return (
    <Load state={state}>
      {(launches) => {
        if (!launches.length)
          return (
            <Empty title="Todavía no corrió ningún lanzamiento">
              Cuando cierre el primer lanzamiento, acá vas a ver alcance, compradores, conversión por zona y por canal.
            </Empty>
          );
        const n = sel ?? launches[launches.length - 1].launch_no;
        const l = launches.find((x) => x.launch_no === n)!;
        const prev = launches.find((x) => x.launch_no === n - 1);
        const retro = retros.data?.find((r) => r.launch_no === n);
        return (
          <div className="space-y-10">
            <LaunchPicker launches={launches} value={n} onChange={setSel} />
            <Section title={`Lanzamiento ${n}`}>
              <Traction l={l} prev={prev} />
            </Section>
            <Section title="Unit economics" description="Lo que te deja cada cliente contra lo que te cuesta conseguirlo.">
              <UnitEconomics key={`${n}-${form.data?.version}`} l={l} form={form.data} />
            </Section>
            <Section
              title="Retro del lanzamiento"
              action={!retro && retros.data && <Pill tone="warning">Pendiente</Pill>}
            >
              <RetroCard key={n} launchNo={n} retro={retro} onSaved={retros.reload} />
            </Section>
            <Section title="Opiniones de compradores">
              <NotYet title="Reseñas y quejas">
                Cuando el simulador devuelva los motivos de cada persona, acá vas a leer qué dicen los que compraron y los que no.
              </NotYet>
            </Section>
          </div>
        );
      }}
    </Load>
  );
}
