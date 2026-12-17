import assert from "node:assert/strict";
import { test } from "node:test";
import { agenda, kindOf, night, summary, tierOf } from "./agenda.ts";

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

const full = {
  items: [
    item("apertura", "stage", "2026-12-18T20:00:00-03:00", "2026-12-18T20:30:00-03:00"),
    item("ideacion", "stage", "2026-12-18T20:30:00-03:00", "2026-12-18T22:30:00-03:00"),
    item("cierre-l1", "launch_close", "2026-12-18T22:30:00-03:00"),
    item("cp1", "checkpoint", "2026-12-18T22:30:00-03:00"),
    item("cena", "event", "2026-12-18T23:00:00-03:00", "2026-12-19T00:00:00-03:00"),
    item("iteracion", "stage", "2026-12-19T00:00:00-03:00", "2026-12-19T01:30:00-03:00"),
    item("consultor", "event", "2026-12-19T00:00:00-03:00", "2026-12-19T04:30:00-03:00"),
    item("pitches", "pitch", "2026-12-19T06:00:00-03:00", "2026-12-19T07:30:00-03:00"),
    item("slide-sorpresa", "event", "2026-12-19T06:00:00-03:00", "2026-12-19T06:10:00-03:00"),
    item("premiacion", "event", "2026-12-19T07:30:00-03:00", "2026-12-19T08:00:00-03:00"),
  ],
};

test("tiers: hitos, momentos and logística", () => {
  const t = Object.fromEntries(full.items.map((i) => [i.id, tierOf(i)]));
  assert.deepEqual(t, { apertura: 2, ideacion: 2, "cierre-l1": 1, cp1: 2, cena: 3, iteracion: 2, consultor: 2, pitches: 1, "slide-sorpresa": 2, premiacion: 1 });
});

test("night: deliveries close the stage that ends then, the rest join the latest stage", () => {
  const n = night(full, at("2026-12-19T00:30:00-03:00"));
  const ids = Object.fromEntries(n.sections.map((s) => [s.head.item.id, s.rows.map((r) => r.item.id)]));
  assert.deepEqual(ids, {
    apertura: [],
    ideacion: ["cierre-l1", "cp1", "cena"],
    iteracion: ["consultor"],
    pitches: ["slide-sorpresa", "premiacion"],
  });
});

test("night: the now marker sits above the first entry that has not started", () => {
  assert.equal(night(full, at("2026-12-18T19:00:00-03:00")).markerBefore, "sec:apertura");
  assert.equal(night(full, at("2026-12-18T22:00:00-03:00")).markerBefore, "cierre-l1");
  assert.equal(night(full, at("2026-12-19T00:30:00-03:00")).markerBefore, "sec:pitches");
  assert.equal(night(full, at("2026-12-19T09:00:00-03:00")).markerBefore, null);
});

test("summary: phase, current stage and the next two hitos or momentos", () => {
  const s = summary(full, at("2026-12-18T22:00:00-03:00"));
  assert.equal(s.phase, "live");
  assert.equal(s.current.item.id, "ideacion");
  assert.deepEqual(s.next.map((r) => r.item.id), ["cierre-l1", "cp1"]);
  assert.equal(s.logistics, null);
  assert.equal(summary(full, at("2026-12-18T19:00:00-03:00")).phase, "before");
  assert.equal(summary(full, at("2026-12-19T09:00:00-03:00")).phase, "after");
});

test("summary: logistics only when it is the very next thing", () => {
  const s = summary(full, at("2026-12-18T22:40:00-03:00"));
  assert.equal(s.logistics.item.id, "cena");
  assert.deepEqual(s.next.map((r) => r.item.id), ["iteracion", "consultor"]);
});
