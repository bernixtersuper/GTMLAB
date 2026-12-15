"use client";

import { ArrowLeft, Check, Plus, Siren, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Exhibit } from "@/components/exhibit";
import { FieldDiff, FormFieldsEditor } from "@/components/form-fields";
import { Chips, Failed, Field, Loading } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { post, useApi } from "@/lib/api";
import { CATEGORY_ES, dateTime, senderOf, usd } from "@/lib/format";
import { clock, useNow, useTeam } from "@/lib/team";
import type { Case, Cash, Evidence, FormFields, FormState, Hypothesis, Launch } from "@/lib/types";
import { cn } from "@/lib/utils";

/** FR-33, design §9.4: a case arrives as an incident from a sender, with evidence and a countdown. */

const sender = senderOf;
const initials = (n: string) =>
  n
    .split(/[\s,]+/)
    .filter((w) => /^[A-ZÁÉÍÓÚ]/.test(w))
    .slice(0, 2)
    .map((w) => w[0])
    .join("") || n[0];

function Avatar({ c, size = "md" }: { c: Case; size?: "md" | "lg" }) {
  return (
    <span
      className={cn(
        "num flex shrink-0 items-center justify-center rounded-full font-semibold",
        size === "lg" ? "size-12 text-lg" : "size-9 text-sm",
        c.status === "open" ? "bg-primary text-primary-foreground" : "bg-surface-2 text-muted-foreground",
      )}
    >
      {initials(sender(c).name_es)}
    </span>
  );
}

function Countdown({ c }: { c: Case }) {
  const now = useNow();
  if (c.status === "resolved") return <span className={cn("text-sm font-medium", c.resolution?.late ? "text-warning" : "text-success")}>{c.resolution?.late ? "Resuelto tarde" : "Resuelto"}</span>;
  if (!c.due_at) return <span className="text-sm font-medium text-muted-foreground">Sin plazo</span>;
  if (!now) return <span className="num text-sm text-muted-foreground">-:-</span>;
  const ms = Date.parse(c.due_at) - now.getTime();
  if (ms <= 0) return <span className={cn("text-sm font-medium", c.required ? "text-danger" : "text-muted-foreground")}>{c.required ? "Atrasado" : "Vencido"}</span>;
  return <span className={cn("num text-sm font-semibold", ms < 15 * 60_000 ? "text-primary" : "text-foreground")}>{clock(ms)}</span>;
}

function IncidentList({ cases, selected, onOpen }: { cases: Case[]; selected: string | null; onOpen: (id: string) => void }) {
  const order = { open: 0, expired: 1, resolved: 2 } as const;
  const list = [...cases].sort(
    (a, b) => order[a.status] - order[b.status] || (a.due_at ?? "9").localeCompare(b.due_at ?? "9") || Number(b.required) - Number(a.required),
  );
  return (
    <ul className="space-y-1.5">
      {list.map((c) => (
        <li key={c.id}>
          <button
            onClick={() => onOpen(c.id)}
            className={cn(
              "flex w-full items-start gap-3 rounded-xl border p-3 text-left transition-colors",
              selected === c.id ? "border-primary bg-primary-soft" : "border-transparent hover:bg-surface",
              c.status === "resolved" && selected !== c.id && "opacity-60",
            )}
          >
            <Avatar c={c} />
            <span className="min-w-0 flex-1">
              <span className="flex items-center gap-2">
                <span className="truncate text-sm text-muted-foreground">{sender(c).name_es}</span>
                <span className="ml-auto shrink-0">
                  <Countdown c={c} />
                </span>
              </span>
              <span className="mt-0.5 block leading-snug font-medium">{c.title}</span>
              <span className="mt-1 flex gap-2">
                {c.required && c.status === "open" && <span className="text-sm font-medium text-primary">Obligatorio</span>}
                {c.live && <span className="text-sm font-medium text-warning">En vivo</span>}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// ---- resolution: diagnose → options → decide → impact (FR-06, FR-08, FR-33) ----

type Option = { label: string; pros: string; cons: string };
const STEPS = ["Diagnóstico", "Opciones", "Decisión", "Impacto"] as const;

function Stepper({ step }: { step: number }) {
  return (
    <ol className="grid grid-cols-4 gap-2">
      {STEPS.map((s, i) => (
        <li key={s} className="min-w-0">
          <div className={cn("h-1.5 rounded-full", i <= step ? "bg-primary" : "bg-surface-2")} />
          <p className={cn("mt-2 truncate text-sm", i === step ? "font-semibold text-foreground" : "text-muted-foreground")}>
            <span className="num mr-1.5">{i + 1}</span>
            {s}
          </p>
        </li>
      ))}
    </ol>
  );
}

function Resolve({ c, onDone }: { c: Case; onDone: () => void }) {
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  const hyps = useApi<Hypothesis[]>("/hypotheses");
  const cash = useApi<Cash>("/cash");
  const { refresh } = useTeam();

  const [step, setStepRaw] = useState(0);
  const top = useRef<HTMLDivElement>(null);
  const setStep = (n: number) => {
    setStepRaw(n);
    top.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  };
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [diagnosis, setDiagnosis] = useState("");
  const [evidence, setEvidence] = useState<string[]>([]);
  const [options, setOptions] = useState<Option[]>(() => {
    const seed = c.options_hint.slice(0, 2).map((label) => ({ label, pros: "", cons: "" }));
    while (seed.length < 2) seed.push({ label: "", pros: "", cons: "" });
    return seed;
  });
  const [chosen, setChosen] = useState<number | null>(null);
  const [rationale, setRationale] = useState("");
  const [changes, setChanges] = useState<FormFields>({});
  const [busy, setBusy] = useState(false);

  const evidenceOptions = useMemo(() => {
    const m = new Map<string, { label: string; ev: Evidence }>();
    for (const l of launches.data ?? []) m.set(`launch:${l.launch_no}`, { label: `Lanzamiento ${l.launch_no}`, ev: { type: "launch", id: String(l.launch_no) } });
    for (const h of hyps.data ?? [])
      m.set(`hypothesis:${h.id}`, { label: `Hipótesis: ${h.statement.length > 36 ? h.statement.slice(0, 36) + "…" : h.statement}`, ev: { type: "hypothesis", id: h.id } });
    return m;
  }, [launches.data, hyps.data]);

  const filled = options.filter((o) => o.label.trim().length >= 2);
  const can = [
    diagnosis.trim().length >= 10,
    filled.length >= 2,
    chosen != null && !!options[chosen]?.label.trim() && rationale.trim().length >= 10,
    true,
  ];
  const base = form.data?.fields ?? {};
  const after = { ...base, ...changes };
  const newZones = (changes.zones ?? []).filter((z) => !(base.zones ?? []).includes(z));
  const charge = newZones.length * (form.data?.expansion_cost_usd ?? 0);
  const unused = c.options_hint.filter((h) => !options.some((o) => o.label === h));

  async function confirm() {
    if (chosen == null) return;
    setBusy(true);
    try {
      await post(`/cases/${c.id}/resolution`, {
        diagnosis,
        answers,
        evidence: evidence.map((k) => evidenceOptions.get(k)?.ev).filter(Boolean),
        options: filled.map((o) => ({ label: o.label.trim(), pros: o.pros, cons: o.cons })),
        chosen: options[chosen].label.trim(),
        rationale,
        form_changes: changes,
      });
      toast.success(Object.keys(changes).length ? "Incidente resuelto. Tu producto tiene una versión nueva." : "Incidente resuelto. Quedó en tus decisiones.");
      await refresh();
      onDone();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  const setOpt = (i: number, patch: Partial<Option>) => setOptions(options.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  return (
    <div ref={top} className="scroll-mt-32 space-y-6 rounded-2xl border bg-surface p-5 sm:p-6">
      {c.status === "expired" && (
        <p className="rounded-xl border border-warning/30 bg-warning-soft px-4 py-3 text-warning">
          Se venció el plazo. Igual podés resolverlo: queda registrado como fuera de plazo y el jurado lo ve así.
        </p>
      )}
      <Stepper step={step} />

      {step === 0 && (
        <div className="animate-unlock space-y-5">
          {c.questions.map((q) => (
            <Field key={q.key} label={q.label_es} htmlFor={`q-${q.key}`}>
              <Textarea id={`q-${q.key}`} rows={3} value={answers[q.key] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })} />
            </Field>
          ))}
          <Field label="¿Por qué pasó?" htmlFor="diagnosis" hint="Tu diagnóstico. Citá los números de la evidencia.">
            <Textarea id="diagnosis" rows={4} value={diagnosis} onChange={(e) => setDiagnosis(e.target.value)} />
          </Field>
          {evidenceOptions.size > 0 && (
            <Field label="Qué miraste para decidir">
              <Chips options={[...evidenceOptions.keys()]} value={evidence} onChange={setEvidence} render={(k) => evidenceOptions.get(k)!.label} />
            </Field>
          )}
        </div>
      )}

      {step === 1 && (
        <div className="animate-unlock space-y-3">
          <p className="text-muted-foreground">Poné al menos dos caminos posibles, con lo bueno y lo malo de cada uno.</p>
          {options.map((o, i) => (
            <div key={i} className="rounded-xl border bg-background p-4">
              <div className="flex items-center gap-2">
                <span className="num flex size-7 shrink-0 items-center justify-center rounded-md bg-surface-2 text-sm">{String.fromCharCode(65 + i)}</span>
                <Input value={o.label} placeholder={`Opción ${String.fromCharCode(65 + i)}`} onChange={(e) => setOpt(i, { label: e.target.value })} className="font-medium" />
                {options.length > 2 && (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label="Quitar opción"
                    onClick={() => {
                      setOptions(options.filter((_, j) => j !== i));
                      setChosen(null);
                    }}
                  >
                    <Trash2 />
                  </Button>
                )}
              </div>
              <div className="mt-3 grid gap-3 pl-9 sm:grid-cols-2">
                <Input value={o.pros} placeholder="A favor" onChange={(e) => setOpt(i, { pros: e.target.value })} />
                <Input value={o.cons} placeholder="En contra" onChange={(e) => setOpt(i, { cons: e.target.value })} />
              </div>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            {options.length < 6 && (
              <Button variant="outline" size="sm" onClick={() => setOptions([...options, { label: "", pros: "", cons: "" }])}>
                <Plus /> Otra opción
              </Button>
            )}
            {options.length < 6 &&
              unused.map((h) => (
                <button
                  key={h}
                  onClick={() => setOptions([...options.filter((o) => o.label.trim()), { label: h, pros: "", cons: "" }])}
                  className="h-9 rounded-full border border-dashed border-input px-3 text-sm text-muted-foreground hover:border-primary/60 hover:text-foreground"
                >
                  + {h}
                </button>
              ))}
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="animate-unlock space-y-5">
          <div className="grid gap-2 sm:grid-cols-2">
            {options.map((o, i) =>
              o.label.trim() ? (
                <button
                  key={i}
                  onClick={() => setChosen(i)}
                  aria-pressed={chosen === i}
                  className={cn(
                    "flex items-start gap-3 rounded-xl border p-4 text-left transition-colors",
                    chosen === i ? "border-primary bg-primary-soft" : "bg-background hover:border-input",
                  )}
                >
                  <span className={cn("num flex size-7 shrink-0 items-center justify-center rounded-md text-sm", chosen === i ? "bg-primary text-primary-foreground" : "bg-surface-2")}>
                    {chosen === i ? <Check className="size-4" strokeWidth={3} /> : String.fromCharCode(65 + i)}
                  </span>
                  <span className="min-w-0">
                    <span className="block font-medium">{o.label}</span>
                    {(o.pros || o.cons) && (
                      <span className="mt-1 block text-sm text-muted-foreground">
                        {o.pros && <>+ {o.pros} </>}
                        {o.cons && <>− {o.cons}</>}
                      </span>
                    )}
                  </span>
                </button>
              ) : null,
            )}
          </div>
          <Field label="Por qué eligen esa" htmlFor="rationale">
            <Textarea id="rationale" rows={3} value={rationale} onChange={(e) => setRationale(e.target.value)} />
          </Field>
          {c.form_fields.length > 0 && form.data && (
            <div className="space-y-4 rounded-xl border bg-background p-4">
              <div>
                <p className="font-medium">¿Cambia tu producto? (opcional)</p>
                <p className="text-sm text-muted-foreground">El próximo lanzamiento usa la versión nueva.</p>
              </div>
              <FormFieldsEditor
                fields={c.form_fields}
                base={form.data.fields}
                value={changes}
                onChange={setChanges}
                zones={form.data.zones}
                expansionCost={form.data.expansion_cost_usd}
              />
            </div>
          )}
        </div>
      )}

      {step === 3 && (
        <div className="animate-unlock space-y-4">
          <p className="text-muted-foreground">Revisá qué cambia antes de confirmar. Después no se puede editar, solo reemplazar con otra decisión.</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border bg-background p-4">
              <p className="text-sm font-medium text-muted-foreground">Decisión</p>
              <p className="mt-1 font-medium">{chosen != null ? options[chosen].label : "-"}</p>
            </div>
            <div className="rounded-xl border bg-background p-4">
              <p className="text-sm font-medium text-muted-foreground">Producto</p>
              <p className="num mt-1 text-xl font-semibold">
                {Object.keys(changes).length ? `v${form.data?.version} → v${(form.data?.version ?? 0) + 1}` : `sigue en v${form.data?.version ?? 0}`}
              </p>
            </div>
            <div className="rounded-xl border bg-background p-4">
              <p className="text-sm font-medium text-muted-foreground">Caja</p>
              <p className={cn("num mt-1 text-xl font-semibold", charge > 0 && "text-warning")}>{charge > 0 ? `− ${usd(charge)}` : "sin cambios"}</p>
              {charge > 0 && cash.data && <p className="num text-sm text-muted-foreground">queda {usd(cash.data.balance_usd - charge)}</p>}
            </div>
          </div>
          {Object.keys(changes).length > 0 && (
            <div className="rounded-xl border bg-background p-4">
              <p className="mb-3 text-sm font-medium text-muted-foreground">Qué cambia en el producto</p>
              <FieldDiff before={base} after={after} />
            </div>
          )}
        </div>
      )}

      <div className="flex items-center gap-3 border-t pt-5">
        {step > 0 && (
          <Button variant="ghost" onClick={() => setStep(step - 1)}>
            Atrás
          </Button>
        )}
        <span className="flex-1" />
        {step < 3 ? (
          <Button onClick={() => setStep(step + 1)} disabled={!can[step]} className="font-semibold">
            Siguiente: {STEPS[step + 1].toLowerCase()}
          </Button>
        ) : (
          <Button onClick={confirm} disabled={busy || !can[2]} size="lg" className="font-semibold">
            {busy ? "Guardando…" : "Confirmar y resolver"}
          </Button>
        )}
      </div>
    </div>
  );
}

function Resolved({ c }: { c: Case }) {
  const r = c.resolution!;
  return (
    <div className="space-y-4 rounded-2xl border bg-surface p-5 sm:p-6">
      <p className="text-sm font-medium text-muted-foreground">Resuelto el {dateTime(r.created_at)}{r.late && ", fuera de plazo"}</p>
      <div className="grid gap-2 sm:grid-cols-2">
        {r.options.map((o) => (
          <div key={o.label} className={cn("rounded-xl border p-4", o.label === r.chosen ? "border-primary bg-primary-soft" : "bg-background opacity-60")}>
            <p className="flex items-center gap-2 font-medium">
              {o.label === r.chosen && <Check className="size-4 text-primary" strokeWidth={3} />}
              {o.label}
            </p>
          </div>
        ))}
      </div>
      <div>
        <p className="text-sm font-medium text-muted-foreground">Diagnóstico</p>
        <p className="mt-1">{r.diagnosis}</p>
      </div>
      <div>
        <p className="text-sm font-medium text-muted-foreground">Por qué</p>
        <p className="mt-1">{r.rationale}</p>
      </div>
      {r.form_version && <p className="num text-sm text-primary">Generó el producto v{r.form_version}</p>}
    </div>
  );
}

function Incident({ c, onBack, onDone }: { c: Case; onBack: () => void; onDone: () => void }) {
  const s = sender(c);
  return (
    <div className="space-y-5">
      <Button variant="ghost" size="sm" className="-ml-3 lg:hidden" onClick={onBack}>
        <ArrowLeft /> Incidentes
      </Button>
      <div className="flex items-start gap-4">
        <Avatar c={c} size="lg" />
        <div className="min-w-0 flex-1">
          <p className="text-sm text-muted-foreground">
            <span className="font-medium text-foreground">{s.name_es}</span>, {s.role_es}
          </p>
          <h2 className="mt-1">{c.title}</h2>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-sm font-medium text-muted-foreground">{CATEGORY_ES[c.category] ?? c.category}</span>
            <span className="text-sm font-medium text-muted-foreground">{c.required ? "Obligatorio" : "Opcional"}</span>
            <span className="flex items-center gap-1.5">
              <span className="text-sm text-muted-foreground">Plazo</span> <Countdown c={c} />
            </span>
          </div>
        </div>
      </div>
      <div className="relative rounded-2xl rounded-tl-sm border bg-surface p-5">
        <p className="text-lg leading-relaxed">{c.narrative}</p>
      </div>
      <Exhibit c={c} />
      {c.status === "resolved" && c.resolution ? <Resolved c={c} /> : <Resolve key={c.id} c={c} onDone={onDone} />}
    </div>
  );
}

function Board() {
  const state = useApi<Case[]>("/cases");
  const params = useSearchParams();
  const router = useRouter();
  const [picked, setPicked] = useState<string | null>(params.get("c"));

  if (state.data == null) return state.error ? <Failed message={state.error} retry={state.reload} /> : <Loading />;
  const cases = state.data;
  const open = cases.filter((c) => c.status === "open");
  const sel = cases.find((c) => c.id === picked) ?? (picked === null ? (open[0] ?? cases[0]) : undefined);
  const choose = (id: string | null) => {
    setPicked(id);
    router.replace(id ? `/equipo/casos?c=${id}` : "/equipo/casos", { scroll: false });
  };

  if (!cases.length)
    return (
      <div className="flex flex-col items-center rounded-2xl border border-dashed py-16 text-center">
        <Siren className="size-8 text-muted-foreground" />
        <p className="mt-3 font-semibold">Sin incidentes por ahora</p>
        <p className="mt-1 max-w-md text-muted-foreground">Cuando pase algo en tu mercado o en tu caja, te llega acá. Mientras, completá tu startup en el Lab.</p>
      </div>
    );

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
      <aside className={cn("space-y-3", sel && picked !== null && "hidden lg:block")}>
        <div className="flex items-baseline justify-between">
          <p className="text-sm font-medium text-muted-foreground">Incidentes</p>
          <p className="num text-sm text-muted-foreground">
            {open.length} abiertos, {cases.length - open.length} cerrados
          </p>
        </div>
        <IncidentList cases={cases} selected={sel?.id ?? null} onOpen={choose} />
      </aside>
      {sel && (
        <section className={cn("min-w-0", picked === null && "hidden lg:block")}>
          <Incident
            c={sel}
            onBack={() => choose(null)}
            onDone={() => {
              state.reload();
              window.scrollTo({ top: 0 });
            }}
          />
        </section>
      )}
    </div>
  );
}

export default function Casos() {
  return (
    <Suspense fallback={<Loading />}>
      <Board />
    </Suspense>
  );
}
