import "./_es.mjs";
// Pruebas de web/catalogar.js (sin navegador): node web/tests/catalogar_node.mjs
import assert from "node:assert/strict";
import { catalogProblem, defaultPlaces, figureName, needsNewVersion, placeLabel, summarize } from "../catalogar.js";

let n = 0;
const t = (name, fn) => { fn(); n++; console.log("  ✓ " + name); };
const opts = (over = {}) => ({ prefijo: "x", cabeza_reemplazo: null, lugares: [
  { lugar: "cabeza", disponible: true, nota: "", existentes: [] },
  { lugar: "torso", disponible: true, nota: "", existentes: ["torso-x-01@1"] },
  { lugar: "brazo", disponible: false, nota: "el proyecto no define un brazo", existentes: [] },
  { lugar: "pierna", disponible: true, nota: "", existentes: [] }], ...over });

t("las casillas llevan la nota y lo que ya está", () => {
  const o = opts();
  assert.equal(placeLabel(o.lugares[0]), "Cabeza");
  assert.equal(placeLabel(o.lugares[1]), "Torso  (ya está: torso-x-01@1)");
  assert.equal(placeLabel(o.lugares[2]), "Brazo — el proyecto no define un brazo");
});
t("viene marcado lo disponible que todavía no salió de esta figura", () => {
  assert.deepEqual(defaultPlaces(opts()), ["cabeza", "pierna"]);
});
t("con cabeza de reemplazo la cabeza se marca aunque ya esté", () => {
  const o = opts({ cabeza_reemplazo: "cabeza.stl" });
  o.lugares[0].existentes = ["cabeza-x-01@1"];
  assert.deepEqual(defaultPlaces(o), ["cabeza", "pierna"]);
  o.cabeza_reemplazo = null;
  assert.deepEqual(defaultPlaces(o), ["pierna"]);
});
t("elegir algo que ya está pide versión nueva", () => {
  assert.equal(needsNewVersion(opts(), ["cabeza", "pierna"]), false);
  assert.equal(needsNewVersion(opts(), ["cabeza", "torso"]), true);
  assert.equal(needsNewVersion(opts(), []), false);
});
t("el nombre sale del archivo sin carpeta ni .stl", () => {
  assert.equal(figureName("muneco.STL"), "muneco");
  assert.equal(figureName("C:\\mis figuras\\Sucre v2.stl"), "Sucre v2");
  assert.equal(figureName(null), "figura");
  assert.equal(figureName(".stl"), "figura");
});
t("dice por qué no se puede catalogar, en orden", () => {
  const ok = { hasStl: true, hasProject: true, hasCatalog: true, running: false };
  assert.equal(catalogProblem(ok), "");
  assert.equal(catalogProblem({ ...ok, running: true }), "hay una acción en curso");
  assert.equal(catalogProblem({ ...ok, hasStl: false }), "falta cargar el STL");
  assert.equal(catalogProblem({ ...ok, hasProject: false }), "falta cargar el proyecto");
  assert.equal(catalogProblem({ ...ok, hasCatalog: false }), "falta abrir un catálogo o crear uno nuevo");
});
t("el resumen lista las piezas y los avisos", () => {
  const s = summarize({ piezas: [{ ref: "brazo-x-01@1", tipo: "brazo" }], avisos: ["a"] });
  assert.deepEqual(s, { piezas: ["brazo-x-01@1 (brazo)"], avisos: ["a"] });
  assert.deepEqual(summarize({}), { piezas: [], avisos: [] });
});
console.log(`catalogar_node: ${n} pruebas ✓`);
