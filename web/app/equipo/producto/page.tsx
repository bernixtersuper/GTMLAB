"use client";

import { useState } from "react";
import { toast } from "sonner";
import { ALL_FIELDS, FieldDiff, FormFieldsEditor } from "@/components/form-fields";
import { Field, Load, Panel, Pill, Section } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { dateTime, FIELD_ES, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { FormFields, FormState, Launch } from "@/lib/types";

function show(k: keyof FormFields, v: unknown) {
  if (v == null || v === "") return <span className="text-muted-foreground">Sin completar</span>;
  if (Array.isArray(v)) return v.length ? v.join(", ") : <span className="text-muted-foreground">Ninguna</span>;
  if (k === "price_usd" || k === "variable_cost_usd") return <span className="num">{usd(Number(v), true)}</span>;
  if (k === "card_fee_pct") return <span className="num">{String(v)}%</span>;
  return String(v);
}

function Editor({ form, onSaved }: { form: FormState; onSaved: () => void }) {
  const { refresh } = useTeam();
  const [changes, setChanges] = useState<FormFields>({});
  const [rationale, setRationale] = useState("");
  const [busy, setBusy] = useState(false);
  const first = form.version === 0;
  const n = Object.keys(changes).length;

  async function save() {
    setBusy(true);
    try {
      const r = await post<{ version: number }>("/form", { fields: changes, rationale: rationale.trim() || null });
      toast.success(`Guardaste la versión ${r.version} del producto.`);
      setChanges({});
      setRationale("");
      await refresh();
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="space-y-6">
      <FormFieldsEditor
        fields={ALL_FIELDS}
        base={form.fields}
        value={changes}
        onChange={setChanges}
        zones={form.zones}
        expansionCost={first ? 0 : form.expansion_cost_usd}
      />
      {!first && n > 0 && (
        <Field
          label="¿Por qué lo cambian? (opcional)"
          htmlFor="why"
          hint="Si escriben el motivo, el cambio queda como decisión para el jurado."
        >
          <Textarea id="why" rows={2} value={rationale} onChange={(e) => setRationale(e.target.value)} />
        </Field>
      )}
      <div className="flex flex-wrap items-center gap-3 border-t pt-5">
        <Button onClick={save} disabled={!n || busy}>
          {busy ? "Guardando…" : first ? "Guardar mi producto" : `Guardar versión ${form.version + 1}`}
        </Button>
        {n > 0 && (
          <Button variant="ghost" onClick={() => setChanges({})}>
            Descartar cambios
          </Button>
        )}
        <p className="text-sm text-muted-foreground">
          {n ? `${n === 1 ? "Un campo cambiado" : `${n} campos cambiados`}. El próximo lanzamiento usa la versión nueva.` : "Sin cambios."}
        </p>
      </div>
    </Panel>
  );
}

function History({ form, launches }: { form: FormState; launches: Launch[] }) {
  const versions = [...form.versions].reverse();
  return (
    <ol className="space-y-3">
      {versions.map((v) => {
        const prev = form.versions.find((x) => x.version === v.version - 1);
        const used = launches.filter((l) => l.form_version === v.version);
        return (
          <li key={v.version} className="rounded-xl border bg-surface px-5 py-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-heading text-lg">Versión {v.version}</span>
              {v.version === form.version && <Pill tone="accent">Actual</Pill>}
              {v.case_instance_id && <Pill>Por un caso</Pill>}
              {v.decision_id && !v.case_instance_id && <Pill>Con decisión</Pill>}
              {used.map((l) => (
                <Pill key={l.launch_no} tone="success">
                  Lanzamiento {l.launch_no}
                </Pill>
              ))}
              <span className="ml-auto text-sm text-muted-foreground">{dateTime(v.created_at)}</span>
            </div>
            <div className="mt-3">
              {prev ? <FieldDiff before={prev.fields} after={v.fields} /> : <p className="text-muted-foreground">Primera versión del producto.</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export default function Producto() {
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  const [editing, setEditing] = useState(false);

  return (
    <Load state={form}>
      {(f) => (
        <div className="space-y-10">
          <Section
            title={f.version ? `Tu producto hoy · versión ${f.version}` : "Armá tu producto"}
            description={
              f.version
                ? "Esto es lo que el mercado ve en el próximo lanzamiento. Cada cambio guarda una versión nueva."
                : "Completá el formulario. Es lo que el simulador usa para tu primer lanzamiento."
            }
            action={
              f.version > 0 && (
                <Button variant={editing ? "ghost" : "outline"} onClick={() => setEditing(!editing)}>
                  {editing ? "Cerrar edición" : "Editar producto"}
                </Button>
              )
            }
          >
            {editing || f.version === 0 ? (
              <Editor
                form={f}
                onSaved={() => {
                  setEditing(false);
                  form.reload();
                }}
              />
            ) : (
              <Panel>
                <dl className="divide-y">
                  {ALL_FIELDS.map((k) => (
                    <div key={k} className="grid gap-x-4 gap-y-0.5 py-3 first:pt-0 last:pb-0 sm:grid-cols-[13rem_1fr]">
                      <dt className="text-muted-foreground">{FIELD_ES[k]}</dt>
                      <dd>{show(k, f.fields[k])}</dd>
                    </div>
                  ))}
                </dl>
              </Panel>
            )}
          </Section>
          {f.versions.length > 0 && (
            <Section title="Historial de versiones" description="Qué cambió, cuándo, y qué lanzamiento usó cada versión.">
              <History form={f} launches={launches.data ?? []} />
            </Section>
          )}
        </div>
      )}
    </Load>
  );
}
