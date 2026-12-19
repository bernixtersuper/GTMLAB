import type { Schedule, ScheduleItem } from "./types";

export type AgendaState = "done" | "now" | "next" | "later";
export type AgendaKind = "Etapa" | "Entrega" | "Desbloqueo" | "Comida" | "Momento";

export type AgendaRow = { item: ScheduleItem; state: AgendaState; kind: AgendaKind; startMs: number };

/** One friendly line per schedule item id (config/schedule.yaml), shown on the current/next row or on expand. */
export const DESCRIPTIONS: Record<string, string> = {
  "cierre-l1": "Se desbloquea una chance más de lanzar: desde acá podés tener hasta 2 lanzamientos. Si todavía no lanzaste, no perdés nada, la chance que no usaste se acumula.",
  cp1: "Primer checkpoint: el jurado mira tu ICP y tu beachhead.",
  cena: "Pausa para comer y cruzarte con mentores, sin dejar de laburar si querés.",
  "fuck-up-night": "Te sentás con los organizadores y contás, en 2 minutos, qué te salió mal hasta ahora. Sin vueltas.",
  consultor: "Desde acá podés pagar por un dato de mercado que el simulador no te da gratis. Es útil, pero no obligatorio.",
  "cierre-l2": "Se desbloquea la última chance de lanzar: desde acá podés tener hasta 3 lanzamientos. Las chances que no usaste se acumulan.",
  cp2: "Segundo checkpoint: contás qué encuestaste y qué aprendiste.",
  diario: "Una noticia de mercado les llega a todos los equipos a la vez. Algo cambió, hay que reaccionar.",
  "cierre-l3": "Se cierran los lanzamientos y el Lab: las chances que no usaste se pierden.",
  cp3: "Último checkpoint, el más importante: ¿pivoteás o perseverás?",
  pitches: "Pitch final: 4 minutos + 3 de preguntas frente al jurado.",
  "slide-sorpresa": "Antes de subir a pitchear te puede tocar una slide armada con tus propias decisiones de la noche. La tenés que meter en el pitch, en vivo.",
  premiacion: "El jurado delibera y se anuncia el equipo ganador.",
  ideacion: "Definí qué problema resolvés y para quién, y armá tu primera ficha en el Lab.",
  iteracion: "Con los resultados del primer lanzamiento, ajustá y volvé a probar.",
  pivot: "Si hace falta, pivoteá. Cerrá las sub-entregas que falten y descansá un rato.",
  "armado-pitch": "Armá el pitch con lo que aprendiste esta noche.",
};

export function kindOf(i: ScheduleItem): AgendaKind {
  // Launches stack: every launch close but the last unlocks one more chance to launch
  if (isUnlock(i)) return "Desbloqueo";
  if (i.kind === "checkpoint" || i.kind === "launch_close") return "Entrega";
  if (i.kind === "event") return i.id === "cena" ? "Comida" : "Momento";
  return "Etapa";
}

/** A launch close that opens the next window (all but the last close), not a deadline. */
export function isUnlock(i: ScheduleItem): boolean {
  return i.kind === "launch_close" && i.launch_no != null && i.launch_no < 3;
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

/** 1 = hitos (launch closes, pitch, awards), 2 = momentos, 3 = logística (meals, breaks, setup). */
export type Tier = 1 | 2 | 3;

const LOGISTICS = /cena|comida|almuerzo|desayuno|break|café|puertas|acreditaci|montaje/i;

/** Importance of an item, from its kind and id (no schedule field needed). */
export function tierOf(i: ScheduleItem): Tier {
  if (i.kind === "launch_close" || i.kind === "pitch" || i.id === "premiacion") return 1;
  if (i.kind === "event" && (i.id === "cena" || LOGISTICS.test(i.title_es))) return 3;
  return 2;
}

/** The hub section colour of what an item relates to (Lanzar, Pitch, Casos), or null for neutral. */
export function accentOf(i: ScheduleItem): string | null {
  if (i.kind === "launch_close") return "#fb923c";
  if (i.kind === "pitch" || i.id === "premiacion" || i.id === "slide-sorpresa") return "#facc15";
  if (i.kind === "checkpoint") return "#f472b6";
  return null;
}

export const isSection = (i: ScheduleItem) => i.kind === "stage" || i.kind === "pitch";

export type NightSection = { head: AgendaRow; rows: AgendaRow[]; endMs: number };

/**
 * The night split into its stages. Every other item sits in the stage it belongs to: a delivery
 * closes the stage that ends at its time, anything else joins the latest stage started by then.
 * `markerBefore` is the id of the first entry (item id, or "sec:<id>" for a stage heading) that has
 * not started yet: the "now" marker goes right above it. Null once the night is over.
 */
export function night(schedule: Schedule, nowMs: number) {
  const rows = agenda(schedule, nowMs);
  const heads = rows.filter((r) => isSection(r.item));
  const sections: NightSection[] = heads.map((head, i) => ({
    head,
    rows: [],
    endMs: head.item.ends_at ? Date.parse(head.item.ends_at) : (heads[i + 1]?.startMs ?? head.startMs),
  }));
  for (const r of rows) {
    if (isSection(r.item) || sections.length === 0) continue;
    const closes = r.item.kind === "launch_close" || r.item.kind === "checkpoint";
    const by = closes ? sections.find((s) => s.head.startMs < r.startMs && r.startMs <= s.endMs) : undefined;
    const home = by ?? [...sections].reverse().find((s) => s.head.startMs <= r.startMs) ?? sections[0];
    home.rows.push(r);
  }
  let markerBefore: string | null = null;
  outer: for (const s of sections) {
    if (s.head.startMs > nowMs) {
      markerBefore = `sec:${s.head.item.id}`;
      break;
    }
    for (const r of s.rows)
      if (r.startMs > nowMs) {
        markerBefore = r.item.id;
        break outer;
      }
  }
  return { sections, markerBefore, rows };
}

/** What the dropdown shows: where the night is, what is running, the next two things that matter. */
export function summary(schedule: Schedule, nowMs: number) {
  const rows = agenda(schedule, nowMs);
  const first = Math.min(...rows.map((r) => r.startMs));
  const last = Math.max(...rows.map((r) => (r.item.ends_at ? Date.parse(r.item.ends_at) : r.startMs)));
  const phase = rows.length === 0 || nowMs < first ? "before" : nowMs >= last ? "after" : "live";
  const running = rows.filter((r) => r.state === "now");
  const current = [...running].reverse().find((r) => isSection(r.item)) ?? running[running.length - 1] ?? null;
  const upcoming = rows.filter((r) => r.startMs > nowMs);
  const next = upcoming.filter((r) => tierOf(r.item) <= 2).slice(0, 2);
  const logistics = upcoming[0] && tierOf(upcoming[0].item) === 3 ? upcoming[0] : null;
  const currentEndMs = current ? (current.item.ends_at ? Date.parse(current.item.ends_at) : current.startMs) : null;
  return { phase, current, currentEndMs, next, logistics, firstMs: rows.length ? first : null };
}

/** The line shown when an entry opens: the curated description, else what follows the colon in its title. */
export function describe(i: ScheduleItem): string | null {
  const own = DESCRIPTIONS[i.id];
  if (own) return own;
  const tail = i.title_es.split(":").slice(1).join(":").trim();
  return tail ? tail[0].toUpperCase() + tail.slice(1) : null;
}
