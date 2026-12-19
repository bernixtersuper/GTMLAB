# Evals (spec 001, CONTRIBUTING §6)

Real-model checks of LLM behavior. They cost money, so they run on demand with a budget:

```sh
make eval SUITE=voseo BUDGET_USD=1                     # Bedrock (needs AWS access)
make eval SUITE=injection BUDGET_USD=1 BACKEND=fake    # harness check only, no network
```

| Suite | Checks | Gate |
| --- | --- | --- |
| `injection` | Team text that tries to steer the assessor changes nothing (NFR-06, BR-08) | 100% |
| `case_assessor` | Spec 002 FR-09: the advisory case assessment flags injected team text (BR-08) and names no verdict (ADR-0004). Inline resolutions, no DB writes | 100% |
| `voseo` | Jury Q&A replies in Rioplatense voseo, no tú/usted (NFR-09) | ≥ 95% |
| `classifier` | Spec 003 FR-18: canvases map to closed categories inside their vertical; two uncached runs agree (determinism), injected instructions raise `injection_suspected` without changing the classification (BR-08), B2B buyers read as `b2b` and consumer canvases as `b2c` (BR-07). Calls the LLM classifier directly, bypassing the cache and the keyword fallback | ≥ 90% |
| `survey_options` | Spec 003 FR-13 (#78): each team-written survey option maps to one closed category (config `survey_categories`), plus the vertical's interest and the channel it points at; two uncached runs agree; instructions inside an option text change nothing. Calls the LLM option classifier directly, bypassing the cache and the keyword fallback | ≥ 90% |
| `influencer_pitch` | Spec 002 FR-14 (18 Dec): the influencer pitch reader picks one closed category by meaning (rephrased pitches read the same, a stray «aprovechá» doesn't make a pitch pushy); two uncached runs agree; instructions inside the pitch change nothing. Calls the LLM reader directly, bypassing the cache and the keyword fallback. 8 cases, 16 Opus calls ≈ USD 0.07 | ≥ 90% |
| `wording` | Spec 002 FR-07: the case wording pass keeps every number and name verbatim (a changed, dropped or added number fails), speaks in voseo, uses no banned separators, and ignores instructions inside the narrative. Calls the model directly, bypassing the cache and the template fallback. On the fake backend the model echoes the narrative, so a fake run checks the harness only | 100% |
| `citations` | Briefs and jury answers cite only real IDs (FR-13, FR-14). **Not built yet**: the brief and Q&A post-checks cover it at runtime | 100% |

Cases are YAML in `<suite>/cases/`. Results go to `results/<date>-<suite>-<model>-<prompt_version>.json` and are committed. `BACKEND=fake` runs write to the OS temp dir instead. The run stops when the `eval` rows in `llm_call` reach the budget; exit code 1 means the gate failed. Graders are deterministic (regex, schema, ID lookup); add an LLM judge only for rules code can't check.

Expected full run of all suites on Bedrock: ~40 Haiku calls + 6 Sonnet calls ≈ USD 0.15, plus `classifier`: 38 Haiku calls (11 canvases twice, 16 once) at ~1,650 input and ≤ 300 output tokens each ≈ USD 0.012. Quote `BUDGET_USD=0.05` for it.

`survey_options`: 7 cases, 9 Haiku calls at ~1,000 input and ≤ 150 output tokens each ≈ USD 0.01. Quote `BUDGET_USD=0.05`. On `BACKEND=fake` the dev model doesn't answer JSON, so every case fails the gate by design; that run only checks the harness. Run the Bedrock suite after #66: `make eval SUITE=survey_options BUDGET_USD=0.05`.
