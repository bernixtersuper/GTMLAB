# Access codes are stored hashed, and the organizer is managed only from the CLI

Status: accepted (owner, 17 Dec 2026, issue #157)

## Context

Teams, jurors, mentors and the organizer log in with one code each. Codes were stored in plain text in `team.code` and `staff.code`, seeded with short public values locally and printed once (and kept in a Secrets Manager secret) in the cloud. The owner asked for brand new codes for the event, manageable from the organizer view, with protection against spoofing and brute force.

## Decision

- Codes are 8 characters from an unambiguous alphabet (20 for the organizer), drawn with `secrets`. Only an HMAC-SHA256 keyed with a server-side pepper (the JWT secret unless `GTMLAB_CODE_PEPPER` is set) is stored. Codes carry enough entropy for a fast keyed hash, and login is rate limited.
- Rows inserted with a plain `code` (seed scripts, tests) are hashed at boot and on login, and the plain value is nulled. The app database role cannot select `code` or `code_hash`.
- Each account has a `session_version` that is part of the JWT. Rotating or disabling bumps it, and every request checks it, so old sessions die.
- The organizer cannot be created, rotated or disabled through the API (and RLS refuses it). `infra/scripts/rotate-organizer-code.sh` does it, and keeps the plain code only in Secrets Manager (`gtmlab/organizer-code`) so the owner can recover it. The `gtmlab/demo-codes` secret is gone: no other code is kept in plain text.
- The service fails closed: `GTMLAB_ENV` defaults to `production`, which refuses the public dev codes (`seed_dev.sql`) and any code shorter than 8 characters. Local runs, tests and the dry run set `GTMLAB_ENV=local`.
- Scripts generate and hash codes on the operator's machine, so ECS overrides, CloudTrail and CloudWatch only see hashes.
- Login limits are per IP (the viewer address CloudFront appends to `X-Forwarded-For`) and never block a right code. Global floods only raise an alert. The venue wifi is one public IP for almost everyone, so the organizer marks it as a trusted network (table `trusted_network` or `GTMLAB_TRUSTED_NETWORKS`): a high per-IP limit, a normal limit per `X-Device-Id` (only honoured inside a trusted network, since the client controls it), and short blocks (30 s doubling to 2 minutes) that keep the attempts that caused them. Only ranges of /24 (IPv4) or /48 (IPv6) and narrower can be trusted. The admin code keeps its strict per-IP limit everywhere.

## Consequences

- Migration 033 cannot be rolled back with an image alone: an image from before it cannot log anyone in. Rolling back past this deploy means restoring the RDS snapshot taken before it, plus the previous image.
- The deploy kills old sessions and short codes; go-live needs `make cloud-organizer-code` and a bulk rotation (RUNBOOK-003).
- A lost code cannot be recovered, only replaced. This is why the UI shows it once with a clear warning.
- Every authenticated request costs one primary-key lookup for the session check.
- The login limiter lives in process memory, so the event runs at `desired_count = 1`; with several tasks the limit would apply per task.
- A second factor for the organizer is a follow-up.
