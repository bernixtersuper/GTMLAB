// Run with `npm test` (node --test; Node strips the TypeScript types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { journeyState, newlyUnlocked, revisitRound, stepNumeral } from "./journey.ts";

test("stepNumeral pads to two digits and never adds more", () => {
  assert.equal(stepNumeral(1), "01");
  assert.equal(stepNumeral(4), "04");
  assert.equal(stepNumeral(10), "10");
});

const step = (id, status) => ({ id, status, override: false, blocked_by: null, needs_es: "" });
const path = (...st) => ["rules", "lab", "validate"].map((id, i) => step(id, st[i]));

test("newlyUnlocked: nothing is new on the first load", () => {
  assert.deepEqual(newlyUnlocked(null, path("done", "current", "locked")), []);
});

test("newlyUnlocked: locked to current is an unlock", () => {
  const prev = journeyState(path("current", "locked", "locked"));
  assert.deepEqual(newlyUnlocked(prev, path("done", "current", "locked")), ["lab"]);
});

test("newlyUnlocked: unchanged, done and already-open steps do not count", () => {
  const prev = journeyState(path("done", "current", "locked"));
  assert.deepEqual(newlyUnlocked(prev, path("done", "current", "locked")), []);
  assert.deepEqual(newlyUnlocked(prev, path("done", "done", "current")), ["validate"]);
  // locked straight to done (data saved elsewhere) is not announced
  assert.deepEqual(newlyUnlocked(journeyState(path("done", "locked", "locked")), path("done", "done", "done")), []);
});

test("newlyUnlocked: a step missing from the stored state is not an unlock", () => {
  assert.deepEqual(newlyUnlocked({ rules: "done" }, path("done", "current", "locked")), []);
});

test("newlyUnlocked: several unlocks at once keep path order (override of all)", () => {
  const prev = journeyState(path("current", "locked", "locked"));
  assert.deepEqual(newlyUnlocked(prev, path("current", "current", "current")), ["lab", "validate"]);
});

test("revisitRound: only from the second launch with a window open", () => {
  const w = (next_launch_no, open) => ({ next_launch_no, open, max_launches: 3 });
  assert.equal(revisitRound(null), null);
  assert.equal(revisitRound(w(1, true)), null);
  assert.equal(revisitRound(w(2, false)), null);
  assert.equal(revisitRound(w(null, true)), null);
  assert.deepEqual(revisitRound(w(2, true)), { n: 2, of: 3 });
  assert.deepEqual(revisitRound(w(3, true)), { n: 3, of: 3 });
});
