// Regression check for the "some mission cards render darker on reload" bug (spec 005, PR #112).
// Not part of CI (no browser there). Run against a local stack with a team that has a vertical:
//   HUB_URL=http://localhost:3103 HUB_CODE=DEMO01 NODE_PATH=<dir containing playwright> node scripts/check-hub-cards.mjs
// (playwright is not a web dependency on purpose; any local or global install works via NODE_PATH)
// Loads /equipo 10 times without a pointer and 10 times with the pointer resting over the cards, and
// asserts every card's computed opacity is 1 and filter is none, with no pointer movement after load.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const base = process.env.HUB_URL ?? "http://localhost:3103";
const code = process.env.HUB_CODE ?? "DEMO01";
const RUNS = 10;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(`${base}/`);
await page.locator("input").first().fill(code);
await page.keyboard.press("Enter");
await page.waitForURL(/\/equipo/);
const skip = page.getByRole("button", { name: "Saltar" });
if (await skip.count()) await skip.click();
await page.locator(".vcard").first().waitFor();

const grid = await page.locator(".vcard").nth(1).boundingBox();
const failures = [];
for (const pointer of [false, true]) {
  if (pointer) await page.mouse.move(grid.x + grid.width / 2, grid.y + grid.height / 2);
  for (let i = 0; i < RUNS; i++) {
    await page.reload();
    await page.locator(".vcard").nth(3).waitFor();
    await page.waitForTimeout(600);
    const cards = await page.evaluate(() =>
      [...document.querySelectorAll(".vcard")].map((c) => {
        const s = getComputedStyle(c);
        return { opacity: s.opacity, filter: s.filter };
      }),
    );
    cards.forEach((c, k) => {
      if (c.opacity !== "1" || c.filter !== "none") failures.push(`pointer=${pointer} run=${i} card=${k} ${JSON.stringify(c)}`);
    });
  }
}
await browser.close();
if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}
console.log(`ok: ${RUNS * 2} loads, every card at opacity 1 and filter none`);
