import { SIDE_QUESTS, STEPS } from "./journey.ts";

/**
 * Where a staff message link goes and what to call it (#130). One place so the toast and the
 * panel say the same thing. Section names come from the journey config.
 */
export type MessageLink = { href: string; label: string };

const FALLBACK = "Abrir →";

/** Pages whose journey step title is broader than the page ("Lanzar y mercado" for /lanzar). */
const PAGE_NAMES: Record<string, string> = { lanzar: "Lanzar", metricas: "Mercado", mercado: "Mercado" };

/** Links with a more specific destination than the section: `<path>?<query>` -> label. */
const SPECIFIC: Record<string, string> = {
  "/equipo/encuestas?tab=resultados": "Ver resultados de encuestas →",
};

function sectionName(page: string): string | null {
  if (PAGE_NAMES[page]) return PAGE_NAMES[page];
  const href = `/equipo/${page}`;
  const step = STEPS.find((s) => s.href === href) ?? STEPS.find((s) => s.pages.includes(page));
  return step?.title ?? SIDE_QUESTS.find((q) => q.href === href)?.title ?? null;
}

export function messageLink(link: string | null | undefined): MessageLink | null {
  if (!link) return null;
  if (/^case:[0-9a-f-]+$/i.test(link)) return { href: "/equipo/casos", label: "Ver el caso →" };
  if (!link.startsWith("/equipo/")) return { href: "/equipo", label: FALLBACK };
  if (SPECIFIC[link]) return { href: link, label: SPECIFIC[link] };
  const page = link.slice("/equipo/".length).split(/[?#/]/)[0];
  const name = sectionName(page);
  return { href: link, label: name ? `Ir a ${name} →` : FALLBACK };
}
