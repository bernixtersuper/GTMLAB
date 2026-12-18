"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getSession, post, setSession, type Session } from "@/lib/api";
import { homeFor } from "@/lib/session";
import { LaunchScene } from "@/components/launch-scene";
import { HudCursor } from "@/components/hud-cursor";

function Organizers({ size }: { size: "sm" | "lg" }) {
  const k = size === "lg" ? 1.6 : 1;
  return (
    <div className="flex items-center gap-5 sm:gap-6" aria-label="Tech Trek, Picanthon y Talo">
      <Image src="/logos/techtrek.png" alt="Tech Trek" width={256} height={256} style={{ height: 36 * k, width: 36 * k }} className="rounded-full opacity-90" />
      <Image src="/logos/picanthon.svg" alt="Picanthon" width={2406} height={487} unoptimized style={{ height: 16 * k, width: "auto" }} className="opacity-80" />
      <Image src="/logos/talo.png" alt="Talo" width={700} height={144} style={{ height: 17 * k, width: "auto" }} className="opacity-80" />
    </div>
  );
}

/** Sponsor credit under the organizers. The wordmark is drawn white so it reads on the dark scene. */
function PoweredBy({ size }: { size: "sm" | "lg" }) {
  const k = size === "lg" ? 1.6 : 1;
  return (
    <a
      href="https://takenos.com/"
      target="_blank"
      rel="noopener noreferrer"
      className="flex items-center gap-2 text-muted-foreground opacity-80 transition-opacity hover:opacity-100 focus-visible:opacity-100"
      style={{ fontSize: 11 * k }}
    >
      <span className="uppercase tracking-[0.18em]">Powered by</span>
      <Image src="/logos/takenos.svg" alt="Takenos" width={162} height={19} unoptimized style={{ height: 11 * k, width: "auto" }} className="brightness-0 invert" />
    </a>
  );
}

const IDLE_MS = 30_000;
const TAKEOFF_MS = 1100;

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [idle, setIdle] = useState(false);
  const [launchKey, setLaunchKey] = useState(0);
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
      <HudCursor />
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
                autoCorrect="off"
                spellCheck={false}
                enterKeyHint="go"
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
        <div
          className={`relative mt-10 transition-opacity duration-1000 ${idle ? "opacity-0" : "opacity-100"}`}
        >
          <div className="flex flex-col items-center gap-3">
            <Organizers size="sm" />
            <PoweredBy size="sm" />
          </div>
        </div>
      </main>
      {idle && (
        <div className="hero-in pointer-events-none fixed inset-x-0 top-[14%] flex flex-col items-center px-6 text-center">
          <div className="flex flex-col items-center gap-3">
            <Organizers size="lg" />
            <PoweredBy size="lg" />
          </div>
          <p className="mt-8 text-5xl font-semibold sm:text-6xl lg:text-8xl">
            GTM <span className="text-brand">Lab</span>
          </p>
          <p className="mt-4 text-xl text-foreground sm:text-2xl">Tu startup arranca en blanco.</p>
          <p className="num mt-3 text-sm tracking-[0.25em] text-muted-foreground uppercase">18 y 19 de diciembre</p>
        </div>
      )}
    </>
  );
}
