"use client";

import { useEffect, useRef } from "react";

/** The route stations, in hub order, with their section tokens from globals.css. */
const STATIONS = ["rules", "lab", "validate", "launch", "cases", "cash", "pitch"] as const;

type Star = { x: number; y: number; z: number; r: number; ph: number; sp: number };
type Puff = { x: number; y: number; life: number; r: number };

const TAU = Math.PI * 2;

function readColors() {
  const cs = getComputedStyle(document.documentElement);
  const get = (n: string, fb: string) => cs.getPropertyValue(n).trim() || fb;
  return {
    brand: get("--brand", "#eec416"),
    stations: STATIONS.map((s) => get(`--section-${s}`, "#94a3b8")),
  };
}

function drawRocket(ctx: CanvasRenderingContext2D, x: number, y: number, angle: number, s: number, flame: number) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.scale(s, s);
  // flame
  const fl = 10 + flame * 8;
  const g = ctx.createLinearGradient(0, 8, 0, 8 + fl);
  g.addColorStop(0, "rgba(255,200,80,0.95)");
  g.addColorStop(1, "rgba(251,146,60,0)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(-3.2, 8);
  ctx.quadraticCurveTo(0, 8 + fl * 1.2, 3.2, 8);
  ctx.fill();
  // fins
  ctx.fillStyle = "#c9cdd3";
  ctx.beginPath();
  ctx.moveTo(-4, 2);
  ctx.lineTo(-8, 10);
  ctx.lineTo(-4, 8);
  ctx.closePath();
  ctx.moveTo(4, 2);
  ctx.lineTo(8, 10);
  ctx.lineTo(4, 8);
  ctx.closePath();
  ctx.fill();
  // body
  ctx.fillStyle = "#f2f3f5";
  ctx.beginPath();
  ctx.moveTo(0, -13);
  ctx.bezierCurveTo(6, -6, 5, 4, 4, 9);
  ctx.lineTo(-4, 9);
  ctx.bezierCurveTo(-5, 4, -6, -6, 0, -13);
  ctx.fill();
  // window
  ctx.fillStyle = "#38bdf8";
  ctx.beginPath();
  ctx.arc(0, -3, 2.1, 0, TAU);
  ctx.fill();
  ctx.restore();
}

export function LaunchScene({
  launchKey = 0,
  paused = false,
  idle = false,
}: {
  /** Bump to trigger the takeoff micro-animation (successful login). */
  launchKey?: number;
  paused?: boolean;
  /** Idle/attract mode: the scene is the hero, so it gets a bit brighter. */
  idle?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const launchRef = useRef({ key: launchKey, t: -1 });
  const pausedRef = useRef(paused);

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    if (launchKey !== launchRef.current.key) {
      launchRef.current = { key: launchKey, t: 0 };
    }
  }, [launchKey]);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const colors = readColors();
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");

    let w = 0;
    let h = 0;
    let stars: Star[] = [];
    const puffs: Puff[] = [];
    const ptr = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5, on: false, px: -999, py: -999 };
    let raf = 0;
    let last = 0;
    let time = 0;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas!.clientWidth;
      h = canvas!.clientHeight;
      canvas!.width = Math.round(w * dpr);
      canvas!.height = Math.round(h * dpr);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      // seeded so the reduced-motion still frame is stable
      let seed = 146;
      const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
      const n = Math.round(Math.min(220, (w * h) / 6500));
      stars = Array.from({ length: n }, () => {
        const z = rnd();
        return { x: rnd(), y: rnd(), z, r: 0.4 + z * 1.1, ph: rnd() * TAU, sp: 0.2 + rnd() * 0.5 };
      });
      if (reduce.matches) frame(0);
    }

    /** Station positions: a route that dips under the form column and rises at the sides. */
    function stationPts(): { x: number; y: number }[] {
      const pad = w * 0.07;
      return STATIONS.map((_, i) => {
        const u = i / (STATIONS.length - 1);
        const edge = Math.abs(2 * u - 1) ** 1.6;
        return { x: pad + u * (w - 2 * pad), y: h * (0.9 - 0.55 * edge) + Math.sin(u * 9) * h * 0.02 };
      });
    }

    function frame(dt: number) {
      time += dt;
      const c = ctx!;
      c.clearRect(0, 0, w, h);
      ptr.x += (ptr.tx - ptr.x) * Math.min(1, dt * 3);
      ptr.y += (ptr.ty - ptr.y) * Math.min(1, dt * 3);
      const ox = ptr.x - 0.5;
      const oy = ptr.y - 0.5;

      // soft glows
      const horizon = c.createRadialGradient(w * 0.5, h * 1.08, 0, w * 0.5, h * 1.08, h * 0.8);
      horizon.addColorStop(0, "rgba(238,196,22,0.10)");
      horizon.addColorStop(1, "rgba(238,196,22,0)");
      c.fillStyle = horizon;
      c.fillRect(0, 0, w, h);

      // stars with 3 parallax layers; brighten near the pointer
      for (const s of stars) {
        const sx = (((s.x * w + ox * -40 * s.z + time * 2 * s.z) % w) + w) % w;
        const sy = s.y * h + oy * -40 * s.z;
        const tw = 0.55 + 0.45 * Math.sin(time * s.sp + s.ph);
        let a = (0.18 + 0.42 * s.z) * tw;
        let r = s.r;
        if (ptr.on) {
          const d = Math.hypot(sx - ptr.px, sy - ptr.py);
          const k = Math.max(0, 1 - d / 160);
          a = Math.min(1, a + k * 0.6);
          r += k * 1.1;
        }
        c.fillStyle = `rgba(235,240,255,${a.toFixed(3)})`;
        c.beginPath();
        c.arc(sx, sy, r, 0, TAU);
        c.fill();
      }

      // route, stations and rocket
      let rx = 0;
      let ry = 0;
      let ang = 0;
      let scale = Math.max(0.9, Math.min(1.6, w / 900));
      const L = launchRef.current;
      if (L.t >= 0) L.t += dt;

      {
        const pts = stationPts();
        c.lineWidth = 1;
        for (let i = 0; i < pts.length - 1; i++) {
          const g = c.createLinearGradient(pts[i].x, pts[i].y, pts[i + 1].x, pts[i + 1].y);
          g.addColorStop(0, colors.stations[i]);
          g.addColorStop(1, colors.stations[i + 1]);
          c.strokeStyle = g;
          c.globalAlpha = 0.22;
          c.setLineDash([3, 7]);
          c.beginPath();
          c.moveTo(pts[i].x + ox * -20, pts[i].y + oy * -20);
          c.lineTo(pts[i + 1].x + ox * -20, pts[i + 1].y + oy * -20);
          c.stroke();
        }
        c.setLineDash([]);
        pts.forEach((p, i) => {
          const x = p.x + ox * -20;
          const y = p.y + oy * -20;
          let k = 0;
          if (ptr.on) k = Math.max(0, 1 - Math.hypot(x - ptr.px, y - ptr.py) / 140);
          const pulse = 0.5 + 0.5 * Math.sin(time * 0.8 + i);
          c.fillStyle = colors.stations[i];
          c.globalAlpha = 0.12 + 0.1 * pulse + k * 0.3;
          c.beginPath();
          c.arc(x, y, 12 + k * 8, 0, TAU);
          c.fill();
          c.globalAlpha = 0.7 + k * 0.3;
          c.beginPath();
          c.arc(x, y, 3.2 + k * 1.5, 0, TAU);
          c.fill();
          c.globalAlpha = 1;
        });
        const loop = 40;
        const u = (reduce.matches ? 0.5 : (time % loop) / loop) * (pts.length - 1);
        const i = Math.min(pts.length - 2, Math.floor(u));
        const f = u - i;
        const ease = f * f * (3 - 2 * f) * 0.35 + f * 0.65;
        rx = pts[i].x + (pts[i + 1].x - pts[i].x) * ease + ox * -20;
        ry = pts[i].y + (pts[i + 1].y - pts[i].y) * ease + oy * -20;
        ang = Math.atan2(pts[i + 1].y - pts[i].y, pts[i + 1].x - pts[i].x) + Math.PI / 2;
        if (!reduce.matches) puffs.push({ x: rx, y: ry, life: 1, r: 2 });
      }

      // takeoff micro-animation overrides the rocket position
      if (L.t >= 0) {
        const t = L.t;
        if (t > 1.6) L.t = -1;
        else {
          const k = (t / 1.6) ** 2.4;
          if (t === L.t && t < 0.05) launchRef.current = { ...L, t };
          ry = ry - k * (h + 200);
          ang = 0;
          scale *= 1 + k * 0.6;
          puffs.push({ x: rx, y: ry + 12 * scale, life: 1, r: 3 + k * 6 });
        }
      }

      // trail
      for (let i = puffs.length - 1; i >= 0; i--) {
        const p = puffs[i];
        p.life -= dt * 0.35;
        if (p.life <= 0) {
          puffs.splice(i, 1);
          continue;
        }
        c.fillStyle = `rgba(255,214,150,${(p.life * 0.18).toFixed(3)})`;
        c.beginPath();
        c.arc(p.x, p.y, p.r * (1.5 - p.life * 0.6) + 1, 0, TAU);
        c.fill();
      }
      if (puffs.length > 260) puffs.splice(0, puffs.length - 260);

      c.globalAlpha = 0.95;
      drawRocket(c, rx, ry, ang, scale, reduce.matches ? 0.3 : 0.5 + 0.5 * Math.sin(time * 14));
      c.globalAlpha = 1;
    }

    function loop(now: number) {
      raf = requestAnimationFrame(loop);
      const dt = Math.min(0.05, (now - last) / 1000 || 0);
      last = now;
      if (pausedRef.current) return;
      frame(dt);
    }
    function start() {
      cancelAnimationFrame(raf);
      if (reduce.matches || document.hidden) return;
      last = performance.now();
      raf = requestAnimationFrame(loop);
    }
    const onMove = (e: PointerEvent) => {
      ptr.tx = e.clientX / window.innerWidth;
      ptr.ty = e.clientY / window.innerHeight;
      ptr.px = e.clientX;
      ptr.py = e.clientY;
      ptr.on = true;
    };
    const onLeave = () => {
      ptr.on = false;
    };
    const onVis = () => start();

    resize();
    start();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("pointerleave", onLeave);
    document.addEventListener("visibilitychange", onVis);
    reduce.addEventListener("change", start);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVis);
      reduce.removeEventListener("change", start);
    };
  }, []);

  return <canvas ref={ref} aria-hidden="true" className={`pointer-events-none fixed inset-0 h-full w-full transition-opacity duration-[1500ms] ${idle ? "opacity-100" : "opacity-70"}`} />;
}
