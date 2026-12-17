"use client";

import { ArrowDown, ArrowUp, Check, CircleAlert, Copy, LoaderCircle, PauseCircle, Square, X } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { SUGGESTIONS, toolLabel, type JuryTeam, type Vertical } from "@/lib/jury";
import { cn } from "@/lib/utils";
import { AiNote } from "./ai-note";
import { Markdown } from "./markdown";
import { VerticalChip } from "./sidebar";
import { textOf, type ChatMsg, type ChatState, type Part } from "./use-chat";

function ToolPill({ p }: { p: Extract<Part, { t: "tool" }> }) {
  return (
    <span
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border bg-surface px-2.5 text-sm",
        p.state === "running" ? "text-foreground/80" : "text-muted-foreground",
      )}
    >
      {p.state === "running" ? (
        <LoaderCircle className="size-3.5 animate-spin" />
      ) : p.state === "ok" ? (
        <Check className="size-3.5" />
      ) : (
        <CircleAlert className="size-3.5 text-warning" />
      )}
      {toolLabel(p.name)}
      {p.state === "running" && "…"}
    </span>
  );
}

function Thinking() {
  return (
    <span className="inline-flex h-7 items-center gap-1" aria-label="Pensando">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="size-1.5 animate-pulse rounded-full bg-muted-foreground"
          style={{ animationDelay: `${i * 150}ms` }}
        />
      ))}
    </span>
  );
}

function AssistantMessage({ m, onCite }: { m: ChatMsg; onCite: (ref: string) => void }) {
  const [copied, setCopied] = useState(false);
  // consecutive tool parts render as one row of pills
  const groups: (Part | Part[])[] = [];
  for (const p of m.parts) {
    const last = groups[groups.length - 1];
    if (p.t === "tool" && Array.isArray(last)) last.push(p);
    else groups.push(p.t === "tool" ? [p] : p);
  }
  const streaming = m.status === "streaming";
  const text = textOf(m);
  const lastIsTool = Array.isArray(groups[groups.length - 1]);
  return (
    <div className="group/msg animate-unlock">
      <AiNote className="mb-2" />
      <div className="space-y-3">
        {groups.map((g, i) =>
          Array.isArray(g) ? (
            <div key={i} className="flex flex-wrap gap-1.5">
              {g.map((p, j) => p.t === "tool" && <ToolPill key={j} p={p} />)}
            </div>
          ) : g.t === "text" ? (
            <Markdown key={i} text={g.text} onCite={onCite} />
          ) : null,
        )}
        {streaming && (!m.parts.length || lastIsTool) && <Thinking />}
      </div>
      <div className="mt-2 flex h-7 items-center gap-2 text-sm text-muted-foreground">
        {m.status === "stopped" && <span>Detuviste la respuesta.</span>}
        {!streaming && text && (
          <button
            onClick={() => {
              navigator.clipboard?.writeText(text).then(() => {
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              });
            }}
            className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 opacity-0 transition-opacity group-hover/msg:opacity-100 hover:bg-white/[0.04] hover:text-foreground focus-visible:opacity-100 pointer-coarse:opacity-100"
            aria-label="Copiar respuesta"
          >
            {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
            {copied ? "Copiado" : "Copiar"}
          </button>
        )}
      </div>
    </div>
  );
}

function UserMessage({ m }: { m: ChatMsg }) {
  return (
    <div className="flex justify-end animate-unlock">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-surface-2 px-4 py-2.5 whitespace-pre-wrap">{textOf(m)}</div>
    </div>
  );
}

function Composer({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  teamName,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: (v: string) => void;
  onStop: () => void;
  streaming: boolean;
  teamName: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [value]);
  useEffect(() => {
    ref.current?.focus();
  }, [teamName]);
  const can = value.trim().length > 0 && !streaming;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (can) onSend(value);
      }}
      className="rounded-2xl border border-input bg-surface shadow-[0_8px_30px_rgb(0_0_0/0.35)] transition-colors focus-within:border-ring"
    >
      <textarea
        ref={ref}
        rows={1}
        value={value}
        maxLength={2000}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            if (can) onSend(value);
          }
        }}
        placeholder={`Preguntá sobre ${teamName}`}
        aria-label="Tu pregunta"
        className="block max-h-[220px] min-h-12 w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-base outline-none placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-between gap-2 px-3 pb-2.5">
        <span className="hidden text-sm text-faint sm:block">Enter para enviar, Shift + Enter para otra línea</span>
        <span className="sm:hidden" />
        {streaming ? (
          <Button type="button" size="icon-sm" onClick={onStop} aria-label="Detener la respuesta" className="rounded-full">
            <Square className="size-3.5 fill-current" />
          </Button>
        ) : (
          <Button type="submit" size="icon-sm" disabled={!can} aria-label="Enviar" className="rounded-full">
            <ArrowUp />
          </Button>
        )}
      </div>
    </form>
  );
}

export function Conversation({
  team,
  vertical,
  specialization,
  chat,
  draft,
  onDraft,
  onSend,
  onStop,
  onDismiss,
  onCite,
  onOpenTimeline,
}: {
  team: JuryTeam;
  vertical: Vertical | null;
  specialization: string | null;
  chat: ChatState;
  draft: string;
  onDraft: (v: string) => void;
  onSend: (q: string) => void;
  onStop: () => void;
  onDismiss: () => void;
  onCite: (ref: string) => void;
  onOpenTimeline: () => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const [atBottom, setAtBottom] = useState(true);
  const stick = useRef(true);

  const toBottom = useCallback((smooth = false) => {
    const el = scroller.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  }, []);

  // New team: jump to the end of its history
  useLayoutEffect(() => {
    stick.current = true;
    toBottom();
  }, [team.id, chat.loaded, toBottom]);

  // While streaming, follow the answer unless the juror scrolled up to read
  useLayoutEffect(() => {
    if (stick.current) toBottom();
  }, [chat.messages, chat.notice, toBottom]);

  const send = (q: string) => {
    stick.current = true;
    onSend(q);
  };

  const empty = chat.loaded && chat.messages.length === 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div
        ref={scroller}
        onScroll={(e) => {
          const el = e.currentTarget;
          const near = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
          stick.current = near;
          setAtBottom(near);
        }}
        className="relative min-h-0 flex-1 overflow-y-auto"
      >
        {!chat.loaded ? (
          <div className="mx-auto max-w-3xl space-y-6 px-4 py-10" aria-busy="true">
            <div className="ml-auto h-10 w-2/5 animate-pulse rounded-2xl bg-surface-2" />
            <div className="h-24 w-4/5 animate-pulse rounded-xl bg-surface" />
          </div>
        ) : empty ? (
          <div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-4 py-10">
            <h1 className="text-3xl sm:text-4xl">{team.name}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground">
              {vertical && <VerticalChip vertical={vertical} />}
              {specialization && <span className="text-sm">Especialización: {specialization}</span>}
            </div>
            <p className="mt-4 max-w-prose text-muted-foreground">
              Preguntá sobre sus decisiones, entregas, casos y logros. El agente solo lee lo que el equipo registró y cita de
              dónde sale cada dato. Sus respuestas son una sugerencia: el puntaje lo ponés vos.
            </p>
            <div className="mt-8 grid gap-2 sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  disabled={chat.streaming}
                  className="rounded-xl border bg-surface px-4 py-3 text-left transition-colors hover:border-input hover:bg-surface-2 disabled:opacity-50"
                >
                  {s}
                </button>
              ))}
            </div>
            {chat.notice && <NoticeBox n={chat.notice} onDismiss={onDismiss} onOpenTimeline={onOpenTimeline} className="mt-6" />}
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-8 px-4 pt-8 pb-6">
            {chat.messages.map((m) =>
              m.role === "user" ? <UserMessage key={m.id} m={m} /> : <AssistantMessage key={m.id} m={m} onCite={onCite} />,
            )}
            {chat.notice && <NoticeBox n={chat.notice} onDismiss={onDismiss} onOpenTimeline={onOpenTimeline} />}
          </div>
        )}
      </div>

      <div className="relative shrink-0 px-4 pb-4 max-lg:pb-[calc(1rem+env(safe-area-inset-bottom))]">
        {!atBottom && !empty && (
          <button
            onClick={() => {
              stick.current = true;
              toBottom(true);
            }}
            className="absolute -top-12 left-1/2 flex size-9 -translate-x-1/2 items-center justify-center rounded-full border bg-surface text-muted-foreground shadow-lg hover:text-foreground"
            aria-label="Ir al final"
          >
            <ArrowDown className="size-4" />
          </button>
        )}
        <div className="mx-auto max-w-3xl">
          <Composer
            value={draft}
            onChange={onDraft}
            onSend={send}
            onStop={onStop}
            streaming={chat.streaming}
            teamName={team.name}
          />
          <p className="mt-2 text-center text-sm text-faint">
            Las respuestas salen de los datos del equipo y pueden tener errores. Verificá las citas.
          </p>
        </div>
      </div>
    </div>
  );
}

function NoticeBox({
  n,
  onDismiss,
  onOpenTimeline,
  className,
}: {
  n: { tone: "paused" | "error"; text: string };
  onDismiss: () => void;
  onOpenTimeline: () => void;
  className?: string;
}) {
  const paused = n.tone === "paused";
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-3 rounded-xl border px-4 py-3",
        paused ? "border-warning/30 bg-warning-soft" : "border-danger/30 bg-danger-soft",
        className,
      )}
    >
      {paused ? <PauseCircle className="mt-0.5 size-4 shrink-0 text-warning" /> : <CircleAlert className="mt-0.5 size-4 shrink-0 text-danger" />}
      <div className="min-w-0 flex-1">
        <p className={paused ? "text-warning" : "text-danger"}>{n.text}</p>
        {paused && (
          <p className="mt-0.5 text-sm text-muted-foreground">
            El resumen guardado, los logros y la línea de tiempo del equipo siguen disponibles.{" "}
            <button onClick={onOpenTimeline} className="font-medium text-foreground underline underline-offset-4">
              Ver la línea de tiempo
            </button>
          </p>
        )}
      </div>
      <button onClick={onDismiss} aria-label="Cerrar aviso" className="rounded-md p-1 text-muted-foreground hover:text-foreground">
        <X className="size-4" />
      </button>
    </div>
  );
}
