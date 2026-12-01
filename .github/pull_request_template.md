<!-- Title must be a Conventional Commit: <type>(<scope>): <subject>  (it becomes the squash commit) -->

## What and why

## Spec

- Spec: `docs/specs/NNN-name/`
- Satisfies: FR-xx, NFR-yy
- Closes #

## How it was tested

- [ ] `make test` / `make lint` pass
- [ ] New tests named after the requirement they verify (`test_frNN_…`)

## Evals (required if prompts, tool descriptions or model/effort changed)

| Suite | Before | After | Gate |
| --- | --- | --- | --- |

## Cost impact (required if this adds an LLM call or an AWS resource)

Estimated USD through the event:

## Checklist

- [ ] Spec / ADR / GLOSSARY updated if a decision or term changed
- [ ] No secrets, `.env` or AWS keys committed
- [ ] `/code-review` run
