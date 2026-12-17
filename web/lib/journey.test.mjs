// Run with `npm test` (node --test; Node strips the TypeScript types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { stepNumeral } from "./journey.ts";

test("stepNumeral pads to two digits and never adds more", () => {
  assert.equal(stepNumeral(1), "01");
  assert.equal(stepNumeral(4), "04");
  assert.equal(stepNumeral(10), "10");
});
