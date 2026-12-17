# GTM Lab web app

Next.js team app for spec 002 (`docs/specs/002-startup-cases-and-workspace/`). To run the whole stack, see "Run it locally" in the [root README](../README.md).

- All data comes from the agent API (`NEXT_PUBLIC_API_URL`, default `http://localhost:8000`). Next.js never talks to the database.
- `components/ui/` holds shadcn/ui components restyled to the theme in `app/globals.css` (design §5.1).
- Checks: `npx tsc --noEmit && npm run lint`.

## Mobile checks (#161)

Phone styles live under `max-width: 1023px` (or `max-sm:`/`max-lg:` variants and `env(safe-area-inset-*)`), so desktop at 1024 px and up renders the same. Three local scripts in `scripts/mobile/` check that. None run in CI: they need a browser, the API and seeded data.

Set up once: `npm ci` installs `@playwright/test` (dev dependency), then `npx playwright install chromium`. Run the API with the dev seed (`agent/scripts/seed_dev.sql`) and the demo team (`make seed-demo`), and the web on its own port.

```sh
API=http://localhost:8161 WEB=http://localhost:3161
# Smoke at 375 px: no horizontal overflow, tap targets >= 44 x 44, inputs >= 16 px. Exit 1 on failure.
API_URL=$API WEB_URL=$WEB node scripts/mobile/smoke.mjs 375 [--report]
# Screenshots of every screen (default widths 375,320; any list works, e.g. 1440,1024)
API_URL=$API WEB_URL=$WEB node scripts/mobile/shots.mjs out/ 375,320 [name-filter]
# Sheets, dropdowns and toasts (posts one urgent staff message to DEMO01)
STATES=1 API_URL=$API WEB_URL=$WEB node scripts/mobile/shots.mjs out/ 375
# Desktop regression: pixel diff of two shot directories, exit 1 on any difference
node scripts/mobile/diff.mjs baseline/ after/ 1440-,1024- [--out report.md]
```

For the desktop diff, take both sets from the same `next dev` server (check out the baseline, shoot, check out the change, shoot again): two server processes can rasterise text a pixel apart.
