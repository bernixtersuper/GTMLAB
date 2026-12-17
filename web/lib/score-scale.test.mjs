import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { isFilled, keyScore, weightedTotal } from "./score-scale.ts";

const fixture = JSON.parse(readFileSync(new URL("../../config/rubric-total-cases.json", import.meta.url), "utf8"));

for (const c of fixture.cases) {
  test(`sheet total matches the server total: ${c.name}`, () => {
    const rubric = { criteria: Object.keys(c.weights).map((id) => ({ id })), weights: c.weights };
    const sheet = Object.fromEntries(Object.entries(c.scores).map(([id, score]) => [id, { score, note: null, at: "" }]));
    const { total, max } = weightedTotal(rubric, sheet);
    assert.equal(total, c.total);
    assert.equal(max, 5 * Object.values(c.weights).reduce((a, b) => a + b, 0));
  });
}

test("total counts only scored criteria while the sheet is incomplete", () => {
  const rubric = { criteria: [{ id: "a" }, { id: "b" }], weights: { a: 1, b: 2 } };
  assert.deepEqual(weightedTotal(rubric, { b: { score: 3 } }), { total: 6, max: 15 });
  assert.deepEqual(weightedTotal(rubric, undefined), { total: 0, max: 15 });
});

test("isFilled covers every step up to and including the shown score", () => {
  assert.deepEqual([1, 2, 3, 4, 5].map((n) => isFilled(n, 4)), [true, true, true, true, false]);
  assert.deepEqual([1, 2, 3, 4, 5].map((n) => isFilled(n, null)), [false, false, false, false, false]);
});

test("keyScore moves by one, clamps, and ignores other keys", () => {
  assert.equal(keyScore("ArrowRight", 4), 5);
  assert.equal(keyScore("ArrowRight", 5), 5);
  assert.equal(keyScore("ArrowLeft", 1), 1);
  assert.equal(keyScore("ArrowLeft", 3), 2);
  assert.equal(keyScore("ArrowRight", null), 1);
  assert.equal(keyScore("Home", 3), 1);
  assert.equal(keyScore("End", 3), 5);
  assert.equal(keyScore("a", 3), null);
});
