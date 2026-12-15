import assert from "node:assert/strict";
import { nextPending } from "../steps.js";

const todo = { figura: "pend", planos: "pend", miembros: "pend", parametros: "pend", recortes: "pend", generar: "pend" };
assert.equal(nextPending(todo, null), "figura");
assert.equal(nextPending(todo, "figura"), "planos");
// parámetros y recortes nunca piden atención, aunque estén «pend»
assert.equal(nextPending({ ...todo, figura: "ok", planos: "ok", miembros: "ok" }, "miembros"), "generar");
assert.equal(nextPending({ ...todo, figura: "ok", planos: "ok", miembros: "ok" }, "planos"), "generar");
// da la vuelta desde el último
assert.equal(nextPending({ ...todo, figura: "aviso", planos: "ok", miembros: "ok", generar: "ok" }, "generar"), "figura");
// lista para generar y desactualizada piden atención; hecho no
assert.equal(nextPending({ ...todo, figura: "ok", planos: "ok", miembros: "ok", generar: "listo" }, "figura"), "generar");
assert.equal(nextPending({ ...todo, figura: "ok", planos: "ok", miembros: "ok", generar: "viejo" }, null), "generar");
assert.equal(nextPending({ ...todo, figura: "ok", planos: "ok", miembros: "ok", generar: "ok" }, "figura"), null);
// un paso opcional como «actual» no rompe nada
assert.equal(nextPending(todo, "catalogo"), "figura");
console.log("steps_node: OK (8 pruebas)");
