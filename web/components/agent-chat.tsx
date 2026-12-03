"use client";

import { ArrowUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Failed, Loading, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api, API_URL, ApiError, getSession } from "@/lib/api";
import { FIELD_ES, KIND_ES } from "@/lib/format";
import { useTeam } from "@/lib/team";
import { cn } from "@/lib/utils";

type Msg = { role: "team" | "coach"; text: string };
type Pending = { id: string; value: { type: string; tool_call_id: string; draft: Record<string, unknown> } };
type Thread = { messages: Msg[]; pending: Pending[] };

const CARD_ES: Record<string, string> = {
  decision: "Registrar esta decisión",
  submission: "Enviar esta entrega",
  case_resolution: "Resolver este caso",
};

const LABEL_ES: Record<string, string> = {
  ...FIELD_ES,
  kind: "Tipo",
  summary: "Decisión",
  rationale: "Por qué",
  alternatives: "Alternativas",
  evidence: "Evidencia",
  checkpoint_id: "Checkpoint",
  deliverables: "Entregables",
  diagnosis: "Diagnóstico",
  chosen: "Opción elegida",
};

/** Reads an SSE body sent by FastAPI: `event:` + JSON `data:` lines, blank line between events. */
async function* sse(res: Response): AsyncGenerator<{ event: string; data: unknown }> {
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value;
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (!data.length) continue; // keep-alive pings
      try {
        yield { event, data: JSON.parse(data.join("\n")) };
      } catch {
        yield { event, data: data.join("\n") };
      }
    }
  }
}

function show(v: unknown): string {
  if (v == null || v === "") return "—";
  if (Array.isArray(v))
    return v.map((x) => (typeof x === "object" && x && "type" in x ? `${(x as { type: string }).type} ${(x as { id: string }).id}` : String(x))).join(", ") || "—";
  if (typeof v === "object")
    return Object.entries(v as Record<string, unknown>)
      .map(([k, x]) => `${LABEL_ES[k] ?? k}: ${show(x)}`)
      .join("\n");
  return String(v);
}

function ConfirmCard({ p, busy, onAnswer }: { p: Pending; busy: boolean; onAnswer: (action: "confirm" | "discard") => void }) {
  const draft = p.value.draft;
  return (
    <div className="rounded-xl border border-primary/40 bg-surface p-5">
      <div className="flex items-center gap-2">
        <Pill tone="accent">Borrador del agente</Pill>
        <span className="font-medium">{CARD_ES[p.value.type] ?? "Confirmar"}</span>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">No se guarda nada hasta que lo confirmes.</p>
      <dl className="mt-4 space-y-2">
        {Object.entries(draft)
          .filter(([k]) => k !== "author")
          .map(([k, v]) => (
            <div key={k} className="grid gap-x-3 sm:grid-cols-[9rem_1fr]">
              <dt className="text-muted-foreground">{LABEL_ES[k] ?? k}</dt>
              <dd className="whitespace-pre-line">{k === "kind" ? (KIND_ES[String(v)] ?? String(v)) : show(v)}</dd>
            </div>
          ))}
      </dl>
      <div className="mt-5 flex gap-2">
        <Button onClick={() => onAnswer("confirm")} disabled={busy}>
          Confirmar y guardar
        </Button>
        <Button variant="ghost" onClick={() => onAnswer("discard")} disabled={busy}>
          Descartar
        </Button>
      </div>
    </div>
  );
}

const STARTERS = [
  "¿Qué caso debería resolver primero?",
  "¿Por qué GBA Sur convirtió tan poco?",
  "Ayudame a preparar el checkpoint 1",
];

/** The 001 coach chat (FR-15 rev 2: a drawer on every tab, not a tab). */
export function AgentChat() {
  const { refresh } = useTeam();
  const [msgs, setMsgs] = useState<Msg[] | null>(null);
  const [pending, setPending] = useState<Pending[]>([]);
  const [tool, setTool] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<Thread>("/coach/thread")
      .then((t) => {
        setMsgs(t.messages);
        setPending(t.pending);
      })
      .catch((e: ApiError) => {
        setMsgs([]);
        setError(e.status === 404 ? "El agente está apagado en este servidor. Usá los formularios de cada pestaña." : e.message);
      });
  }, []);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [msgs, pending, tool]);

  async function send(body: { message: string } | { resume: { action: string } }) {
    setBusy(true);
    setError(null);
    setPending([]);
    if ("message" in body) setMsgs((m) => [...(m ?? []), { role: "team", text: body.message }, { role: "coach", text: "" }]);
    else setMsgs((m) => [...(m ?? []), { role: "coach", text: "" }]);
    const append = (t: string) =>
      setMsgs((m) => {
        const copy = [...(m ?? [])];
        copy[copy.length - 1] = { role: "coach", text: copy[copy.length - 1].text + t };
        return copy;
      });
    try {
      const res = await fetch(`${API_URL}/coach/chat`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getSession()?.token}`, "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => null);
        throw new Error(typeof b?.detail === "string" ? b.detail : "El agente no respondió.");
      }
      for await (const e of sse(res)) {
        if (e.event === "token") append(String(e.data));
        else if (e.event === "tool_start") setTool("Consultando tus datos…");
        else if (e.event === "tool_end") setTool(null);
        else if (e.event === "interrupt") setPending((p) => [...p, e.data as Pending]);
        else if (e.event === "error") setError((e.data as { message?: string }).message ?? "El agente tuvo un problema.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Se cortó la conexión.");
    } finally {
      setMsgs((m) => (m ?? []).filter((x, i, a) => !(i === a.length - 1 && x.role === "coach" && !x.text)));
      setTool(null);
      setBusy(false);
      if ("resume" in body) refresh();
    }
  }

  function submit(e?: React.FormEvent) {
    e?.preventDefault();
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    send({ message: t });
  }

  if (msgs == null) return <Loading />;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 pt-5 pb-6">
        {msgs.length === 0 && !error && (
          <div className="py-4">
            <h3>¿En qué te ayudo?</h3>
            <p className="mt-2 max-w-prose text-muted-foreground">
              El agente conoce tus lanzamientos, tus casos y tus decisiones. Te ayuda a pensar; no decide por vos ni guarda nada sin
              que confirmes.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {STARTERS.map((s) => (
                <button
                  key={s}
                  onClick={() => send({ message: s })}
                  className="rounded-full border bg-surface px-4 py-2 text-left text-sm hover:bg-muted"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={cn("flex", m.role === "team" && "justify-end")}>
            <div
              className={cn(
                "max-w-[85%] whitespace-pre-line",
                m.role === "team" ? "rounded-2xl rounded-br-md bg-primary-soft px-4 py-2.5" : "leading-relaxed",
              )}
            >
              {m.text}
            </div>
          </div>
        ))}
        {tool && <p className="text-sm text-muted-foreground">{tool}</p>}
        {busy && !tool && msgs[msgs.length - 1]?.text === "" && <p className="text-muted-foreground">Pensando…</p>}
        {pending.map((p) => (
          <ConfirmCard key={p.id} p={p} busy={busy} onAnswer={(action) => send({ resume: { action } })} />
        ))}
        {error && <Failed message={error} />}
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="border-t bg-background px-4 py-3">
        <div className="flex items-end gap-2 rounded-xl border bg-surface p-2 focus-within:border-ring">
          <Textarea
            value={text}
            rows={1}
            placeholder={pending.length ? "Confirmá o descartá el borrador primero" : "Escribile al agente"}
            disabled={pending.length > 0}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            className="max-h-40 min-h-10 resize-none border-0 bg-transparent shadow-none focus-visible:ring-0"
          />
          <Button type="submit" size="icon" aria-label="Enviar" disabled={!text.trim() || busy || pending.length > 0}>
            <ArrowUp />
          </Button>
        </div>
      </form>
    </div>
  );
}
