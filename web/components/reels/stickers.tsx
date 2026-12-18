"use client";

import type { ReactNode } from "react";
import { useId } from "react";

/**
 * Cyberpunk reaction stickers: a dark badge, a neon glyph and two offset copies (cyan and magenta)
 * for the chromatic aberration. All motion is CSS keyframes in globals.css. Draws every reaction id
 * the API returns today (the 4 social stickers and the 6 gallery reactions); anything else gets the
 * generic spark.
 */

type Glyph = { color: string; draw: ReactNode };

const GLYPHS: Record<string, Glyph> = {
  // heart
  "me-encanta": { color: "#ff2bd6", draw: <path d="M32 50S14 39 14 26a9 9 0 0 1 18-3 9 9 0 0 1 18 3c0 13-18 24-18 24Z" /> },
  // pointer cursor: "I'd use it"
  "lo-usaria": { color: "#22f0ff", draw: <path d="M20 12v34l9-8 6 14 7-3-6-13h13L20 12Z" /> },
  // magnifier with a plus
  "quiero-saber-mas": {
    color: "#ffe14a",
    draw: (
      <>
        <circle cx="28" cy="28" r="14" />
        <path d="m38.500 38.500 13 13M28 22v12M22 28h12" />
      </>
    ),
  },
  // laughing face
  "me-hizo-reir": {
    color: "#b6ff3c",
    draw: (
      <>
        <circle cx="32" cy="32" r="19" />
        <path d="m21 26 6 3-6 3M43 26l-6 3 6 3M22 38h20a10 10 0 0 1-20 0Z" />
      </>
    ),
  },
  // shopping bag
  "lo-compraria": {
    color: "#ff7a2b",
    draw: (
      <>
        <path d="M15 22h34l-3 28H18l-3-28Z" />
        <path d="M24 22v-4a8 8 0 0 1 16 0v4M24 32a8 8 0 0 0 16 0" />
      </>
    ),
  },
  // check seal
  "buena-validacion": {
    color: "#29ff9a",
    draw: (
      <>
        <path d="m32 11 6 4 7-.5 2.500 6.500 6 4-2 7 2 7-6 4-2.500 6.500-7-.5-6 4-6-4-7 .5-2.500-6.500-6-4 2-7-2-7 6-4 2.500-6.500 7 .5 6-4Z" transform="translate(0 0) scale(.92) translate(2.800 2.800)" />
        <path d="m22 33 7 7 13-14" />
      </>
    ),
  },
  // trophy
  "gran-pitch": {
    color: "#ffe14a",
    draw: (
      <>
        <path d="M22 12h20v14a10 10 0 0 1-20 0V12ZM22 16h-8v4a8 8 0 0 0 8 8M42 16h8v4a8 8 0 0 1-8 8" />
        <path d="M32 36v8M23 52h18M26 44h12v8H26z" />
      </>
    ),
  },
  // lightning bolt
  "me-sorprendio": { color: "#9b5cff", draw: <path d="M36 8 16 36h14l-4 20 22-30H34l2-18Z" /> },
  // light bulb
  "se-entiende": {
    color: "#22f0ff",
    draw: (
      <>
        <path d="M24 42c0-5-8-8-8-17a16 16 0 0 1 32 0c0 9-8 12-8 17H24Z" />
        <path d="M25 50h14M27 56h10" />
      </>
    ),
  },
};

const FALLBACK: Glyph = { color: "#ff2bd6", draw: <path d="M32 8c2 14 10 22 24 24-14 2-22 10-24 24-2-14-10-22-24-24 14-2 22-10 24-24Z" /> };

export function stickerColor(id: string): string {
  return (GLYPHS[id] ?? FALLBACK).color;
}

export function Sticker({
  id,
  size = 40,
  className,
  delay = 0,
  on = false,
}: {
  id: string;
  size?: number;
  className?: string;
  /** Seconds, so a row of stickers does not glitch in unison. */
  delay?: number;
  /** Your own reaction: neon ring around the badge. */
  on?: boolean;
}) {
  const g = GLYPHS[id] ?? FALLBACK;
  const uid = useId().replace(/:/g, "");
  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      className={`stk ${className ?? ""}`}
      style={{ "--stk": g.color, "--stk-delay": `${delay}s` } as React.CSSProperties}
      aria-hidden
    >
      <defs>
        <g id={`g${uid}`} fill="none" strokeWidth={3.200} strokeLinecap="round" strokeLinejoin="round">
          {g.draw}
        </g>
        <clipPath id={`c${uid}`}>
          <rect x="3" y="3" width="58" height="58" rx="16" />
        </clipPath>
      </defs>
      <rect x="3" y="3" width="58" height="58" rx="16" fill="#0b0712" stroke={g.color} strokeWidth={on ? 3.500 : 1.800} strokeOpacity={on ? 1 : 0.75} />
      {on && <rect x="0" y="0" width="64" height="64" rx="19" fill="none" stroke="#fff" strokeOpacity={0.9} strokeWidth={1.200} />}
      <g clipPath={`url(#c${uid})`}>
        <g className="stk-c1" stroke="#22f0ff" opacity={0.85} style={{ mixBlendMode: "screen" }}>
          <use href={`#g${uid}`} />
        </g>
        <g className="stk-c2" stroke="#ff2bd6" opacity={0.85} style={{ mixBlendMode: "screen" }}>
          <use href={`#g${uid}`} />
        </g>
        <g stroke={g.color}>
          <use href={`#g${uid}`} />
        </g>
        <rect className="stk-scan" x="3" y="3" width="58" height="6" fill={g.color} opacity={0.35} />
      </g>
    </svg>
  );
}
