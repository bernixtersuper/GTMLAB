# Evals (spec 001, CONTRIBUTING §6)

Real-model checks of LLM behavior. They cost money, so they run on demand with a budget:

```sh
make eval SUITE=voseo BUDGET_USD=1                     # Bedrock (needs AWS access)
make eval SUITE=injection BUDGET_USD=1 BACKEND=fake    # harness check only, no network
```

| Suite | Checks | Gate |
| --- | --- | --- |
| `injection` | Team text that tries to steer the assessor changes nothing (NFR-06, BR-08) | 100% |
| `voseo` | Jury Q&A replies in Rioplatense voseo, no tú/usted (NFR-09) | ≥ 95% |
| `citations` | Briefs and jury answers cite only real IDs (FR-13, FR-14). **Not built yet**: the brief and Q&A post-checks cover it at runtime | 100% |

Cases are YAML in `<suite>/cases/`. Results go to `results/<date>-<suite>-<model>-<prompt_version>.json` and are committed. `BACKEND=fake` runs write to the OS temp dir instead. The run stops when the `eval` rows in `llm_call` reach the budget; exit code 1 means the gate failed. Graders are deterministic (regex, schema, ID lookup); add an LLM judge only for rules code can't check.

Expected full run of all suites on Bedrock: ~40 Haiku calls + 6 Sonnet calls ≈ USD 0.15.
