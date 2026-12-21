import "./_es.mjs";
// Lógica pura del editor del pasador (web/pin-editor.js): distancia al borde, ajuste del pasador, flechas y paso (u, v) → 3D.
import assert from "node:assert/strict";
import { faceDistance, pinFit, touchesFace, nudged, uvToPoint, heatStep, snapLine, nudgedLine, offsetOnLine, NUDGE_MM } from "../pin-editor.js";

const close = (a, b, e = 1e-9) => assert.ok(Math.abs(a - b) < e, `${a} ≉ ${b}`);
const ring = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];
const sq = [{ exterior: ring(0, 0, 10, 10), holes: [] }];

// distancia al borde y dentro / fuera
let d = faceDistance(sq, [5, 5]);
assert.equal(d.inside, true); close(d.dist, 5);
d = faceDistance(sq, [2, 5]); close(d.dist, 2);
d = faceDistance(sq, [13, 5]); assert.equal(d.inside, false); close(d.dist, 3);
// un agujero: adentro del agujero es afuera de la cara
const ring2 = [{ exterior: ring(0, 0, 20, 20), holes: [ring(8, 8, 12, 12)] }];
assert.equal(faceDistance(ring2, [10, 10]).inside, false);
close(faceDistance(ring2, [10, 10]).dist, 2);
assert.equal(faceDistance(ring2, [4, 4]).inside, true);
// varios trozos: vale el que contiene el punto
const two = [{ exterior: ring(0, 0, 4, 4) }, { exterior: ring(10, 0, 20, 10) }];
assert.equal(faceDistance(two, [15, 5]).inside, true); close(faceDistance(two, [15, 5]).dist, 5);

// ajuste: igual que `limbs.pin_fit` + `evaluate_pin` (margen = distancia − radio; niveles ok / aviso / no)
let f = pinFit(sq, [5, 5], 4, 0.8);                 // Ø4 en el centro de 10×10: 5 − 2 = 3 mm de borde
close(f.margin, 3); assert.equal(f.level, "ok"); close(f.maxShaft, 10);
f = pinFit(sq, [2.5, 5], 4, 0.8); close(f.margin, 0.5); assert.equal(f.level, "aviso");
f = pinFit(sq, [1, 5], 4, 0.8); close(f.margin, -1); assert.equal(f.level, "no"); assert.equal(f.inside, true);
f = pinFit(sq, [12, 5], 4, 0.8); assert.equal(f.inside, false); close(f.margin, -4); assert.equal(f.level, "no"); assert.equal(f.maxShaft, 0);

// el vástago tiene que tocar la cara: hasta un diámetro de borde por fuera no vale (`Session.set_limb_pin`)
assert.equal(touchesFace(pinFit(sq, [12, 5], 4, 0.8), 4), false);       // a 2 mm del borde: margen −4 = −Ø
assert.equal(touchesFace(pinFit(sq, [11, 5], 4, 0.8), 4), true);        // a 1 mm: margen −3
assert.equal(touchesFace(pinFit(sq, [5, 5], 4, 0.8), 4), true);

// flechas: 0,1 mm; Mayús 1 mm
close(NUDGE_MM, 0.1);
let n = nudged([1, 1], 1, 0); close(n[0], 1.1); close(n[1], 1);
n = nudged([1, 1], 0, -1, true); close(n[0], 1); close(n[1], 0);

// (u, v) → 3D
const pl = { origin: [10, 0, 5], u: [0, 1, 0], v: [0, 0, 1] };
assert.deepEqual(uvToPoint(pl, [2, 3]), [10, 2, 8]);
// mapa de calor: el lado de la celda sale de la menor diferencia entre las u de los puntos
close(heatStep({ ok: [[1.5, 2.5], [2.5, 2.5], [4.5, 3.5]], no: [[3.5, 1.5]] }), 1);
close(heatStep({ ok: [[0.25, 0], [0.75, 0], [1.75, 0]] }), 0.5);
assert.equal(heatStep({}), 1); assert.equal(heatStep({ ok: [[3, 3]] }), 1);
// cuello / cintura: solo se mueve por la recta x = 0 de la cara (en (u, v) del cuello: u = −x, v = y, recta hacia adelante = (0, 1))
const line = { p0: [0, 0], d: [0, 1] };
let q = snapLine(line, [3, 2.5]); close(q[0], 0); close(q[1], 2.5);
const diag = { p0: [0, 0], d: [Math.SQRT1_2, Math.SQRT1_2] };
q = snapLine(diag, [4, 0]); close(q[0], 2); close(q[1], 2);                              // proyección ortogonal sobre la recta
q = nudgedLine(line, [0, 1], 1, 0); close(q[0], 0); close(q[1], 1.1);                    // derecha = adelante
q = nudgedLine(line, [0, 1], -1, 0); close(q[1], 0.9);                                   // izquierda = atrás
q = nudgedLine(line, [0, 1], 0, 1); close(q[1], 1.1);                                    // arriba = adelante
q = nudgedLine(line, [0, 1], 0, -1, true); close(q[1], 0);                               // Mayús: 1 mm
q = nudgedLine(line, [0, 1], 1, -1); close(q[1], 1);                                     // las dos a la vez se compensan
close(offsetOnLine(line, [0, 3], [0, 1]), 2); close(offsetOnLine(line, [0, -1], [0, 1]), -2);
close(offsetOnLine(diag, [1, 1], [0, 0]), Math.SQRT2);
// el paso del barrido también sirve para una recta (puntos separados 0,5 mm en v)
close(heatStep({ ok: [[0, 0], [0, 0.5], [0, 1.5]], no: [[0, -1]] }), 0.5);
console.log("pin_node: OK");
