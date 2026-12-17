"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getSession, post, setSession, type Session } from "@/lib/api";
import { homeFor } from "@/lib/session";
import { LaunchScene } from "@/components/launch-scene";

const IDLE_MS = 30_000;
/** 18 Dec 2026, 00:00 in Argentina (UTC-3). Static: the schedule needs auth. */
const EVENT_START_MS = Date.parse("2026-12-18T00:00:00-03:00");
const TAKEOFF_MS = 1100;

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [idle, setIdle] = useState(false);
  const [launchKey, setLaunchKey] = useState(0);
  const [days, setDays] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const busyRef = useRef(false);
  const idleRef = useRef(false);

  // Idle/attract mode: after IDLE_MS without input the form fades back and the scene is the hero.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const arm = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (busyRef.current) return arm();
        idleRef.current = true;
        setIdle(true);
      }, IDLE_MS);
    };
    const wake = () => {
      if (idleRef.current) {
        idleRef.current = false;
        setIdle(false);
        inputRef.current?.focus({ preventScroll: true });
      }
      arm();
    };
    const events = ["keydown", "pointerdown", "pointermove", "touchstart", "wheel"] as const;
    events.forEach((e) => window.addEventListener(e, wake, { passive: true }));
    arm();
    return () => {
      clearTimeout(timer);
      events.forEach((e) => window.removeEventListener(e, wake));
    };
  }, []);

  useEffect(() => {
    // Client-only (avoids a hydration mismatch), so set it from a callback.
    const t = setTimeout(() => {
      const left = Math.ceil((EVENT_START_MS - Date.now()) / 86_400_000);
      setDays(left > 0 ? left : null);
    }, 0);
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    const s = getSession();
    if (s && homeFor(s.role) !== "/") router.replace(homeFor(s.role));
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    busyRef.current = true;
    setError(null);
    try {
      const s = await post<Session>("/auth/login", { code: code.trim() });
      const home = homeFor(s.role);
      if (home === "/") {
        setError("Este código no tiene una vista asignada. Hablá con la organización.");
        return;
      }
      setSession(s);
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (!calm) {
        setLaunchKey((k) => k + 1);
        await new Promise((r) => setTimeout(r, TAKEOFF_MS));
      }
      router.push(home);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No pudimos ingresar.");
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  return (
    <>
      <LaunchScene launchKey={launchKey} idle={idle} />
      <main className="relative flex min-h-dvh flex-col justify-center px-6 py-12 sm:px-10 lg:pl-[8vw]">
        {/* Soft scrim so the copy stays AA over the scene without a card. */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_70%_60%_at_30%_50%,rgb(13_13_13/0.88),rgb(13_13_13/0)_100%)] lg:bg-[radial-gradient(ellipse_45%_70%_at_20%_50%,rgb(13_13_13/0.9),rgb(13_13_13/0)_100%)]"
        />
        <div
          inert={idle}
          className={`relative w-full max-w-md transition-all duration-1000 ease-out ${
            idle ? "translate-y-3 opacity-0" : "translate-y-0 opacity-100"
          }`}
        >
          <h1 className="text-4xl">Tu startup arranca en blanco.</h1>
          <p className="mt-3 text-lg text-muted-foreground">
            Esta noche la armás pieza por pieza, la lanzás a un mercado simulado y respondés a lo que pase.
            Todo lo que decidas queda registrado para el jurado.
          </p>
          <form onSubmit={submit} className="mt-8 space-y-4">
            <div className="space-y-2">
              <Label htmlFor="code">Código de acceso</Label>
              <Input
                ref={inputRef}
                id="code"
                aria-describedby="code-hint"
                autoFocus
                autoComplete="off"
                autoCapitalize="characters"
                placeholder="EQ1A2B"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="num h-14 border-input bg-surface text-xl tracking-[0.3em] uppercase"
              />
              <p id="code-hint" className="text-sm text-muted-foreground">
                Equipos, jurado y organización entran con el código que les dimos.
              </p>
            </div>
            {error && <p className="text-danger">{error}</p>}
            <Button type="submit" size="lg" className="h-12 w-full text-base font-semibold" disabled={busy || !code.trim()}>
              {busy ? "Entrando…" : "Entrar"}
            </Button>
          </form>
        </div>
        <p
          className={`relative mt-10 text-sm tracking-[0.2em] uppercase text-muted-foreground transition-opacity duration-1000 ${
            idle ? "opacity-0" : "opacity-100"
          }`}
        >
          Tech Trek · Picanthon · Talo
        </p>
      </main>
      <div
        aria-hidden={!idle}
        className={`pointer-events-none fixed inset-x-0 top-[14%] flex flex-col items-center px-6 text-center transition-opacity duration-1000 ${
          idle ? "opacity-100 delay-500" : "opacity-0"
        }`}
      >
        <p className="text-sm tracking-[0.25em] text-muted-foreground uppercase">Tech Trek · Picanthon · Talo</p>
        <p className="mt-4 text-5xl font-semibold sm:text-6xl lg:text-8xl">
          GTM <span className="text-brand">Lab</span>
        </p>
        <p className="mt-4 text-xl text-foreground sm:text-2xl">Tu startup arranca en blanco · 18–19 dic</p>
        {days !== null && (
          <p className="num mt-3 text-base text-muted-foreground">
            {days === 1 ? "Falta 1 día" : `Faltan ${days} días`}
          </p>
        )}
      </div>
    </>
  );
}
