"use client";

import { useEffect, useRef } from "react";

const FRAMES = 4;
/** Distance between sprites along the pointer path, in px, and the cap on live ghosts. */
const SPACING = 26;
const MAX_GHOSTS = 28;
const YELLOW = "#eec416";
const CYAN = "#38bdf8";
const PINK = "#f472b6";

/**
 * The landing's cursor: a futuristic targeting reticle, the landing mark the rocket flies to.
 * While the pointer moves it swaps between four sprites (and jitters a pixel) for a glitch feel;
 * at rest it settles into a slowly rotating reticle. A DOM element follows the pointer with no lag.
 * Over inputs and buttons it hides so the native cursor shows; touch input has no cursor.
 */
export function HudCursor() {
  const root = useRef<HTMLDivElement>(null);
  const ghosts = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = root.current;
    const layer = ghosts.current;
    if (!el || !layer) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.documentElement.classList.add("hud-cursor-on");
    let frame = 0;
    let lastX = 0;
    let lastY = 0;
    let acc = 0;
    const show = (i: number) => {
      frame = i;
      el.dataset.frame = String(i);
    };
    let settle: ReturnType<typeof setTimeout>;

    /** Leave a copy of the current sprite at (x, y); it fades out quickly. */
    const leaveGhost = (x: number, y: number) => {
      const g = document.createElement("div");
      g.className = "hud-cursor hud-ghost pointer-events-none fixed top-0 left-0 z-40";
      g.dataset.frame = String(frame);
      g.style.transform = `translate3d(${x - 16}px, ${y - 16}px, 0)`;
      g.appendChild(el.firstElementChild!.cloneNode(true));
      g.addEventListener("animationend", () => g.remove(), { once: true });
      layer.appendChild(g);
      while (layer.childElementCount > MAX_GHOSTS) layer.firstElementChild?.remove();
    };
    const onMove = (e: PointerEvent) => {
      const native = e.pointerType === "touch" || (e.target instanceof Element && e.target.closest("input, button, a, textarea"));
      el.style.opacity = native ? "0" : "1";
      const x = e.clientX;
      const y = e.clientY;
      const dx = x - lastX;
      const dy = y - lastY;
      const dist = Math.hypot(dx, dy);
      if (!calm && !native && dist > 0 && dist < 2000) {
        // One sprite every SPACING px of travel, whatever the speed: a fast flick fills the path with more of them.
        acc += dist;
        let walked = 0;
        let steps = 0;
        while (acc >= SPACING && steps < 40) {
          acc -= SPACING;
          walked = dist - acc;
          steps++;
          const t = walked / dist;
          leaveGhost(lastX + dx * t, lastY + dy * t);
          show((frame + 1 + Math.floor(Math.random() * (FRAMES - 1))) % FRAMES);
        }
        el.dataset.moving = "1";
        clearTimeout(settle);
        settle = setTimeout(() => {
          show(0);
          acc = 0;
          delete el.dataset.moving;
        }, 140);
      }
      lastX = x;
      lastY = y;
      el.style.transform = `translate3d(${x - 16}px, ${y - 16}px, 0)`;
    };
    const onLeave = () => {
      el.style.opacity = "0";
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("pointerleave", onLeave);
    return () => {
      clearTimeout(settle);
      layer.replaceChildren();
      document.documentElement.classList.remove("hud-cursor-on");
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  const ticks = [0, 90, 180, 270].map((a) => (
    <line key={a} x1="16" y1="3.5" x2="16" y2="8" transform={`rotate(${a} 16 16)`} />
  ));

  return (
    <>
      <div ref={ghosts} aria-hidden="true" />
    <div ref={root} data-frame="0" aria-hidden="true" className="hud-cursor pointer-events-none fixed top-0 left-0 z-50 opacity-0 transition-opacity duration-150">
      <svg width="32" height="32" viewBox="0 0 32 32" fill="none" strokeLinecap="round" strokeLinejoin="round">
        {/* 0: ring, ticks and a slow dashed outer ring */}
        <g className="hud-f hud-f0">
          <g className="hud-spin">
            <circle cx="16" cy="16" r="12.5" stroke="rgba(255,255,255,0.55)" strokeWidth="1" strokeDasharray="3 5" />
          </g>
          <circle cx="16" cy="16" r="7.5" stroke={YELLOW} strokeWidth="1.5" />
          <g stroke={YELLOW} strokeWidth="1.5">{ticks}</g>
          <circle cx="16" cy="16" r="1.6" fill="#fff" />
        </g>
        {/* 1: diamond with corner brackets */}
        <g className="hud-f hud-f1">
          <path d="M16 5.5 26.5 16 16 26.5 5.5 16Z" stroke="#fff" strokeWidth="1.3" />
          <path d="M4 10V4h6M22 4h6v6M28 22v6h-6M10 28H4v-6" stroke={YELLOW} strokeWidth="1.5" />
          <path d="M13 16h6M16 13v6" stroke={YELLOW} strokeWidth="1.3" />
        </g>
        {/* 2: hexagon with an inner triangle */}
        <g className="hud-f hud-f2">
          <path d="M16 4.5 26 10.25v11.5L16 27.5 6 21.75v-11.5Z" stroke={CYAN} strokeWidth="1.4" />
          <path d="M16 11.5 21 20h-10Z" stroke="#fff" strokeWidth="1.3" />
          <circle cx="16" cy="16.5" r="1.2" fill={YELLOW} />
        </g>
        {/* 3: chromatic split of the reticle */}
        <g className="hud-f hud-f3">
          <g transform="translate(-2.2 0)" stroke={CYAN} strokeWidth="1.4" opacity="0.9">
            <circle cx="16" cy="16" r="7.5" />
            {ticks}
          </g>
          <g transform="translate(2.2 0)" stroke={PINK} strokeWidth="1.4" opacity="0.9">
            <circle cx="16" cy="16" r="7.5" />
            {ticks}
          </g>
          <g stroke="#fff" strokeWidth="1.3">
            <path d="M8.5 16h15M16 8.5v15" />
          </g>
        </g>
      </svg>
    </div>
    </>
  );
}
