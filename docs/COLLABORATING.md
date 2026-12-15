# Collaborating on GTM Lab — quickstart for picking up issues

For someone joining to resolve or review tickets, not to relitigate decisions. The real rulebook
is [`CONTRIBUTING.md`](../CONTRIBUTING.md) — this is the fast path to your first PR, and to your
first review.

## 1. What this is, in one breath

A GTM simulator + coaching agent for Tech Trek Picanthon (an overnight ideathon, 18–19 Dec 2026).
Python/FastAPI + a deterministic market engine in `agent/`, Next.js in `web/`, Postgres, config in
`config/*.yaml`. Everything is built from specs in `docs/specs/NNN-*/` (requirements → design →
plan, in that order — don't skip ahead). Non-negotiables live in the root `CLAUDE.md`: the market
engine is deterministic (no LLM decides who buys), a human jury rules on checkpoints, the decision
log is append-only, team data is isolated server-side. A PR that breaks one of these gets rejected
regardless of how well-tested it otherwise is.

## 2. Find something to work on

Issues live on GitHub (`bernixtersuper/GTMLAB`), not anywhere else.

```sh
gh issue list --label ready-for-agent --state open
```

- `ready-for-agent` means: scoped, no open design question left, go.
- Every ticket body starts with `Spec: docs/specs/NNN-.../` and `Satisfies: FR-xx, NFR-yy` — read
  both before writing anything. That's your actual spec, the issue body is just a pointer to it.
- Labels tell you the area: `backend`/`frontend`, `area:motor` (the engine), `area:jurado`,
  `area:staff`, `area:participantes`, `area:ui-ux`, `area:infra`. `epic` issues are tracking
  parents, not things to close directly.
- Claim before you start — `gh issue edit <n> --add-assignee @me` — so two people don't write the
  same files at once.

## 3. Resolving one

- Branch `<you>/<slug>` off `main`. Never commit to `main` directly.
- TDD (skill `tdd`): a failing test named after the requirement first (`test_fr07_...`,
  `test_003_fr13_...`), then the code.
- `make test` must stay green and must never touch the network or Bedrock (fake LLM only — a test
  that reaches out fails by design). `make lint` (ruff + mypy + eslint + tsc) too.
- Run `git config core.hooksPath .githooks` once per clone — it enforces Conventional Commits:
  `<type>(<scope>): <subject>`, a `Refs: FR-xx` footer, `Closes #n`.
- PRs are squash-merged and **the PR title becomes the commit on `main`**, so it has to be a valid
  Conventional Commit header too. Body: how you tested it, eval summary if you touched `prompts/`
  or model settings, cost estimate if you added an LLM call or an AWS resource.
- Spec/ADR changes go in their own commit, separate from the code that implements them.

## 4. Auditing / reviewing one

This matters as much as writing code here — we explicitly need people doing this, not just
shipping tickets.

- Run `/code-review` on the PR. Code from an AI agent gets the same bar as anyone else's, no
  exception.
- Check it against `CLAUDE.md`'s non-negotiables (§1 above) before anything else — a clean diff
  that quietly breaks determinism or team isolation is worse than an obviously broken one.
- Check traceability: does the diff actually satisfy the ticket's `Satisfies:` line? Do the test
  names match real requirement IDs, or were they renamed to fit?
- If it touches `prompts/`, tool descriptions, or model/effort settings — the PR must paste the
  affected eval suite results (`make eval SUITE=... BUDGET_USD=...`). No results, no merge.
- If it adds an AWS resource or a new LLM call path — does the PR state the cost, and does it fit
  inside the USD 100 total cap (ADR-0007)? Nothing gets created by clicking in the AWS console.

## 5. Run it locally

```sh
make db && make seed && make dev   # Postgres + agent on :8000
make web                            # Next.js on :3000 (or cd web && npm run dev)
```

Login codes are in `agent/scripts/seed_dev.sql`: teams `EQ1A2B`…`EQ0U3V`, jurors `JUR001`/`JUR002`,
mentor `MEN001`, staff `ORG001`. `make seed-demo` adds a scripted demo team with a full night's
traction already in it, if you need data to look at rather than build up by hand.

## 6. Where things live

| Path | What |
| --- | --- |
| `agent/src/gtmlab_agent/engine/` | The deterministic market engine — pure functions, no DB |
| `agent/src/gtmlab_agent/routers/` | HTTP contract per area (launch, rubric, social, alliances, …) |
| `web/app/equipo` · `/jurado` · `/staff` | The three role-specific apps |
| `config/*.yaml` | The knobs: verticals, market, cases, achievements, schedule, rubric |
| `docs/specs/NNN-*/` | requirements.md → design.md → plan.md, per feature |
| `docs/adr/` | Why, for decisions that are expensive to reverse |
| `GLOSSARY.md` | Terms, so "checkpoint" and "case" mean one thing everywhere |
