import "./_es.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { planeFromPoints, mergeProject, toFigure, flipFront, autoSymmetryPoints, floorPlanePoints, floorRange, floorDefault, floorHeightOf, symLimbPlane, planeOnSymmetry, cutOffsetOf, DEFAULT_CUT_MM } from "../planes.js";

const cases = [[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[1, 2, 3], [4, -1, 2], [0.5, 7, 9]], [[0, 0, 0], [0, 5, 0], [0, 0, 5]]];
const py = (c) => JSON.parse(execFileSync("python3", ["-c", `
import json,sys; sys.path.insert(0,'../src')
from afm.planes import Plane
p=Plane.from_points(*json.loads(sys.argv[1]))
print(json.dumps({'origin':p.origin.tolist(),'normal':p.normal.tolist()}))`, JSON.stringify(c)], { cwd: new URL("..", import.meta.url).pathname, env: { ...process.env, PYTHONPATH: "../src" } }));
for (const c of cases) {
  const j = planeFromPoints(...c), p = py(c);
  for (let i = 0; i < 3; i++) { assert.ok(Math.abs(j.normal[i] - p.normal[i]) < 1e-12); assert.equal(j.origin[i], p.origin[i]); }
}
assert.throws(() => planeFromPoints([0, 0, 0], [1, 1, 1], [2, 2, 2]), /colineales/);
const out = JSON.parse(mergeProject({ version: 1, symmetry: null, crown_z: null, front: "+Y", limbs: [] }, { symmetry: planeFromPoints(...cases[2], "simetría"), crown_z: 98.5, front: "-Y" }));
assert.deepEqual(out.symmetry.normal, [1, 0, 0]); assert.equal(out.crown_z, 98.5); assert.equal(out.front, "-Y");
const q = toFigure([[1, 2, 3]], { k: 100, offset: [-500, -300, -200] });
assert.deepEqual(q, [[-400, -100, 100]]);

// frente −Y: el motor gira 180° sobre Z; los puntos del visor tienen que llegar girados al marco del proyecto
assert.deepEqual(flipFront([[1, 2, 3]]), [[-1, -2, 3]]);
assert.deepEqual(toFigure([[1, 2, 3]], { k: 100, offset: [-500, -300, -200] }, "-Y"), [[400, 100, 100]]);
assert.deepEqual(toFigure([[1, 2, 3]], { k: 100, offset: [-500, -300, -200] }, "+Y"), [[-400, -100, 100]]);
// simetría automática: el plano x = 0 con normal +X en el marco del proyecto, con cualquier frente y marco
const near = (a, b) => assert.ok(a.every((v, i) => Math.abs(v - b[i]) < 1e-9), JSON.stringify([a, b]));
for (const front of ["+Y", "-Y"]) {
  for (const frame of [{ k: 1, offset: [0, 0, 0] }, { k: 0.37, offset: [-12.5, 40, -3.2] }]) {
    const raw = autoSymmetryPoints(frame, 100, front);
    const pl = planeFromPoints(...toFigure(raw, frame, front));
    near(pl.normal, [1, 0, 0]);
    near(pl.origin, [0, 0, 0]);
  }
}
const small = autoSymmetryPoints({ k: 1, offset: [0, 0, 0] }, 5, "+Y");
assert.equal(small[1][1], 10);                                // lado mínimo de 10 mm
console.log("planes_node: OK");

// Plano paralelo al piso (PLA-7): horizontal, a la altura pedida y con normal +Z en el marco del proyecto, con cualquier frente y marco
for (const front of ["+Y", "-Y"]) {
  for (const frame of [{ k: 1, offset: [0, 0, 0] }, { k: 0.37, offset: [-12.5, 40, -3.2] }]) {
    for (const h of [0.5, 41, 99.5]) {
      const raw = floorPlanePoints(frame, h, front), fig = toFigure(raw, frame, front), pl = planeFromPoints(...fig, "piso");
      near(pl.normal, [0, 0, 1]); assert.ok(Math.abs(pl.origin[2] - h) < 1e-9 && fig.every((p) => Math.abs(p[2] - h) < 1e-9), `altura ${h} frente ${front}`);
      assert.ok(Math.abs(floorHeightOf(frame, raw[0][2]) - h) < 1e-9, "la altura de un punto crudo vuelve a ser h");
    }
  }
}
// rango y valor inicial (FLOOR_CUT_DEFAULT_FRAC: cuello 82 %, cintura 50 %)
const fr1 = { k: 0.5, offset: [0, 0, -10] }, rg = floorRange(fr1, 220);        // coronilla a 0,5·220 − 10 = 100 mm
assert.deepEqual(rg, [0.5, 99.5]);
assert.equal(floorDefault("head", 100, rg), 82); assert.equal(floorDefault("waist", 100, rg), 50);
assert.equal(floorDefault("head", 100, [0.5, 60]), 60, "se recorta al rango");
// miembro «desde la simetría» (PLA-4/12): el plano de simetría corrido N mm hacia el lado de trabajo, N/k en unidades del archivo
const sp = planeFromPoints([0, 0, 0], [0, 1, 0], [0, 0, 1], "simetría");               // normal +X
near(sp.normal, [1, 0, 0]);
const moved = symLimbPlane(sp, 7, 0.5);
near(moved.origin, [14, 0, 0]); near(moved.normal, [1, 0, 0]);
near(symLimbPlane(sp, 7).origin, [0, 0, 0]);                                           // sin escala conocida: sobre el propio plano
assert.deepEqual(DEFAULT_CUT_MM, { leg: 7, arm: 12 });
assert.equal(cutOffsetOf({ kind: "leg" }), 7); assert.equal(cutOffsetOf({ kind: "arm", cut_offset: 5.7 }), 5.7); assert.equal(cutOffsetOf({ kind: "arm" }), 12);
// `plane_on_symmetry` de limbs.py: de costado y por el origen
assert.equal(planeOnSymmetry({ origin: [0.457, 4.19, 60], normal: [1, 0, 0] }), true);                 // pierna del ejemplo de Egon
assert.equal(planeOnSymmetry({ origin: [11.43, -0.69, 99.4], normal: [0.9937, -0.1107, 0.0178] }), false);   // brazo: sale a 11 mm
assert.equal(planeOnSymmetry({ origin: [0, 0, 5], normal: [0, 1, 0] }), false);
assert.equal(planeOnSymmetry({ origin: [-0.3, 0, 5], normal: [-1, 0, 0] }), true, "la normal puede apuntar a −X");
console.log("planes_node: pisos y miembros desde la simetría ✓");
