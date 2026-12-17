"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { stepNumeral } from "@/lib/journey";
import { cn } from "@/lib/utils";

/** Spec 005 FR-04: four short screens. They point at what to figure out and never define it (D-03). */
const SCREENS: { title: string; body: string; accent: string }[] = [
  {
    accent: "#a78bfa",
    title: "Un camino, paso a paso",
    body: "Arrancás por Reglas: marcalas como leídas y se abre el Lab. Después se abren Validar, Lanzar, Casos, Caja y Pitch. El camino da la vuelta en cada lanzamiento: volvés a Lab, Validar y Lanzar. Si algo se traba, la organización te lo puede abrir.",
  },
  {
    accent: "#38bdf8",
    title: "Misiones opcionales",
    body: "Social, Alianzas, Logros y Decisiones están siempre abiertas. No frenan tu camino ni te quitan tiempo si no las querés: sumá las que te sirvan.",
  },
  {
    accent: "#facc15",
    title: "El jurado decide",
    body: "Quién lo hizo mejor lo define el jurado, con personas. La IA y el lab te guían y te ayudan a pensar, pero nunca tienen la última palabra. Lo que cuenta es lo que decidís vos y cómo lo explicás.",
  },
  {
    accent: "#34d399",
    title: "Averigualo vos",
    body: "Vas a tener que descubrir quién es tu cliente ideal (ICP) y por dónde conviene empezar (beachhead). Acá nadie te lo explica: rebuscátela, preguntale al mercado y discutilo con tu equipo.",
  },
];

export function Onboarding({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  const [dir, setDir] = useState<"next" | "prev">("next");
  const go = (n: number) => {
    setDir(n > i ? "next" : "prev");
    setI(n);
  };
  const last = i === SCREENS.length - 1;
  const s = SCREENS[i];
  const close = () => {
    setI(0);
    onClose();
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="flex max-w-[calc(100%-2rem)] flex-col gap-6 overflow-hidden max-lg:overflow-y-auto p-7 sm:max-w-lg sm:p-10" style={{ "--vc": s.accent } as React.CSSProperties}>
        <span
          className="pointer-events-none absolute inset-x-0 top-0 h-40"
          style={{ background: "radial-gradient(120% 100% at 50% 0%, color-mix(in srgb, var(--vc) 18%, transparent), transparent 70%)" }}
          aria-hidden
        />
        {/* Fixed frame (owner feedback #4): only this area changes; it scrolls if a screen ever overflows. */}
        {/*
          The viewport clips; the screen inside scrolls and slides. Before (feedback #7) the slide's
          translateX ran inside an overflow-y-auto box, which also scrolls on x, so a horizontal
          scrollbar flashed for each transition. A transformed scroller never grows its own scroll area.
        */}
        <div data-onboarding-viewport className="relative h-80 overflow-hidden sm:h-72">
          <div
            key={i}
            className={cn("absolute inset-0 grid content-start gap-3 overflow-y-auto overscroll-contain", dir === "next" ? "slide-next" : "slide-prev")}
          >
            <p className="flex items-baseline gap-2" aria-live="polite">
              <span className="num font-heading text-5xl leading-none font-semibold" style={{ color: "var(--vc)" }} aria-hidden>
                {stepNumeral(i + 1)}
              </span>
              <span className="text-sm text-muted-foreground" aria-hidden>
                de {SCREENS.length}
              </span>
              <span className="sr-only">
                {i + 1} de {SCREENS.length}
              </span>
            </p>
            <DialogTitle className="mt-3 font-heading text-2xl">{s.title}</DialogTitle>
            <DialogDescription className="text-base leading-relaxed text-foreground/90">{s.body}</DialogDescription>
          </div>
        </div>
        <div className="flex gap-1.5" aria-hidden>
          {SCREENS.map((_, n) => (
            <span key={n} className={cn("h-1 flex-1 rounded-full transition-colors duration-300", n > i && "bg-white/15")} style={n <= i ? { background: s.accent } : undefined} />
          ))}
        </div>
        <div className="flex items-center justify-between gap-2">
          <Button variant="ghost" onClick={close}>
            Saltar
          </Button>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => go(i - 1)} className={cn(i === 0 && "invisible")} aria-hidden={i === 0} tabIndex={i === 0 ? -1 : undefined}>
              Atrás
            </Button>
            <Button onClick={() => (last ? close() : go(i + 1))}>{last ? "Arrancar" : "Siguiente"}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** First visit only, per team and browser. Re-openable from the hub. */
export function seenKey(teamId: string | null | undefined) {
  return `gtmlab.onboarding.${teamId ?? "-"}`;
}
