"use client";

import { useState, useSyncExternalStore } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Panel, Pill } from "@/components/kit";
import { dateTime, num } from "@/lib/format";
import type {
  PollDimension,
  PollSegment,
  PollSurvey,
  SurveyOptions,
} from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 003 FR-13 (#78): percentages per option, per archetype, and per one dimension at a time. */

const NSE_ES: Record<string, string> = {
  bajo: "Bajo",
  "medio-bajo": "Medio bajo",
  medio: "Medio",
  "medio-alto": "Medio alto",
  alto: "Alto",
};

const DIMENSIONS: {
  id: Exclude<PollDimension, "by_archetype">;
  label: string;
  name: (id: string) => string;
}[] = [
  { id: "by_zone", label: "Zona", name: (id) => id },
  { id: "by_age", label: "Edad", name: (id) => `${id} años` },
  {
    id: "by_nse",
    label: "Nivel socioeconómico",
    name: (id) => NSE_ES[id] ?? id,
  },
];

type Col = {
  key: string;
  text: string;
  hypothetical: boolean;
  segments: PollSegment[];
};

/** One row per segment, one column per option; the cell is the % of that segment who chose it. */
function Matrix({
  cols,
  rows,
  name,
}: {
  cols: Col[];
  rows: { id: string; n: number }[];
  name: (id: string) => string;
}) {
  const shown = rows.filter((r) => r.n > 0);
  return (
    <div className="scroll-hint overflow-x-auto rounded-xl border">
      <table className="w-full min-w-[34rem] border-collapse text-sm">
        <thead>
          <tr className="border-b bg-surface-2 text-left">
            <th
              scope="col"
              className="sticky left-0 z-10 bg-surface-2 px-3 py-2 font-medium"
            >
              Grupo
            </th>
            {cols.map((c) => (
              <th
                key={c.key}
                scope="col"
                className="max-w-40 px-3 py-2 align-bottom font-medium"
              >
                <span className="line-clamp-3">{c.text}</span>
                {c.hypothetical && (
                  <span className="block text-xs font-normal text-warning">
                    hipotética
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.id} className="border-b last:border-0">
              <th
                scope="row"
                className="sticky left-0 z-10 bg-surface px-3 py-2 text-left font-medium"
              >
                {name(r.id)}
                <span className="num block text-xs font-normal text-muted-foreground">
                  {r.n} personas
                </span>
              </th>
              {cols.map((c) => {
                const seg = c.segments.find((s) => s.id === r.id);
                const p = seg?.pct ?? 0;
                return (
                  <td key={c.key} className="px-3 py-2">
                    <div className="num font-medium">{num(p)}%</div>
                    <div className="mt-1 h-1.5 rounded-full bg-muted">
                      <div
                        className="h-1.5 rounded-full"
                        style={{ width: `${p}%`, background: colorOf(c.key) }}
                      />
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One colour per option, the same in the legend, the bars and the tables. Readable on the dark theme. */
export const OPTION_COLORS = [
  "#60a5fa",
  "#34d399",
  "#fbbf24",
  "#f472b6",
  "#a78bfa",
  "#fb923c",
];
const NONE_COLOR = "#8a8a8a";
export const colorOf = (key: string) =>
  key === "none"
    ? NONE_COLOR
    : OPTION_COLORS[Number(key) % OPTION_COLORS.length];

const AXIS = {
  fill: "var(--muted-foreground)",
  fontSize: 13,
  fontFamily: "var(--font-jetbrains)",
};
const TIP = {
  contentStyle: {
    background: "var(--popover)",
    border: "1px solid var(--input)",
    borderRadius: 8,
    fontFamily: "var(--font-jetbrains)",
  },
  labelStyle: { color: "var(--foreground)" },
  itemStyle: { color: "var(--foreground)" },
  cursor: { fill: "rgb(255 255 255 / 0.04)" },
};

const subscribe = (cb: () => void) => {
  const m = window.matchMedia("(prefers-reduced-motion: reduce)");
  m.addEventListener("change", cb);
  return () => m.removeEventListener("change", cb);
};
/** No chart animation when the visitor asked for less motion. */
function useReducedMotion() {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    () => true,
  );
}

const noop = () => () => {};
/** False while rendering on the server and during hydration, so charts first draw on the client with the real motion setting. */
function useMounted() {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}

/** Splits a label over two lines at the nearest space so long names don't run into the bars. */
function Tick({
  x,
  y,
  payload,
  width = 110,
}: {
  x?: number;
  y?: number;
  payload?: { value: string };
  width?: number;
}) {
  const text = payload?.value ?? "";
  const max = Math.floor(width / 8.6);
  let a = text;
  let b = "";
  if (text.length > max) {
    const cut = text.lastIndexOf(" ", max);
    a = text.slice(0, cut > 0 ? cut : max);
    b = text.slice(a.length).trim();
    if (b.length > max) b = `${b.slice(0, max - 1)}…`;
  }
  return (
    <text
      x={x}
      y={y}
      textAnchor="end"
      fill="var(--muted-foreground)"
      fontSize={13}
      fontFamily="var(--font-jetbrains)"
    >
      <tspan x={x} dy={b ? "-0.3em" : "0.35em"}>
        {a}
      </tspan>
      {b && (
        <tspan x={x} dy="1.2em">
          {b}
        </tspan>
      )}
    </text>
  );
}

type Series = { key: string; text: string; hypothetical: boolean };

/** Grouped horizontal bars: one group per segment (archetype, zone, ...), one bar per option. */
function GroupedBars({
  series,
  rows,
  label,
}: {
  series: Series[];
  rows: { id: string; name: string; values: Record<string, number> }[];
  label: string;
}) {
  const still = useReducedMotion();
  const data = rows.map((r) => ({ name: r.name, ...r.values }));
  const barH = 13;
  const height = data.length * (series.length * barH + 22) + 36;
  const mounted = useMounted();
  return (
    <div role="img" aria-label={label} style={{ height }} className="w-full">
      {mounted && (
        <ResponsiveContainer>
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 16, left: 0, bottom: 0 }}
            barCategoryGap="22%"
            barGap={2}
          >
            <CartesianGrid horizontal={false} stroke="var(--border)" />
            <XAxis
              type="number"
              domain={[0, 100]}
              tick={AXIS}
              axisLine={false}
              tickLine={false}
              unit="%"
              ticks={[0, 50, 100]}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={120}
              tick={<Tick width={112} />}
              axisLine={false}
              tickLine={false}
              interval={0}
            />
            <Tooltip
              {...TIP}
              formatter={(v, k) => [
                `${num(Number(v))}%`,
                series.find((s) => s.key === k)?.text ?? String(k),
              ]}
            />
            {series.map((s) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.key}
                fill={colorOf(s.key)}
                barSize={barH}
                radius={[0, 4, 4, 0]}
                isAnimationActive={!still}
                minPointSize={2}
              >
                {data.map((d) => (
                  <Cell
                    key={d.name}
                    fill={colorOf(s.key)}
                    stroke={s.hypothetical ? "#fff" : undefined}
                    strokeDasharray={s.hypothetical ? "3 2" : undefined}
                    strokeOpacity={0.6}
                  />
                ))}
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

function Legend({ series, numbered = false }: { series: Series[]; numbered?: boolean }) {
  return (
    <ul className="flex flex-col gap-1.5 text-sm sm:flex-row sm:flex-wrap sm:gap-x-5">
      {series.map((s) => (
        <li key={s.key} className="flex items-start gap-2">
          <span
            aria-hidden
            className="mt-1 size-3 shrink-0 rounded-sm"
            style={{
              background: colorOf(s.key),
              outline: s.hypothetical ? "1px dashed #fff" : undefined,
              outlineOffset: 1,
            }}
          />
          <span>
            {numbered && <span className="num mr-1.5 text-muted-foreground">{series.indexOf(s) + 1}.</span>}
            {s.text}
            {s.hypothetical && (
              <span className="ml-1.5 rounded-full bg-warning-soft px-2 py-0.5 text-xs font-medium text-warning">
                hipotética
              </span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Chart with a "Ver tabla" switch, so the numbers stay reachable (and readable by a screen reader). */
function ChartOrTable({
  title,
  hint,
  chart,
  table,
}: {
  title: React.ReactNode;
  hint?: string;
  chart: React.ReactNode;
  table: React.ReactNode;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-heading text-lg">{title}</h4>
        <button
          type="button"
          aria-pressed={asTable}
          onClick={() => setAsTable((v) => !v)}
          className="h-9 rounded-full border px-3.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          {asTable ? "Ver gráfico" : "Ver tabla"}
        </button>
      </div>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      {asTable ? table : chart}
    </section>
  );
}

export function PollResult({
  s,
  categories,
}: {
  s: PollSurvey;
  categories: SurveyOptions["categories"];
}) {
  const [dim, setDim] = useState<(typeof DIMENSIONS)[number]["id"]>("by_zone");
  const label = (id: string) =>
    categories.find((c) => c.id === id)?.label_es ?? id;
  const archetypeName = (id: string) =>
    s.archetypes.find((a) => a.id === id)?.label_es ?? id;
  const series: Series[] = [
    ...s.options.map((o) => ({
      key: String(o.index),
      text: o.text,
      hypothetical: o.hypothetical,
    })),
    ...(s.none
      ? [{ key: "none", text: s.none.text, hypothetical: false }]
      : []),
  ];
  const cols = (d: PollDimension): Col[] =>
    series.map((x) => ({
      key: x.key,
      text: x.text,
      hypothetical: x.hypothetical,
      segments: x.key === "none" ? s.none![d] : s.options[Number(x.key)][d],
    }));
  const rowsOf = (d: PollDimension, name: (id: string) => string) =>
    cols(d)[0]
      .segments.filter((g) => g.n > 0)
      .map((g) => ({
        id: g.id,
        n: g.n,
        name: name(g.id),
        values: Object.fromEntries(
          cols(d).map((c) => [
            c.key,
            c.segments.find((x) => x.id === g.id)?.pct ?? 0,
          ]),
        ) as Record<string, number>,
      }));
  const d = DIMENSIONS.find((x) => x.id === dim)!;
  const overall = series.map((x) => ({
    ...x,
    pct: x.key === "none" ? s.none!.pct : s.options[Number(x.key)].pct,
  }));
  const hyp = s.options.filter((o) => o.hypothetical);
  const summary = (rows: { name: string; values: Record<string, number> }[]) =>
    rows
      .map(
        (r) =>
          `${r.name}: ${series.map((x) => `${x.text} ${num(r.values[x.key])}%`).join(", ")}`,
      )
      .join(". ");
  const arch = rowsOf("by_archetype", archetypeName);
  const dimRows = rowsOf(dim, d.name);
  const still = useReducedMotion();
  const mounted = useMounted();

  return (
    <Panel className="space-y-8">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="accent">
            {s.answer_mode === "single" ? "Una sola opción" : "Varias opciones"}
          </Pill>
          {s.classified_by === "keywords" && (
            <Pill>Categorías por palabras clave</Pill>
          )}
          <span className="num ml-auto text-sm text-muted-foreground">
            {dateTime(s.created_at)}
          </span>
        </div>
        <p className="text-lg font-medium">{s.wording}</p>
        <p className="text-sm text-muted-foreground">
          Respondieron{" "}
          <span className="num text-foreground">{s.sample_size}</span> personas
          al azar de todo el mercado.
        </p>
      </div>

      {s.repeated && (
        <p className="rounded-lg border bg-surface-2 px-3 py-2 text-sm">
          Ya habías hecho esta encuesta: misma muestra, misma respuesta.
        </p>
      )}

      <ChartOrTable
        title="Qué eligió el mercado"
        hint={
          s.answer_mode === "single"
            ? "Cada persona eligió una opción: los porcentajes suman 100."
            : "Cada persona pudo marcar varias: los porcentajes no suman 100."
        }
        chart={
          <div className="space-y-3">
            <Legend series={series} />
            <div
              role="img"
              aria-label={overall
                .map((x) => `${x.text}: ${num(x.pct)}%`)
                .join(". ")}
              style={{ height: overall.length * 44 + 28 }}
              className="w-full"
            >
              {mounted && (
                <ResponsiveContainer>
                  <BarChart
                    data={overall.map((x, i) => ({ ...x, n: String(i + 1) }))}
                    layout="vertical"
                    margin={{ top: 0, right: 44, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid horizontal={false} stroke="var(--border)" />
                    <XAxis
                      type="number"
                      domain={[0, 100]}
                      tick={AXIS}
                      axisLine={false}
                      tickLine={false}
                      unit="%"
                      ticks={[0, 50, 100]}
                    />
                    <YAxis
                      type="category"
                      dataKey="n"
                      width={22}
                      tick={AXIS}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      {...TIP}
                      formatter={(v) => [`${num(Number(v))}%`, "Eligieron"]}
                      labelFormatter={(_, p) => p?.[0]?.payload?.text ?? ""}
                    />
                    <Bar
                      dataKey="pct"
                      barSize={24}
                      radius={[0, 6, 6, 0]}
                      isAnimationActive={!still}
                    >
                      {overall.map((x) => (
                        <Cell
                          key={x.key}
                          fill={colorOf(x.key)}
                          stroke={x.hypothetical ? "#fff" : undefined}
                          strokeDasharray={x.hypothetical ? "3 2" : undefined}
                          strokeOpacity={0.6}
                        />
                      ))}
                      <LabelList
                        dataKey="pct"
                        position="right"
                        formatter={(v) => `${num(Number(v))}%`}
                        style={{ ...AXIS, fill: "var(--foreground)" }}
                      />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
            {hyp.length > 0 && (
              <p className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-sm text-warning">
                {hyp.length === 1
                  ? "La opción con borde punteado es hipotética"
                  : "Las opciones con borde punteado son hipotéticas"}
                : la gente dice que sí más fácil de lo que después hace. Tomala
                como techo, no como pronóstico.
              </p>
            )}
            <ul className="grid gap-1 text-sm text-muted-foreground">
              {s.options.map((o) => (
                <li key={o.index}>
                  <span style={{ color: colorOf(String(o.index)) }}>●</span> «
                  {o.text}» la leímos como{" "}
                  <span className="text-foreground">{label(o.category)}</span>.
                </li>
              ))}
            </ul>
          </div>
        }
        table={
          <ul className="divide-y rounded-xl border">
            {overall.map((x) => (
              <li
                key={x.key}
                className="flex items-baseline justify-between gap-3 px-3 py-2 text-sm"
              >
                <span>
                  <span style={{ color: colorOf(x.key) }}>●</span> {x.text}
                  {x.hypothetical ? " (hipotética)" : ""}
                </span>
                <span className="num font-medium">{num(x.pct)}%</span>
              </li>
            ))}
          </ul>
        }
      />

      <ChartOrTable
        title="Por tipo de usuario"
        hint="Cada persona del mercado está en un solo grupo, así que podés comparar con otros equipos."
        chart={
          <div className="space-y-3">
            <Legend series={series} />
            <GroupedBars series={series} rows={arch} label={summary(arch)} />
          </div>
        }
        table={
          <Matrix
            cols={cols("by_archetype")}
            rows={arch}
            name={(id) => archetypeName(id)}
          />
        }
      />

      <ChartOrTable
        title={
          <span className="flex flex-wrap items-center gap-3">
            Cortar por
            <span
              role="group"
              aria-label="Cortar por"
              className="flex flex-wrap gap-2"
            >
              {DIMENSIONS.map((x) => (
                <button
                  key={x.id}
                  type="button"
                  aria-pressed={dim === x.id}
                  onClick={() => setDim(x.id)}
                  className={cn(
                    "h-9 rounded-full border px-3.5 font-sans text-sm font-medium transition-colors",
                    dim === x.id
                      ? "border-primary bg-primary-soft text-primary"
                      : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
                  )}
                >
                  {x.label}
                </button>
              ))}
            </span>
          </span>
        }
        chart={
          <div className="space-y-3">
            <Legend series={series} />
            <GroupedBars
              series={series}
              rows={dimRows}
              label={summary(dimRows)}
            />
          </div>
        }
        table={
          <Matrix cols={cols(dim)} rows={dimRows} name={(id) => d.name(id)} />
        }
      />
    </Panel>
  );
}
