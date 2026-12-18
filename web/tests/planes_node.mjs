import "./_es.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { planeFromPoints, mergeProject, toFigure, flipFront, autoSymmetryPoints } from "../planes.js";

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
