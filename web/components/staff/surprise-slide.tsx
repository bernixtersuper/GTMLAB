"use client";

import { ArrowLeft, Printer } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { dateTime, KIND_ES, num, pct } from "@/lib/format";
import type { JuryTeam } from "@/lib/jury";
import type { SlideLaunch, StaffTeam, SurpriseSlide } from "@/lib/staff";

const KIND: Record<string, string> = { ...KIND_ES, persevere: "Perseverar" };

const EVIDENCE_ES: Record<string, string> = {
  launch: "Lanzamiento",
  survey: "Encuesta",
  traction: "Tracción",
  case: "Caso",
  interview: "Entrevista",
  form: "Formulario",
  hypothesis: "Hipótesis",
};

type Card =
  | { team: { id: string; name: string }; state: "ok"; slide: SurpriseSlide }
  | { team: { id: string; name: string }; state: "empty" }
  | { team: { id: string; name: string }; state: "error"; message: string };

/** Teams for names (and for "all"). Like the staff panel: a 403 falls back to the jury list. */
function loadTeams(): Promise<{ id: string; name: string }[]> {
  return api<StaffTeam[]>("/organizer/teams").catch((e) => {
    if (e instanceof ApiError && e.status === 403) return api<JuryTeam[]>("/jury/teams");
    throw e;
  });
}

async function loadCard(team: { id: string; name: string }): Promise<Card> {
  try {
    const slide = await api<SurpriseSlide>(`/organizer/teams/${encodeURIComponent(team.id)}/surprise-slide`);
    return { team, state: "ok", slide };
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return { team, state: "empty" };
    return { team, state: "error", message: e instanceof Error ? e.message : "No se pudo cargar." };
  }
}

/**
 * `/staff/slide?team=<id>` prints one team's card; `/staff/slide` prints every team's, one per page
 * (spec 003 FR-10, design §7). Plain content on purpose: no design pass.
 */
export function SurpriseSlides() {
  const teamId = useSearchParams().get("team");
  const [cards, setCards] = useState<Card[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    loadTeams()
      .then((teams) => {
        const wanted = teamId ? [teams.find((t) => t.id === teamId) ?? { id: teamId, name: teamId }] : teams;
        return Promise.all(wanted.map((t) => loadCard({ id: t.id, name: t.name })));
      })
      .then(
        (cs) => {
          if (!live) return;
          setCards(cs);
          setError(null);
        },
        (e) => live && setError(e instanceof Error ? e.message : "No se pudo cargar."),
      );
    return () => {
      live = false;
    };
  }, [teamId, tick]);

  const ready = cards != null;
  return (
    <div className="slide-print mx-auto max-w-3xl px-4 py-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 print:hidden">
        <Button variant="ghost" size="sm" asChild>
          <Link href="/staff">
            <ArrowLeft /> Volver al staff
          </Link>
        </Button>
        <div className="flex flex-wrap gap-2">
          {teamId && (
            <Button variant="outline" size="sm" asChild>
              <Link href="/staff/slide">Ver todas</Link>
            </Button>
          )}
          <Button size="sm" onClick={() => window.print()} disabled={!ready}>
            <Printer /> {teamId ? "Imprimir" : "Imprimir todas"}
          </Button>
        </div>
      </div>

      {error ? (
        <div className="print:hidden">
          <p className="text-danger">{error}</p>
          <button onClick={() => setTick((n) => n + 1)} className="mt-2 font-medium underline underline-offset-4">
            Reintentar
          </button>
        </div>
      ) : !cards ? (
        <p className="py-10 text-center text-muted-foreground">Cargando…</p>
      ) : !cards.length ? (
        <p className="py-10 text-center text-muted-foreground">No hay equipos.</p>
      ) : (
        <div className="space-y-6 print:space-y-0">
          {cards.map((c) => (
            <SlideCard key={c.team.id} card={c} />
          ))}
        </div>
      )}
    </div>
  );
}

function Launch({ label, l }: { label: string; l: SlideLaunch | null }) {
  return (
    <tr className="border-t">
      <th scope="row" className="py-1.5 pr-4 text-left font-medium">
        {label}
      </th>
      {l ? (
        <>
          <td className="py-1.5 pr-4">Lanzamiento {l.launch_no}</td>
          <td className="py-1.5 pr-4 text-right">{pct(l.conversion)}</td>
          <td className="py-1.5 text-right">{num(l.buyers)}</td>
        </>
      ) : (
        <td colSpan={3} className="py-1.5 text-muted-foreground">
          Sin lanzamiento
        </td>
      )}
    </tr>
  );
}

function SlideCard({ card }: { card: Card }) {
  const { team } = card;
  return (
    <article className="slide-card rounded-lg border p-6 print:rounded-none print:border-0 print:p-0">
      <header className="mb-4 border-b pb-3">
        <p className="text-sm text-muted-foreground">Slide sorpresa</p>
        <h1 className="text-2xl font-semibold">
          {team.name} <span className="text-base font-normal text-muted-foreground">({team.id})</span>
        </h1>
      </header>

      {card.state === "empty" ? (
        <p>Sin decisiones: este equipo todavía no registró ninguna.</p>
      ) : card.state === "error" ? (
        <p>No se pudo cargar: {card.message}</p>
      ) : (
        <SlideBody s={card.slide} />
      )}
    </article>
  );
}

function SlideBody({ s }: { s: SurpriseSlide }) {
  const d = s.decision;
  return (
    <div className="space-y-4 leading-relaxed">
      <section>
        <h2 className="text-sm font-semibold text-muted-foreground">
          Decisión, {KIND[d.kind] ?? d.kind}, {dateTime(d.at)}
        </h2>
        <p className="mt-1 text-lg">{d.summary}</p>
      </section>

      <section>
        <h2 className="text-sm font-semibold text-muted-foreground">Por qué la tomaron</h2>
        <p className="mt-1 whitespace-pre-line">{d.rationale}</p>
      </section>

      {d.alternatives.length > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-muted-foreground">Alternativas que miraron</h2>
          <ul className="mt-1 list-disc pl-5">
            {d.alternatives.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h2 className="text-sm font-semibold text-muted-foreground">Evidencia citada</h2>
        {s.evidence.length ? (
          <ul className="mt-1 list-disc pl-5">
            {s.evidence.map((e, i) => (
              <li key={i}>
                {EVIDENCE_ES[String(e.type ?? "")] ?? e.type ?? "Dato"} {e.id != null && <span className="font-mono">{String(e.id)}</span>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1">No citaron evidencia.</p>
        )}
      </section>

      <section>
        <h2 className="text-sm font-semibold text-muted-foreground">Antes y después</h2>
        <div className="scroll-hint overflow-x-auto">
        <table className="mt-1 w-full border-collapse">
          <thead>
            <tr className="text-left text-sm text-muted-foreground">
              <th className="py-1 pr-4 font-normal" />
              <th className="py-1 pr-4 font-normal">Lanzamiento</th>
              <th className="py-1 pr-4 text-right font-normal">Conversión</th>
              <th className="py-1 text-right font-normal">Compradores</th>
            </tr>
          </thead>
          <tbody>
            <Launch label="Antes" l={s.before} />
            <Launch label="Después" l={s.after} />
          </tbody>
        </table>
        </div>
      </section>

      <p className="border-t pt-3">{s.reason_es}</p>
      <p className="text-sm text-muted-foreground">
        Conversión y compradores son referencia, no resultado: el puntaje final sale de las notas del jurado.
      </p>
    </div>
  );
}
