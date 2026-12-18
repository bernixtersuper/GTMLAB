// Pixel diff of two screenshot directories made by shots.mjs (desktop regression check).
//   node scripts/mobile/diff.mjs <baselineDir> <afterDir> [prefix=1440-,1024-] [--out report.md]
// Compares every PNG whose name starts with a prefix. Exit code 1 on any difference.
import { createRequire } from "node:module";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { PNG } = require("playwright-core/lib/utilsBundle");

const args = process.argv.slice(2).filter((a) => a !== "--out");
const outIdx = process.argv.indexOf("--out");
const outFile = outIdx > -1 ? process.argv[outIdx + 1] : null;
const [base, after, prefixArg = "1440-,1024-"] = args.filter((a) => a !== outFile);
const prefixes = prefixArg.split(",");

const rows = [];
let bad = 0;
for (const f of readdirSync(base).filter((n) => n.endsWith(".png") && prefixes.some((p) => n.startsWith(p))).sort()) {
  if (!existsSync(`${after}/${f}`)) {
    rows.push([f, "missing in after", ""]);
    bad++;
    continue;
  }
  const a = PNG.sync.read(readFileSync(`${base}/${f}`));
  const b = PNG.sync.read(readFileSync(`${after}/${f}`));
  if (a.width !== b.width || a.height !== b.height) {
    rows.push([f, `size ${a.width}x${a.height} vs ${b.width}x${b.height}`, ""]);
    bad++;
    continue;
  }
  let diff = 0;
  let [x0, y0, x1, y1] = [Infinity, Infinity, -1, -1];
  for (let i = 0; i < a.data.length; i += 4)
    if (a.data[i] !== b.data[i] || a.data[i + 1] !== b.data[i + 1] || a.data[i + 2] !== b.data[i + 2] || a.data[i + 3] !== b.data[i + 3]) {
      diff++;
      const x = (i / 4) % a.width;
      const y = Math.floor(i / 4 / a.width);
      [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
    }
  if (diff) bad++;
  rows.push([f, diff ? `${diff} px differ in x ${x0}-${x1}, y ${y0}-${y1}` : "identical", `${a.width}x${a.height}`]);
}
const md = ["| Screenshot | Result | Size |", "|---|---|---|", ...rows.map((r) => `| ${r.join(" | ")} |`), "", `${rows.length} compared, ${bad} with differences`].join("\n");
console.log(md);
if (outFile) writeFileSync(outFile, md + "\n");
process.exit(bad ? 1 : 0);
