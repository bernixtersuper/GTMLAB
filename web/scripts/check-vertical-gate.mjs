// Regression check for #129: a team without a vertical must never see the onboarding (or any /equipo
// chrome) on the way to /vertical; the onboarding shows once on /equipo after the vertical is chosen.
// Not part of CI (no browser there). Run against a local stack with a team that has NO vertical yet:
//   GATE_URL=http://localhost:3129 GATE_CODE=EQ1A2B NODE_PATH=<dir containing playwright> node scripts/check-vertical-gate.mjs
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const base = process.env.GATE_URL ?? "http://localhost:3129";
const code = process.env.GATE_CODE ?? "EQ1A2B";

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
// Records, on every DOM mutation, whether the onboarding dialog or /equipo header chrome ever existed.
await page.addInitScript(() => {
  window.__seen = { dialogOnEquipo: false, chromeOnEquipo: false };
  const check = () => {
    if (location.pathname.startsWith("/equipo")) {
      if (document.querySelector('[role="dialog"]')) window.__seen.dialogOnEquipo = true;
      if (document.querySelector("header")) window.__seen.chromeOnEquipo = true;
    }
  };
  new MutationObserver(check).observe(document, { childList: true, subtree: true });
});
await page.goto(`${base}/`);
await page.locator("input").first().fill(code);
await page.keyboard.press("Enter");
await page.waitForURL(/\/vertical/);
await page.locator(".vcard").first().waitFor();
const before = await page.evaluate(() => window.__seen);
const failures = [];
if (before.dialogOnEquipo) failures.push("onboarding dialog mounted on /equipo before the redirect");
if (before.chromeOnEquipo) failures.push("shell header mounted on /equipo before the redirect");
if (await page.getByText("Un camino, paso a paso").count()) failures.push("onboarding visible on /vertical");

await page.locator(".vcard:not([disabled])").first().click();
await page.getByRole("button", { name: "Confirmar" }).click();
await page.waitForURL(/\/equipo/);
await page.getByText("Un camino, paso a paso").waitFor({ timeout: 5000 });
if ((await page.getByText("Un camino, paso a paso").count()) !== 1) failures.push("onboarding did not appear exactly once");
await browser.close();
if (failures.length) {
  console.error("FAIL\n" + failures.join("\n"));
  process.exit(1);
}
console.log("OK: no onboarding or shell chrome before the vertical; onboarding shown once after choosing");
