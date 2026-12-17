// Screenshot every screen at several widths, for before/after reviews and the desktop pixel-diff.
// Not part of CI. Needs the API and the web running with seeded data (DEMO01, EQ1A2B, JUR001, ORG001):
//   API_URL=http://localhost:8161 WEB_URL=http://localhost:3161 \
//   node scripts/mobile/shots.mjs <outDir> [widths=375,320] [filter]
// Pair with scripts/mobile/diff.mjs to compare two output directories.
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";

const API = process.env.API_URL ?? "http://localhost:8161";
const WEB = process.env.WEB_URL ?? "http://localhost:3161";
const out = process.argv[2] ?? "shots";
const widths = (process.argv[3] ?? "375,320").split(",").map(Number);
const filter = process.argv[4];

// STATES=1 shoots only the interactive states (sheets, dropdowns, toasts); the toast posts a real staff message
const onlyStates = Boolean(process.env.STATES);
const NOW = "2026-12-18T20:00:00-03:00";
const HEIGHT = { 1440: 900, 1024: 768 };

/** [name, role code, path, optional action run after load] */
export const SCREENS = [
  ["landing", null, "/"],
  ["vertical", "EQ1A2B", "/vertical"],
  ["onboarding", "DEMO01", "/equipo", { onboarding: true }],
  ["hub", "DEMO01", "/equipo"],
  ["hub-empty", "EQ1A2B", "/equipo", { vertical: true }],
  ["consigna", "DEMO01", "/equipo/consigna"],
  ["lab", "DEMO01", "/equipo/lab"],
  ["encuestas", "DEMO01", "/equipo/encuestas"],
  ["producto", "DEMO01", "/equipo/producto"],
  ["mercado", "DEMO01", "/equipo/mercado"],
  ["canales", "DEMO01", "/equipo/canales"],
  ["lanzar", "DEMO01", "/equipo/lanzar"],
  ["casos", "DEMO01", "/equipo/casos"],
  ["caja", "DEMO01", "/equipo/caja"],
  ["metricas", "DEMO01", "/equipo/metricas"],
  ["decisiones", "DEMO01", "/equipo/decisiones"],
  ["social", "DEMO01", "/equipo/social"],
  ["alianzas", "DEMO01", "/equipo/alianzas"],
  ["logros", "DEMO01", "/equipo/logros"],
  ["galeria-equipo", "DEMO01", "/equipo/galeria"],
  ["agenda", "DEMO01", "/equipo/agenda"],
  ["entregas", "DEMO01", "/equipo/entregas"],
  ["resumen", "DEMO01", "/equipo/resumen"],
  ["demo", "DEMO01", "/equipo/demo"],
  ["galeria", null, "/galeria"],
  ["jurado", "JUR001", "/jurado"],
  ["staff", "ORG001", "/staff"],
  ["staff-slide", "ORG001", "/staff/slide"],
];

const STAFF_TABS = ["Puntajes", "Mercado (consultor)", "Diario", "Alianzas", "Logros", "Mensajes", "Cuentas", "Agente"];

/**
 * Interactive states, shot after the screen's own screenshot: [suffix, screen name, action(page)].
 * They run on phone widths and 1024/1440 alike; actions that find nothing (a control a layout hides) are skipped.
 */
export const STATES = [
  ["agenda-open", "hub", async (p) => p.getByRole("button", { name: "Ver el cronograma de la noche" }).click()],
  ["mensajes", "hub", async (p) => p.getByRole("button", { name: /^Mensajes/ }).click()],
  ["toast-urgente", "hub", async (p) => {
    const org = await session("ORG001");
    await fetch(`${API}/staff/messages`, {
      method: "POST",
      headers: { "content-type": "application/json", authorization: `Bearer ${org.token}` },
      body: JSON.stringify({ body: "Cambio de sala: el pitch es en el auditorio, 10 minutos antes.", level: "urgent", targets: ["team-demo"], link: null }),
    });
    await p.evaluate(() => window.dispatchEvent(new Event("focus")));
    await p.getByRole("alert").waitFor({ timeout: 8000 });
  }],
  ["detalle", "logros", async (p) => p.locator("[aria-label^='Primer canal']").first().click()],
  ["acercarte", "canales", async (p) => p.getByRole("button", { name: "Acercarte" }).first().click()],
  ["equipos", "jurado", async (p) => p.getByRole("button", { name: "Mostrar la lista de equipos" }).click()],
  ["puntaje", "jurado", async (p) => p.getByRole("button", { name: "Puntuar al equipo" }).click()],
  ["equipo-panel", "jurado", async (p) => p.getByRole("button", { name: "Mostrar el panel del equipo" }).click()],
  ["casos-abrir", "casos", async (p) => p.locator("a[href], button").filter({ hasText: /PagoYa|Estudio/ }).first().click()],
];

const tokens = {};
async function session(code) {
  if (!tokens[code]) {
    const r = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ code }),
    });
    tokens[code] = await r.json();
  }
  return tokens[code];
}

export async function openScreen(browser, [, code, path, opt], width, height) {
  const ctx = await browser.newContext({
    viewport: { width, height },
    deviceScaleFactor: 1,
    hasTouch: width < 768,
    isMobile: width < 768,
    reducedMotion: "no-preference",
  });
  const page = await ctx.newPage();
  const s = code ? await session(code) : null;
  await page.addInitScript(
    ({ s, seen }) => {
      if (s) sessionStorage.setItem("gtmlab.session", JSON.stringify(s));
      if (s && seen) localStorage.setItem(`gtmlab.onboarding.${s.team_id}`, "1");
    },
    { s, seen: !opt?.onboarding },
  );
  // The countdown is the schedule's server time minus the browser clock: pin both so shots repeat exactly
  await page.clock.setFixedTime(new Date(NOW));
  await ctx.route("**/schedule", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const res = await route.fetch();
    const body = await res.json();
    await route.fulfill({ response: res, json: { ...body, now: NOW } });
  });
  await page.goto(`${WEB}${path}`, { waitUntil: "load" });
  await page.waitForTimeout(2500);
  return { ctx, page };
}

async function settle(page) {
  // MASK=1 (desktop diff): hide the landing's animated starfield, the only non-repeatable pixels
  if (process.env.MASK) await page.addStyleTag({ content: "canvas{visibility:hidden!important}" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important}*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}" });
  await page.waitForTimeout(300);
}

async function main() {
  mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  for (const width of widths) {
    const height = HEIGHT[width] ?? 800;
    for (const sc of SCREENS) {
      if (filter && !sc[0].includes(filter)) continue;
      if (onlyStates && !STATES.some(([, on]) => on === sc[0])) continue;
      let ctx;
      try {
        const o = await openScreen(browser, sc, width, height);
        ctx = o.ctx;
        const page = o.page;
        if (sc[3]?.vertical) {
          await page.goto(`${WEB}/vertical`, { waitUntil: "load" });
        }
        await settle(page);
        const base = `${out}/${width}-${sc[0]}`;
        if (!onlyStates) await page.screenshot({ path: `${base}.png`, fullPage: true });
        for (const [suffix, on, act] of onlyStates ? STATES : []) {
          if (on !== sc[0]) continue;
          // each state starts from a fresh page, so sheets and toasts don't pile up
          const o = await openScreen(browser, sc, width, height);
          try {
            await act(o.page);
            await o.page.waitForTimeout(700);
            await settle(o.page);
            await o.page.screenshot({ path: `${base}-${suffix}.png`, fullPage: false });
          } catch {
            console.error(`skip ${width} ${sc[0]}-${suffix}`);
          }
          await o.ctx.close();
        }
        if (sc[0] === "staff" && !onlyStates) {
          for (const t of STAFF_TABS) {
            const tab = page.getByRole("tab", { name: t });
            if (await tab.count()) {
              await tab.first().click();
              await page.waitForTimeout(600);
              await settle(page);
              await page.screenshot({ path: `${base}-${t.split(" ")[0].toLowerCase()}.png`, fullPage: true });
            }
          }
        }
      } catch (e) {
        console.error(`FAIL ${width} ${sc[0]}: ${e.message}`);
      }
      await ctx?.close();
    }
  }
  await browser.close();
}

if (import.meta.url === `file://${process.argv[1]}`) await main();
