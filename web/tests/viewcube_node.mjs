import "./_es.mjs";
// Matemática del cubo de vista (web/viewcube.js): la cara que mira a la cámara es la de la vista, y cada cara se lee derecha.
import assert from "node:assert/strict";
import { FACES, faceTransforms, toCss } from "../viewcube.js";

let n = 0;
const test = (name, fn) => { try { fn(); n++; console.log("  ✓ " + name); } catch (e) { console.error("  ✗ " + name + "\n    " + e.message); process.exitCode = 1; } };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const close = (a, b) => a.every((x, i) => Math.abs(x - b[i]) < 1e-9);
// Ejes de la cámara [derecha, arriba, atrás] para cada vista del visor (cámara en c + dir·k, mirando al centro, Z arriba).
const VIEWS = {
  front: [1, 0, 0, 0, 0, 1, 0, -1, 0], back: [-1, 0, 0, 0, 0, 1, 0, 1, 0],
  right: [0, 1, 0, 0, 0, 1, 1, 0, 0], left: [0, -1, 0, 0, 0, 1, -1, 0, 0],
  top: [1, 0, 0, 0, 1, 0, 0, 0, 1], bottom: [1, 0, 0, 0, -1, 0, 0, 0, -1],
};
const mat = (s) => s.match(/matrix3d\((.*)\)/)[1].split(",").map(Number);

test("cada cara cumple n = d × r (se lee derecha vista desde afuera)", () => {
  for (const f of FACES) assert.ok(close(cross(f.d, f.r), f.n), f.name);
});
test("en cada vista, la cara de esa vista es la única de frente y su normal apunta a quien mira", () => {
  for (const [vista, basis] of Object.entries(VIEWS)) {
    const t = faceTransforms(basis, 56);
    assert.deepEqual(t.filter((x) => x.facing).map((x) => x.name), [vista], vista);
    const m = mat(t.find((x) => x.name === vista).matrix);
    assert.deepEqual(m.slice(8, 11), [0, 0, 1].map((x) => x), vista + ": la normal es +z de CSS (hacia quien mira)");
    assert.equal(m[14], 28, vista + ": la cara está a medio lado hacia quien mira");
  }
});
test("vista de frente: derecha = +x de CSS, abajo = +y de CSS (la cara no sale espejada ni cabeza abajo)", () => {
  const m = mat(faceTransforms(VIEWS.front, 56).find((x) => x.name === "front").matrix);
  assert.deepEqual(m.slice(0, 3), [1, 0, 0]); assert.deepEqual(m.slice(4, 7), [0, 1, 0]);
});
test("vista de frente: la cara «Derecha» (+X) queda a la derecha de pantalla y de canto", () => {
  const m = mat(faceTransforms(VIEWS.front, 56).find((x) => x.name === "right").matrix);
  assert.deepEqual(m.slice(8, 11), [1, 0, 0], "su normal apunta a la derecha");
  assert.equal(m[12], 28);
});
test("las cuatro vistas laterales ven «Arriba» por arriba (normal hacia −y de CSS)", () => {
  for (const v of ["front", "back", "right", "left"]) {
    const m = mat(faceTransforms(VIEWS[v], 56).find((x) => x.name === "top").matrix);
    assert.deepEqual(m.slice(8, 11), [0, -1, 0], v);
  }
});
test("toCss: el espacio de CSS tiene y hacia abajo", () => {
  assert.deepEqual(toCss(VIEWS.front, [0, 0, 1]).map((x) => x + 0), [0, -1, 0].map((x) => x + 0));
});

console.log(process.exitCode ? "viewcube_node: FALLÓ" : `viewcube_node: OK (${n} pruebas)`);
