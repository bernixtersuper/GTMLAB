# GTM Lab

A go-to-market simulator for an overnight ideathon. Teams launch B2C ideas into a synthetic Argentine market, a coaching agent helps them reason about the results, and a jury evaluates their process.

## People

**Team**:
A group of about three students competing together, identified by a single team code. The unit that owns a **Form**, **Launches** and a **Decision log**.
_Avoid_: Group, startup, user

**Juror**:
A person from the jury who rules on **Checkpoint submissions** and evaluates teams at the pitch.
_Avoid_: Judge, evaluator

**Organizer**:
Tech Trek staff who configure **Checkpoints** and the **Knowledge base** and monitor teams.
_Avoid_: Admin, coordinator

**Mentor**:
A person who advises teams during the night. Has no ruling power.

## Simulator

**Market**:
The fixed synthetic population of about 10,000 **Personas** generated before the event.

**Persona**:
One synthetic consumer in the **Market**, with demographics, interests and an adopter type.
_Avoid_: Agent (reserved for the coaching **Agent**), user, customer

**Form**:
The team's structured description of its idea: problem, ICP, price, channels, beachhead.
_Avoid_: Ficha (in English docs), pitch sheet, submission

**Launch**:
One run of a **Form** with a channel budget through the **Engine**. Each team gets three.
_Avoid_: Run, campaign, simulation

**Engine**:
The deterministic code that turns a **Form** plus a channel budget into reach, purchases and referrals.
_Avoid_: Model, AI, simulator (for this specific component)

**Traction sheet**:
The **Engine**'s report for a **Launch**: reach, buyers, CAC, per-channel results and main reasons.
_Avoid_: Results, dashboard, hoja (in English docs)

**Survey**:
A question a team sends to a sample of **Personas**, with answers derived from persona attributes.

## Process

**Agent**:
The conversational coach that teams and jurors talk to. It calls the **Engine** but never decides outcomes.
_Avoid_: Bot, assistant, mentor

**Decision**:
A team's choice of direction (ICP, channel, price, pivot, dropped hypothesis) recorded with alternatives, rationale and evidence.
_Avoid_: Note, event, action

**Decision log**:
A team's append-only sequence of **Decisions**. A correction is a new **Decision** that supersedes an earlier one.
_Avoid_: History, journal, transcript

**Checkpoint**:
A task with deliverables and a deadline tied to a **Launch** close in the run of show.
_Avoid_: Milestone, sub-entrega (in English docs), task

**Checkpoint submission**:
A team's deliverables for one **Checkpoint**, timestamped and linked to evidence.

**Assessment**:
The **Agent**'s advisory reading of a **Checkpoint submission**. Never a ruling.
_Avoid_: Grade, score, evaluation

**Ruling**:
A **Juror**'s verdict on a **Checkpoint submission**: approved, needs work or rejected.
_Avoid_: Grade, approval

**Timeline**:
The jury's chronological view of a team's **Decisions**, **Launches**, **Surveys** and **Checkpoint submissions**.

**Team brief**:
An **Agent**-generated summary of a team's process for the jury, where every claim links to evidence.
_Avoid_: Report, summary (alone)

**Knowledge base**:
Organizer-authored files (rules, rubric, frameworks, **Checkpoint** definitions) the **Agent** cites.
_Avoid_: KB (in prose), docs, context
