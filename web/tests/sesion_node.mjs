import "./_es.mjs";
import assert from "node:assert/strict";
import { hace } from "../sesion.js";

const t = 1_000_000_000_000;
assert.equal(hace(t, t + 5_000), "hace un momento");
assert.equal(hace(t, t + 10 * 60_000), "hace 10 minutos");
assert.equal(hace(t, t + 60 * 60_000), "hace 1 hora");
assert.equal(hace(t, t + 5 * 3600_000), "hace 5 horas");
assert.equal(hace(t, t + 3 * 86400_000), "hace 3 días");
assert.equal(hace(t, t - 1000), "hace un momento", "un reloj atrasado no da tiempos negativos");
console.log("sesion_node: OK (5 pruebas)");
