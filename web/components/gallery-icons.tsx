import type { ReactNode } from "react";

/**
 * Spec 006 BR-04: the gallery's six reactions, drawn for the app (not emoji). One 24px glyph per
 * reaction id from `GET /gallery`. `on` fills the shape with the current colour.
 */

const PATHS: Record<string, (fill: string) => ReactNode> = {
  // heart
  "me-encanta": (f) => <path d="M12 20.5s-7.5-4.6-7.5-10.3A4.2 4.2 0 0 1 12 7.8a4.2 4.2 0 0 1 7.5 2.4c0 5.7-7.5 10.3-7.5 10.3Z" fill={f} />,
  // shopping bag
  "lo-compraria": (f) => (
    <>
      <path d="M5.5 8.5h13l-1 11h-11l-1-11Z" fill={f} />
      <path d="M9 8.5V7a3 3 0 0 1 6 0v1.5" />
    </>
  ),
  // check seal
  "buena-validacion": (f) => (
    <>
      <path d="m12 3 2.2 1.6 2.7-.1.9 2.6 2.2 1.6-.8 2.6.8 2.6-2.2 1.6-.9 2.6-2.7-.1L12 21l-2.2-1.6-2.7.1-.9-2.6-2.2-1.6.8-2.6-.8-2.6 2.2-1.6.9-2.6 2.7.1L12 3Z" fill={f} />
      <path d="m8.8 12.2 2.3 2.3 4.2-4.6" stroke={f === "none" ? "currentColor" : "var(--surface)"} />
    </>
  ),
  // podium with star
  "gran-pitch": (f) => (
    <>
      <path d="M4 20.5v-5h5v5M9 20.5V12h6v8.5M15 20.5v-3h5v3M3 20.5h18" fill={f} />
      <path d="m12 3.2.9 1.9 2 .3-1.5 1.4.4 2-1.8-1-1.8 1 .4-2-1.5-1.4 2-.3.9-1.9Z" />
    </>
  ),
  // burst
  "me-sorprendio": (f) => <path d="m12 3 1.7 5.3L19 6.6l-2.1 5.1L21 14l-5.4.6L14.5 20 12 15.4 9.5 20l-1.1-5.4L3 14l4.1-2.3L5 6.6l5.3 1.7L12 3Z" fill={f} />,
  // light bulb
  "se-entiende": (f) => (
    <>
      <path d="M9 17.5c0-1.6-2.5-2.6-2.5-5.6a5.5 5.5 0 0 1 11 0c0 3-2.5 4-2.5 5.6H9Z" fill={f} />
      <path d="M9.5 20.5h5" />
    </>
  ),
};

export function ReactionIcon({ id, on = false, className }: { id: string; on?: boolean; className?: string }) {
  const draw = PATHS[id];
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className ?? "size-5"}
      aria-hidden
    >
      {draw ? draw(on ? "currentColor" : "none") : <circle cx="12" cy="12" r="8" />}
    </svg>
  );
}
