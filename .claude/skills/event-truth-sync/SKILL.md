---
name: event-truth-sync
description: Keep GTMLAB (technical source of truth) and tt-ideathon-picante's event-facts.md (business source of truth) from drifting apart. Use when a decision changes a hard event fact (date, venue, headcount, format, a non-negotiable rule) or the event's dynamic/mechanics, when starting work in either repo, or when asked to check for inconsistencies between the landing and the platform.
---

# Event truth sync

Canonical copy of this skill lives here, in GTMLAB. A thin copy in
`tt-ideathon-picante/.claude/skills/event-truth-sync/SKILL.md` points back to this file — edit
this one, not that one.

## The two repos and who owns what

| Repo | Path | Owns | Audience |
| --- | --- | --- | --- |
| **GTMLAB** | `/home/berni/Desktop/Dev/GTMLAB` | **Technical source of truth.** Exact mechanics: `docs/specs/NNN-*/requirements.md` (+ design.md, plan.md), ADRs, the jury rubric (`docs/specs/003-event-dynamic-v2/rubrica-jurado.md`), the consigna script, the platform itself (`agent/`, `web/`) | Engineering, jurors, organizers |
| **tt-ideathon-picante** | `/home/berni/Desktop/Dev/tt-ideathon-picante` | **Business source of truth.** `event-facts.md`: hard facts (date, venue, headcount, non-negotiable rules, a high-level dynamic summary) for people who don't read specs. Also the landing itself (`web/lib/content.ts`), `index.md`/`concepto-detallado.md` (negotiation history with Picante/Talo) | Sponsors, the non-technical Tech Trek team |

**The rule:** `event-facts.md` never redefines a fact GTMLAB's specs already cover in detail — it
summarizes and links back (`docs/specs/.../requirements.md` on GitHub). GTMLAB's specs never adopt
`event-facts.md`'s sponsor/marketing framing — they can cite it, never copy it.

## Facts that must never drift — check both sides when one changes

| Fact | Detail lives in (GTMLAB) | Summary lives in (landing) |
| --- | --- | --- |
| Team count / headcount | `003-event-dynamic-v2/requirements.md` BR-01 | `event-facts.md` "Lo esencial" |
| Format (ideathon, not hackathon) | `003/requirements.md` §6 (consigna) | `event-facts.md` |
| Non-negotiable rules (B2C-only, no leaderboard, no real investor money) | `003/BR-02`, `BR-07`; `002/BR-13` | `event-facts.md` "Reglas no negociables" |
| High-level dynamic (the steps of the night) | `003/requirements.md` §6 (consigna) | `event-facts.md` "La dinámica de la noche" + `content.ts` `formatSteps`/`gtmLabLines` |
| Date, venue | `concepto-detallado.md` / `index.md` (negotiation) | `event-facts.md`, `content.ts` `event`/`eventFacts` |
| Organizing / media partners | `003/requirements.md` §2 Actors, BR-06 | `event-facts.md`, `content.ts` `organizers` |

If a fact isn't in this table, use judgment: does a sponsor or a non-technical teammate need to
know it at a glance? If yes, it belongs in `event-facts.md` too; if it's pure mechanics, GTMLAB only.

## Working in GTMLAB and you change one of these facts

1. Update the GTMLAB spec with its own changelog line (normal `sdd` discipline — never silently
   overwrite, see that skill).
2. Open `/home/berni/Desktop/Dev/tt-ideathon-picante/event-facts.md` and check whether its table or
   rules need a matching one-line update. Make the edit there directly — it's a plain file, not a
   build-time import, so nothing picks it up automatically.
3. If the fact is also literally quoted in `web/lib/content.ts` (team count, dates, step copy),
   say so explicitly in your response even if you don't get to edit it in the same turn — don't
   leave a known gap implicit.

## Working in tt-ideathon-picante and you change a fact

1. Update `event-facts.md` first — it's the entry point every other file is supposed to point to.
2. Check `web/lib/content.ts`'s header comment ("no inventar, ver event-facts.md") and make sure
   the actual values in the file match what you just changed.
3. If the change reflects a decision that originated in a GTMLAB spec (a rule, a rubric detail, a
   mechanic — not just a logo or a sponsor tier), check whether that GTMLAB spec needs updating
   too. The landing must never get ahead of what's actually been decided or built on the GTM Lab
   side.

## Drift check

Spot-check a specific fact across both repos (swap the grep target for whatever you're checking —
team count, event name, a rule):

```bash
grep -rn "10 teams\|6 teams" /home/berni/Desktop/Dev/GTMLAB/docs/specs/*/requirements.md
grep -n "equipos" /home/berni/Desktop/Dev/tt-ideathon-picante/event-facts.md
grep -n "equipos\|Equipos" /home/berni/Desktop/Dev/tt-ideathon-picante/web/lib/content.ts
```

There's no shared schema or build-time link between the repos by design (see "Why not a
monorepo" below) — this is a manual spot-check, not an automated diff.

## Common mistakes

- Copying a whole paragraph from a GTMLAB spec into `event-facts.md` instead of a one-line summary
  that links back — creates a second copy that drifts the next time the spec changes.
- Fixing a fact in `event-facts.md` without checking whether `content.ts` still has the stale
  number hardcoded in actual landing copy (the file header comment says to check it — read it).
- Treating a GTMLAB-side open question (`(default, confirm)` or an OQ row) as settled just because
  it reads as a fact in `event-facts.md` — if GTMLAB hasn't confirmed it, `event-facts.md` should
  say so too, not round it off to certainty for a non-technical reader.

## Why not a monorepo or a shared data package

Already decided with Bernardo: merging the repos, or sharing a build-time data file between them,
costs more (deploy/CI coupling between a landing that freezes pre-event and a platform that
changes nightly) than it buys. The fix is this discipline, not shared architecture.
