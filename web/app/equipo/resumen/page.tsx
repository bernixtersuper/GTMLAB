"use client";

import { Empty, Load, Panel, Section, Stat } from "@/components/kit";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api";
import { dateTime, num, pct, time, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { Case, Decision, FormState, Launch } from "@/lib/types";

type Event = { at: string; kind: string; ref: string; detail: Record<string, unknown> };

function describe(e: Event, cases: Case[]): string | null {
  const d = e.detail;
  const title = (instance: unknown, caseId?: unknown) =>
    cases.find((c) => c.id === instance)?.title ?? cases.find((c) => c.case_id === caseId)?.title ?? "un caso";
  switch (e.kind) {
    case "form_version":
      return e.ref === "1" ? "Primera versión del producto" : `Producto versión ${e.ref}${d.case_instance_id ? ", por un caso" : ""}`;
    case "case_fired":
      return `Llegó el caso «${title(e.ref, d.case_id)}»`;
    case "case_resolved":
      return `Resolvieron «${title(d.instance_id)}»: ${d.chosen}${d.late ? " (tarde)" : ""}`;
    case "decision":
      return d.kind === "case" ? null : String(d.summary); // case decisions already show as case_resolved
    case "launch":
      return `Lanzamiento ${e.ref}: ${num(Number(d.buyers))} compradores, CAC ${usd(Number(d.cac))}`;
    case "retro":
      return `Retro del lanzamiento ${d.launch_no}: ${d.change}`;
    case "submission":
      return "Enviaron una entrega";
    case "ruling":
      return "El jurado revisó una entrega";
    default:
      return null;
  }
}

export default function Resumen() {
  const { cash } = useTeam();
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  const cases = useApi<Case[]>("/cases");
  const decisions = useApi<Decision[]>("/decisions");
  const timeline = useApi<Event[]>("/timeline");

  const ls = launches.data ?? [];
  const resolved = (cases.data ?? []).filter((c) => c.status === "resolved");

  return (
    <div className="space-y-10">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Producto" value={form.data ? `v${form.data.version}` : "-"} hint={form.data?.fields.name} />
        <Stat label="Lanzamientos" value={ls.length} />
        <Stat tone="accent" label="Casos resueltos" value={`${resolved.length} de ${cases.data?.length ?? 0}`} />
        <Stat label="Caja" value={usd(cash?.balance_usd)} />
      </div>

      <Section title="Tracción">
        {ls.length ? (
          <Panel className="scroll-hint overflow-x-auto p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-5">Lanzamiento</TableHead>
                  <TableHead>Producto</TableHead>
                  <TableHead className="text-right">Compradores</TableHead>
                  <TableHead className="text-right">Conversión</TableHead>
                  <TableHead className="text-right">CAC</TableHead>
                  <TableHead className="pr-5 text-right">Ingresos</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {ls.map((l) => (
                  <TableRow key={l.launch_no}>
                    <TableCell className="pl-5 font-medium">{l.launch_no}</TableCell>
                    <TableCell>v{l.form_version}</TableCell>
                    <TableCell className="num text-right">{num(l.traction.buyers)}</TableCell>
                    <TableCell className="num text-right">{pct(l.traction.conversion)}</TableCell>
                    <TableCell className="num text-right">{usd(l.traction.cac)}</TableCell>
                    <TableCell className="num pr-5 text-right">{usd(l.traction.revenue_usd)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Panel>
        ) : (
          <Empty title="Todavía no hay lanzamientos" />
        )}
      </Section>

      <Section title="Decisiones clave">
        <Load state={decisions}>
          {(ds) =>
            ds.length ? (
              <ul className="space-y-2">
                {[...ds].reverse().map((d) => (
                  <li key={d.id} className="rounded-xl border bg-surface px-5 py-3">
                    <p className="font-medium">{d.summary}</p>
                    <p className="mt-0.5 text-muted-foreground">{d.rationale}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="Todavía no hay decisiones" />
            )
          }
        </Load>
      </Section>

      <Section title="Cronología" description="Todo lo que pasó en tu startup, en orden.">
        <Load state={timeline}>
          {(evs) => {
            const rows = evs.map((e) => ({ e, text: describe(e, cases.data ?? []) })).filter((r) => r.text);
            return (
              <ol className="relative space-y-0 border-l-2 border-border pl-5">
                {rows.reverse().map(({ e, text }, i) => (
                  <li key={i} className="relative py-2">
                    <span className="absolute top-4 -left-[1.625rem] size-2.5 rounded-full border-2 border-background bg-section" />
                    <p>{text}</p>
                    <p className="num text-sm text-muted-foreground" title={dateTime(e.at)}>
                      {time(e.at)}
                    </p>
                  </li>
                ))}
              </ol>
            );
          }}
        </Load>
      </Section>
    </div>
  );
}
