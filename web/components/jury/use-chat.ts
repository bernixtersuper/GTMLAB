"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Thread } from "@/lib/jury";
import { streamSSE } from "@/lib/sse";

export type Part = { t: "text"; text: string } | { t: "tool"; name: string; state: "running" | "ok" | "error" };

export type ChatMsg = {
  id: string;
  role: "user" | "assistant";
  parts: Part[];
  status?: "streaming" | "stopped";
};

export type Notice = { tone: "paused" | "error"; text: string };

export type ChatState = {
  messages: ChatMsg[];
  loaded: boolean;
  streaming: boolean;
  notice: Notice | null;
};

const EMPTY: ChatState = { messages: [], loaded: false, streaming: false, notice: null };

let seq = 0;
const uid = () => `m${Date.now().toString(36)}${(seq++).toString(36)}`;

export const textOf = (m: ChatMsg) =>
  m.parts
    .filter((p): p is Extract<Part, { t: "text" }> => p.t === "text")
    .map((p) => p.text)
    .join("");

export function tokenText(data: unknown): string {
  if (typeof data === "string") return data;
  if (data && typeof data === "object" && "text" in data) return String((data as { text: unknown }).text ?? "");
  return "";
}

export function withAssistant(s: ChatState, f: (m: ChatMsg) => ChatMsg): ChatState {
  const i = s.messages.length - 1;
  const last = s.messages[i];
  if (!last || last.role !== "assistant") return s;
  const messages = s.messages.slice();
  messages[i] = f(last);
  return { ...s, messages };
}

export function addText(m: ChatMsg, text: string): ChatMsg {
  const parts = m.parts.slice();
  const last = parts[parts.length - 1];
  if (last && last.t === "text") parts[parts.length - 1] = { t: "text", text: last.text + text };
  else parts.push({ t: "text", text });
  return { ...m, parts };
}

export function endTool(m: ChatMsg, name: string, ok: boolean): ChatMsg {
  const parts = m.parts.slice();
  for (let i = parts.length - 1; i >= 0; i--) {
    const p = parts[i];
    if (p.t === "tool" && p.state === "running" && p.name === name) {
      parts[i] = { ...p, state: ok ? "ok" : "error" };
      break;
    }
  }
  return { ...m, parts };
}

/** Juror × team conversations (FR-11). One state per team, kept while switching teams. */
export function useJuryChat(teamId: string | null) {
  const [chats, setChats] = useState<Record<string, ChatState>>({});
  const controllers = useRef<Record<string, AbortController>>({});

  const patch = useCallback((id: string, f: (s: ChatState) => ChatState) => {
    setChats((all) => ({ ...all, [id]: f(all[id] ?? EMPTY) }));
  }, []);

  // History reloads from the server's checkpointer when a team is opened (works with the agent paused)
  const requested = useRef(new Set<string>());
  useEffect(() => {
    if (!teamId || requested.current.has(teamId)) return;
    requested.current.add(teamId);
    api<Thread>(`/jury/teams/${encodeURIComponent(teamId)}/thread`).then(
      (t) => {
        patch(teamId, (s) => ({
          ...s,
          loaded: true,
          // anything sent before history arrived stays after it
          messages: [
            ...(t?.messages ?? []).map<ChatMsg>((m) => ({
              id: uid(),
              role: m.role,
              parts: [
                ...(m.tools ?? []).map<Part>((name) => ({ t: "tool", name, state: "ok" })),
                ...(m.text ? [{ t: "text", text: m.text } as Part] : []),
              ],
            })),
            ...s.messages,
          ],
        }));
      },
      (e: unknown) => {
        const status = e instanceof ApiError ? e.status : 0;
        patch(teamId, (s) => ({
          ...s,
          loaded: true,
          notice:
            status === 404 || status === 405
              ? null // no stored conversation (or an older backend without /thread): start fresh
              : { tone: "error", text: `No pudimos cargar la conversación anterior. ${e instanceof Error ? e.message : ""}`.trim() },
        }));
      },
    );
  }, [teamId, patch]);

  const send = useCallback(
    async (id: string, question: string) => {
      const q = question.trim();
      if (!q) return;
      controllers.current[id]?.abort();
      const ctl = new AbortController();
      controllers.current[id] = ctl;
      patch(id, (s) => ({
        ...s,
        streaming: true,
        notice: null,
        messages: [
          ...s.messages,
          { id: uid(), role: "user", parts: [{ t: "text", text: q }] },
          { id: uid(), role: "assistant", parts: [], status: "streaming" },
        ],
      }));
      const onAssistant = (f: (m: ChatMsg) => ChatMsg) => patch(id, (s) => withAssistant(s, f));
      try {
        await streamSSE(
          `/jury/teams/${encodeURIComponent(id)}/ask`,
          { question: q },
          (e) => {
            const d = (e.data ?? {}) as Record<string, unknown>;
            if (e.event === "token") onAssistant((m) => addText(m, tokenText(e.data)));
            else if (e.event === "tool_start")
              onAssistant((m) => ({ ...m, parts: [...m.parts, { t: "tool", name: String(d.name ?? ""), state: "running" }] }));
            else if (e.event === "tool_end") onAssistant((m) => endTool(m, String(d.name ?? ""), d.ok !== false));
            else if (e.event === "error")
              patch(id, (s) => ({
                ...s,
                notice: {
                  tone: d.code === "agent_disabled" ? "paused" : "error",
                  text: typeof d.message === "string" ? d.message : "El agente tuvo un problema.",
                },
              }));
          },
          ctl.signal,
        );
      } catch (err) {
        const status = err instanceof ApiError ? err.status : 0;
        patch(id, (s) => ({
          ...s,
          notice: {
            tone: status === 503 ? "paused" : "error",
            text: err instanceof Error ? err.message : "Se cortó la conexión.",
          },
        }));
      } finally {
        if (controllers.current[id] === ctl) delete controllers.current[id];
        const stopped = ctl.signal.aborted;
        patch(id, (s) => {
          const next = withAssistant(s, (m) => ({
            ...m,
            parts: m.parts.map((p) => (p.t === "tool" && p.state === "running" ? { ...p, state: stopped ? "error" : "ok" } : p)),
            status: stopped ? "stopped" : undefined,
          }));
          const last = next.messages[next.messages.length - 1];
          // drop an assistant turn that never produced anything (paused agent, network error)
          const messages = last && last.role === "assistant" && !last.parts.length && !stopped ? next.messages.slice(0, -1) : next.messages;
          return { ...next, messages, streaming: false };
        });
      }
    },
    [patch],
  );

  const stop = useCallback((id: string) => controllers.current[id]?.abort(), []);
  const dismiss = useCallback((id: string) => patch(id, (s) => ({ ...s, notice: null })), [patch]);

  // Leaving the page cancels any stream in flight
  useEffect(() => {
    const all = controllers.current;
    return () => Object.values(all).forEach((c) => c.abort());
  }, []);

  return { chat: teamId ? (chats[teamId] ?? EMPTY) : EMPTY, chats, send, stop, dismiss };
}
