import type { CSSProperties } from "react";

/**
 * Section accents (issue #125). The colours live in `app/globals.css` as `--section-*` tokens, one
 * per route station and side quest. This file maps a page to its token, so the hub and every page
 * share one source and no component hard-codes a hex value.
 */
export type SectionId =
  | "rules"
  | "lab"
  | "validate"
  | "launch"
  | "cases"
  | "cash"
  | "pitch"
  | "social"
  | "alliances"
  | "achievements"
  | "decisions"
  | "gallery"
  | "agenda"
  | "jury"
  | "staff";

/** The CSS colour value for a section (`var(--section-lab)`), usable in inline styles and color-mix(). */
export const sectionColor = (id: SectionId): string => `var(--section-${id})`;

/** Inline style that makes `bg-section`, `text-section`, `border-section` and `[data-section]` rules use this section. */
export const sectionStyle = (id: SectionId): CSSProperties => ({ "--section": sectionColor(id) }) as CSSProperties;

/** First path segment after /equipo/ mapped to its section. Pages shared by two steps take the one they read as. */
const PAGE_SECTION: Record<string, SectionId> = {
  consigna: "rules",
  lab: "lab",
  producto: "lab",
  encuestas: "validate",
  metricas: "launch",
  mercado: "launch",
  canales: "launch",
  lanzar: "launch",
  casos: "cases",
  caja: "cash",
  entregas: "pitch",
  demo: "pitch",
  resumen: "pitch",
  social: "social",
  alianzas: "alliances",
  logros: "achievements",
  decisiones: "decisions",
  galeria: "gallery",
  agenda: "agenda",
};

/** Section of a team page, or null for the hub and unknown paths. */
export function sectionForPath(path: string): SectionId | null {
  const m = /^\/equipo\/([^/?#]+)/.exec(path);
  return m ? (PAGE_SECTION[m[1]] ?? null) : null;
}
