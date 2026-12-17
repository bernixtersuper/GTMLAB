"use client";

import { useCallback, useEffect, useState } from "react";

/** The browser calls the service directly (spec 001 design §1, 002 design §1). */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const KEY = "gtmlab.session";

export type Session = { token: string; role: string; team_id: string | null; name: string };

export function getSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function setSession(s: Session | null) {
  try {
    if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
    else sessionStorage.removeItem(KEY);
  } catch {
    /* private mode: the session lasts this page only */
  }
}

/** A random id per browser, sent only with the login. The venue wifi puts everyone behind one IP, so the
 * server limits login typos per device inside a trusted network (it never trusts this id elsewhere). */
function deviceId(): string | null {
  try {
    let id = localStorage.getItem("gtmlab.device");
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem("gtmlab.device", id);
    }
    return id;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detail(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return "Revisá los campos: hay datos incompletos o muy cortos.";
  }
  return status >= 500 ? "Algo falló del lado del servidor. Probá de nuevo." : "No se pudo completar.";
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const s = getSession();
  const headers = new Headers(init.headers);
  if (s) headers.set("Authorization", `Bearer ${s.token}`);
  if (path === "/auth/login") {
    const d = deviceId();
    if (d) headers.set("X-Device-Id", d);
  }
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "No hay conexión con el servidor.");
  }
  if (res.status === 401) {
    setSession(null);
    // Outside React, so no router here: a full reload to the login page is what we want anyway
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (typeof window !== "undefined") window.location.href = "/";
  }
  const body = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) throw new ApiError(res.status, detail(body, res.status));
  return body as T;
}

export const post = <T>(path: string, data: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });

/** Tiny data hook: load on mount, `reload()` after a write. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then(
      (d) => {
        if (!live) return;
        setData(d);
        setError(null);
        setLoading(false);
      },
      (e) => {
        if (!live) return;
        setError(e instanceof Error ? e.message : "Error");
        setLoading(false);
      },
    );
    return () => {
      live = false;
    };
  }, [path, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}
