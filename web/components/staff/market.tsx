"use client";

import { Plus, RefreshCw, Search, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Chips, Empty, Failed, Field, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useResource } from "@/lib/jury";
import {
  SEGMENT_ES,
  usePolled,
  type MarketAttribute,
  type MarketCatalog,
  type MarketGap,
  type MarketQuery,
  type MarketQueryResult,
  type SegmentDim,
} from "@/lib/staff";
import { MarketChat } from "./market-chat";

const ALL = "__all";
const GAPS_POLL_MS = 30_000;
const KEY_RE = /^[a-z][a-z0-9_]{1,39}$/;

const intFmt = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 });
const pctFmt = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 2 });
const int = (n: number) => intFmt.format(n);
/** `part / whole` as a percentage string. */
const share = (part: number, whole: number) => (whole ? `${pctFmt.format((part / whole) * 100)}%` : "-");
/** A 0–1 prevalence as a percentage string. */
const prev = (p: number) => `${pctFmt.format(p * 100)}%`;

/** Turns a gap's target (or anything a team typed) into a valid attribute key, if it can. */
function slug(s: string | null): string {
  return (s ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^[^a-z]+|_+$/g, "")
    .slice(0, 40);
}

type Prefill = { key: string; question: string; n: number };

/** Consultor's tools (spec 003 FR-11, FR-12, BR-09). Organisers append attributes; mentors query and read. */
export function MarketPanel({
  canWrite,
  teamNames,
  verticalNames,
}: {
  canWrite: boolean;
  teamNames: Record<string, string>;
  verticalNames: Record<string, string>;
}) {
  const catalog = useResource<MarketCatalog>("/organizer/market/catalog");
  const attributes = useResource<MarketAttribute[]>("/organizer/market/attributes");
  const gaps = usePolled<MarketGap[]>("/organizer/market/gaps", GAPS_POLL_MS);
  const [prefill, setPrefill] = useState<Prefill | null>(null);

  const added = () => {
    attributes.reload();
    gaps.reload();
  };

  return (
    <div className="space-y-6">
      <div>
        <h2>Mercado (consultor)</h2>
        <p className="mt-1 text-muted-foreground">
          Consultá el mercado simulado en vivo. Si un equipo pregunta algo que el mercado no tiene, agregalo como dato nuevo: lo
          ven todos los equipos desde ese momento y no cambia lanzamientos que ya corrieron.
        </p>
      </div>

      {/* flex, not grid: the chat may not render, and then the query takes the whole row */}
      <div className="flex flex-col gap-6 xl:flex-row xl:items-start">
        <div className="min-w-0 xl:flex-[3]">
          {catalog.error ? (
            <Failed message={catalog.error.message} retry={catalog.reload} />
          ) : !catalog.data ? (
            <p className="py-10 text-center text-muted-foreground">Cargando…</p>
          ) : (
            <QueryTool catalog={catalog.data} attributes={attributes.data ?? []} verticalNames={verticalNames} />
          )}
        </div>
        <MarketChat className="min-w-0 xl:sticky xl:top-20 xl:flex-[2]" />
      </div>

      <Panel className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3>Datos que faltan</h3>
            <p className="mt-1 text-muted-foreground">Preguntas de encuestas que el mercado todavía no puede responder. Se actualiza cada 30 s.</p>
          </div>
          <Button variant="outline" size="sm" onClick={gaps.reload}>
            <RefreshCw /> Actualizar
          </Button>
        </div>
        <Gaps
          gaps={gaps}
          teamNames={teamNames}
          canWrite={canWrite}
          onFill={(g) => setPrefill((p) => ({ key: slug(g.target), question: g.question, n: (p?.n ?? 0) + 1 }))}
        />
      </Panel>

      <div className={canWrite ? "grid gap-6 xl:grid-cols-2" : undefined}>
        {canWrite &&
          (catalog.data ? (
            <AttributeForm key={prefill?.n ?? 0} catalog={catalog.data} prefill={prefill} onAdded={added} onClear={() => setPrefill(null)} />
          ) : (
            <Panel>
              <p className="text-muted-foreground">Cargando…</p>
            </Panel>
          ))}
        <Panel className="space-y-3">
          <h3>Datos agregados</h3>
          {attributes.error ? (
            <Failed message={attributes.error.message} retry={attributes.reload} />
          ) : !attributes.data ? (
            <p className="text-muted-foreground">Cargando…</p>
          ) : !attributes.data.length ? (
            <Empty title="Todavía no agregaron datos">Los datos nuevos aparecen acá y en los filtros de la consulta.</Empty>
          ) : (
            <ul className="space-y-2">
              {attributes.data.map((a) => (
                <li key={a.key} className="rounded-lg border px-3 py-2.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium">
                      {a.label_es} <span className="num text-sm text-faint">{a.key}</span>
                    </span>
                    <span className="num">{prev(a.prevalence)}</span>
                  </div>
                  {Object.entries(a.by_segment ?? {}).map(([dim, o]) => (
                    <p key={dim} className="text-sm text-muted-foreground">
                      {SEGMENT_ES[dim as SegmentDim] ?? dim}:{" "}
                      {Object.entries(o ?? {})
                        .map(([id, p]) => `${id} ${prev(p)}`)
                        .join(", ")}
                    </p>
                  ))}
                  <p className="text-sm text-faint">
                    Fuente: {a.source}
                    {a.added_at && `, ${dateTime(a.added_at)}`}
                    {a.added_by && `, ${a.added_by}`}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}

/* ---- query ---- */

function QueryTool({
  catalog,
  attributes,
  verticalNames,
}: {
  catalog: MarketCatalog;
  attributes: MarketAttribute[];
  verticalNames: Record<string, string>;
}) {
  const [zone, setZone] = useState(ALL);
  const [ageMin, setAgeMin] = useState("");
  const [ageMax, setAgeMax] = useState("");
  const [nse, setNse] = useState<string[]>([]);
  const [interests, setInterests] = useState<string[]>([]);
  const [attrs, setAttrs] = useState<string[]>([]);
  const [find, setFind] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ q: MarketQuery; r: MarketQueryResult; summary: string } | null>(null);

  const nseLabel = useMemo(() => Object.fromEntries(catalog.nse.map((n) => [n.id, n.label_es])), [catalog]);
  const interestLabel = useMemo(() => Object.fromEntries(catalog.interests.map((i) => [i.id, i.label_es])), [catalog]);
  const attrLabel = useMemo(() => Object.fromEntries(attributes.map((a) => [a.key, a.label_es])), [attributes]);
  const byVertical = useMemo(() => {
    const out: Record<string, string[]> = {};
    const f = find.trim().toLowerCase();
    for (const i of catalog.interests)
      if (!f || i.label_es.toLowerCase().includes(f) || i.id.includes(f)) (out[i.vertical] ??= []).push(i.id);
    return out;
  }, [catalog, find]);

  const min = ageMin === "" ? undefined : Number(ageMin);
  const max = ageMax === "" ? undefined : Number(ageMax);
  const ageBad =
    (min != null && (!Number.isInteger(min) || min < 0 || min > 120)) ||
    (max != null && (!Number.isInteger(max) || max < 0 || max > 120)) ||
    (min != null && max != null && min > max);

  function clear() {
    setZone(ALL);
    setAgeMin("");
    setAgeMax("");
    setNse([]);
    setInterests([]);
    setAttrs([]);
    setFind("");
    setResult(null);
    setError(null);
  }

  async function run(e?: React.FormEvent) {
    e?.preventDefault();
    if (ageBad || busy) return;
    const q: MarketQuery = {
      ...(zone !== ALL && { zone }),
      ...(min != null && { age_min: min }),
      ...(max != null && { age_max: max }),
      ...(nse.length > 0 && { nse }),
      ...(interests.length > 0 && { interests }),
      ...(attrs.length > 0 && { attributes: attrs }),
    };
    const parts = [
      q.zone,
      min != null || max != null ? `${min ?? 0} a ${max ?? 120} años` : null,
      nse.length ? `NSE ${nse.map((n) => nseLabel[n] ?? n).join(" o ")}` : null,
      interests.length ? interests.map((i) => interestLabel[i] ?? i).join(" o ") : null,
      ...attrs.map((a) => attrLabel[a] ?? a),
    ].filter(Boolean);
    setBusy(true);
    setError(null);
    try {
      const r = await post<MarketQueryResult>("/organizer/market/query", q);
      setResult({ q, r, summary: parts.length ? parts.join(", ") : "Todo el mercado" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo consultar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="space-y-5">
      <h3>Consulta</h3>
      <form onSubmit={run} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto]">
          <Field label="Zona" htmlFor="q-zone">
            <Select value={zone} onValueChange={setZone}>
              <SelectTrigger id="q-zone" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>Todas las zonas</SelectItem>
                {catalog.zones.map((z) => (
                  <SelectItem key={z.id} value={z.id}>
                    {z.id}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Edad" htmlFor="q-age-min">
            <div className="flex items-center gap-2">
              <Input
                id="q-age-min"
                type="number"
                inputMode="numeric"
                min={0}
                max={120}
                placeholder="Desde"
                value={ageMin}
                onChange={(e) => setAgeMin(e.target.value)}
                className="w-24"
                aria-invalid={ageBad || undefined}
              />
              <span className="text-muted-foreground">a</span>
              <Input
                aria-label="Edad hasta"
                type="number"
                inputMode="numeric"
                min={0}
                max={120}
                placeholder="Hasta"
                value={ageMax}
                onChange={(e) => setAgeMax(e.target.value)}
                className="w-24"
                aria-invalid={ageBad || undefined}
              />
            </div>
          </Field>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-sm text-muted-foreground">Franjas:</span>
          {catalog.age_bands.map((b) => (
            <Button
              key={b.id}
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => {
                setAgeMin(String(b.min));
                setAgeMax(String(b.max));
              }}
            >
              {b.id}
            </Button>
          ))}
        </div>
        {ageBad && <p className="text-sm text-danger">Revisá la edad: números enteros de 0 a 120, y la mínima no puede pasar a la máxima.</p>}

        <Field label="Nivel socioeconómico" hint="Cualquiera de los elegidos.">
          <Chips options={catalog.nse.map((n) => n.id)} value={nse} onChange={setNse} render={(o) => nseLabel[o] ?? o} />
        </Field>

        <Field label="Intereses" hint="Alcanza con tener uno de los elegidos.">
          <div className="space-y-3">
            <Input placeholder="Buscar un interés…" value={find} onChange={(e) => setFind(e.target.value)} className="max-w-xs" />
            {Object.entries(byVertical).map(([v, ids]) => (
              <div key={v} className="space-y-1.5">
                <p className="text-sm text-muted-foreground">{verticalNames[v] ?? `Vertical ${v}`}</p>
                <Chips
                  options={ids}
                  value={interests}
                  onChange={(next) => setInterests(next)}
                  render={(o) => interestLabel[o] ?? o}
                />
              </div>
            ))}
            {!Object.keys(byVertical).length && <p className="text-sm text-muted-foreground">Ningún interés coincide.</p>}
            {interests.length > 0 && (
              <p className="text-sm text-muted-foreground">
                Elegidos: {interests.map((i) => interestLabel[i] ?? i).join(", ")}{" "}
                <button type="button" className="underline underline-offset-4" onClick={() => setInterests([])}>
                  Sacar todos
                </button>
              </p>
            )}
          </div>
        </Field>

        <Field label="Datos agregados" hint="La persona tiene que tener todos los elegidos.">
          {attributes.length ? (
            <Chips options={attributes.map((a) => a.key)} value={attrs} onChange={setAttrs} render={(o) => attrLabel[o] ?? o} />
          ) : (
            <p className="text-sm text-muted-foreground">Todavía no hay datos agregados.</p>
          )}
        </Field>

        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={busy || ageBad}>
            <Search />
            {busy ? "Consultando…" : "Consultar"}
          </Button>
          <Button type="button" variant="ghost" onClick={clear}>
            <X /> Limpiar
          </Button>
        </div>
      </form>

      {error && <Failed message={error} />}
      {result && <QueryResultView result={result} catalog={catalog} nseLabel={nseLabel} />}
    </Panel>
  );
}

function QueryResultView({
  result,
  catalog,
  nseLabel,
}: {
  result: { r: MarketQueryResult; summary: string };
  catalog: MarketCatalog;
  nseLabel: Record<string, string>;
}) {
  const { r } = result;
  const groups: { title: string; rows: [string, number][] }[] = [
    { title: "Por zona", rows: catalog.zones.map((z) => [z.id, r.by_zone[z.id] ?? 0]) },
    { title: "Por edad", rows: catalog.age_bands.map((b) => [b.id, r.by_age[b.id] ?? 0]) },
    { title: "Por NSE", rows: catalog.nse.map((n) => [nseLabel[n.id] ?? n.id, r.by_nse[n.id] ?? 0]) },
  ];
  return (
    <div className="space-y-4 border-t pt-4" aria-live="polite">
      <div>
        <p className="text-sm text-muted-foreground">{result.summary}</p>
        <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
          <span className="num font-heading text-4xl">{int(r.count)}</span>
          <span className="text-muted-foreground">
            personas de {int(r.total)} ({share(r.count, r.total)} del mercado)
          </span>
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {groups.map((g) => (
          <div key={g.title} className="rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-3">{g.title}</TableHead>
                  <TableHead className="text-right">Personas</TableHead>
                  <TableHead className="pr-3 text-right">%</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {g.rows.map(([label, n]) => (
                  <TableRow key={label}>
                    <TableCell className="pl-3">{label}</TableCell>
                    <TableCell className="num text-right">{int(n)}</TableCell>
                    <TableCell className="num pr-3 text-right text-muted-foreground">{share(n, r.count)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---- gaps ---- */

function Gaps({
  gaps,
  teamNames,
  canWrite,
  onFill,
}: {
  gaps: { data: MarketGap[] | null; error: { message: string } | null; reload: () => void };
  teamNames: Record<string, string>;
  canWrite: boolean;
  onFill: (g: MarketGap) => void;
}) {
  if (!gaps.data)
    return gaps.error ? <Failed message={gaps.error.message} retry={gaps.reload} /> : <p className="text-muted-foreground">Cargando…</p>;
  if (!gaps.data.length) return <Empty title="No hay datos pendientes">Cuando una encuesta pregunte algo que el mercado no tiene, aparece acá.</Empty>;
  return (
    <div className="scroll-hint overflow-x-auto rounded-lg border">
      <Table className="text-base">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-3">Equipo</TableHead>
            <TableHead>Pregunta</TableHead>
            <TableHead>Dato</TableHead>
            <TableHead>Cuándo</TableHead>
            <TableHead className="pr-3 text-right">Estado</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {gaps.data.map((g, i) => (
            <TableRow key={`${g.team_id}-${g.asked_at}-${i}`}>
              <TableCell className="pl-3">{teamNames[g.team_id] ?? g.team_id}</TableCell>
              <TableCell className="max-w-md whitespace-normal">{g.question}</TableCell>
              <TableCell className="num text-sm text-muted-foreground">{g.target ?? "-"}</TableCell>
              <TableCell className="text-muted-foreground">{dateTime(g.asked_at)}</TableCell>
              <TableCell className="pr-3 text-right">
                {g.filled ? (
                  <Pill tone="success">Cubierto</Pill>
                ) : canWrite ? (
                  <Button size="xs" variant="outline" onClick={() => onFill(g)}>
                    <Plus /> Agregar este dato
                  </Button>
                ) : (
                  <Pill tone="warning">Falta</Pill>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/* ---- append an attribute (FR-12) ---- */

type Override = { dim: SegmentDim; id: string; pct: string };

function AttributeForm({
  catalog,
  prefill,
  onAdded,
  onClear,
}: {
  catalog: MarketCatalog;
  prefill: Prefill | null;
  onAdded: () => void;
  onClear: () => void;
}) {
  const [key, setKey] = useState(prefill?.key ?? "");
  const [label, setLabel] = useState("");
  const [pct, setPct] = useState("");
  const [source, setSource] = useState("");
  const [overrides, setOverrides] = useState<Override[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const labelInput = useRef<HTMLInputElement>(null);

  // Coming from "Agregar este dato": bring the form into view, ready to type the label
  useEffect(() => {
    if (!prefill) return;
    box.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    labelInput.current?.focus({ preventScroll: true });
  }, [prefill]);

  const segments: Record<SegmentDim, { id: string; label: string }[]> = {
    zone: catalog.zones.map((z) => ({ id: z.id, label: z.id })),
    age_band: catalog.age_bands.map((b) => ({ id: b.id, label: b.id })),
    nse: catalog.nse.map((n) => ({ id: n.id, label: n.label_es })),
  };

  const isPct = (s: string) => s.trim() !== "" && Number.isFinite(Number(s)) && Number(s) >= 0 && Number(s) <= 100;
  const keyOk = KEY_RE.test(key);
  const pctOk = isPct(pct);
  const seen = new Set<string>();
  const overridesOk = overrides.every((o) => {
    const k = `${o.dim}:${o.id}`;
    const ok = !!o.id && isPct(o.pct) && !seen.has(k);
    seen.add(k);
    return ok;
  });
  const can = keyOk && label.trim() !== "" && pctOk && source.trim() !== "" && overridesOk && !busy;

  const setOverride = (i: number, patch: Partial<Override>) =>
    setOverrides((os) => os.map((o, j) => (j === i ? { ...o, ...patch, ...(patch.dim && patch.dim !== o.dim ? { id: "" } : {}) } : o)));

  function reset() {
    setKey("");
    setLabel("");
    setPct("");
    setSource("");
    setOverrides([]);
    setError(null);
    onClear();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!can) return;
    const by_segment: Partial<Record<SegmentDim, Record<string, number>>> = {};
    for (const o of overrides) (by_segment[o.dim] ??= {})[o.id] = Number(o.pct) / 100;
    setBusy(true);
    setError(null);
    try {
      const a = await post<MarketAttribute>("/organizer/market/attributes", {
        key,
        label_es: label.trim(),
        prevalence: Number(pct) / 100,
        ...(overrides.length > 0 && { by_segment }),
        source: source.trim(),
      });
      toast.success(`Agregaste “${a.label_es}” al mercado (${prev(a.prevalence)}).`);
      reset();
      onAdded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo agregar el dato.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="scroll-mt-24 space-y-4" ref={box}>
      <div>
        <h3>Agregar dato al mercado</h3>
        <p className="mt-1 text-muted-foreground">
          Cada persona lo tiene o no según la prevalencia, siempre igual. No se edita: si te equivocás, cargalo con otra clave.
        </p>
      </div>
      {prefill && (
        <div className="rounded-lg border bg-muted/40 px-3 py-2 text-sm">
          <span className="text-muted-foreground">Pregunta del equipo: </span>
          {prefill.question}
        </div>
      )}
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Clave" htmlFor="a-key" hint="Minúsculas, números y guion bajo. Ej.: ceguera">
            <Input
              id="a-key"
              value={key}
              maxLength={40}
              onChange={(e) => setKey(e.target.value.toLowerCase())}
              aria-invalid={(key !== "" && !keyOk) || undefined}
              className="num"
            />
          </Field>
          <Field label="Nombre" htmlFor="a-label" hint="Cómo lo ven los equipos. Ej.: Personas ciegas">
            <Input id="a-label" ref={labelInput} value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)} />
          </Field>
        </div>
        <Field label="Prevalencia general (%)" htmlFor="a-pct" hint="Ej.: 1,5 para 1,5% (≈ 150 de 10.000 personas).">
          <Input
            id="a-pct"
            type="number"
            inputMode="decimal"
            min={0}
            max={100}
            step="any"
            value={pct}
            onChange={(e) => setPct(e.target.value)}
            aria-invalid={(pct !== "" && !pctOk) || undefined}
            className="w-36"
          />
        </Field>

        <div className="space-y-2">
          <p className="font-medium">Por segmento (opcional)</p>
          <p className="text-sm text-muted-foreground">Si una persona cae en varios, gana zona, después edad, después NSE.</p>
          {overrides.map((o, i) => (
            <div key={i} className="flex flex-wrap items-center gap-2">
              <Select value={o.dim} onValueChange={(v) => setOverride(i, { dim: v as SegmentDim })}>
                <SelectTrigger className="w-40" aria-label="Tipo de segmento">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(segments) as SegmentDim[]).map((d) => (
                    <SelectItem key={d} value={d}>
                      {SEGMENT_ES[d]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select value={o.id} onValueChange={(v) => setOverride(i, { id: v })}>
                <SelectTrigger className="w-40" aria-label="Segmento">
                  <SelectValue placeholder="Elegí" />
                </SelectTrigger>
                <SelectContent>
                  {segments[o.dim].map((s) => (
                    <SelectItem key={s.id} value={s.id}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                aria-label="Prevalencia del segmento (%)"
                type="number"
                inputMode="decimal"
                min={0}
                max={100}
                step="any"
                placeholder="%"
                value={o.pct}
                onChange={(e) => setOverride(i, { pct: e.target.value })}
                className="w-24"
              />
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Sacar este segmento"
                onClick={() => setOverrides((os) => os.filter((_, j) => j !== i))}
              >
                <Trash2 />
              </Button>
            </div>
          ))}
          {!overridesOk && <p className="text-sm text-danger">Completá cada segmento con un porcentaje de 0 a 100, sin repetir.</p>}
          <Button type="button" variant="outline" size="sm" onClick={() => setOverrides((os) => [...os, { dim: "zone", id: "", pct: "" }])}>
            <Plus /> Agregar segmento
          </Button>
        </div>

        <Field label="Fuente" htmlFor="a-source" hint="De dónde sale el número. Ej.: OMS 2023, estimación del consultor">
          <Input id="a-source" value={source} maxLength={500} onChange={(e) => setSource(e.target.value)} />
        </Field>

        {error && <Failed message={error} />}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!can}>
            {busy ? "Guardando…" : "Agregar dato"}
          </Button>
          <Button type="button" variant="ghost" onClick={reset}>
            Limpiar
          </Button>
        </div>
      </form>
    </Panel>
  );
}
