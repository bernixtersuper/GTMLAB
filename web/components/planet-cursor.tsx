"use client";

import { useEffect, useRef } from "react";

/**
 * The landing's cursor: a tiny ringed planet the rocket flies to and lands on.
 * A DOM element follows the pointer with no lag; over inputs and buttons it hides so the
 * native text/pointer cursor shows. Touch input has no cursor, so it stays hidden.
 */
export function PlanetCursor() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const onMove = (e: PointerEvent) => {
      const native = e.pointerType === "touch" || (e.target instanceof Element && e.target.closest("input, button, a, textarea"));
      el.style.opacity = native ? "0" : "1";
      el.style.transform = `translate3d(${e.clientX - 14}px, ${e.clientY - 14}px, 0)`;
    };
    const onLeave = () => {
      el.style.opacity = "0";
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("pointerleave", onLeave);
    return () => {
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  return (
    <div
      ref={ref}
      aria-hidden="true"
      className="pointer-events-none fixed top-0 left-0 z-50 opacity-0 transition-opacity duration-200"
    >
      <svg width="28" height="28" viewBox="0 0 28 28" className="planet-float">
        <defs>
          <radialGradient id="planet-body" cx="35%" cy="30%" r="80%">
            <stop offset="0" stopColor="#ffe27a" />
            <stop offset="0.6" stopColor="#eec416" />
            <stop offset="1" stopColor="#a8860a" />
          </radialGradient>
        </defs>
        <g className="planet-ring-back" transform="rotate(-24 14 14)">
          <ellipse cx="14" cy="14" rx="12.5" ry="3.6" fill="none" stroke="rgba(255,255,255,0.45)" strokeWidth="1.2" />
        </g>
        <circle cx="14" cy="14" r="6.2" fill="url(#planet-body)" />
        <g transform="rotate(-24 14 14)">
          <path d="M1.5 14a12.5 3.6 0 0 0 25 0" fill="none" stroke="rgba(255,255,255,0.85)" strokeWidth="1.2" />
        </g>
      </svg>
    </div>
  );
}
