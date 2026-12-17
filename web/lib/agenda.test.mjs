import assert from "node:assert/strict";
import { test } from "node:test";
import { agenda, kindOf } from "./agenda.ts";

const item = (id, kind, from, to) => ({
  id,
  kind,
  title_es: id,
  starts_at: from,
  ends_at: to ?? null,
  checkpoint_id: null,
  launch_no: null,
});
const schedule = {
  items: [
    item("b", "launch_close", "2026-12-18T22:30:00-03:00"),
    item("a", "stage", "2026-12-18T20:00:00-03:00", "2026-12-18T22:30:00-03:00"),
    item("cena", "event", "2026-12-18T23:00:00-03:00", "2026-12-19T00:00:00-03:00"),
    item("d", "event", "2026-12-19T03:30:00-03:00", "2026-12-19T03:45:00-03:00"),
  ],
};
const at = (s) => Date.parse(s);
const states = (s) => agenda(schedule, at(s)).map((r) => `${r.item.id}:${r.state}`).join(" ");

test("before the start the first item is next", () => {
  assert.equal(states("2026-12-18T19:00:00-03:00"), "a:next b:later cena:later d:later");
});

test("mid-night: past done, running now, then one next", () => {
  assert.equal(states("2026-12-18T23:10:00-03:00"), "a:done b:done cena:now d:next");
});

test("a delivery is done at its time and the stage ends at its end", () => {
  assert.equal(states("2026-12-18T22:30:00-03:00"), "a:done b:done cena:next d:later");
});

test("after the last item everything is done", () => {
  assert.equal(states("2026-12-19T09:00:00-03:00"), "a:done b:done cena:done d:done");
});

test("kinds use the four names of the agenda", () => {
  assert.equal(kindOf(item("x", "stage", "")), "Etapa");
  assert.equal(kindOf(item("x", "checkpoint", "")), "Entrega");
  assert.equal(kindOf(item("cena", "event", "")), "Comida");
  assert.equal(kindOf(item("x", "event", "")), "Momento");
});
