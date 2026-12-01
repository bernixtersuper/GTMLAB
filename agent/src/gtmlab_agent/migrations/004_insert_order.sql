-- Tie-breaker for "latest" when timestamps are equal (same second, or a fixed test/dry-run clock).
alter table submission add column seq bigint generated always as identity;
alter table ruling add column seq bigint generated always as identity;
