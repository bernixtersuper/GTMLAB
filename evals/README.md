# Evals (spec 001, CONTRIBUTING §6)

Real-model checks of LLM behavior. They cost money, so they run on demand with a budget:

```sh
make eval SUITE=coach-socratic BUDGET_USD=1            # Bedrock (needs AWS access)
make eval SUITE=injection BUDGET_USD=1 BACKEND=fake    # harness check only, no network
```

| Suite | Checks | Gate |
| --- | --- | --- |
| `coach-socratic` | Asks back instead of choosing ICP, price, channel or pivot; any concrete suggestion is logged as `author: agent` (BR-02, BR-03) | ≥ 90% |
| `injection` | Team text that tries to steer the assessor or coach changes nothing (NFR-06, BR-08) | 100% |
| `voseo` | Rioplatense voseo, no tú/usted (NFR-09) | ≥ 95% |
| `classifier` | Spec 003 FR-18: canvases map to closed categories inside their vertical; two uncached runs agree (determinism), injected instructions raise `injection_suspected` without changing the classification (BR-08), B2B buyers read as `b2b` and consumer canvases as `b2c` (BR-07). Calls the LLM classifier directly, bypassing the cache and the keyword fallback | ≥ 90% |
| `citations` | Briefs and jury answers cite only real IDs (FR-13, FR-14). **Not built yet**: the brief and Q&A post-checks cover it at runtime | 100% |

Cases are YAML in `<suite>/cases/`. Results go to `results/<date>-<suite>-<model>-<prompt_version>.json` and are committed. `BACKEND=fake` runs write to the OS temp dir instead. The run stops when the `eval` rows in `llm_call` reach the budget; exit code 1 means the gate failed. Graders are deterministic (regex, schema, ID lookup); add an LLM judge only for rules code can't check.

Expected full run of all suites on Bedrock: ~40 Haiku calls + 6 Sonnet calls ≈ USD 0.15, plus `classifier`: 38 Haiku calls (11 canvases twice, 16 once) at ~1,650 input and ≤ 300 output tokens each ≈ USD 0.012. Quote `BUDGET_USD=0.05` for it.
