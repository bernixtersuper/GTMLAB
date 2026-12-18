// Screenshots of the feed (Social, Galería) at 375 and 1440 px, for before/after reviews.
// Not part of CI. Needs the API and the web running with seeded data (DEMO01, EQ6L7M, JUR001, ORG001):
//   API_URL=http://localhost:8000 WEB_URL=http://localhost:3172 \
//   node scripts/mobile/reels-shots.mjs <outDir> [widths=375,1440] [states=0|1]
// states=1 also shoots the expanded caption, a selected reaction, the video poster and both publish dialogs.
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";
import { openScreen } from "./shots.mjs";

const out = process.argv[2] ?? "shots-reels";
const widths = (process.argv[3] ?? "375,1440").split(",").map(Number);
const states = process.argv[4] === "1";
const HEIGHT = { 375: 800, 1440: 900 };
const HIDE = "nextjs-portal,[data-next-badge-root]{display:none!important}";

const SCREENS = [
  ["social-equipo", "DEMO01", "/equipo/social"],
  ["galeria-equipo", "DEMO01", "/equipo/galeria"],
  ["galeria-jurado", "JUR001", "/galeria"],
];

const card = (p, n = 0) => p.locator("[data-reel]").nth(n);
/** Scroll card n to just under the sticky header. */
const rest = async (p, n = 0) => {
  await p.evaluate((i) => document.querySelectorAll("[data-reel]")[i].scrollIntoView({ block: "start" }), n);
  await p.evaluate(() => window.scrollBy(0, -80));
  await p.waitForTimeout(500);
};

/** [name, screen, action(page)] */
const STATES = [
  ["social-ver-mas", "social-equipo", async (p) => {
    const more = p.getByRole("button", { name: "ver más" }).first();
    await more.scrollIntoViewIfNeeded();
    await more.click();
    await p.evaluate(() => window.scrollBy(0, 160));
  }],
  ["social-reaccion", "social-equipo", async (p) => {
    await rest(p, 0);
    await card(p, 0).locator("button[aria-pressed=false]:not([disabled])").first().click();
    await p.waitForTimeout(100);
  }],
  ["galeria-poster", "galeria-equipo", async (p) => rest(p, 0)],
  ["galeria-reaccion", "galeria-equipo", async (p) => {
    // the second card another team can be reacted to (the viewer's own team is read-only)
    const c = p.locator("[data-reel]:has(button[aria-pressed=false]:not([disabled]))").nth(1);
    await c.evaluate((el) => el.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -80));
    await p.waitForTimeout(500);
    await c.locator("button[aria-pressed=false]:not([disabled])").first().click();
    await p.waitForTimeout(100);
  }],
  ["social-modal", "social-equipo", async (p) => p.getByRole("button", { name: "Publicar", exact: true }).first().click()],
  ["galeria-modal", "galeria-equipo", async (p) => p.getByRole("button", { name: /pitch/ }).first().click()],
];

mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const width of widths) {
  const height = HEIGHT[width] ?? 800;
  for (const sc of SCREENS) {
    if (!states) {
      const o = await openScreen(browser, sc, width, height);
      await o.page.addStyleTag({ content: HIDE });
      await o.page.screenshot({ path: `${out}/${width}-${sc[0]}.png`, fullPage: false });
      await o.ctx.close();
      continue;
    }
    for (const [name, on, act] of STATES) {
      if (on !== sc[0] || (process.env.ONLY && !name.includes(process.env.ONLY))) continue;
      const o = await openScreen(browser, sc, width, height);
      try {
        await o.page.addStyleTag({ content: HIDE });
        await act(o.page);
        await o.page.waitForTimeout(350);
        await o.page.screenshot({ path: `${out}/${width}-${name}.png` });
      } catch (e) {
        console.error(`skip ${width} ${name}: ${e.message.split("\n")[0]}`);
      }
      await o.ctx.close();
    }
  }
}
await browser.close();
