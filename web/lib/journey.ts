/** Guided journey (spec 005): the steps of the main quest, the side quests and the page map. */

export type StepId = "rules" | "lab" | "validate" | "launch" | "cases" | "cash" | "pitch";
export type StepStatus = "done" | "current" | "locked";

/** One entry of `GET /journey`. Derived server-side from what the team saved (005 FR-02). */
export type JourneyStep = {
  id: StepId;
  status: StepStatus;
  /** Open only because staff unlocked it (005 FR-05). */
  override: boolean;
  blocked_by: StepId | null;
  needs_es: string;
};

export type StepMeta = {
  id: StepId;
  title: string;
  /** "Qué tenés que resolver acá" (005 FR-01). Points at what to figure out, never defines it (D-03). */
  goal: string;
  href: string;
  /** Pages (first path segment after /equipo/) that belong to the step. */
  pages: string[];
};

/** Main quest order: docs/specs/003-event-dynamic-v2/side-quest-roster.md §1. */
export const STEPS: StepMeta[] = [
  { id: "rules", title: "Reglas", goal: "Entendé cómo se juega la noche antes de arrancar.", href: "/equipo/consigna", pages: ["consigna"] },
  {
    id: "lab",
    title: "Lab",
    goal: "Definí qué problema resolvés y para quién. Quién es tu cliente ideal lo averiguás vos.",
    href: "/equipo/lab",
    pages: ["lab", "producto", "entregas"],
  },
  {
    id: "validate",
    title: "Validar",
    goal: "Salí a preguntarle al mercado con encuestas y entrevistas. ¿A alguien le importa tu idea?",
    href: "/equipo/encuestas",
    pages: ["encuestas"],
  },
  {
    id: "launch",
    title: "Lanzar y mercado",
    goal: "Armá tu lanzamiento y fijate qué pasó cuando salió al mercado.",
    href: "/equipo/metricas",
    pages: ["metricas", "mercado", "canales", "lanzar"],
  },
  { id: "cases", title: "Casos", goal: "Pasan cosas entre lanzamientos. Resolvelas y dejá escrito por qué decidiste lo que decidiste.", href: "/equipo/casos", pages: ["casos"] },
  { id: "cash", title: "Caja y métricas", goal: "Mirá cuánta plata te queda y qué aprendiste de cada lanzamiento.", href: "/equipo/caja", pages: ["caja", "metricas"] },
  { id: "pitch", title: "Pitch", goal: "Preparate para contarle tu historia al jurado. Ellos deciden.", href: "/equipo/demo", pages: ["demo", "resumen", "entregas"] },
];

export type SideQuest = { id: string; title: string; goal: string; href: string; gated?: "gallery" };

/** Always open (005 FR-03). Roster §2: the social tab, alliances and achievements have a team page. */
export const SIDE_QUESTS: SideQuest[] = [
  { id: "social", title: "Social", goal: "Mostrale al resto lo que hacés y reaccioná a lo de los demás.", href: "/equipo/social" },
  { id: "alliances", title: "Alianzas", goal: "Aliate con otro equipo y compartan lo que cuesta llegar a la gente.", href: "/equipo/alianzas" },
  { id: "achievements", title: "Logros", goal: "Un mapa de lo que fuiste desbloqueando. Es color, no puntaje.", href: "/equipo/logros" },
  { id: "decisions", title: "Decisiones", goal: "Tu bitácora: qué decidieron y por qué.", href: "/equipo/decisiones" },
  // Shown only while staff have the gallery open (006)
  { id: "gallery", title: "Galería", goal: "Publicá tu pitch y mirá los de los demás equipos.", href: "/equipo/galeria", gated: "gallery" },
];

export const STEP_BY_ID = Object.fromEntries(STEPS.map((s) => [s.id, s])) as Record<StepId, StepMeta>;

/** First path segment after /equipo/, or null for the hub. */
function page(path: string): string | null {
  const m = /^\/equipo\/([^/?#]+)/.exec(path);
  return m ? m[1] : null;
}

/** Steps that own a page. Empty for the hub and the side quests (always open). */
export function stepsForPath(path: string): StepId[] {
  const p = page(path);
  return p ? STEPS.filter((s) => s.pages.includes(p)).map((s) => s.id) : [];
}

/** A page opens when any step that owns it is open (a page like Entregas belongs to two). */
export function lockedFor(path: string, journey: JourneyStep[] | null): JourneyStep | null {
  if (!journey) return null;
  const owners = stepsForPath(path);
  if (owners.length === 0) return null;
  const mine = owners.map((id) => journey.find((j) => j.id === id));
  if (mine.some((j) => !j || j.status !== "locked")) return null;
  return mine[0] ?? null;
}

/** "Primero terminá Lab: …" for a locked step (005 FR-02). */
export function unlockHint(step: JourneyStep, journey: JourneyStep[]): string {
  const by = journey.find((j) => j.id === step.blocked_by);
  if (!by) return "Todavía está cerrado.";
  return `Primero terminá ${STEP_BY_ID[by.id].title}: ${by.needs_es}`;
}

/** Onboarding counter: the big two-digit numeral ("01"), shown before a small "de 4" (005 FR-04). */
export function stepNumeral(n: number): string {
  return String(Math.trunc(n)).padStart(2, "0");
}
