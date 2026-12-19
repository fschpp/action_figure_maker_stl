import "./_es.mjs";
// Barra contextual del visor (web/modebar.js): lo que dice para cada modo y en cada idioma, sin DOM.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MODES, describeMode } from "../modebar.js";
import { useDicts } from "../i18n.js";

let n = 0;
const test = (name, fn) => { try { fn(); n++; console.log("  ✓ " + name); } catch (e) { console.error("  ✗ " + name + "\n    " + e.message); process.exitCode = 1; } };
const dicts = Object.fromEntries(["es", "en", "pt"].map((c) => [c, JSON.parse(readFileSync(new URL(`../i18n/${c}.json`, import.meta.url), "utf8"))]));

test("sin selección no hay barra", () => assert.equal(describeMode(null), null));
test("tres clics: título del modo, avance «Punto i de n» y ayuda", () => {
  useDicts(dicts, "es");
  assert.deepEqual(describeMode({ mode: "sym", n: 3, count: 0 }).progress, "Punto 1 de 3");
  const d = describeMode({ mode: "arm", n: 3, count: 2 });
  assert.equal(d.title, "Plano del brazo"); assert.equal(d.progress, "Punto 3 de 3"); assert.ok(d.canUndo); assert.match(d.help, /Retroceso/);
});
test("sin puntos marcados no se puede quitar ninguno", () => assert.equal(describeMode({ mode: "head", n: 3, count: 0 }).canUndo, false));
test("un solo clic (coronilla) no muestra «Punto 1 de 1»", () => {
  const d = describeMode({ mode: "crown", n: 1, count: 0 });
  assert.equal(d.progress, "Un clic sobre la figura"); assert.equal(d.title, "Coronilla");
});
test("un modo desconocido cae en un texto genérico, no en una clave", () => {
  const d = describeMode({ mode: "otro", n: 2, count: 0 });
  assert.equal(d.title, "Marcar puntos"); assert.doesNotMatch(d.help, /^js\./);
});
test("cada modo tiene título y ayuda en los tres idiomas", () => {
  for (const code of ["es", "en", "pt"]) {
    useDicts(dicts, code);
    for (const mode of Object.keys(MODES)) {
      const d = describeMode({ mode, n: 3, count: 1 });
      assert.doesNotMatch(d.title + d.help + d.progress, /js\.(modo|ayuda)/, `${code}/${mode}`);
    }
  }
});
test("en inglés y portugués cambia todo", () => {
  useDicts(dicts, "en"); assert.deepEqual(describeMode({ mode: "leg", n: 3, count: 1 }).title, "Leg plane"); assert.equal(describeMode({ mode: "leg", n: 3, count: 1 }).progress, "Point 2 of 3");
  useDicts(dicts, "pt"); assert.equal(describeMode({ mode: "leg", n: 3, count: 1 }).progress, "Ponto 2 de 3");
});
test("los modos de cuello y cintura paralelos al piso existen en los tres idiomas", () => {
  for (const [code, head, waist] of [["es", "Cuello paralelo al piso", "Cintura paralela al piso"], ["en", "Neck parallel to the floor", "Waist parallel to the floor"], ["pt", "Pescoço paralelo ao piso", "Cintura paralela ao piso"]]) {
    useDicts(dicts, code);
    assert.equal(describeMode({ mode: "floor_head", n: 1, count: 0 }).title, head); assert.equal(describeMode({ mode: "floor_waist", n: 1, count: 0 }).title, waist);
  }
});
console.log(`modebar_node: ${n} comprobaciones`);
