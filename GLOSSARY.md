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

**Archetype** (UI: _arquetipo_):
One of the 4 to 6 fixed, named groups of personas of a vertical, assigned by rules over zone, age, NSE, interests and budget. Every persona belongs to exactly one, so survey percentages by archetype are comparable across teams. _Avoid_: segment, cluster.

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

**Zone**:
A fixed area of Argentina (CABA, GBA Norte, Córdoba…) that **Personas** live in and a **Form** can target. Expanding means adding zones.
_Avoid_: Region, market (alone), country

**Form version**:
One saved state of a team's **Form**. A product change creates a new version. Each **Launch** records the version it ran with.
_Avoid_: Revision, iteration

**Profile interview**:
A closed question a team asks a persona profile, answered from persona attributes and only worded by the LLM. Like a **Survey**, never free chat.
_Avoid_: Chat, conversation

**Influencer**:
A fictional creator with a niche and follower count. Price and reach come from a fixed formula. Teams approach them with a closed set of offers.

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

**Case**:
A realistic startup problem handed to a team during the night, from a template with a deterministic trigger or published live by a **Juror** or **Organizer**. Required or optional, with a deadline.
_Avoid_: Challenge, scenario, event, problem (alone)

**Case resolution**:
A team's answer to a **Case**: diagnosis, evidence, options considered, chosen action, and any product change. It writes **Decisions** and may create a **Form version**.
_Avoid_: Answer, solution

**Workspace**:
The team's own startup page (the "Demo" tab): name, pitch, description, deck, landing link, and cards from the current **Form**.
_Avoid_: Profile, demo (in English docs)

**Cash ledger**:
A team's append-only record of money in and out (launch budgets, deals, revenue). Every team starts with the same balance.
_Avoid_: Wallet, credits, budget (alone)

**Hypothesis**:
A risky assumption on the team's board, marked open, validated or invalidated with linked evidence.
_Avoid_: Assumption (in the UI), guess

**Retro**:
A team's three-field reflection after a **Launch**: expected, happened, what changes.
_Avoid_: Post-mortem, review


**Lab progression**:
How complete a team's own startup is in the Lab tab: which blueprint slots (problem, ICP, value proposition, price, channels, zones) are filled and which areas are unlocked. Never a score and never compared between teams.
_Avoid_: Score, points, level, XP

**Event schedule**:
The night's ordered list of stages, **Checkpoints**, launch closes and mini events (dinner, mentor round, pitches), on the real clock. Organizers can change it live; every deadline follows it.
_Avoid_: Agenda, run of show (once it lives in the app), virtual time

**Staff message**:
A one-way notice from an **Organizer**, **Mentor** or **Juror** to all or chosen **Teams**, marked info or urgent.
_Avoid_: Chat, alert (alone), notification (for the stored message)

## Team app

**Hub**:
The team's home screen at `/equipo`: one tile per step of the main quest plus a row of optional missions, each with its status (locked, current, done). Replaces the old row of tabs (spec 005).
_Avoid_: Dashboard, menu

**Side quest** (UI: _misión opcional_):
An optional activity that is always open and sits outside the sequence: Social, Alianzas, Logros and Decisiones in the hub. Others (consultor, slide sorpresa, diario de la noche, fuck-up night) are run by staff and have no team page.
_Avoid_: Extra, bonus

**Main quest**:
The required path of steps: Reglas, Lab, Validar, Lanzar y mercado, Casos, Caja, Pitch. A step unlocks when the previous one is done.

**Round** (UI: _ronda_):
One of the up to three launch windows. Once the second opens, the recurring steps (Lab, Validar, Lanzar y mercado, Casos) show "Ronda n/3", because teams go back to them between launches.
_Avoid_: Iteration, sprint

**Rules read** (UI: _reglas leídas_):
The append-only, idempotent record that a team pressed "Ya leí las reglas". Lab stays locked until it exists. A team with later data counts as having read them.

**Staff unlock**:
An organizer's override that opens one step or all steps for a team, with a reason, written to the audit log. Locks guide navigation and never block saving.

**Galería** (gallery):
The page where every participant sees the pitches and social posts that teams published and reacts with six fixed SVG reactions. Closed to teams while they play; the organizer opens it. Reactions never feed scores.
_Avoid_: Showcase, feed
