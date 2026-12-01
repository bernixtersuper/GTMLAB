# Checkpoint lifecycle and event night

Spec: [001 requirements BR-04, BR-05, OQ-01–04](../specs/001-gtm-lab-agent/requirements.md) · [ADR-0004](../adr/0004-human-jury-rules-checkpoints.md)

**What it shows:** the agent's assessment is a side branch the team never sees. Only a juror's ruling changes what the team sees, and "needs work" loops back to a resubmission.

![Checkpoint lifecycle](img/04-checkpoint-lifecycle.png)

Source: [`src/04-checkpoint-lifecycle.html`](src/04-checkpoint-lifecycle.html)

**When it happens:** each checkpoint closes with a launch. Jurors rule as submissions arrive and must finish by 05:45, before the pitches.

![Event night and checkpoint deadlines](img/05-event-night.png)

Source: [`src/05-event-night.html`](src/05-event-night.html)
