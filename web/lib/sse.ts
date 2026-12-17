"use client";

import { API_URL, ApiError, getSession, setSession } from "@/lib/api";

export type SSEEvent = { event: string; data: unknown };

/** Spanish message for a failed stream request, from FastAPI's `detail` when there is one. */
function detailOf(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
  }
  if (status === 503) return "El agente está pausado.";
  if (status === 403) return "No tenés permiso para hacer esto.";
  if (status === 404) return "No encontramos ese recurso.";
  return status >= 500 ? "Algo falló del lado del servidor. Probá de nuevo." : "No se pudo completar.";
}

/** Splits an SSE body (`event:` + `data:` lines, blank line between events). Data is JSON when it parses. */
async function* parse(body: ReadableStream<Uint8Array>, signal?: AbortSignal): AsyncGenerator<SSEEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      if (signal?.aborted) return;
      const { value, done } = await reader.read();
      if (done) break;
      // normalise CRLF; a trailing CR waits for the next chunk in case its LF is there
      buf = (buf + decoder.decode(value, { stream: true })).replace(/\r\n/g, "\n").replace(/\r(?!$)/g, "\n");
      let i: number;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, i);
        buf = buf.slice(i + 2);
        const e = parseBlock(block);
        if (e) yield e;
      }
    }
    const tail = parseBlock(buf);
    if (tail) yield tail;
  } finally {
    reader.releaseLock();
  }
}

function parseBlock(block: string): SSEEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // comment / keep-alive
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (!data.length) return null;
  const raw = data.join("\n");
  try {
    return { event, data: JSON.parse(raw) };
  } catch {
    return { event, data: raw };
  }
}

/**
 * POSTs `body` as JSON (or GETs when `body` is undefined) with the session's bearer token and calls `onEvent` for every SSE event.
 * Resolves when the stream ends or `signal` aborts (an abort resolves quietly).
 * Throws `ApiError` with the server's Spanish `detail` for non-2xx answers (401 also logs out).
 */
export async function streamSSE(
  path: string,
  body: unknown,
  onEvent: (e: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getSession()?.token;
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method: body === undefined ? "GET" : "POST", headers, body: body === undefined ? undefined : JSON.stringify(body), signal });
  } catch (e) {
    if (signal?.aborted) return;
    throw new ApiError(0, e instanceof Error && e.name === "AbortError" ? "Se canceló." : "No hay conexión con el servidor.");
  }
  if (res.status === 401) {
    setSession(null);
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (typeof window !== "undefined") window.location.href = "/";
  }
  if (!res.ok) {
    const b = res.headers.get("content-type")?.includes("json") ? await res.json().catch(() => null) : null;
    throw new ApiError(res.status, detailOf(b, res.status));
  }
  if (!res.body) return;
  try {
    for await (const e of parse(res.body, signal)) onEvent(e);
  } catch (e) {
    if (signal?.aborted) return;
    throw new ApiError(0, e instanceof Error && e.name === "AbortError" ? "Se canceló." : "Se cortó la conexión.");
  }
}
