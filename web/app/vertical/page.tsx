"use client";

import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Failed } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { NamedIcon, VerticalCard } from "@/components/vertical-card";
import { ApiError, api, post, setSession } from "@/lib/api";
import { useRequireRole } from "@/lib/session";
import type { Vertical, VerticalChoice } from "@/lib/types";
import { cn } from "@/lib/utils";

/** How long the chosen card shows before the Lab opens: the 300 ms pulse plus a short hold. */
const UNLOCK_HOLD_MS = 450;

/** Spec 003 BR-07, FR-01: the B2C rule, stated before the team commits to an idea. */
function B2CNote({ className }: { className?: string }) {
  return (
    <p className={cn("flex items-start gap-3 rounded-xl border bg-surface-2 px-4 py-3", className)}>
      <span className="num mt-px shrink-0 rounded-md border px-1.5 text-sm font-semibold text-foreground">B2C</span>
      <span className="text-foreground/90">
        <strong className="font-semibold text-foreground">Tu idea tiene que ser B2C:</strong> le vendés a personas, no a
        empresas. El simulador solo mide consumidores finales, así que una idea B2B no va a tener con qué medirse.
      </span>
    </p>
  );
}

/**
 * 004 FR-02: the first screen a team sees. Three cards, one choice, for the whole night.
 * Outside the /equipo shell on purpose: no tabs, no event bar, nothing else to do yet.
 */
export default function VerticalPicker() {
  const router = useRouter();
  const session = useRequireRole(["team"]);
  const [verticals, setVerticals] = useState<Vertical[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [pick, setPick] = useState<Vertical | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unlocked, setUnlocked] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      const [mine, all] = await Promise.all([
        api<VerticalChoice>("/vertical"),
        api<{ verticals: Vertical[] }>("/verticals"),
      ]);
      if (mine.vertical) {
        router.replace("/equipo/lab");
        return;
      }
      setVerticals(all.verticals);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "No pudimos cargar las verticales.");
    }
  }, [router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch once the session is known
    if (session) load();
  }, [session, load]);

  async function confirm() {
    if (!pick) return;
    setBusy(true);
    setError(null);
    try {
      await post<VerticalChoice>("/vertical", { vertical_id: pick.id });
      setUnlocked(pick.id);
      setPick(null);
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      setTimeout(() => router.replace("/equipo/lab"), reduce ? 0 : UNLOCK_HOLD_MS);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        // Already chosen (another device of the team) or the vertical filled up: re-read and decide.
        const mine = await api<VerticalChoice>("/vertical").catch(() => null);
        if (mine?.vertical) {
          router.replace("/equipo/lab");
          return;
        }
        await load();
        setPick(null);
        setError(e.message || "Esa vertical se llenó. Elegí otra.");
      } else {
        setError(e instanceof Error ? e.message : "No pudimos guardar la elección.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex min-h-dvh flex-col overflow-x-hidden">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 pt-6 lg:px-8">
        <span className="flex flex-col leading-none">
          <span className="num text-sm font-semibold tracking-widest text-brand">GTM LAB</span>
          <span className="mt-1 text-sm text-muted-foreground">{session?.name ?? "\u00a0"}</span>
        </span>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Salir"
          title="Salir"
          onClick={() => {
            setSession(null);
            router.replace("/");
          }}
        >
          <LogOut />
        </Button>
      </header>

      <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-5 py-10 lg:px-8">
        <div className="max-w-2xl">
          <p className="eyebrow">Antes de arrancar</p>
          <h1 className="mt-3 text-4xl sm:text-5xl">Elegí tu power-up.</h1>
          <p className="mt-4 text-lg text-muted-foreground">
            Tu startup compite en una de estas tres verticales. Charlalo con tu equipo antes de tocar: la elección es para
            toda la noche.
          </p>
          <B2CNote className="mt-5" />
        </div>

        {error && !pick && <p className="mt-6 text-danger" role="alert">{error}</p>}

        <div className="mt-10">
          {loadError ? (
            <Failed message={loadError} retry={load} />
          ) : !verticals ? (
            <div className="grid gap-5 md:grid-cols-3" aria-label="Cargando verticales">
              {[0, 1, 2].map((i) => (
                <div key={i} className="hidden min-h-[26rem] animate-pulse rounded-2xl border bg-surface first:block md:block" />
              ))}
            </div>
          ) : (
            <>
              <div
                className="vgrid -mx-5 flex snap-x snap-mandatory gap-4 overflow-x-auto px-5 pt-2 pb-6 md:mx-0 md:grid md:grid-cols-3 md:gap-5 md:overflow-visible md:px-0"
                data-done={unlocked ? "" : undefined}
                role="list"
                aria-label="Verticales"
              >
                {verticals.map((v, i) => (
                  <div key={v.id} role="listitem" className="w-[85%] shrink-0 snap-center md:w-auto">
                    <VerticalCard
                      vertical={v}
                      index={i}
                      unlocked={unlocked === v.id}
                      disabled={busy || unlocked != null}
                      onChoose={(x) => {
                        setError(null);
                        setPick(x);
                      }}
                    />
                  </div>
                ))}
              </div>
              <p className="text-sm text-muted-foreground md:hidden">Deslizá para ver las tres.</p>
            </>
          )}
        </div>
      </div>

      <p className="sr-only" aria-live="polite">
        {unlocked ? "Vertical elegida. Abriendo el Lab." : ""}
      </p>

      <Dialog open={pick != null} onOpenChange={(o) => !o && !busy && setPick(null)}>
        <DialogContent
          className="gap-5 border bg-surface p-6 sm:max-w-md"
          style={pick ? ({ "--vc": pick.accent } as React.CSSProperties) : undefined}
        >
          <DialogHeader className="gap-3">
            <span className="vcard-icon flex size-12 items-center justify-center rounded-xl border">
              <NamedIcon name={pick?.icon} className="size-6" strokeWidth={1.75} />
            </span>
            <DialogTitle className="text-2xl font-semibold">¿Van con {pick?.name_es}?</DialogTitle>
            <DialogDescription className="text-base">
              Es para toda la noche, no se puede cambiar. Si después hace falta, solo la organización puede moverla.
            </DialogDescription>
          </DialogHeader>
          <B2CNote />
          {error && <p className="text-danger">{error}</p>}
          <DialogFooter className="-mx-6 -mb-6 bg-transparent px-6 pb-6">
            <Button variant="outline" size="lg" onClick={() => setPick(null)} disabled={busy}>
              Volver
            </Button>
            <Button size="lg" onClick={confirm} disabled={busy} autoFocus>
              {busy ? "Guardando…" : "Confirmar"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
