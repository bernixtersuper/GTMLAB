# The agent is a layer over a deterministic engine

The agent talks to teams and the jury, and calls the simulator (launch, survey, traction sheet) as tools. It never decides who buys, conversion or traction. LLM consumers are optimistic and low-variance (see `docs/propuesta-gtm-lab.md` § riesgos), and a team must get the same result for the same input. Satisfies BR-01, BR-07.

## Considered Options

- **Agent replaces the engine:** rejected, because the evidence in the proposal shows LLM purchase intent is biased and non-reproducible.
- **Agent separate from the engine:** rejected, because the agent couldn't explain a team's own traction data, which is most of its coaching value.
