// Mobile smoke: on the main screens at a phone width, asserts there is no horizontal overflow, that
// visible interactive elements are at least 44 x 44 px, and that text fields use 16 px or more.
// Not part of CI (needs a browser, the API and seeded data). Run it locally:
//   API_URL=http://localhost:8161 WEB_URL=http://localhost:3161 node scripts/mobile/smoke.mjs [width=375] [--report]
// Exit code 1 on any failure; --report prints every offender instead of the first few.
import { chromium } from "@playwright/test";
import { SCREENS, openScreen } from "./shots.mjs";

const width = Number(process.argv.find((a) => /^\d+$/.test(a)) ?? 375);
const verbose = process.argv.includes("--report");
const MIN = 44;

const browser = await chromium.launch();
let failures = 0;
for (const sc of SCREENS) {
  const { ctx, page } = await openScreen(browser, sc, width, 800);
  const r = await page.evaluate(
    ({ MIN }) => {
      const vw = document.documentElement.clientWidth;
      const desc = (el) => {
        const t = (el.getAttribute("aria-label") || el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 30);
        return `${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}[${t}]`;
      };
      const visible = (el) => {
        const cs = getComputedStyle(el);
        if (cs.visibility === "hidden" || cs.display === "none" || Number(cs.opacity) === 0) return false;
        const b = el.getBoundingClientRect();
        return b.width > 0 && b.height > 0;
      };
      const inScroller = (el) => {
        for (let p = el.parentElement; p; p = p.parentElement) {
          const o = getComputedStyle(p).overflowX;
          if ((o === "auto" || o === "scroll" || o === "hidden") && p.scrollWidth > p.clientWidth + 1) return true;
          if (p === document.body) break;
        }
        return false;
      };
      const overflow = document.documentElement.scrollWidth - vw;
      const wide = [];
      for (const el of document.body.querySelectorAll("*")) {
        if (!visible(el) || inScroller(el)) continue;
        const b = el.getBoundingClientRect();
        if (b.right > vw + 1 && getComputedStyle(el).position !== "fixed") wide.push(desc(el));
      }
      const small = [];
      const sel = "a[href],button,[role=button],[role=tab],[role=menuitem],[role=switch],[role=checkbox],input:not([type=hidden]),select,textarea,summary";
      for (const el of document.querySelectorAll(sel)) {
        if (!visible(el) || el.closest("[inert],[aria-hidden=true],nextjs-portal")) continue;
        // Inline text links inside a sentence are exempt (WCAG 2.5.8), checkboxes and radios are tapped through their label
        if (el.tagName === "A" && getComputedStyle(el).display === "inline") continue;
        if (el.matches("input[type=checkbox],input[type=radio]") && el.closest("label")) continue;
        const b = el.getBoundingClientRect();
        if (b.width < MIN - 0.5 || b.height < MIN - 0.5) small.push(`${desc(el)} ${Math.round(b.width)}x${Math.round(b.height)}`);
      }
      const fonts = [];
      for (const el of document.querySelectorAll("input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=range]),select,textarea")) {
        if (visible(el) && parseFloat(getComputedStyle(el).fontSize) < 16) fonts.push(`${desc(el)} ${getComputedStyle(el).fontSize}`);
      }
      return { overflow, wide, small, fonts };
    },
    { MIN },
  );
  await ctx.close();
  const bad = r.overflow > 0 || r.wide.length || r.small.length || r.fonts.length;
  if (bad) failures++;
  console.log(`${bad ? "FAIL" : "ok  "} ${sc[0]} (${width}px)`);
  const show = (label, list) => list.length && console.log(`     ${label} (${list.length}): ${(verbose ? list : list.slice(0, 4)).join("; ")}`);
  if (r.overflow > 0) console.log(`     horizontal overflow: ${r.overflow}px`);
  show("outside viewport", r.wide);
  show("tap target < 44px", r.small);
  show("font < 16px", r.fonts);
}
await browser.close();
console.log(failures ? `\n${failures} screen(s) failed` : "\nall screens pass");
process.exit(failures ? 1 : 0);
