# Checkpoint lifecycle and event night

Spec: [001 requirements BR-04, BR-05, OQ-01–04](../specs/001-gtm-lab-agent/requirements.md) · [ADR-0004](../adr/0004-human-jury-rules-checkpoints.md)

**What it shows:** the agent's assessment is a side branch the team never sees. Only a juror's ruling changes what the team sees, and "needs work" loops back to a resubmission.

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Open: opens_at
  Open --> Submitted: team submits (chat or form)
  Open --> Submitted_late: after due_at (flag late, still accepted)
  Submitted_late --> Submitted
  Submitted --> Assessed: assessor (Sonnet 5.5), advisory, hidden from team
  Submitted --> Ruled: juror rules directly (LLM down)
  Assessed --> Ruled: juror rules, with assessment alongside
  state Ruled {
    direction LR
    [*] --> Approved
    [*] --> Needs_work
    [*] --> Rejected
  }
  Ruled --> Open: needs work → resubmit
  Ruled --> [*]: by 05:45
```

**When it happens:** each checkpoint closes with a launch. Jurors rule as submissions arrive and must finish by 05:45, before the pitches.

```mermaid
gantt
  title Event night, 18→19 Dec (6 teams)
  dateFormat YYYY-MM-DD HH:mm
  axisFormat %H:%M
  todayMarker off
  section Run of show
  Ideation, form 1, surveys      :a1, 2026-12-18 20:00, 150m
  Dinner + mentors, launch 2     :a2, 2026-12-18 22:30, 180m
  Pivot, launch 3                :a3, 2026-12-19 01:30, 180m
  Pitch prep                     :a4, 2026-12-19 04:30, 90m
  Pitches (6 × 7 min)            :a5, 2026-12-19 06:00, 45m
  section Checkpoints due
  CP1 ICP + beachhead            :milestone, c1, 2026-12-18 22:30, 0m
  CP2 surveys + learnings        :milestone, c2, 2026-12-19 01:30, 0m
  CP3 pivot + unit economics     :milestone, c3, 2026-12-19 04:30, 0m
  section Jury
  Live rulings                   :j1, 2026-12-18 22:30, 435m
  Rulings deadline               :milestone, j2, 2026-12-19 05:45, 0m
```
