"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "@/lib/api";
import { num, usd } from "@/lib/format";
import type { Case, Cash, ChannelRow, FormState, Launch, ZoneRow } from "@/lib/types";

/**
 * The incident's evidence board (FR-33, design §9.4): a chart drawn from the team's own launches,
 * form or cash. It never shows a number the team's data doesn't have (FR-07).
 */

const AXIS = { fill: "var(--muted-foreground)", fontSize: 14, fontFamily: "var(--font-jetbrains)" };
const GRID = "var(--border)";
const TIP = {
  contentStyle: { background: "var(--popover)", border: "1px solid var(--input)", borderRadius: 8, fontFamily: "var(--font-jetbrains)" },
  labelStyle: { color: "var(--foreground)" },
  itemStyle: { color: "var(--foreground)" },
  cursor: { fill: "rgb(255 255 255 / 0.04)" },
};

function Frame({ title, note, height, children }: { title: string; note?: string; height?: number; children: React.ReactNode }) {
  return (
    <figure className="rounded-xl border border-t-2 border-t-section bg-background p-4">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-medium text-section">Evidencia: {title}</span>
        {note && <span className="text-sm text-muted-foreground">{note}</span>}
      </figcaption>
      <div className={height ? "mt-3" : "mt-3 h-56"} style={height ? { height } : undefined}>{children}</div>
    </figure>
  );
}

/** Conversion by zone. Zones under half the launch's total conversion are drawn red. */
export function ZoneChart({ zones, total, low }: { zones: ZoneRow[]; total: number; low?: string }) {
  return (
      <ResponsiveContainer>
        <BarChart data={zones} margin={{ top: 24, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="zone" tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis tick={AXIS} axisLine={false} tickLine={false} unit="%" />
          <Tooltip
            {...TIP}
            formatter={(v, _n, p) => [`${num(Number(v))}%, ${num(p.payload.buyers)} de ${num(p.payload.reached)}`, "Conversión"]}
          />
          <Bar dataKey="conversion" radius={[6, 6, 0, 0]} maxBarSize={72} isAnimationActive={false}>
            {zones.map((z) => (
              <Cell key={z.zone} fill={z.zone === low || (!low && z.conversion < total / 2) ? "var(--destructive)" : "var(--section)"} />
            ))}
            <LabelList dataKey="conversion" position="top" formatter={(v) => `${num(Number(v))}%`} style={{ ...AXIS, fill: "var(--foreground)" }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
  );
}

function ZoneConversion({ c, launches }: { c: Case; launches: Launch[] }) {
  const no = Number(c.trigger_values?.launch_no) || launches[launches.length - 1]?.launch_no;
  const l = launches.find((x) => x.launch_no === no);
  const zones = l?.traction.by_zone ?? [];
  if (!zones.length) return null;
  return (
    <Frame title={`conversión por zona, lanzamiento ${no}`} note={`Total ${num(l!.traction.conversion)}%`}>
      <ZoneChart zones={zones} total={l!.traction.conversion} low={String(c.trigger_values?.zone_low ?? "")} />
    </Frame>
  );
}

const ROW_PX = 48;
const CHANNEL_AXIS_PX = 32;

/** Height the channel chart needs so that two-line labels never touch the next row's. */
export const channelChartHeight = (rows: number) => Math.max(rows, 1) * ROW_PX + CHANNEL_AXIS_PX;

/** Greedy word wrap to `lines` lines of `max` chars; the last line is cut with an ellipsis. */
function wrapLabel(text: string, max: number, lines = 2): string[] {
  const out: string[] = [];
  let rest = text.trim();
  while (rest && out.length < lines) {
    if (rest.length <= max) {
      out.push(rest);
      rest = "";
      break;
    }
    let cut = rest.lastIndexOf(" ", max);
    if (cut <= 0) cut = max;
    out.push(rest.slice(0, cut).trimEnd());
    rest = rest.slice(cut).trimStart();
  }
  if (rest) {
    const last = out[out.length - 1];
    out[out.length - 1] = `${last.length >= max ? last.slice(0, max - 1) : last}…`;
  }
  return out;
}

function ChannelTick({ x, y, payload, chars, fontSize }: { x?: number; y?: number; payload?: { value: string }; chars: number; fontSize: number }) {
  const full = String(payload?.value ?? "");
  const lines = wrapLabel(full, chars);
  const lh = fontSize * 1.2;
  return (
    <text x={x} y={y} textAnchor="end" {...AXIS} fontSize={fontSize}>
      <title>{full}</title>
      {lines.map((ln, i) => (
        <tspan key={i} x={x} dy={i === 0 ? ((1 - lines.length) * lh) / 2 + fontSize * 0.35 : lh}>
          {ln}
        </tspan>
      ))}
    </text>
  );
}

/** CAC by channel, horizontal bars. Sizes itself from the row count; the parent must give it `channelChartHeight(rows.length)`. */
export function ChannelChart({ rows }: { rows: ChannelRow[] }) {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 480px)");
    const on = () => setNarrow(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  const fontSize = narrow ? 11 : 13;
  const width = narrow ? 104 : 170;
  const chars = Math.floor(width / (fontSize * 0.62));
  return (
    <div style={{ height: channelChartHeight(rows.length) }}>
      <ResponsiveContainer>
        <BarChart data={rows} layout="vertical" margin={{ top: 0, right: narrow ? 72 : 80, left: 0, bottom: 0 }}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis
            type="category"
            dataKey="channel"
            axisLine={false}
            tickLine={false}
            width={width}
            interval={0}
            tick={<ChannelTick chars={chars} fontSize={fontSize} />}
          />
          <Tooltip
            {...TIP}
            formatter={(v, _n, p) => [`${usd(Number(v))}, ${num(p.payload.buyers)} compradores con ${usd(p.payload.spend_usd)}`, "CAC"]}
          />
          <Bar dataKey="cac" fill="var(--section)" radius={[0, 6, 6, 0]} maxBarSize={28} isAnimationActive={false}>
            <LabelList
              dataKey="cac"
              position="right"
              formatter={(v) => usd(Number(v))}
              style={{ ...AXIS, fontSize, fill: "var(--foreground)", whiteSpace: "nowrap" }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function ChannelCac({ launches }: { launches: Launch[] }) {
  const l = launches[launches.length - 1];
  const rows = l?.traction.by_channel ?? [];
  if (!rows.length) return null;
  return (
    <Frame title={`CAC por canal, lanzamiento ${l.launch_no}`} height={channelChartHeight(rows.length)}>
      <ChannelChart rows={rows} />
    </Frame>
  );
}

function UnitMargin({ form }: { form: FormState }) {
  const f = form.fields;
  const price = f.price_usd ?? 0;
  if (!price) return null;
  const fee = (price * form.card_fee_pct) / 100;
  const variable = form.variable_cost_usd;
  const margin = price - fee - variable;
  const parts = [
    { k: "Comisión", v: fee, c: "var(--destructive)" },
    { k: "Costo variable", v: variable, c: "var(--warning)" },
    { k: "Te queda", v: Math.max(0, margin), c: "var(--success)" },
  ];
  return (
    <Frame title="a dónde va cada venta" note={`Precio ${usd(price, true)}`}>
      <div className="flex h-full flex-col justify-center gap-4">
        {/* One stacked bar; the whole bar fills in, never the segments one by one */}
        <div className="animate-fill flex h-12 w-full overflow-hidden rounded-lg">
          {parts.map((p) =>
            p.v > 0 ? (
              <div key={p.k} className="h-full shrink-0" style={{ flexBasis: `${(p.v / price) * 100}%`, background: p.c }} title={`${p.k}: ${usd(p.v, true)}`} />
            ) : null,
          )}
        </div>
        <div className="grid grid-cols-3 gap-3">
          {parts.map((p) => (
            <div key={p.k}>
              <div className="flex items-center gap-2">
                <span className="size-2.5 rounded-sm" style={{ background: p.c }} />
                <span className="text-sm text-muted-foreground">{p.k}</span>
              </div>
              <p className="num mt-0.5 text-xl font-semibold">{usd(p.v, true)}</p>
              <p className="num text-sm text-muted-foreground">{num((p.v / price) * 100)}%</p>
            </div>
          ))}
        </div>
      </div>
    </Frame>
  );
}

/** Balance after every ledger entry, as a step line. */
export function CashChart({ cash }: { cash: Cash }) {
  const data = cash.entries.reduce<{ i: number; saldo: number; label: string }[]>(
    (acc, e, i) => [...acc, { i, saldo: (acc[i - 1]?.saldo ?? 0) + e.amount_usd, label: e.reason }],
    [],
  );
  return (
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="i" tick={false} axisLine={false} tickLine={false} />
          <YAxis tick={AXIS} axisLine={false} tickLine={false} tickFormatter={(v) => `${num(v / 1000)}k`} />
          <Tooltip {...TIP} labelFormatter={(_, p) => p?.[0]?.payload.label ?? ""} formatter={(v) => [usd(Number(v)), "Saldo"]} />
          <Line type="linear" dataKey="saldo" stroke="var(--section)" strokeWidth={2.5} dot={{ r: 3, fill: "var(--section)" }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
  );
}

function CashRunway({ cash }: { cash: Cash }) {
  if (cash.entries.length < 2) return null;
  return (
    <Frame title="caja después de cada movimiento" note={cash.runway_launches != null ? `Runway ${num(cash.runway_launches)} lanzamientos` : undefined}>
      <CashChart cash={cash} />
    </Frame>
  );
}

export function Exhibit({ c }: { c: Case }) {
  const kind = c.exhibit ?? "none";
  const launches = useApi<Launch[]>(kind === "zone_conversion" || kind === "channel_cac" ? "/launches" : null);
  const form = useApi<FormState>(kind === "unit_margin" ? "/form" : null);
  const cash = useApi<Cash>(kind === "cash_runway" ? "/cash" : null);
  if (kind === "zone_conversion" && launches.data) return <ZoneConversion c={c} launches={launches.data} />;
  if (kind === "channel_cac" && launches.data) return <ChannelCac launches={launches.data} />;
  if (kind === "unit_margin" && form.data) return <UnitMargin form={form.data} />;
  if (kind === "cash_runway" && cash.data) return <CashRunway cash={cash.data} />;
  return null;
}
