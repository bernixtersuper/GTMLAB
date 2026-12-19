"use client";

import { useState } from "react";
import { Empty, Failed, Field, Load, Loading, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ApiError, post, useApi } from "@/lib/api";
import { dateTime, num } from "@/lib/format";
import type { Interview, InterviewOptions, InterviewProfile, InterviewQuestion } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 002 FR-13: entrevistas a perfiles. Answers come from persona data, never an LLM (ADR-0001). */

const ANY = "__any__";
const ICP = "__icp__";

const NSE_ES: Record<string, string> = {
  bajo: "Bajo",
  "medio-bajo": "Medio bajo",
  medio: "Medio",
  "medio-alto": "Medio alto",
  alto: "Alto",
};

const GROUPS: { title: string; hint: string; kinds: InterviewQuestion["kind"][] }[] = [
  { title: "Lo que ya hizo", hint: "Conducta pasada: la respuesta más fiel.", kinds: ["behaviour", "interest"] },
  { title: "Lo que haría", hint: "Hipotéticas: la gente dice que sí más de lo que después hace.", kinds: ["hypothetical"] },
];

function describe(p: InterviewProfile, o: InterviewOptions): string {
  if (p.icp) return "Tu ICP";
  const bits: string[] = [];
  if (p.zones.length) bits.push(p.zones.join(", "));
  if (p.age_min != null || p.age_max != null) bits.push(`${p.age_min ?? "0"} a ${p.age_max ?? "+"} años`);
  if (p.nse.length) bits.push(p.nse.map((n) => NSE_ES[n] ?? n).join(", "));
  if (p.interests.length) bits.push(p.interests.map((i) => o.interests.find((x) => x.id === i)?.label_es ?? i).join(", "));
  return bits.length ? bits.join(", ") : "Todo el mercado";
}

function Cap({ o }: { o: InterviewOptions }) {
  const left = Math.max(0, o.cap_per_window - o.used);
  return (
    <p className={cn("text-sm", left === 0 ? "text-warning" : "text-muted-foreground")} aria-live="polite">
      <span className="num text-foreground">
        {o.used} de {o.cap_per_window}
      </span>{" "}
      respuestas en esta ventana de lanzamiento.
      {left === 0 ? " Llegaste al tope: podés repetir preguntas, las nuevas se habilitan cuando se desbloquee la próxima chance de lanzar." : ""}
    </p>
  );
}

function Pick({
  id,
  value,
  onChange,
  placeholder,
  items,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  items: { id: string; label: string }[];
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ANY}>{placeholder}</SelectItem>
        {items.map((i) => (
          <SelectItem key={i.id} value={i.id}>
            {i.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function Picker({ o, onDone }: { o: InterviewOptions; onDone: (i: Interview) => void }) {
  const [mode, setMode] = useState<string>(ICP);
  const [zone, setZone] = useState(ANY);
  const [nse, setNse] = useState(ANY);
  const [interest, setInterest] = useState(ANY);
  const [ageMin, setAgeMin] = useState("");
  const [ageMax, setAgeMax] = useState("");
  const [qid, setQid] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const num0 = (s: string) => (s.trim() === "" ? null : Number(s));
  const icp = mode === ICP;
  const full = o.used >= o.cap_per_window;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!qid) return;
    setBusy(true);
    setError(null);
    const profile = icp
      ? { icp: true }
      : {
          zone: zone === ANY ? null : zone,
          nse: nse === ANY ? null : nse,
          interest: interest === ANY ? null : interest,
          age_min: num0(ageMin),
          age_max: num0(ageMax),
        };
    try {
      onDone(await post<Interview>("/interviews", { profile, question_id: qid }));
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "No pudimos hacer la entrevista.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <fieldset className="space-y-2">
        <legend className="mb-1.5 font-medium">A quién entrevistás</legend>
        <div className="grid grid-cols-2 gap-2">
          {[
            { id: ICP, label: "Mi ICP" },
            { id: "custom", label: "Armar un perfil" },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              aria-pressed={mode === m.id}
              onClick={() => {
                setMode(m.id);
                setError(null);
              }}
              className={cn(
                "min-h-11 rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors",
                mode === m.id ? "border-section bg-surface-2 text-foreground" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
        {icp ? (
          <p className="text-sm text-muted-foreground">
            {describe(o.icp, o)}: {o.icp.zones.join(", ") || "todas las zonas"}, {o.icp.age_min} a {o.icp.age_max} años
            {o.icp.interests.length ? `, con interés en ${o.icp.interests.map((i) => o.interests.find((x) => x.id === i)?.label_es ?? i).join(", ")}` : ""}.
            Sale de tu canvas. Entrevistás a {o.profile_size} personas de ese perfil.
          </p>
        ) : (
          <div className="grid gap-4 pt-1 sm:grid-cols-2">
            <Field label="Zona" htmlFor="i-zone">
              <Pick id="i-zone" value={zone} onChange={setZone} placeholder="Cualquier zona" items={o.zones.map((z) => ({ id: z, label: z }))} />
            </Field>
            <Field label="Nivel socioeconómico" htmlFor="i-nse">
              <Pick id="i-nse" value={nse} onChange={setNse} placeholder="Cualquiera" items={o.nse.map((n) => ({ id: n.id, label: n.label_es }))} />
            </Field>
            <Field label="Interés" htmlFor="i-int">
              <Pick id="i-int" value={interest} onChange={setInterest} placeholder="Cualquiera" items={o.interests.map((i) => ({ id: i.id, label: i.label_es }))} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Edad desde" htmlFor="i-min">
                <Input id="i-min" type="number" inputMode="numeric" min={0} max={120} value={ageMin} onChange={(e) => setAgeMin(e.target.value)} />
              </Field>
              <Field label="hasta" htmlFor="i-max">
                <Input id="i-max" type="number" inputMode="numeric" min={0} max={120} value={ageMax} onChange={(e) => setAgeMax(e.target.value)} />
              </Field>
            </div>
          </div>
        )}
      </fieldset>

      <fieldset className="space-y-4">
        <legend className="mb-1.5 font-medium">Qué les preguntás</legend>
        {GROUPS.map((g) => {
          const qs = o.questions.filter((q) => g.kinds.includes(q.kind));
          if (!qs.length) return null;
          return (
            <div key={g.title} className="space-y-2">
              <p className="text-sm text-muted-foreground">
                <strong className="font-semibold text-foreground">{g.title}.</strong> {g.hint}
              </p>
              {qs.map((q) => (
                <label
                  key={q.id}
                  className={cn(
                    "flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border px-3 py-2 text-sm transition-colors",
                    qid === q.id ? "border-section bg-surface-2" : "bg-surface hover:bg-muted",
                  )}
                >
                  <input type="radio" name="question" className="mt-1" checked={qid === q.id} onChange={() => setQid(q.id)} />
                  <span>{q.text_es}</span>
                </label>
              ))}
            </div>
          );
        })}
      </fieldset>

      {error && (
        <p className="text-danger" role="alert">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" disabled={!qid || busy}>
          {busy ? "Preguntando…" : "Preguntar"}
        </Button>
        <Cap o={o} />
      </div>
      {full && <p className="text-sm text-muted-foreground">Si repetís un perfil con la misma pregunta, te devolvemos la misma respuesta.</p>}
    </form>
  );
}

function Result({ i, o }: { i: Interview; o: InterviewOptions }) {
  return (
    <Panel className="space-y-5">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="accent">{i.question_kind === "hypothetical" ? "Lo que haría" : "Lo que ya hizo"}</Pill>
          <Pill>{describe(i.profile, o)}</Pill>
          <span className="num ml-auto text-sm text-muted-foreground">{dateTime(i.created_at)}</span>
        </div>
        <p className="text-lg font-medium">{i.wording}</p>
      </div>
      {i.repeated && <p className="rounded-lg border bg-surface-2 px-3 py-2 text-sm">Ya habías preguntado esto: mismas personas, misma respuesta.</p>}
      <div className="flex items-end gap-4">
        <p className="num font-heading text-5xl">{num(i.share * 100)}%</p>
        <p className="pb-1.5 text-muted-foreground">
          dijo que sí: <span className="num text-foreground">{i.yes}</span> de <span className="num">{i.sample_size}</span>
          <span className="block text-sm">Hay {num(i.matched)} personas con este perfil en el mercado.</span>
        </p>
      </div>
      {i.question_kind === "hypothetical" && (
        <p className="text-sm text-muted-foreground">Es una pregunta hipotética: este número viene inflado. Comparalo con lo que ya hicieron.</p>
      )}
      <ul className="divide-y rounded-lg border">
        {i.answers.map((a) => (
          <li key={a.persona_id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
            <span className="min-w-0 truncate">
              {a.age} años, {a.zone}, {NSE_ES[a.nse] ?? a.nse}
            </span>
            <span className={cn("shrink-0 font-medium", a.yes ? "text-success" : "text-muted-foreground")}>{a.yes ? "Sí" : "No"}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function Interviews() {
  const options = useApi<InterviewOptions>("/interviews/options");
  const history = useApi<Interview[]>("/interviews");
  const [shown, setShown] = useState<Interview | null>(null);
  const current = shown ?? history.data?.[0] ?? null;

  return (
    <Load state={options}>
      {(o) => (
        <div className="space-y-8">
          <p className="max-w-3xl text-muted-foreground">
            Elegí un perfil de persona y hacele preguntas. Las respuestas salen de los datos de cada persona, no de una IA: mismo
            equipo, mismo perfil y misma pregunta, misma respuesta. Preguntar por lo que ya hicieron es más fiel que «¿lo comprarías?».
          </p>
          <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
            <Picker
              o={o}
              onDone={(i) => {
                setShown(i);
                history.reload();
                options.reload();
              }}
            />
            <div>
              {current ? (
                <Result i={current} o={o} />
              ) : history.error ? (
                <Failed message={history.error} retry={history.reload} />
              ) : history.loading ? (
                <Loading />
              ) : (
                <Empty title="Todavía no entrevistaste a nadie">Elegí un perfil y una pregunta, y mirá qué contestan.</Empty>
              )}
            </div>
          </div>
          {history.data && history.data.length > 1 && (
            <Panel className="divide-y p-0">
              {history.data.map((i) => (
                <button
                  key={i.id}
                  type="button"
                  onClick={() => setShown(i)}
                  aria-current={current?.id === i.id ? "true" : undefined}
                  className={cn("flex w-full items-start gap-4 px-5 py-3 text-left transition-colors hover:bg-white/[0.03]", current?.id === i.id && "bg-surface-2")}
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate">{i.wording}</p>
                    <p className="truncate text-sm text-muted-foreground">{describe(i.profile, o)}</p>
                  </div>
                  <p className="num shrink-0 font-medium">{num(i.share * 100)}%</p>
                </button>
              ))}
            </Panel>
          )}
        </div>
      )}
    </Load>
  );
}
