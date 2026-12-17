"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

/** Spec 005 FR-04: four short screens. They point at what to figure out and never define it (D-03). */
const SCREENS = [
  {
    title: "Un camino, paso a paso",
    body: "Arrancás por Reglas y Lab. Cada paso se abre cuando guardás o enviás el anterior: Validar, Lanzar, Casos, Caja y Pitch. Si algo se traba, la organización te lo puede abrir.",
  },
  {
    title: "Misiones opcionales",
    body: "Social, Alianzas, Logros y Decisiones están siempre abiertas. No frenan tu camino ni te quitan tiempo si no las querés: sumá las que te sirvan.",
  },
  {
    title: "El jurado decide",
    body: "Quién lo hizo mejor lo define el jurado, con personas. La IA y el lab te guían y te ayudan a pensar, pero nunca tienen la última palabra. Lo que cuenta es lo que decidís vos y cómo lo explicás.",
  },
  {
    title: "Averigualo vos",
    body: "Vas a tener que descubrir quién es tu cliente ideal (ICP) y por dónde conviene empezar (beachhead). Acá nadie te lo explica: rebuscátela, preguntale al mercado y discutilo con tu equipo.",
  },
] as const;

export function Onboarding({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  const last = i === SCREENS.length - 1;
  const s = SCREENS[i];
  const close = () => {
    setI(0);
    onClose();
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-w-[calc(100%-2rem)] sm:max-w-md">
        <p className="num text-sm text-muted-foreground" aria-live="polite">
          {i + 1} de {SCREENS.length}
        </p>
        <DialogTitle className="font-heading text-2xl">{s.title}</DialogTitle>
        <DialogDescription className="text-base leading-relaxed text-foreground/90">{s.body}</DialogDescription>
        <div className="flex gap-1.5" aria-hidden>
          {SCREENS.map((_, n) => (
            <span key={n} className={cn("h-1 flex-1 rounded-full", n <= i ? "bg-foreground" : "bg-white/15")} />
          ))}
        </div>
        <div className="flex items-center justify-between gap-2 pt-1">
          <Button variant="ghost" onClick={close}>
            Saltar
          </Button>
          <div className="flex gap-2">
            {i > 0 && (
              <Button variant="outline" onClick={() => setI(i - 1)}>
                Atrás
              </Button>
            )}
            <Button onClick={() => (last ? close() : setI(i + 1))}>{last ? "Arrancar" : "Siguiente"}</Button>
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
