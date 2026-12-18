"use client";

import { Star } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { DecisionTree } from "@/components/decision-tree";
import { Button } from "@/components/ui/button";
import { post, useApi } from "@/lib/api";
import { dateTime, num, pct, time, usd } from "@/lib/format";
import { useTeam } from "@/lib/team";
import type { Case, Decision, Hypothesis, Launch } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Decisiones (FR-34, FR-22, FR-16; design §9.5b): a journal you write in, and the list of
 * what you still don't know. No forms to fill: you write, the app files it.
 */

// ---- composer (FR-34) ----

function firstSentence(t: string) {
  const s = t.trim().split(/(?<=[.!?])\s|\n/)[0] ?? t;
  return s.length > 200 ? `${s.slice(0, 197)}…` : s;
}

function Composer({ launches, onSaved }: { launches: Launch[]; onSaved: () => void }) {
  const [text, setText] = useState("");
  const [ev, setEv] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);
  const ok = text.trim().length >= 10;

  async function save() {
    if (!ok || busy) return;
    setBusy(true);
    try {
      await post("/decisions", {
        kind: "other",
        summary: firstSentence(text),
        rationale: text.trim(),
        evidence: ev.map((n) => ({ type: "launch", id: String(n) })),
      });
      setText("");
      setEv([]);
      onSaved();
      toast("Decisión anotada.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-xl border bg-surface focus-within:border-input">
      <textarea
        ref={ref}
        rows={3}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          e.target.style.height = "0px";
          e.target.style.height = `${Math.max(88, e.target.scrollHeight)}px`;
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            save();
          }
        }}
        placeholder="¿Qué decidieron? Escribilo como lo dirían: qué, por qué y qué descartaron."
        aria-label="Nueva decisión"
        className="block w-full resize-none bg-transparent px-4 pt-3.5 pb-2 text-lg outline-none placeholder:text-faint"
      />
      <div className="flex flex-wrap items-center gap-2 px-3 pb-3">
        {launches.length > 0 && <span className="pl-1 text-sm text-muted-foreground">Basado en</span>}
        {launches.map((l) => {
          const on = ev.includes(l.launch_no);
          return (
            <button
              key={l.launch_no}
              type="button"
              aria-pressed={on}
              onClick={() => setEv(on ? ev.filter((x) => x !== l.launch_no) : [...ev, l.launch_no])}
              className={cn(
                "h-7 rounded-md px-2 text-sm transition-colors",
                on ? "bg-surface-2 text-foreground shadow-[inset_0_-2px_0_var(--section)]" : "text-muted-foreground hover:bg-white/[0.06] hover:text-foreground",
              )}
            >
              Lanzamiento {l.launch_no}
            </button>
          );
        })}
        <span className="flex-1" />
        <span className="hidden text-sm text-faint sm:inline">⌘ Enter</span>
        <Button size="sm" onClick={save} disabled={!ok || busy}>
          {busy ? "Guardando…" : "Anotar"}
        </Button>
      </div>
    </div>
  );
}

// ---- journal (FR-34, FR-16) ----

function CaseEntry({ d, c, launches }: { d: Decision; c?: Case; launches: Launch[] }) {
  const r = c?.resolution;
  const chosen = r?.chosen ?? d.summary.split(": ").slice(1).join(": ");
  const others = r ? r.options.map((o) => o.label).filter((x) => x !== chosen) : d.alternatives;
  const v = r?.form_version ?? null;
  const next = v != null ? launches.find((l) => l.form_version >= v) : undefined;
  return (
    <>
      <p className="text-sm text-muted-foreground">Respuesta a «{c?.title ?? "un caso"}»</p>
      <p className="mt-1 text-lg">{chosen}</p>
      {others.length > 0 && <p className="mt-1 text-sm text-faint">Descartaron: {others.join(", ")}</p>}
      {(v != null || next) && (
        <p className="mt-2 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
          {v != null && <span className="num text-foreground">→ producto v{v}</span>}
          {next && (
            <span className="num">
              → lanzamiento {next.launch_no}: {num(next.traction.buyers)} compradores, {pct(next.traction.conversion)}, CAC {usd(next.traction.cac)}
            </span>
          )}
        </p>
      )}
    </>
  );
}

const SOURCE_ES: Record<string, string> = {
  case: "Caso",
  hypothesis: "Hipótesis",
  hypothesis_dropped: "Hipótesis",
  product: "Producto",
  expansion: "Expansión",
};

function Journal({ decisions, cases, launches }: { decisions: Decision[]; cases: Case[]; launches: Launch[] }) {
  const replaced = new Set(decisions.map((d) => d.supersedes).filter(Boolean));
  const list = [...decisions].reverse();
  if (!list.length)
    return <p className="py-6 text-muted-foreground">Todavía no anotaron nada. Cada caso que respondan y cada cambio con motivo aparece acá.</p>;
  const dayOf = (iso: string) => new Date(iso).toLocaleDateString("es-AR", { weekday: "long", timeZone: "America/Argentina/Buenos_Aires" });
  return (
    <ol className="relative">
      {list.map((d, i) => {
        const day = dayOf(d.created_at);
        const showDay = i === 0 || dayOf(list[i - 1].created_at) !== day;
        const c = cases.find((x) => x.id === d.evidence.find((e) => e.type === "case")?.id);
        const launchEv = d.evidence.filter((e) => e.type === "launch").map((e) => e.id);
        return (
          <li key={d.id}>
            {showDay && <p className="pt-2 pb-3 text-sm font-medium text-muted-foreground first:pt-0">{day}</p>}
            <div className={cn("grid grid-cols-[3.5rem_1fr] gap-4 border-t py-4", replaced.has(d.id) && "opacity-50")}>
              <span className="num pt-0.5 text-sm text-muted-foreground" title={dateTime(d.created_at)}>
                {time(d.created_at)}
              </span>
              <div className="min-w-0">
                {d.kind === "case" ? (
                  <CaseEntry d={d} c={c} launches={launches} />
                ) : (
                  <>
                    {SOURCE_ES[d.kind] && <p className="text-sm text-muted-foreground">{SOURCE_ES[d.kind]}</p>}
                    <p className={cn("text-lg whitespace-pre-line", SOURCE_ES[d.kind] && "mt-1")}>
                      {d.rationale?.trim().startsWith(d.summary.replace(/…$/, "").trim()) ? d.rationale : d.summary}
                    </p>
                  </>
                )}
                {d.rationale && !d.rationale.trim().startsWith(d.summary.replace(/…$/, "").trim()) && (
                  <p className="mt-2 whitespace-pre-line text-muted-foreground">{d.rationale}</p>
                )}
                <p className="mt-2 flex flex-wrap gap-x-3 text-sm text-faint">
                  {d.author === "agent" && <span>con el agente</span>}
                  {launchEv.length > 0 && <span>basado en lanzamiento {launchEv.join(", ")}</span>}
                  {replaced.has(d.id) && <span>reemplazada después</span>}
                </p>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

// ---- hypotheses (FR-22 rev 3) ----

const STATUS: { key: Hypothesis["status"]; label: string }[] = [
  { key: "open", label: "Por probar" },
  { key: "validated", label: "Se sostuvo" },
  { key: "invalidated", label: "No se sostuvo" },
];

function HypothesisRow({ h, launches, onChanged }: { h: Hypothesis; launches: Launch[]; onChanged: () => void }) {
  const [to, setTo] = useState<Hypothesis["status"] | null>(null);
  const [note, setNote] = useState("");
  const [ev, setEv] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);

  async function bet() {
    try {
      await post("/hypotheses/bet", { hypothesis_id: h.riskiest ? null : h.id });
      onChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    }
  }

  async function change() {
    if (!to || note.trim().length < 3) return;
    setBusy(true);
    try {
      await post(`/hypotheses/${h.id}/status`, { status: to, note, evidence: ev.map((n) => ({ type: "launch", id: String(n) })) });
      setTo(null);
      setNote("");
      setEv([]);
      onChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="group border-t py-3">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <button
          type="button"
          onClick={bet}
          aria-pressed={h.riskiest}
          aria-label={h.riskiest ? "Quitar como apuesta principal" : "Marcar como apuesta principal"}
          title={h.riskiest ? "Apuesta principal" : "Marcar como apuesta principal"}
          className={cn(
            "mt-1 shrink-0 rounded p-0.5 transition-opacity",
            h.riskiest ? "text-foreground" : "text-faint opacity-0 group-hover:opacity-100 focus:opacity-100 pointer-coarse:opacity-100",
          )}
        >
          <Star className="size-4" fill={h.riskiest ? "currentColor" : "none"} />
        </button>
        <div className="min-w-0 flex-1 basis-48">
          <p className={cn(h.status === "invalidated" && "text-muted-foreground line-through decoration-faint")}>{h.statement}</p>
          {h.riskiest && <p className="mt-0.5 text-sm text-muted-foreground">Apuesta principal</p>}
          {h.note && <p className="mt-1 text-sm text-muted-foreground">{h.note}</p>}
        </div>
        <div className="ml-8 flex shrink-0 rounded-md border p-0.5 max-[359px]:ml-0 sm:ml-0">
          {STATUS.map((s) => (
            <button
              key={s.key}
              type="button"
              onClick={() => (s.key === h.status ? setTo(null) : setTo(s.key))}
              aria-pressed={h.status === s.key}
              className={cn(
                "h-7 rounded px-2 text-sm whitespace-nowrap transition-colors",
                h.status === s.key ? "bg-surface-2 text-foreground" : to === s.key ? "bg-white/[0.06] text-foreground" : "text-faint hover:text-foreground",
              )}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>
      {to && (
        <div className="mt-2 ml-8 flex flex-wrap items-center gap-2">
          <input
            autoFocus
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") change();
              if (e.key === "Escape") setTo(null);
            }}
            placeholder={to === "open" ? "¿Por qué la reabren?" : "¿Qué lo muestra? Un número, una respuesta…"}
            className="h-9 min-w-0 flex-1 rounded-md border border-input bg-surface-2 px-3 outline-none focus:border-faint"
          />
          {launches.map((l) => {
            const on = ev.includes(l.launch_no);
            return (
              <button
                key={l.launch_no}
                type="button"
                onClick={() => setEv(on ? ev.filter((x) => x !== l.launch_no) : [...ev, l.launch_no])}
                className={cn("h-9 rounded-md px-2 text-sm", on ? "bg-surface-2 text-foreground shadow-[inset_0_-2px_0_var(--section)]" : "text-muted-foreground hover:bg-white/[0.06]")}
              >
                L{l.launch_no}
              </button>
            );
          })}
          <Button size="sm" onClick={change} disabled={note.trim().length < 3 || busy}>
            {STATUS.find((s) => s.key === to)!.label}
          </Button>
        </div>
      )}
    </li>
  );
}

function Hypotheses({ hyps, launches, onChanged }: { hyps: Hypothesis[]; launches: Launch[]; onChanged: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  async function add() {
    if (text.trim().length < 5 || busy) return;
    setBusy(true);
    try {
      await post("/hypotheses", { statement: text.trim() });
      setText("");
      onChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }
  const order = { open: 0, validated: 1, invalidated: 2 } as const;
  const list = [...hyps].sort((a, b) => Number(b.riskiest) - Number(a.riskiest) || order[a.status] - order[b.status]);
  return (
    <section>
      <h2 className="border-l-2 border-section pl-3 text-xl">Lo que todavía no sabemos</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Una idea por línea. Marcá con <Star className="inline size-3.5 align-[-2px]" /> la <span className="text-foreground">apuesta principal</span>: la
        que, si es falsa, hace que el negocio no funcione. Es la que pide el Checkpoint 1.
      </p>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && add()}
        placeholder="Creemos que… (Enter para sumar)"
        aria-label="Nueva hipótesis"
        className="mt-4 h-11 w-full rounded-lg border bg-surface px-3 outline-none placeholder:text-faint focus:border-input"
      />
      <ul className="mt-2">
        {list.map((h) => (
          <HypothesisRow key={h.id} h={h} launches={launches} onChanged={onChanged} />
        ))}
      </ul>
    </section>
  );
}

export default function Decisiones() {
  const [view, setView] = useState<"bitacora" | "arbol">("bitacora");
  const decisions = useApi<Decision[]>("/decisions");
  const hyps = useApi<Hypothesis[]>("/hypotheses");
  const launches = useApi<Launch[]>("/launches");
  const { cases } = useTeam();
  const ls = launches.data ?? [];
  return (
    <div className="grid grid-cols-1 gap-12 lg:grid-cols-[minmax(0,1fr)_24rem]">
      <section className="min-w-0">
        <h2 className="border-l-2 border-section pl-3 text-xl">Bitácora</h2>
        <p className="mt-1 text-sm text-muted-foreground">Lo que decidieron, en orden. El jurado lee esto para entender cómo pensaron.</p>
        <div className="mt-4">
          <Composer launches={ls} onSaved={decisions.reload} />
        </div>
        <div role="tablist" aria-label="Cómo ver las decisiones" className="mt-8 flex w-fit rounded-md border p-0.5">
          {(
            [
              ["bitacora", "Bitácora"],
              ["arbol", "Árbol"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={view === k}
              onClick={() => setView(k)}
              className={cn("h-8 rounded px-3 text-sm transition-colors", view === k ? "bg-surface-2 text-foreground" : "text-faint hover:text-foreground")}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="mt-4">
          {!decisions.data ? (
            <div className="h-40" aria-busy="true" />
          ) : view === "arbol" ? (
            <DecisionTree decisions={decisions.data} cases={cases ?? []} launches={ls} />
          ) : (
            <Journal decisions={decisions.data} cases={cases ?? []} launches={ls} />
          )}
        </div>
      </section>
      <aside>
        {hyps.data ? (
          <Hypotheses
            hyps={hyps.data}
            launches={ls}
            onChanged={() => {
              hyps.reload();
              decisions.reload();
            }}
          />
        ) : (
          <div className="h-40" aria-busy="true" />
        )}
      </aside>
    </div>
  );
}
