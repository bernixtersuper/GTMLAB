"use client";

import { useEffect, useRef } from "react";

/** Muted, cohesive glow tints: cool blue-white with a few warm ambers (the brand yellow family). */
const GLOW = ["#9db7e8", "#f3d57a", "#b4bdf0", "#e8c46a", "#a6c4ee", "#d9def7", "#f0cf7e"];

type Star = { x: number; y: number; z: number; r: number; ph: number; sp: number };
type Puff = { x: number; y: number; life: number; r: number };

const TAU = Math.PI * 2;
/** Loose, hand-placed spots (fractions of the free area) for the station glows. */
const SCATTER = [
  [0.88, 0.12],
  [0.55, 0.2],
  [0.18, 0.42],
  [0.72, 0.38],
  [0.42, 0.62],
  [0.9, 0.62],
  [0.65, 0.84],
];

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
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");

    let w = 0;
    let h = 0;
    let stars: Star[] = [];
    const puffs: Puff[] = [];
    const ptr = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5, on: false, px: -999, py: -999, t: 0 };
    let raf = 0;
    let last = 0;
    let time = 0;
    // Rocket: flies the scripted path until the pointer moves, then trails the cursor.
    const rk = { x: -100, y: -100, vx: 0, vy: 0, a: 0, ang: 0, follow: false, shown: 0 };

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

    /** Flight path: a smooth S-curve through the right part of the screen, clear of the left text column. */
    function flight(u: number) {
      const wide = w >= 1024;
      const L = wide ? w * 0.42 : 0;
      const W = w - L;
      const p = [
        { x: L + W * 0.12, y: h * 1.1 },
        { x: L + W * 0.95, y: h * 0.8 },
        { x: L + W * 0.05, y: h * 0.35 },
        { x: L + W * 0.85, y: h * -0.1 },
      ];
      const m = 1 - u;
      const x = m * m * m * p[0].x + 3 * m * m * u * p[1].x + 3 * m * u * u * p[2].x + u * u * u * p[3].x;
      const y = m * m * m * p[0].y + 3 * m * m * u * p[1].y + 3 * m * u * u * p[2].y + u * u * u * p[3].y;
      return { x, y };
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
      let rocketAlpha = 1;
      let scale = Math.max(0.9, Math.min(1.6, w / 900));
      const L = launchRef.current;
      if (L.t >= 0) L.t += dt;

      {
        // a big, quiet planet rising at the bottom right, lit from the top-left
        const L0 = w >= 1024 ? w * 0.42 : 0;
        const pr = Math.max(w - L0, h) * 0.55;
        const pcx = L0 + (w - L0) * 0.8 + ox * -12;
        const pcy = h + pr * 0.62 + oy * -12;
        const pg = c.createRadialGradient(pcx - pr * 0.3, pcy - pr * 0.45, pr * 0.2, pcx, pcy, pr);
        pg.addColorStop(0, "rgba(40,42,52,0.55)");
        pg.addColorStop(1, "rgba(13,13,13,0.9)");
        c.fillStyle = pg;
        c.beginPath();
        c.arc(pcx, pcy, pr, 0, TAU);
        c.fill();
        c.strokeStyle = "rgba(238,196,22,0.28)";
        c.lineWidth = 1.5;
        c.beginPath();
        c.arc(pcx, pcy, pr, Math.PI * 1.15, Math.PI * 1.75);
        c.stroke();
        // soft glows (no lines) where the stations sit along the flight path
        SCATTER.forEach((sp, i) => {
          const L = w >= 1024 ? w * 0.42 : 0;
          const x = L + (w - L) * sp[0] + ox * -26 + Math.sin(time * 0.15 + i) * 8;
          const y = h * sp[1] + oy * -26 + Math.cos(time * 0.12 + i * 2) * 8;
          let k = 0;
          if (ptr.on) k = Math.max(0, 1 - Math.hypot(x - ptr.px, y - ptr.py) / 180);
          const pulse = 0.5 + 0.5 * Math.sin(time * 0.5 + i * 1.3);
          const R = 90 + k * 30;
          const g = c.createRadialGradient(x, y, 0, x, y, R);
          g.addColorStop(0, GLOW[i]);
          g.addColorStop(1, "rgba(0,0,0,0)");
          c.fillStyle = g;
          c.globalAlpha = 0.16 + 0.07 * pulse + k * 0.22;
          c.beginPath();
          c.arc(x, y, R, 0, TAU);
          c.fill();
          c.fillStyle = GLOW[i];
          c.globalAlpha = 0.45 + 0.25 * pulse + k * 0.3;
          c.beginPath();
          c.arc(x, y, 2 + k * 1.5, 0, TAU);
          c.fill();
          c.globalAlpha = 1;
        });
        const loop = 48;
        const u = reduce.matches ? 0.5 : 0.04 + 0.92 * ((time % loop) / loop);
        const here = flight(u);
        const ahead = flight(Math.min(1, u + 0.004));
        const sinceMove = (performance.now() - ptr.t) / 1000;
        const wantFollow = ptr.t > 0 && sinceMove < 8 && !reduce.matches;
        // follow: show while the pointer moves, "land" (fade out) once it rests, return to the path after 8 s
        const rest = sinceMove > 2.2;
        if (wantFollow) {
          if (!rk.follow) {
            rk.follow = true;
            if (rk.shown < 0.05) {
              rk.x = ptr.px - 90;
              rk.y = ptr.py + 90;
              rk.vx = rk.vy = 0;
            }
          }
          const tx = ptr.px - 38 * scale;
          const ty = ptr.py + 34 * scale;
          const ax = (tx - rk.x) * 7 - rk.vx * 3.6;
          const ay = (ty - rk.y) * 7 - rk.vy * 3.6;
          rk.vx += ax * dt;
          rk.vy += ay * dt;
          rk.x += rk.vx * dt;
          rk.y += rk.vy * dt;
          const sp = Math.hypot(rk.vx, rk.vy);
          const want = sp > 25 ? Math.atan2(rk.vy, rk.vx) + Math.PI / 2 : 0;
          let d = want - rk.ang;
          d = Math.atan2(Math.sin(d), Math.cos(d));
          rk.ang += d * Math.min(1, dt * 5);
          rk.shown += ((rest ? 0 : 1) - rk.shown) * Math.min(1, dt * (rest ? 1.6 : 4));
          if (rest && rk.shown > 0.3 && sp < 8) {
            // arrived: a small burst of sparks
            for (let k = 0; k < 2; k++) puffs.push({ x: rk.x + (Math.random() - 0.5) * 16, y: rk.y + (Math.random() - 0.5) * 16, life: 1, r: 1.5 });
          }
          rx = rk.x;
          ry = rk.y;
          ang = rk.ang;
          if (sp > 40) puffs.push({ x: rx - Math.sin(ang) * 12 * scale, y: ry + Math.cos(ang) * 12 * scale, life: 1, r: 1 });
        } else {
          rk.follow = false;
          rk.shown += (1 - rk.shown) * Math.min(1, dt * 1.2);
          rx = here.x + ox * -18;
          ry = here.y + oy * -18;
          ang = Math.atan2(ahead.y - here.y, ahead.x - here.x) + Math.PI / 2;
          rk.x = rx;
          rk.y = ry;
          rk.vx = rk.vy = 0;
          rk.ang = ang;
          if (!reduce.matches) puffs.push({ x: rx - Math.sin(ang) * 12 * scale, y: ry + Math.cos(ang) * 12 * scale, life: 1, r: 1 });
        }
        rocketAlpha = rk.shown;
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
        p.life -= dt * 0.3;
        if (p.life <= 0) {
          puffs.splice(i, 1);
          continue;
        }
        c.fillStyle = `rgba(255,214,150,${(p.life * 0.16).toFixed(3)})`;
        c.beginPath();
        c.arc(p.x, p.y, p.r * (1.5 - p.life * 0.6) + 1, 0, TAU);
        c.fill();
      }
      if (puffs.length > 420) puffs.splice(0, puffs.length - 420);

      c.globalAlpha = 0.95 * (L.t >= 0 ? 1 : rocketAlpha);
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
      ptr.t = performance.now();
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
