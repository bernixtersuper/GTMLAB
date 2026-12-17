import type { Schedule, ScheduleItem } from "./types";

export type AgendaState = "done" | "now" | "next" | "later";
export type AgendaKind = "Etapa" | "Entrega" | "Comida" | "Momento";

export type AgendaRow = { item: ScheduleItem; state: AgendaState; kind: AgendaKind; startMs: number };

/** One friendly line per schedule item id (config/schedule.yaml), shown on the current/next row or on expand. */
export const DESCRIPTIONS: Record<string, string> = {
  "cierre-l1": "Se cierra la ventana para lanzar por primera vez al mercado simulado.",
  cp1: "Primer checkpoint: el jurado mira tu ICP y tu beachhead.",
  cena: "Pausa para comer y cruzarte con mentores, sin dejar de laburar si querés.",
  "fuck-up-night": "Te sentás con los organizadores y contás, en 2 minutos, qué te salió mal hasta ahora. Sin vueltas.",
  consultor: "Desde acá podés pagar por un dato de mercado que el simulador no te da gratis. Es útil, pero no obligatorio.",
  "cierre-l2": "Se cierra la ventana para tu segundo lanzamiento.",
  cp2: "Segundo checkpoint: contás qué encuestaste y qué aprendiste.",
  diario: "Una noticia de mercado les llega a todos los equipos a la vez. Algo cambió, hay que reaccionar.",
  "cierre-l3": "Se cierra la ventana para tu tercer y último lanzamiento, y el Lab.",
  cp3: "Último checkpoint, el más importante: ¿pivoteás o perseverás?",
  pitches: "Pitch final: 4 minutos + 3 de preguntas frente al jurado.",
  "slide-sorpresa": "Antes de subir a pitchear te puede tocar una slide armada con tus propias decisiones de la noche. La tenés que meter en el pitch, en vivo.",
  premiacion: "El jurado delibera y se anuncia el equipo ganador.",
};

export function kindOf(i: ScheduleItem): AgendaKind {
  if (i.kind === "checkpoint" || i.kind === "launch_close") return "Entrega";
  if (i.kind === "event") return i.id === "cena" ? "Comida" : "Momento";
  return "Etapa";
}

/** Title without the explanatory tail ("Checkpoint 1: ICP y beachhead" -> "Checkpoint 1"). */
export function shortTitle(i: ScheduleItem): string {
  return i.title_es.split(":")[0];
}

/**
 * The schedule as an ordered agenda for the clock `nowMs`. Items without an end (deliveries) are
 * done once their time passes; spans are done at their end and "now" in between. The first item
 * that has not started is "next"; the rest are "later".
 */
export function agenda(schedule: Schedule, nowMs: number): AgendaRow[] {
  const sorted = [...schedule.items].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  let nextFound = false;
  return sorted.map((item) => {
    const startMs = Date.parse(item.starts_at);
    const endMs = item.ends_at ? Date.parse(item.ends_at) : startMs;
    let state: AgendaState;
    if (endMs <= nowMs) state = "done";
    else if (startMs <= nowMs) state = "now";
    else if (!nextFound) {
      state = "next";
      nextFound = true;
    } else state = "later";
    return { item, state, kind: kindOf(item), startMs };
  });
}
