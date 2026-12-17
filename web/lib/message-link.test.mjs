import assert from "node:assert/strict";
import { test } from "node:test";
import { messageLink } from "./message-link.ts";

const label = (l) => messageLink(l)?.label;

test("no link, no action", () => {
  assert.equal(messageLink(null), null);
  assert.equal(messageLink(""), null);
});

test("section links say where they go", () => {
  assert.equal(label("/equipo/lanzar"), "Ir a Lanzar →");
  assert.equal(label("/equipo/lab"), "Ir a Lab →");
  assert.equal(label("/equipo/casos"), "Ir a Casos →");
  assert.equal(label("/equipo/demo"), "Ir a Pitch →");
  assert.equal(label("/equipo/logros"), "Ir a Logros →");
  assert.equal(label("/equipo/metricas"), "Ir a Mercado →");
});

test("a case link opens the cases page with a specific label", () => {
  const l = messageLink("case:0b6f1c2e-1111-4222-8333-444455556666");
  assert.deepEqual(l, { href: "/equipo/casos", label: "Ver el caso →" });
});

test("survey results link", () => {
  assert.equal(label("/equipo/encuestas?tab=resultados"), "Ver resultados de encuestas →");
  assert.equal(label("/equipo/encuestas"), "Ir a Validar →");
});

test("unknown links fall back to Abrir", () => {
  assert.equal(label("/equipo/zzz"), "Abrir →");
  assert.equal(label("https://example.com"), "Abrir →");
});
