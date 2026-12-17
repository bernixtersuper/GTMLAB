"use client";

import { Check, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Empty, Load } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Markdown } from "@/components/jury/markdown";
import { post, setSession, useApi } from "@/lib/api";
import { useTeam } from "@/lib/team";
import type { Consigna } from "@/lib/types";

const READ_AFTER_MS = 20_000; // fallback if the end marker never reports (005 FR-02)

/**
 * 005 FR-02: "Ya leí las reglas" opens the Lab. Enabled once the end of the page has been on screen,
 * or after a short time (IntersectionObserver can be missing or late on some phones).
 */
function MarkRead() {
  const { journey, refresh } = useTeam();
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const done = journey?.find((j) => j.id === "rules")?.status === "done";
  useEffect(() => {
    const t = setTimeout(() => setReady(true), READ_AFTER_MS);
    const el = end.current;
    if (!el || typeof IntersectionObserver === "undefined") return () => clearTimeout(t);
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setReady(true));
    io.observe(el);
    return () => {
      clearTimeout(t);
      io.disconnect();
    };
  }, []);
  async function mark() {
    setBusy(true);
    try {
      await post("/journey/rules-read", {});
      await refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No pudimos guardarlo. Probá de nuevo.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div ref={end} className="rounded-2xl border bg-surface p-5 sm:p-6">
      {done ? (
        <p className="flex items-center gap-2 font-medium">
          <Check className="size-4 text-success" aria-hidden /> Ya marcaste las reglas como leídas. Podés repasarlas cuando quieras.
        </p>
      ) : (
        <>
          <p className="text-muted-foreground">Cuando termines de leer, marcalas y se abre el Lab.</p>
          <Button className="mt-3" disabled={!ready || busy} onClick={mark}>
            <Check /> Ya leí las reglas
          </Button>
          {!ready && <p className="mt-2 text-sm text-muted-foreground">Se habilita cuando llegues al final.</p>}
        </>
      )}
    </div>
  );
}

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
                  <span className="num w-6 shrink-0 pt-0.5 text-right text-sm text-muted-foreground" aria-hidden>
                    {String(it.n).padStart(2, "0")}
                  </span>
                  <Markdown text={it.text_md} className="min-w-0 flex-1" />
                </li>
              ))}
            </ol>
          )}
          <MarkRead />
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
