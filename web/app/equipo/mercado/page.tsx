"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Chips, Field, Load, NotYet, Panel, Pill, Section } from "@/components/kit";
import { MarketNav } from "@/components/market-nav";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { num, pct, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { FormState, Launch } from "@/lib/types";

function ByZone({ launches }: { launches: Launch[] }) {
  const zones = [...new Set(launches.flatMap((l) => l.traction.by_zone?.map((z) => z.zone) ?? []))];
  if (!zones.length) return <p className="text-muted-foreground">Todavía no hay resultados por zona. Aparecen después de tu primer lanzamiento.</p>;
  return (
    <Panel className="overflow-x-auto p-0">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">Zona</TableHead>
            {launches.map((l) => (
              <TableHead key={l.launch_no} className="pr-5 text-right">
                Lanz. {l.launch_no}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {zones.map((zone) => (
            <TableRow key={zone}>
              <TableCell className="pl-5 font-medium">{zone}</TableCell>
              {launches.map((l) => {
                const z = l.traction.by_zone?.find((x) => x.zone === zone);
                return (
                  <TableCell key={l.launch_no} className="num pr-5 text-right">
                    {z ? (
                      <>
                        {pct(z.conversion)}
                        <span className="block text-sm text-muted-foreground">
                          {num(z.buyers)} de {num(z.reached)}
                        </span>
                      </>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                );
              })}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Panel>
  );
}

function Expansion({ form, onSaved }: { form: FormState; onSaved: () => void }) {
  const { refresh } = useTeam();
  const current = form.fields.zones ?? [];
  const [add, setAdd] = useState<string[]>([]);
  const [hypothesis, setHypothesis] = useState("");
  const [changes, setChanges] = useState("");
  const [busy, setBusy] = useState(false);
  const cost = add.length * form.expansion_cost_usd;
  const ok = add.length > 0 && hypothesis.trim().length >= 10;

  async function save() {
    setBusy(true);
    try {
      const rationale = `Expansión a ${add.join(", ")}. Hipótesis: ${hypothesis.trim()}${changes.trim() ? `. Qué cambia: ${changes.trim()}` : ""}`;
      await post("/form", { fields: { zones: [...current, ...add] }, rationale });
      toast.success(`Sumaste ${add.join(", ")}. Se descontaron ${usd(cost)} de la caja.`);
      setAdd([]);
      setHypothesis("");
      setChanges("");
      await refresh();
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  const available = form.zones.filter((z) => !current.includes(z));
  return (
    <Panel className="space-y-5">
      <Field label="Zonas a sumar" hint={`Cada zona nueva cuesta ${usd(form.expansion_cost_usd)}. Entra en el próximo lanzamiento.`}>
        <Chips options={available} value={add} onChange={setAdd} />
      </Field>
      <Field label="Hipótesis: ¿por qué ahí?" htmlFor="x-hyp" hint="Qué tiene que ser cierto para que esa zona compre.">
        <Textarea id="x-hyp" rows={2} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} />
      </Field>
      <Field label="Qué cambia para esa zona (opcional)" htmlFor="x-chg" hint="Canal, precio, logística.">
        <Textarea id="x-chg" rows={2} value={changes} onChange={(e) => setChanges(e.target.value)} />
      </Field>
      <div className="flex flex-wrap items-center gap-3 border-t pt-5">
        <Button onClick={save} disabled={!ok || busy}>
          {busy ? "Guardando…" : add.length ? `Expandir por ${usd(cost)}` : "Expandir"}
        </Button>
        <p className="text-sm text-muted-foreground">Queda como decisión y crea una versión nueva del producto.</p>
      </div>
    </Panel>
  );
}

export default function Mercado() {
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  return (
    <div>
      <MarketNav />
      <Load state={form}>
        {(f) => (
          <div className="space-y-10">
            <Section title="Dónde vendés hoy">
              <div className="flex flex-wrap gap-2">
                {(f.fields.zones ?? []).length ? (
                  f.fields.zones!.map((z) => (
                    <Pill key={z} tone="accent">
                      {z}
                    </Pill>
                  ))
                ) : (
                  <p className="text-muted-foreground">Todavía no elegiste zonas. Hacelo en Producto.</p>
                )}
              </div>
            </Section>
            <Section title="Resultados por zona" description="Conversión de cada zona en cada lanzamiento, contando a los que llegaron por boca a boca.">
              <ByZone launches={launches.data ?? []} />
            </Section>
            <Section title="Plan de expansión" description="Elegí la próxima zona, decí por qué y qué cambia.">
              <Expansion form={f} onSaved={form.reload} />
            </Section>
            <Section title="Entrevistas">
              <NotYet title="Entrevistas a perfiles">
                Vas a poder elegir un perfil de persona y hacerle preguntas sobre lo que hizo (no lo que haría). Mientras tanto,
                probá con una encuesta al mercado.
              </NotYet>
            </Section>
          </div>
        )}
      </Load>
    </div>
  );
}
