"use client";

import { CashChart } from "@/components/exhibit";
import { Load, Panel, Section, Stat } from "@/components/kit";
import { useApi } from "@/lib/api";
import { CASH_ES, dateTime, num, usd } from "@/lib/format";
import type { Cash } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function Caja() {
  const state = useApi<Cash>("/cash");
  return (
    <Load state={state}>
      {(c) => {
        const initial = c.entries.filter((e) => e.category === "initial").reduce((s, e) => s + e.amount_usd, 0);
        const revenue = c.entries.filter((e) => e.category === "revenue").reduce((s, e) => s + e.amount_usd, 0);
        const spent = Object.values(c.spend_by_category).reduce((s, v) => s + v, 0);
        const runway = c.runway_launches;
        const cats = Object.entries(c.spend_by_category).sort((a, b) => b[1] - a[1]);
        let running = 0;
        const rows = c.entries.map((e) => ({ ...e, balance: (running += e.amount_usd) })).reverse();
        return (
          <div className="space-y-10">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat tone="accent" label="Saldo" value={usd(c.balance_usd)} hint={initial ? `Empezaste con ${usd(initial)}` : undefined} />
              <Stat label="Gastado" value={usd(spent)} />
              <Stat label="Ingresos" value={usd(revenue)} tone={revenue > 0 ? "success" : undefined} />
              <Stat
                label="Runway"
                value={runway == null ? "-" : `${num(runway)} lanz.`}
                tone={runway == null ? undefined : runway < 1.5 ? "danger" : runway < 2.5 ? "warning" : undefined}
                hint={
                  c.avg_launch_spend_usd
                    ? `Saldo ÷ ${usd(c.avg_launch_spend_usd)} promedio por lanzamiento`
                    : "Se calcula después del primer lanzamiento"
                }
              />
            </div>

            {c.entries.length > 1 && (
              <Section title="Caja en el tiempo" description="El saldo después de cada movimiento. Pasá el mouse para ver el motivo.">
                <Panel>
                  <div className="h-64">
                    <CashChart cash={c} />
                  </div>
                </Panel>
              </Section>
            )}

            {cats.length > 0 && (
              <Section title="En qué se fue la plata">
                <Panel className="space-y-3">
                  {cats.map(([k, v]) => (
                    <div key={k}>
                      <div className="flex justify-between gap-3">
                        <span>{CASH_ES[k] ?? k}</span>
                        <span className="num">
                          {usd(v)} <span className="text-muted-foreground">({num((v / spent) * 100)}%)</span>
                        </span>
                      </div>
                      <div className="mt-1 h-2 rounded-full bg-muted">
                        <div className="h-2 rounded-full bg-section/70" style={{ width: `${(v / spent) * 100}%` }} />
                      </div>
                    </div>
                  ))}
                </Panel>
              </Section>
            )}

            <Section title="Movimientos" description="Cada gasto y cada ingreso, con su motivo. No se puede borrar ni editar.">
              <Panel className="divide-y p-0">
                {rows.map((e, i) => (
                  <div key={i} className="flex items-start gap-4 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p>{e.reason}</p>
                      <p className="text-sm text-muted-foreground">
                        {CASH_ES[e.category] ?? e.category}, {dateTime(e.at)}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className={cn("num font-medium", e.amount_usd > 0 ? "text-success" : "text-foreground")}>
                        {e.amount_usd > 0 ? "+" : "−"}
                        {usd(Math.abs(e.amount_usd)).replace("USD ", "")}
                      </p>
                      <p className="num text-sm text-muted-foreground">{usd(e.balance)}</p>
                    </div>
                  </div>
                ))}
              </Panel>
            </Section>
          </div>
        );
      }}
    </Load>
  );
}
