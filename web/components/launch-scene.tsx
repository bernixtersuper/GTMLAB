"use client";

import { useEffect, useRef } from "react";

type Star = { x: number; y: number; z: number; r: number; ph: number; sp: number };

const TAU = Math.PI * 2;

function drawRocket(ctx: CanvasRenderingContext2D, x: number, y: number, angle: number, s: number, flame: number) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.scale(s, s);
  // flame: grows and widens with thrust (flame 0..1.4)
  const fl = 5 + flame * 30;
  const fw = 2.6 + flame * 2.2;
  const g = ctx.createLinearGradient(0, 8, 0, 8 + fl * 1.3);
  g.addColorStop(0, "rgba(255,244,200,0.98)");
  g.addColorStop(0.35, "rgba(255,190,80,0.85)");
  g.addColorStop(1, "rgba(251,120,60,0)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(-fw, 8);
  ctx.quadraticCurveTo(0, 8 + fl * 1.6, fw, 8);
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
    const ptr = { x: 0.5, y: 0.5, tx: 0.5, ty: 0.5, on: false, px: -999, py: -999, t: 0 };
    let small = false;
    let raf = 0;
    let last = 0;
    let time = 0;
    // Rocket: flies the scripted path until the pointer moves, then trails the cursor.
    const rk = { x: -100, y: -100, vx: 0, vy: 0, a: 0, ang: 0, tx: 0, ty: 0, thrust: 0.15, follow: false, shown: 0 };

    function resize() {
      w = canvas!.clientWidth;
      // Phones and small tablets: fewer pixels to fill and 30 fps, so the scene stays light on mid-range hardware
      small = w < 768;
      const dpr = Math.min(window.devicePixelRatio || 1, small ? 1.5 : 2);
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

      // stars with 3 parallax layers; brighten near the pointer
      for (const s of stars) {
        const sx = (((s.x * w + ox * -40 * s.z + time * 2 * s.z) % w) + w) % w;
        const sy = s.y * h + oy * -40 * s.z;
        const tw = 0.55 + 0.45 * Math.sin(time * s.sp + s.ph);
        const a = (0.18 + 0.42 * s.z) * tw;
        const r = s.r;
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
      let flameLevel = 0.3;
      let scale = Math.max(0.9, Math.min(1.6, w / 900));
      const L = launchRef.current;
      if (L.t >= 0) L.t += dt;

      {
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
              rk.tx = rk.x;
              rk.ty = rk.y;
            }
          }
          // low-pass the pointer so jerky mouse input becomes a smooth target
          const off = rest ? 0 : 1;
          rk.tx += (ptr.px - 38 * scale * off - rk.tx) * Math.min(1, dt * 9);
          rk.ty += (ptr.py + 34 * scale * off - rk.ty) * Math.min(1, dt * 9);
          // thrust toward the target, slightly underdamped so it carries momentum and overshoots a little
          let ax = (rk.tx - rk.x) * 9 - rk.vx * 4.4;
          let ay = (rk.ty - rk.y) * 9 - rk.vy * 4.4;
          const am = Math.hypot(ax, ay);
          const maxA = 2400;
          if (am > maxA) {
            ax *= maxA / am;
            ay *= maxA / am;
          }
          rk.vx += ax * dt;
          rk.vy += ay * dt;
          const vm = Math.hypot(rk.vx, rk.vy);
          if (vm > 1500) {
            rk.vx *= 1500 / vm;
            rk.vy *= 1500 / vm;
          }
          rk.x += rk.vx * dt;
          rk.y += rk.vy * dt;
          const sp = Math.hypot(rk.vx, rk.vy);
          // heading turns toward the velocity at a limited rate; settles upright when hovering
          const want = sp > 35 ? Math.atan2(rk.vy, rk.vx) + Math.PI / 2 : 0;
          let d = want - rk.ang;
          d = Math.atan2(Math.sin(d), Math.cos(d));
          rk.ang += d * Math.min(1, dt * (sp > 35 ? 7 : 2.5));
          rk.thrust += (Math.min(1.4, am / 900 + sp / 1100) - rk.thrust) * Math.min(1, dt * 8);
          rk.shown += ((rest ? 0 : 1) - rk.shown) * Math.min(1, dt * (rest ? 1.6 : 4));
          rx = rk.x;
          ry = rk.y;
          ang = rk.ang;
          scale *= 0.55 + 0.45 * rk.shown;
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
          rk.thrust = 0.3;
        }
        rocketAlpha = rk.shown;
        flameLevel = rk.follow ? rk.thrust : 0.3;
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
        }
      }

      c.globalAlpha = 0.95 * (L.t >= 0 ? 1 : rocketAlpha);
      drawRocket(c, rx, ry, ang, scale, reduce.matches ? 0.3 : Math.max(0.1, flameLevel + 0.12 * Math.sin(time * 40)));
      c.globalAlpha = 1;
    }

    function loop(now: number) {
      raf = requestAnimationFrame(loop);
      if (small && now - last < 30) return; // ~30 fps; `last` stays put so dt accumulates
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
