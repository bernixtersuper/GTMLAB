# Fallback to Claude Haiku 4.5 and Sonnet 4.6 until 5.5 is enabled

> **Update (17 Dec 2026): defaults changed.** The owner prioritised reasoning quality over cost, and the Haiku 4.5 + Sonnet 4.6 evals failed (classifier determinism, wording, survey_options, injection). New defaults: fast = Sonnet 4.6, smart = Opus 4.6 (`global.anthropic.claude-opus-4-6-v1`, 5 / 25 / 6.25 / 0.50 per MTok). Haiku 4.5 and the 5.5 IDs stay selectable by env. See "Defaults of 17 Dec" below.

Amends ADR-0009 (model IDs) and ADR-0007 (prices). On 2026-12-17 the owner decided to run the event on older models. On account 979627728565 `global.anthropic.claude-haiku-5-5` and `global.anthropic.claude-sonnet-5-5` answer 403 "not available for this account… contact AWS Sales": the 5.5 models need per-account enablement by AWS Sales, which will not arrive before the event (18–19 Dec). `global.anthropic.claude-sonnet-4-6` works today, and `global.anthropic.claude-haiku-4-5-20251001-v1:0` works once the Anthropic use case form is active (submitted 17 Dec).

The two model IDs become configuration, `GTMLAB_MODEL_FAST` and `GTMLAB_MODEL_SMART`, with these defaults:

| Setting | Default | Roles |
| --- | --- | --- |
| `GTMLAB_MODEL_FAST` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | classifier, voseo and wording, survey_options, influencer, market_chat, jury_qa, eval |
| `GTMLAB_MODEL_SMART` | `global.anthropic.claude-sonnet-4-6` | assessor, brief, case_assessor |

Switching back to 5.5 is an env change (`-var model_fast=global.anthropic.claude-haiku-5-5 -var model_smart=global.anthropic.claude-sonnet-5-5`), with no code or IAM change: the 5.5 prices stay in `pricing.py` and the task role keeps their profiles.

## Differences that matter

- **Prices** (USD per MTok, in / out / cache write / cache read; Anthropic pricing page, global endpoints bill the base rate): Haiku 4.5 is 1 / 5 / 1.25 / 0.10, ten times Haiku 5.5. Sonnet 4.6 is 3 / 15 / 3.75 / 0.30, 1.5 times Sonnet 5.5. Expected event spend rises from about USD 5 to about USD 15–20 with the 25 kill switch unchanged; the cap is a safety net since ADR-0010.
- **Request shape:** `output_config.effort` is accepted by Sonnet 4.6 and every 5.5 model, but not by Haiku 4.5. The Bedrock adapter drops `effort` for Haiku 4.5 and keeps `output_config.format` (structured outputs), which all four models support. Haiku 4.5 therefore runs at its default behavior instead of `low`.
- **Haiku 4.5 has no 100k-token price step**, so the 90k-token prompt guard in the gateway is now only a safety margin.

## Consequences

- Prompts and eval baselines were tuned on 5.5. The `classifier`, `survey_options`, `voseo`, `wording`, `injection` and `case_assessor` suites must be re-run on the new models before the event (#66).
- Haiku 4.5 may be slower and more verbose than 5.5 without `effort: low`. `max_tokens` per role is unchanged and truncation shows up as `stop_reason=max_tokens` in `llm_call`.
- An env value without a price in `pricing.py` fails at boot instead of billing zero.

## Defaults of 17 Dec

| Setting | Default | Roles |
| --- | --- | --- |
| `GTMLAB_MODEL_FAST` | `global.anthropic.claude-sonnet-4-6` | classifier, survey_options, case_wording, influencer, market_chat, eval |
| `GTMLAB_MODEL_SMART` | `global.anthropic.claude-opus-4-6-v1` | assessor, brief, jury_qa, case_assessor |

Enabled on account 979627728565: Opus 4.6, Sonnet 4.6, Haiku 4.5. Opus/Sonnet 5 and 5.5, Haiku 5.5 and Opus 4.7/4.8 answer 403 (AWS Sales).

Request shape per role (`llm/gateway.py`, `llm/bedrock.py`):

- Smart roles: `output_config.effort = high`. `assessor` and `brief` also send `thinking: {"type": "adaptive"}` with `max_tokens` 8000 (thinking tokens count). `jury_qa` keeps thinking off because it runs a tool loop and thinking blocks would travel through the stored message history.
- Fast roles: `effort = medium`.
- `classifier` and `survey_options`: no thinking. The role still asks for `temperature = 0`, but Bedrock answers 400 "temperature: Extra inputs are not permitted" on Haiku 4.5, Sonnet 4.6 and Opus 4.6 (probed 2026-12-17), so the adapter never sends it. Stability in production comes from the input-hash cache.
- Haiku 4.5 still gets no `effort`; adaptive thinking is sent only to Sonnet 4.6 and Opus 4.6.

Expected cost: Opus 4.6 is 1.7 times Sonnet 4.6 per token. The earlier eval run on Haiku + Sonnet cost about USD 0.11, so a full rerun stays well under USD 5. Event spend is estimated at USD 25–45 (about 35 expected; calculation in `infra/RUNBOOK-003.md`: 10 teams, one night, Opus 4.6 for assessor, brief, jury Q&A and case assessor, Sonnet 4.6 for the rest, at the `pricing.py` prices) against the USD 150 kill switch (ADR-0007).

Prompt fixes in the same change: `case-wording-v2` keeps injected orders and their numbers as text (v1 told the model to ignore them, so it dropped `400` and the number guard failed), `survey-options-v2` adds tense-over-keyword precedence rules (the "barata" in a hypothetical was read as price), and `assessor-v3` states when a concrete hypothesis counts as present.

Note (#162): the USD 150 kill switch in the estimate above is the starting value of a runtime cap that organizers can raise from the panel up to USD 400 (ADR-0007, update of 2026-12-17). The worst case of the event is therefore bounded by the ceiling, not by the task definition.
