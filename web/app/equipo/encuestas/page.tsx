"use client";

import { Info } from "lucide-react";
import { useState } from "react";
import { Empty, Failed, Field, Loading, Panel, Pill, Section } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, post, useApi } from "@/lib/api";
import { dateTime, num, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { Survey, SurveyBucket, SurveyKind, SurveyOptions, Vertical } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 003 FR-13: encuestas al mercado. Answers come from persona data, never an LLM (ADR-0001). */

const KINDS: { id: SurveyKind; label: string; what: string; example: string }[] = [
  {
    id: "behaviour",
    label: "Lo que ya hacen",
    what: "Si hoy tienen ese interés y tu precio les entra en el bolsillo. Es la respuesta más fiel.",
    example: "¿Pagaste por clases de idiomas en el último mes?",
  },
  {
    id: "hypothetical",
    label: "¿Lo comprarías?",
    what: "Una pregunta hipotética sobre tu producto. La gente dice que sí más fácil de lo que después compra: tomalo como techo, no como pronóstico.",
    example: "¿Comprarías una app de clases de inglés a USD 12 por mes?",
  },
  {
    id: "interest",
    label: "Interés",
    what: "Si el tema les interesa. Te da el tamaño del interés, no si te van a comprar.",
    example: "¿Te interesa aprender idiomas?",
  },
  {
    id: "attribute",
    label: "Un dato de la persona",
    what: "Una característica (salud, situación, hábito) que puede no estar en el mercado. Si falta, la organización la investiga y la agrega.",
    example: "¿Sos celíaco o celíaca?",
  },
];

const KIND_LABEL: Record<SurveyKind, string> = Object.fromEntries(KINDS.map((k) => [k.id, k.label])) as Record<SurveyKind, string>;

const NSE_ES: Record<string, string> = {
  bajo: "Bajo",
  "medio-bajo": "Medio bajo",
  medio: "Medio",
  "medio-alto": "Medio alto",
  alto: "Alto",
};

/** The hypothetical question's default target: the team's own canvas, sent as `target: null`. */
const PRODUCT = "__product__";

/** Attribute keys are slugs on the server (`^[a-z][a-z0-9_]{1,39}$`): "Celiaquía" → "celiaquia". */
function slug(s: string) {
  return s
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^[^a-z]+|_+$/g, "")
    .slice(0, 40);
}

const pctOf = (yes: number, n: number) => (n ? (yes / n) * 100 : 0);

function Bars({ title, rows, label = (id) => id }: { title: string; rows: SurveyBucket[]; label?: (id: string) => string }) {
  const shown = rows.filter((r) => r.n > 0);
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-muted-foreground">{title}</p>
      {shown.length === 0 && <p className="text-sm text-muted-foreground">Nadie de la muestra.</p>}
      {shown.map((r) => {
        const p = pctOf(r.yes, r.n);
        return (
          <div key={r.id}>
            <div className="flex justify-between gap-3 text-sm">
              <span className="truncate">{label(r.id)}</span>
              <span className="num shrink-0 text-muted-foreground">
                {r.yes}/{r.n}, <span className="text-foreground">{num(p)}%</span>
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-muted">
              <div className="h-1.5 rounded-full bg-primary/70" style={{ width: `${p}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Result({ s, targetLabel }: { s: Survey; targetLabel: (s: Survey) => string | null }) {
  const t = targetLabel(s);
  return (
    <Panel className="space-y-5">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="accent">{KIND_LABEL[s.question_kind] ?? s.question_kind}</Pill>
          {t && <Pill>{t}</Pill>}
          <span className="num ml-auto text-sm text-muted-foreground">{dateTime(s.created_at)}</span>
        </div>
        <p className="text-lg font-medium">{s.wording}</p>
      </div>

      {s.repeated && (
        <p className="rounded-lg border bg-surface-2 px-3 py-2 text-sm">Ya habías preguntado esto: misma muestra, misma respuesta.</p>
      )}

      {s.gap ? (
        <p className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
          El mercado todavía no tiene ese dato; la organización lo va a investigar.
        </p>
      ) : (
        <>
          <div className="flex items-end gap-4">
            <p className="num font-heading text-5xl">{num(s.share * 100)}%</p>
            <p className="pb-1.5 text-muted-foreground">
              dijo que sí: <span className="num text-foreground">{s.yes}</span> de <span className="num">{s.sample_size}</span> personas
            </p>
          </div>
          {s.question_kind === "hypothetical" && (
            <p className="text-sm text-muted-foreground">
              Es una pregunta hipotética: este número viene inflado. Comparalo con lo que ya hacen.
            </p>
          )}
          <div className="grid gap-5 sm:grid-cols-3">
            <Bars title="Por zona" rows={s.by_zone} />
            <Bars title="Por edad" rows={s.by_age} label={(id) => `${id} años`} />
            <Bars title="Por nivel socioeconómico" rows={s.by_nse} label={(id) => NSE_ES[id] ?? id} />
          </div>
        </>
      )}
    </Panel>
  );
}

function Cap({ o }: { o: SurveyOptions }) {
  const left = Math.max(0, o.cap_per_window - o.used);
  return (
    <p className={cn("text-sm", left === 0 ? "text-warning" : "text-muted-foreground")}>
      <span className="num text-foreground">
        {o.used} de {o.cap_per_window}
      </span>{" "}
      encuestas en esta ventana de lanzamiento.
      {left === 0 ? " Llegaste al tope: podés repetir preguntas, las nuevas se habilitan cuando cierre el lanzamiento." : ""}
      {o.cost_usd > 0 ? ` Cada una cuesta ${usd(o.cost_usd)}.` : ""}
    </p>
  );
}

function Composer({
  o,
  myVertical,
  verticals,
  onDone,
}: {
  o: SurveyOptions;
  myVertical: Vertical | null;
  verticals: Vertical[];
  onDone: (s: Survey) => void;
}) {
  const [kind, setKind] = useState<SurveyKind>("behaviour");
  const [interest, setInterest] = useState("");
  const [hypTarget, setHypTarget] = useState(PRODUCT);
  const [attr, setAttr] = useState("");
  const [wording, setWording] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const meta = KINDS.find((k) => k.id === kind)!;

  // Interests of the team's vertical first: those are the ones its canvas classifies into.
  const groups = [...new Set(o.interests.map((i) => i.vertical))]
    .sort((a, b) => Number(b === myVertical?.id) - Number(a === myVertical?.id))
    .map((vid) => ({
      vid,
      name: verticals.find((v) => v.id === vid)?.name_es ?? `Vertical ${vid}`,
      items: o.interests.filter((i) => i.vertical === vid),
    }));

  const target =
    kind === "attribute" ? slug(attr) : kind === "hypothetical" ? (hypTarget === PRODUCT ? null : hypTarget) : interest || null;
  const ready = wording.trim().length > 0 && (kind === "hypothetical" || (target != null && target.length >= 2));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      const s = await post<Survey>("/surveys", { question_kind: kind, target, wording: wording.trim() });
      onDone(s);
      setWording("");
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "No pudimos hacer la encuesta.");
    } finally {
      setBusy(false);
    }
  }

  const interestSelect = (value: string, onChange: (v: string) => void, withProduct: boolean) => (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id="target" className="w-full">
        <SelectValue placeholder="Elegí un interés" />
      </SelectTrigger>
      <SelectContent>
        {withProduct && (
          <SelectGroup>
            <SelectItem value={PRODUCT}>Tu producto, como está en el Lab</SelectItem>
          </SelectGroup>
        )}
        {groups.map((g) => (
          <SelectGroup key={g.vid}>
            <SelectLabel>
              {g.name}
              {g.vid === myVertical?.id ? " (tu vertical)" : ""}
            </SelectLabel>
            {g.items.map((i) => (
              <SelectItem key={i.id} value={i.id}>
                {i.label_es}
              </SelectItem>
            ))}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  );

  return (
    <form onSubmit={submit} className="space-y-5">
      <fieldset className="space-y-2">
        <legend className="mb-1.5 font-medium">Qué tipo de pregunta</legend>
        <div className="grid grid-cols-2 gap-2">
          {KINDS.map((k) => (
            <button
              key={k.id}
              type="button"
              aria-pressed={kind === k.id}
              onClick={() => {
                setKind(k.id);
                setError(null);
              }}
              className={cn(
                "min-h-11 rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors",
                kind === k.id ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {k.label}
            </button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{meta.what}</p>
      </fieldset>

      {kind === "attribute" ? (
        <Field
          label="El dato que buscás"
          htmlFor="target"
          hint={attr && slug(attr) ? `Lo buscamos en el mercado como «${slug(attr)}».` : "Una o dos palabras, por ejemplo: celiaquía."}
        >
          <Input id="target" value={attr} onChange={(e) => setAttr(e.target.value)} maxLength={60} placeholder="celiaquía" />
        </Field>
      ) : kind === "hypothetical" ? (
        <Field label="Sobre qué" htmlFor="target" hint="Por defecto, tu producto con su precio y su ICP. También podés preguntar por un interés.">
          {interestSelect(hypTarget, setHypTarget, true)}
        </Field>
      ) : (
        <Field label="Interés" htmlFor="target" hint="Las respuestas salen de los intereses de cada persona del mercado.">
          {interestSelect(interest, setInterest, false)}
        </Field>
      )}

      <Field label="Tu pregunta" htmlFor="wording" hint="Si repetís la misma pregunta, te devolvemos la misma respuesta y no cuenta para el tope.">
        <Textarea id="wording" value={wording} onChange={(e) => setWording(e.target.value)} maxLength={300} rows={3} placeholder={meta.example} />
      </Field>

      {error && (
        <p className="text-danger" role="alert">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" disabled={!ready || busy}>
          {busy ? "Preguntando…" : "Hacer la encuesta"}
        </Button>
        <Cap o={o} />
      </div>
    </form>
  );
}

export default function Encuestas() {
  const { vertical, schedule } = useTeam();
  const closes = schedule?.items.filter((i) => i.kind === "launch_close").length ?? 3;
  const windowLabel = (n: number) => (n > closes ? "Después del último lanzamiento" : `Antes del lanzamiento ${n}`);
  const options = useApi<SurveyOptions>("/surveys/options");
  const history = useApi<Survey[]>("/surveys");
  const verticals = useApi<{ verticals: Vertical[] }>("/verticals");
  const [shown, setShown] = useState<Survey | null>(null);

  const interestLabel = (id: string) => options.data?.interests.find((i) => i.id === id)?.label_es ?? id;
  const targetLabel = (s: Survey) => (s.target == null ? (s.question_kind === "hypothetical" ? "Tu producto" : null) : interestLabel(s.target));
  const current = shown ?? history.data?.[0] ?? null;

  return (
    <div className="space-y-10">
      <div className="max-w-3xl">
        <h1 className="text-3xl">Encuestas al mercado</h1>
        <p className="mt-2 text-muted-foreground">
          Cada encuesta le pregunta a {options.data?.sample_size ?? 100} personas al azar de todo el mercado, no solo a tu
          ICP. Mismo equipo y misma pregunta, misma respuesta.
        </p>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Section title="Nueva encuesta">
          <p className="flex items-start gap-2.5 rounded-xl border bg-surface-2 px-4 py-3 text-sm">
            <Info className="mt-0.5 size-4 shrink-0 text-brand" />
            <span>
              <strong className="font-semibold">The Mom Test:</strong> preguntar por lo que la gente ya hace da datos más fieles
              que «¿lo comprarías?». Probá las dos sobre lo mismo y compará.
            </span>
          </p>
          {options.data ? (
            <Composer
              o={options.data}
              myVertical={vertical}
              verticals={verticals.data?.verticals ?? []}
              onDone={(s) => {
                setShown(s);
                history.reload();
                options.reload();
              }}
            />
          ) : options.error ? (
            <Failed message={options.error} retry={options.reload} />
          ) : (
            <Loading />
          )}
        </Section>

        <Section title="Resultado">
          {current ? (
            <Result s={current} targetLabel={targetLabel} />
          ) : history.error ? (
            <Failed message={history.error} retry={history.reload} />
          ) : history.loading ? (
            <Loading />
          ) : (
            <Empty title="Todavía no hiciste encuestas">Armá tu primera pregunta y mirá qué contesta el mercado.</Empty>
          )}
        </Section>
      </div>

      {history.data && history.data.length > 0 && (
        <Section title="Historial" description="Todas las encuestas del equipo, la más nueva arriba. Tocá una para ver el detalle.">
          <Panel className="divide-y p-0">
            {history.data.map((s) => {
              const on = current?.id === s.id;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setShown(s)}
                  aria-current={on ? "true" : undefined}
                  className={cn("flex w-full items-start gap-4 px-5 py-3 text-left transition-colors hover:bg-white/[0.03]", on && "bg-surface-2")}
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate">{s.wording}</p>
                    <p className="text-sm text-muted-foreground">
                      {KIND_LABEL[s.question_kind] ?? s.question_kind}
                      {targetLabel(s) ? `, ${targetLabel(s)}` : ""}, {windowLabel(s.launch_window)}, {dateTime(s.created_at)}
                    </p>
                  </div>
                  <p className={cn("num shrink-0 font-medium", s.gap && "text-warning")}>{s.gap ? "Sin dato" : `${num(s.share * 100)}%`}</p>
                </button>
              );
            })}
          </Panel>
        </Section>
      )}
    </div>
  );
}
