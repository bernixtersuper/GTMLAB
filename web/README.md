# GTM Lab web app

Next.js team app for spec 002 (`docs/specs/002-startup-cases-and-workspace/`). To run the whole stack, see "Run it locally" in the [root README](../README.md).

- All data comes from the agent API (`NEXT_PUBLIC_API_URL`, default `http://localhost:8000`). Next.js never talks to the database.
- `components/ui/` holds shadcn/ui components restyled to the theme in `app/globals.css` (design §5.1).
- Checks: `npx tsc --noEmit && npm run lint`.
