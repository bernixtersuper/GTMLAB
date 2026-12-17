"use client";

import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { Empty, Load } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Markdown } from "@/components/jury/markdown";
import { setSession, useApi } from "@/lib/api";
import type { Consigna } from "@/lib/types";

/** Spec 003 FR-07: "Cómo se juega", the same text read at apertura (requirements §6). */
export default function ComoSeJuega() {
  const router = useRouter();
  const state = useApi<Consigna>("/consigna");
  return (
    <Load state={state}>
      {(c) => (
        <div className="mx-auto max-w-3xl space-y-8">
          <div>
            <h1 className="text-3xl sm:text-4xl">{c.title_es}</h1>
            <p className="mt-3 text-muted-foreground">
              Lo mismo que te contaron en la apertura. Volvé acá cuando quieras repasar las reglas de la noche.
            </p>
          </div>
          {c.items.length === 0 ? (
            <Empty title="Todavía no cargamos la consigna">Preguntale a la organización cómo arranca la noche.</Empty>
          ) : (
            <ol className="space-y-3">
              {c.items.map((it) => (
                <li key={it.n} className="flex gap-4 rounded-xl border bg-surface p-4 sm:p-5">
                  <span className="num w-6 shrink-0 pt-0.5 text-right text-sm text-section" aria-hidden>
                    {String(it.n).padStart(2, "0")}
                  </span>
                  <Markdown text={it.text_md} className="min-w-0 flex-1" />
                </li>
              ))}
            </ol>
          )}
          <Button
            variant="outline"
            onClick={() => {
              setSession(null);
              router.replace("/");
            }}
          >
            <LogOut /> Salir
          </Button>
        </div>
      )}
    </Load>
  );
}
