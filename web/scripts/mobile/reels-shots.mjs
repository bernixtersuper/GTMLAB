// Before/after screenshots for the reels feed (Social, Galería) at 375 and 1440 px.
// Not part of CI. Needs the API and the web running with seeded data (DEMO01, EQ6L7M, JUR001, ORG001):
//   API_URL=http://localhost:8000 WEB_URL=http://localhost:3172 \
//   node scripts/mobile/reels-shots.mjs <outDir> [widths=375,1440] [states=0|1]
// states=1 also shoots the reaction mid-animation and both publish dialogs (after the redesign only).
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";
import { openScreen } from "./shots.mjs";

const out = process.argv[2] ?? "shots-reels";
const widths = (process.argv[3] ?? "375,1440").split(",").map(Number);
const states = process.argv[4] === "1";
const HEIGHT = { 375: 800, 1440: 900 };

const SCREENS = [
  ["social-equipo", "DEMO01", "/equipo/social"],
  ["galeria-equipo", "DEMO01", "/equipo/galeria"],
  ["galeria-jurado", "JUR001", "/galeria"],
];

/** [name, screen, action(page)] */
const STATES = [
  ["social-reaccion", "social-equipo", async (p) => {
    // the first card of another team: react and catch the burst mid-flight
    const cards = p.locator("[data-reel]");
    await cards.nth(0).locator("button[aria-pressed=false]:not([disabled])").first().click();
    await p.waitForTimeout(120);
  }],
  ["galeria-reaccion", "galeria-equipo", async (p) => {
    await p.locator("[data-reel]").nth(1).locator("button[aria-pressed=false]:not([disabled])").first().click();
    await p.waitForTimeout(120);
  }],
  ["social-modal", "social-equipo", async (p) => p.getByRole("button", { name: /^Publicar/ }).first().click()],
  ["galeria-modal", "galeria-equipo", async (p) => p.getByRole("button", { name: /pitch/ }).first().click()],
];

mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const width of widths) {
  const height = HEIGHT[width] ?? 800;
  for (const sc of SCREENS) {
    const base = `${out}/${width}-${sc[0]}`;
    if (!states) {
      const o = await openScreen(browser, sc, width, height);
      await o.page.addStyleTag({ content: "nextjs-portal,[data-next-badge-root]{display:none!important}" });
      await o.page.screenshot({ path: `${base}.png`, fullPage: false });
      await o.ctx.close();
      continue;
    }
    for (const [name, on, act] of STATES) {
      if (on !== sc[0]) continue;
      const o = await openScreen(browser, sc, width, height);
      try {
        await o.page.addStyleTag({ content: "nextjs-portal,[data-next-badge-root]{display:none!important}" });
        await act(o.page);
        await o.page.waitForTimeout(name.includes("reaccion") ? 0 : 400);
        await o.page.screenshot({ path: `${out}/${width}-${name}.png` });
      } catch (e) {
        console.error(`skip ${width} ${name}: ${e.message.split("\n")[0]}`);
      }
      await o.ctx.close();
    }
  }
}
await browser.close();
