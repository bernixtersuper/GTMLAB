"use client";

import { Rocket } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { FormFieldsEditor } from "@/components/form-fields";
import { ApproachDialog } from "@/components/influencer-approach";
import { Empty, Field, Load, Panel, Pill, Section } from "@/components/kit";
import { MarketNav } from "@/components/market-nav";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { num, usd } from "@/lib/format";
import { WORD_OF_MOUTH } from "@/lib/launch";
import { useTeam } from "@/lib/team";
import type { ApproachOptions, ApproachReply, ChannelCatalogue, FormFields, FormState, Launch } from "@/lib/types";
import { cn } from "@/lib/utils";

function Performance({ launches }: { launches: Launch[] }) {
  const rows = launches.flatMap((l) => (l.traction.by_channel ?? []).map((c) => ({ ...c, launch_no: l.launch_no })));
  if (!rows.length) return <Empty title="Todavía no hay resultados por canal" />;
  // Best CAC among paid channels that sold: word of mouth costs nothing, so it never competes
  const paid = rows.filter((r) => r.buyers > 0 && r.spend_usd > 0 && r.channel !== WORD_OF_MOUTH);
  const best = paid.length ? Math.min(...paid.map((r) => r.cac)) : null;
  const cac = (r: (typeof rows)[number]) =>
    r.channel === WORD_OF_MOUTH || r.spend_usd === 0 ? "Gratis" : r.buyers > 0 ? usd(r.cac) : "-";
  return (
    <Panel className="scroll-hint overflow-x-auto p-0">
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
              <TableCell className={cn("num pr-5 text-right", best != null && r.cac === best && paid.includes(r) && "font-medium text-success")}>
                {cac(r)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Panel>
  );
}

/** The fictitious influencer roster (spec 003 design §2.4). Buying happens in the launch builder. */
function Roster({ cat, zones }: { cat: ChannelCatalogue; zones: string[] }) {
  const options = useApi<ApproachOptions>("/influencers/approaches/options");
  const history = useApi<ApproachReply[]>("/influencers/approaches");
  const deals = useApi<ApproachReply[]>("/influencers/deals");
  const lastOf = (id: string) => history.data?.find((r) => r.influencer_id === id) ?? null; // newest first
  const dealOf = (id: string) => deals.data?.find((d) => d.influencer_id === id) ?? null;
  const changed = () => {
    history.reload();
    deals.reload();
  };
  return (
    <div className="space-y-3">
      <Panel className="divide-y p-0">
        {cat.influencers.map((i) => {
          const off = i.zones != null && !i.zones.some((z) => zones.includes(z));
          return (
            <div key={i.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 px-5 py-3">
              <div className="min-w-0 flex-1 basis-56">
                <p className="font-medium">{i.name}</p>
                <p className="text-sm text-muted-foreground">
                  {i.interest_label_es}, {num(i.followers)} seguidores, {i.zones == null ? "todo el país" : i.zones.join(", ")}
                </p>
              </div>
              <div className="flex items-center gap-3 text-sm max-sm:flex-wrap">
                {off && <Pill tone="warning">Fuera de tus zonas</Pill>}
                {dealOf(i.id) ? (
                  <Pill tone="success">Acuerdo: {usd(dealOf(i.id)?.price_usd ?? 0)}</Pill>
                ) : (
                  lastOf(i.id) && <Pill tone={lastOf(i.id)?.decision === "decline" ? "danger" : "warning"}>{lastOf(i.id)?.decision === "decline" ? "Te rechazó" : "Te hizo una contraoferta"}</Pill>
                )}
                <span className="num text-muted-foreground">≈ {num(i.est_reach)} personas</span>
                <span className="num font-medium">{usd(i.cost_usd)}</span>
                {options.data && !dealOf(i.id) && <ApproachDialog influencerId={i.id} name={i.name} options={options.data} last={lastOf(i.id)} onChanged={changed} />}
              </div>
            </div>
          );
        })}
      </Panel>
      <Button asChild>
        <Link href="/equipo/lanzar">
          <Rocket /> Sumarlos a un lanzamiento
        </Link>
      </Button>
    </div>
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
  const cat = useApi<ChannelCatalogue>("/channels");
  return (
    <div>
      <MarketNav />
      <div className="space-y-10">
        <Section title="Tus canales" description="Por dónde te encuentra la gente en el próximo lanzamiento.">
          <Load state={form}>{(f) => <ChannelForm form={f} onSaved={form.reload} />}</Load>
        </Section>
        <Section title="Cómo rindió cada canal" description="El CAC más bajo entre los canales pagos está en verde. Boca a boca son los recomendados por tus compradores.">
          <Load state={launches}>{(l) => <Performance launches={l} />}</Load>
        </Section>
        <Section title="Influencers" description="Cuentas ficticias: llegan a gente con su interés, en las zonas de su comunidad. Podés proponerles un trato más barato que el precio de lista.">
          <Load state={cat}>{(c) => <Roster cat={c} zones={form.data?.fields.zones ?? []} />}</Load>
        </Section>
      </div>
    </div>
  );
}
