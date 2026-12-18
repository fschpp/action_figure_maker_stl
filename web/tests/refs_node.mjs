import "./_es.mjs";
// Lógica pura de web/refs.js: qué archivos cita un proyecto de escritorio y qué no soporta la web.
import assert from "node:assert/strict";
import { referencedFiles, refsProblem, baseName } from "../refs.js";

assert.equal(baseName("/home/sa/Desktop/sucre/sucre_cabeza.stl"), "sucre_cabeza.stl");
assert.equal(baseName("C:\\figuras\\sucre\\cabeza.stl"), "cabeza.stl");

// Sin referencias: nada que adjuntar y se puede generar.
assert.deepEqual(referencedFiles({ limbs: [] }), { archivos: [], bloqueos: [], avisos: [] });
assert.equal(refsProblem({ limbs: [] }, new Set()), "");
assert.equal(refsProblem(null, new Set()), "");

// Cabeza de reemplazo (el caso de Sucre): hay que adjuntarla por nombre.
const sucre = { head: { replacement_path: "/home/sa/Desktop/sucre/sucre_cabeza.stl" }, limbs: [] };
assert.deepEqual(referencedFiles(sucre).archivos, [{ campo: "cabeza de reemplazo", archivo: "sucre_cabeza.stl", opcional: false }]);
assert.match(refsProblem(sucre, new Set()), /falta adjuntar «sucre_cabeza\.stl»/);
assert.equal(refsProblem(sucre, new Set(["sucre_cabeza.stl"])), "");
assert.match(refsProblem(sucre, new Set(["otra.stl"])), /sucre_cabeza/, "el nombre tiene que coincidir");

// Mano y pie traen su `.mano.json` al lado, opcional.
const manos = { hand: { path: "C:\\manos\\mano_std.stl" }, foot: { path: "/p/pie_std.stl" } };
assert.deepEqual(referencedFiles(manos).archivos.map((a) => [a.archivo, a.opcional]),
  [["mano_std.stl", false], ["mano_std.mano.json", true], ["pie_std.stl", false], ["pie_std.mano.json", true]]);
assert.match(refsProblem(manos, new Set(["mano_std.stl"])), /pie_std\.stl/);
assert.equal(refsProblem(manos, new Set(["mano_std.stl", "pie_std.stl"])), "", "el .mano.json es opcional");

// Lo que la web no tiene: el catálogo bloquea (cambiaría la figura); el color solo avisa.
assert.match(refsProblem({ parts: { brazo_izq: { ref: "x" } } }, new Set()), /no soporta.*catálogo/);
assert.match(refsProblem({ accesorios: [{ ref: "espada" }] }, new Set()), /accesorios/);
assert.equal(refsProblem({ parts: {}, accesorios: [] }, new Set()), "", "vacíos no bloquean");
const color = referencedFiles({ color: { source_path: "/x.fbx" }, head: { replacement_color_path: "/c.fbx" } });
assert.equal(color.avisos.length, 2); assert.equal(color.bloqueos.length, 0);
assert.equal(refsProblem({ color: { source_path: "/x.fbx" } }, new Set()), "");
console.log("refs_node: ok");
