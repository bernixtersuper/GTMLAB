"use client";

import { useState } from "react";
import { toast } from "sonner";
import { FormFieldsEditor } from "@/components/form-fields";
import { Empty, Field, Load, NotYet, Panel, Section } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { num, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { FormFields, FormState, Launch } from "@/lib/types";
import { cn } from "@/lib/utils";

function Performance({ launches }: { launches: Launch[] }) {
  const rows = launches.flatMap((l) => (l.traction.by_channel ?? []).map((c) => ({ ...c, launch_no: l.launch_no })));
  if (!rows.length) return <Empty title="Todavía no hay resultados por canal" />;
  const best = Math.min(...rows.filter((r) => r.buyers > 0).map((r) => r.cac));
  return (
    <Panel className="overflow-x-auto p-0">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">Canal</TableHead>
            <TableHead>Lanz.</TableHead>
            <TableHead className="text-right">Gasto</TableHead>
            <TableHead className="text-right">Alcance</TableHead>
            <TableHead className="text-right">Compradores</TableHead>
            <TableHead className="pr-5 text-right">CAC</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={`${r.launch_no}-${r.channel}`}>
              <TableCell className="pl-5 font-medium">{r.channel}</TableCell>
              <TableCell className="num">{r.launch_no}</TableCell>
              <TableCell className="num text-right">{usd(r.spend_usd)}</TableCell>
              <TableCell className="num text-right">{num(r.reached)}</TableCell>
              <TableCell className="num text-right">{num(r.buyers)}</TableCell>
              <TableCell className={cn("num pr-5 text-right", r.cac === best && "font-medium text-success")}>{usd(r.cac)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Panel>
  );
}

function ChannelForm({ form, onSaved }: { form: FormState; onSaved: () => void }) {
  const { refresh } = useTeam();
  const [changes, setChanges] = useState<FormFields>({});
  const [why, setWhy] = useState("");
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      await post("/form", { fields: changes, rationale: why.trim() || null });
      toast.success("Canales actualizados para el próximo lanzamiento.");
      setChanges({});
      setWhy("");
      await refresh();
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }
  const dirty = "channels" in changes;
  return (
    <Panel className="space-y-5">
      <FormFieldsEditor
        fields={["channels"]}
        base={form.fields}
        value={changes}
        onChange={setChanges}
        zones={form.zones}
        expansionCost={form.expansion_cost_usd}
      />
      {dirty && (
        <Field label="¿Por qué? (opcional)" htmlFor="c-why" hint="Con motivo, queda como decisión.">
          <Textarea id="c-why" rows={2} value={why} onChange={(e) => setWhy(e.target.value)} />
        </Field>
      )}
      <Button onClick={save} disabled={!dirty || busy}>
        {busy ? "Guardando…" : "Guardar canales"}
      </Button>
    </Panel>
  );
}

export default function Canales() {
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  return (
    <div className="space-y-10">
      <Section title="Tus canales" description="Por dónde te encuentra la gente en el próximo lanzamiento.">
        <Load state={form}>{(f) => <ChannelForm form={f} onSaved={form.reload} />}</Load>
      </Section>
      <Section title="Cómo rindió cada canal" description="El CAC más bajo está marcado en verde.">
        <Load state={launches}>{(l) => <Performance launches={l} />}</Load>
      </Section>
      <Section title="Influencers">
        <NotYet title="Contactar influencers">
          Vas a poder ver influencers ficticios con su nicho y su precio, proponerles un acuerdo y recibir su respuesta. Un acuerdo
          aceptado se suma como canal.
        </NotYet>
      </Section>
    </div>
  );
}
