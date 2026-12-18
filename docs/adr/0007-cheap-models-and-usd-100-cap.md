# Haiku 5.5 by default, Sonnet 5.5 only for low-volume judgment, USD 100 hard cap

> **Status (17 Dec 2026): cap lifted by the owner.** The USD 100 total cap and the cheap-model choice no longer apply (ADR-0010, ADR-0011). The owner: "we don't care how much we spend by the end of the event, as long as it's not something silly like USD 200". The in-app kill switch stays with a default of USD 150 (`spend_cap_usd`), and the organizer panel warns at 80% of it (USD 120).

Total AWS spend for the agent (development, dry run and event, infrastructure plus Bedrock) is capped at **USD 100** for 6 teams. Infrastructure takes most of it (about USD 40, design.md §7), so model calls must be cheap.

**Claude Haiku 5.5** (USD 0.10 / 0.50 per million tokens input/output on Bedrock) runs every high-volume role: the coach, jury Q&A and reminders. **Claude Sonnet 5.5** (USD 2 / 10) runs only the per-submission assessor and the per-team brief. Those are about 30 calls in total, and their quality is what jurors see. Coaching moves to Sonnet only if Haiku fails the coach evals (§9 of design.md) *and* the spend meter projects it fits under the cap.

Enforcement doesn't rely on estimates:

- an AWS Budgets alarm at USD 50 / 80 / 100
- an in-app spend meter that prices every call from its `usage` and stores it in `llm_call`
- an automatic kill switch for the agent when projected event spend crosses USD 25
- a per-team rate limit

## Considered Options

- **Claude Opus 5.5 everywhere:** best quality, but about 4× Sonnet and 40× Haiku per token. It doesn't fit the cap together with infrastructure and development.
- **Sonnet 5.5 everywhere:** fits the event alone (about USD 25), but leaves little room for development, evals and the dry run.

## Update 2026-12-17: the cap is a runtime setting (#162)

The owner asked what happens if the event needs to exceed the cap ("we cannot leave the competition paused"). `GTMLAB_SPEND_CAP_USD` now only seeds `app_flag.spend_cap_usd` on first boot. An organizer raises it from the panel with a reason, no redeploy, audited, up to `GTMLAB_SPEND_CAP_MAX_USD` (400). The gateway reads the effective cap (cached for 5 seconds). The panel warns at 80% and 95%, and the 95% crossing sends one staff message to organizers only. When the agent is off, every LLM-backed feature shows the fallback and a voseo note; the game never pauses. Runbook: `infra/RUNBOOK-003.md`, "Si se llega al tope".
