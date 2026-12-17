"use client";

import { ArrowUp, Check, CircleAlert, LoaderCircle, PauseCircle, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Markdown } from "@/components/jury/markdown";
import {
  addText,
  endTool,
  textOf,
  tokenText,
  withAssistant,
  type ChatMsg,
  type ChatState,
  type Part,
} from "@/components/jury/use-chat";
import { Panel } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, post } from "@/lib/api";
import { streamSSE } from "@/lib/sse";
import { cn } from "@/lib/utils";

const PATH = "/organizer/market/chat";
const PAUSED_ES = "La IA está pausada por la organización; el juego sigue. La consulta de mercado sigue andando sin el chat.";
const RECHECK_MS = 30_000;

type Availability = "checking" | "hidden" | "paused" | "ready";

const TOOL_ES: Record<string, string> = { query_market: "Consultando el mercado" };

let seq = 0;
const uid = () => `mc${Date.now().toString(36)}${(seq++).toString(36)}`;

/**
 * Is the staff market chat mounted, and is the agent on? Probes with an empty question, which never
 * reaches the model: 422 = mounted and on, 503 = paused (kill switch), 404 = not mounted (agent off
 * at boot) and 403 = not allowed, both of which hide the chat.
 */
async function probe(): Promise<Availability> {
  try {
    await post(PATH, { question: "" });
    return "ready";
  } catch (e) {
    const s = e instanceof ApiError ? e.status : 0;
    if (s === 422) return "ready";
    if (s === 503) return "paused";
    return "hidden";
  }
}

/** One question at a time over `POST /organizer/market/chat` (SSE), same events as the jury chat. */
function useMarketChat() {
  const [chat, setChat] = useState<ChatState>({ messages: [], loaded: true, streaming: false, notice: null });
  const ctl = useRef<AbortController | null>(null);

  const send = useCallback(async (question: string): Promise<"paused" | null> => {
    const q = question.trim();
    if (!q) return null;
    ctl.current?.abort();
    const c = new AbortController();
    ctl.current = c;
    let paused = false;
    setChat((s) => ({
      ...s,
      streaming: true,
      notice: null,
      messages: [
        ...s.messages,
        { id: uid(), role: "user", parts: [{ t: "text", text: q }] },
        { id: uid(), role: "assistant", parts: [], status: "streaming" },
      ],
    }));
    const onAssistant = (f: (m: ChatMsg) => ChatMsg) => setChat((s) => withAssistant(s, f));
    try {
      await streamSSE(
        PATH,
        { question: q },
        (e) => {
          const d = (e.data ?? {}) as Record<string, unknown>;
          if (e.event === "token") onAssistant((m) => addText(m, tokenText(e.data)));
          else if (e.event === "tool_start")
            onAssistant((m) => ({ ...m, parts: [...m.parts, { t: "tool", name: String(d.name ?? ""), state: "running" }] }));
          else if (e.event === "tool_end") onAssistant((m) => endTool(m, String(d.name ?? ""), d.ok !== false));
          else if (e.event === "error") {
            paused ||= d.code === "agent_disabled";
            setChat((s) => ({
              ...s,
              notice: {
                tone: d.code === "agent_disabled" ? "paused" : "error",
                text: typeof d.message === "string" ? d.message : "El agente tuvo un problema.",
              },
            }));
          }
        },
        c.signal,
      );
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      paused ||= status === 503;
      setChat((s) => ({
        ...s,
        notice: { tone: status === 503 ? "paused" : "error", text: err instanceof Error ? err.message : "Se cortó la conexión." },
      }));
    } finally {
      if (ctl.current === c) ctl.current = null;
      const stopped = c.signal.aborted;
      setChat((s) => {
        const next = withAssistant(s, (m) => ({
          ...m,
          parts: m.parts.map((p) => (p.t === "tool" && p.state === "running" ? { ...p, state: stopped ? "error" : "ok" } : p)),
          status: stopped ? "stopped" : undefined,
        }));
        const last = next.messages[next.messages.length - 1];
        const messages =
          last && last.role === "assistant" && !last.parts.length && !stopped ? next.messages.slice(0, -1) : next.messages;
        return { ...next, messages, streaming: false };
      });
    }
    return paused ? "paused" : null;
  }, []);

  const stop = useCallback(() => ctl.current?.abort(), []);
  useEffect(() => () => ctl.current?.abort(), []);
  return { chat, send, stop };
}

function ToolPill({ p }: { p: Extract<Part, { t: "tool" }> }) {
  return (
    <span className="inline-flex h-7 items-center gap-1.5 rounded-full border bg-surface px-2.5 text-sm text-muted-foreground">
      {p.state === "running" ? (
        <LoaderCircle className="size-3.5 animate-spin" />
      ) : p.state === "ok" ? (
        <Check className="size-3.5" />
      ) : (
        <CircleAlert className="size-3.5 text-warning" />
      )}
      {TOOL_ES[p.name] ?? "Consultando datos"}
      {p.state === "running" && "…"}
    </span>
  );
}

/** Staff market chat (FR-11, optional S). Hidden when the backend doesn't mount it. */
export function MarketChat({ className }: { className?: string }) {
  const [avail, setAvail] = useState<Availability>("checking");
  const [tick, setTick] = useState(0);
  const { chat, send, stop } = useMarketChat();
  const [draft, setDraft] = useState("");
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    probe().then((a) => live && setAvail(a));
    return () => {
      live = false;
    };
  }, [tick]);
  // While paused, check again now and then so the chat comes back when the agent is turned on
  useEffect(() => {
    if (avail !== "paused") return;
    const t = setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), RECHECK_MS);
    return () => clearInterval(t);
  }, [avail]);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chat.messages]);

  if (avail === "hidden" || avail === "checking") return null;

  async function submit(e?: React.FormEvent) {
    e?.preventDefault();
    if (!draft.trim() || chat.streaming) return;
    const q = draft;
    setDraft("");
    if ((await send(q)) === "paused") setAvail("paused");
  }

  return (
    <Panel className={cn("flex max-h-[44rem] min-h-80 flex-col gap-3", className)}>
      <div>
        <h3>Preguntale al mercado</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          En lenguaje natural. El agente corre la misma consulta y te dice qué filtros usó; los números salen del mercado.
        </p>
      </div>

      <div ref={scroller} className="min-h-0 flex-1 space-y-4 overflow-y-auto">
        {!chat.messages.length && (
          <p className="text-sm text-faint">Ej.: ¿Cuántas personas de 18 a 30 en Córdoba les interesa aprender idiomas?</p>
        )}
        {chat.messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="ml-8 rounded-lg bg-muted px-3 py-2">
              {textOf(m)}
            </div>
          ) : (
            <div key={m.id} className="space-y-2">
              {m.parts.some((p) => p.t === "tool") && (
                <div className="flex flex-wrap gap-1.5">
                  {m.parts.map((p, i) => p.t === "tool" && <ToolPill key={i} p={p} />)}
                </div>
              )}
              {textOf(m) ? (
                <Markdown text={textOf(m)} />
              ) : m.status === "streaming" ? (
                <LoaderCircle className="size-4 animate-spin text-muted-foreground" aria-label="Pensando" />
              ) : null}
              {m.status === "stopped" && <p className="text-sm text-faint">Cortaste la respuesta.</p>}
            </div>
          ),
        )}
      </div>

      {(avail === "paused" || chat.notice) && (
        <p
          className={cn(
            "flex items-start gap-2 rounded-lg px-3 py-2 text-sm",
            avail === "paused" || chat.notice?.tone === "paused" ? "bg-warning-soft text-warning" : "bg-danger-soft text-danger",
          )}
        >
          {avail === "paused" || chat.notice?.tone === "paused" ? (
            <PauseCircle className="mt-0.5 size-4 shrink-0" />
          ) : (
            <CircleAlert className="mt-0.5 size-4 shrink-0" />
          )}
          <span className="flex-1">{avail === "paused" ? PAUSED_ES : chat.notice?.text}</span>
          {avail === "paused" && (
            <button type="button" className="font-medium underline underline-offset-4" onClick={() => setTick((n) => n + 1)}>
              Reintentar
            </button>
          )}
        </p>
      )}

      <form onSubmit={submit} className="flex items-end gap-2">
        <Textarea
          value={draft}
          maxLength={2000}
          disabled={avail === "paused"}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={avail === "paused" ? "El chat vuelve cuando prendan el agente" : "Escribí tu pregunta…"}
          className="min-h-11 flex-1 resize-none"
          rows={2}
        />
        {chat.streaming ? (
          <Button type="button" variant="outline" size="icon" aria-label="Cortar la respuesta" onClick={stop}>
            <Square />
          </Button>
        ) : (
          <Button type="submit" size="icon" aria-label="Preguntar" disabled={avail === "paused" || !draft.trim()}>
            <ArrowUp />
          </Button>
        )}
      </form>
    </Panel>
  );
}
