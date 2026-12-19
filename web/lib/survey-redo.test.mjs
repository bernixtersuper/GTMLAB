import assert from "node:assert/strict";
import { test } from "node:test";
import { hasTwinBug, isReplaced, needsRedo, redoBody } from "./survey-redo.ts";

const opt = (text, category = "past_behaviour", interest = null, channel = null) => ({ text, category, interest, channel });
const lunch = {
  id: 1,
  legacy: false,
  wording: "¿Qué almorzás?",
  answer_mode: "multiple",
  options: [opt("Llevo de casa"), opt("Pido delivery"), opt("No trabajo", "no_need")],
};

test("a survey with twin options stored before the fix needs a redo", () => {
  assert.equal(hasTwinBug(lunch), true);
  assert.equal(needsRedo(lunch, [lunch]), true);
});

test("results after the fix, legacy surveys and distinct options don't", () => {
  assert.equal(hasTwinBug({ ...lunch, twin_rates: [0.5, 0.6, null] }), false);
  assert.equal(hasTwinBug({ ...lunch, legacy: true }), false);
  const distinct = { ...lunch, options: [opt("A", "past_behaviour", "idiomas"), opt("B", "past_behaviour", "lectura")] };
  assert.equal(hasTwinBug(distinct), false);
});

test("once recalculated, the old one is replaced and the button goes away", () => {
  const redo = { ...lunch, id: 7, twin_rates: [0.5, 0.6, null] };
  assert.equal(isReplaced(lunch, [lunch, redo]), true);
  assert.equal(needsRedo(lunch, [lunch, redo]), false);
  assert.equal(isReplaced(redo, [lunch, redo]), false);
  const otherWording = { ...redo, wording: "¿Qué comés?" };
  assert.equal(needsRedo(lunch, [lunch, otherWording]), true);
});

test("the redo sends the same survey again", () => {
  assert.deepEqual(redoBody(lunch), { wording: "¿Qué almorzás?", answer_mode: "multiple", options: ["Llevo de casa", "Pido delivery", "No trabajo"] });
});
