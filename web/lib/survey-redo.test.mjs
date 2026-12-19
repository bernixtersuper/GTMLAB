import assert from "node:assert/strict";
import { test } from "node:test";
import { isRecalculable, isReplaced, needsRedo, redoBody } from "./survey-redo.ts";

const lunch = {
  id: 1,
  legacy: false,
  wording: "¿Qué almorzás?",
  answer_mode: "multiple",
  options: [{ text: "Llevo de casa" }, { text: "Pido delivery" }, { text: "No trabajo" }],
  recalculable: true,
};

test("a survey the server marks recalculable needs a redo", () => {
  assert.equal(isRecalculable(lunch), true);
  assert.equal(needsRedo(lunch, [lunch]), true);
});

test("current results and legacy surveys don't", () => {
  assert.equal(isRecalculable({ ...lunch, recalculable: false }), false);
  assert.equal(isRecalculable({ ...lunch, recalculable: undefined }), false);
  assert.equal(isRecalculable({ ...lunch, legacy: true }), false);
});

test("once recalculated, the old one is replaced and the button goes away", () => {
  const redo = { ...lunch, id: 7, recalculable: false };
  assert.equal(isReplaced(lunch, [lunch, redo]), true);
  assert.equal(needsRedo(lunch, [lunch, redo]), false);
  assert.equal(isReplaced(redo, [lunch, redo]), false);
  const otherWording = { ...redo, wording: "¿Qué comés?" };
  assert.equal(needsRedo(lunch, [lunch, otherWording]), true);
});

test("the redo sends the same survey again", () => {
  assert.deepEqual(redoBody(lunch), { wording: "¿Qué almorzás?", answer_mode: "multiple", options: ["Llevo de casa", "Pido delivery", "No trabajo"] });
});
