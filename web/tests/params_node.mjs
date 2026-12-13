// Pruebas de web/params.js y de web/param_fields.json (sin navegador): node web/tests/params_node.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { clampValue, effective, formatValue, getPath, isModified, matches, modifiedKeys, withParams } from "../params.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const doc = JSON.parse(fs.readFileSync(path.join(here, "..", "param_fields.json"), "utf8"));
const fields = doc.fields, F = (k) => fields.find((f) => f.key === k);
let n = 0;
const t = (name, fn) => { fn(); n++; console.log("  ✓ " + name); };
console.log("params_node:");

t("la lista trae los 49 parámetros del escritorio, en grupos conocidos", () => {
  assert.equal(doc.format, "afm-param-fields");
  assert.equal(fields.length, 49);
  assert.ok(fields.every((f) => doc.groups.includes(f.group)));
  assert.deepEqual(doc.groups.slice(0, 2), ["Generales", "Pasador de hombro"]);
});
t("getPath y effective: el valor del proyecto o el de por defecto", () => {
  const params = { clearance: 0.4, hip_pin: { shaft_d: 5.5 }, torso_mirror: 0 };
  assert.equal(getPath(params, "hip_pin.shaft_d"), 5.5);
  assert.equal(getPath(params, "hip_pin.nada"), undefined);
  assert.equal(effective(params, F("clearance")), 0.4);
  assert.equal(effective(params, F("burr")), F("burr").default);
  assert.equal(effective(params, F("hip_pin.shaft_d")), 5.5);
  assert.equal(effective(params, F("hip_pin.head_d")), F("hip_pin.head_d").default);
  assert.equal(effective(params, F("torso_mirror")), false, "un 0 viejo (el escritorio guardaba 0/1) vale «no»");
  assert.equal(effective(undefined, F("clearance")), 0.5);
});
t("isModified y modifiedKeys", () => {
  assert.equal(isModified(F("clearance"), 0.5), false);
  assert.equal(isModified(F("clearance"), 0.55), true);
  assert.equal(isModified(F("torso_mirror"), false), true);
  const ov = new Map([["clearance", 0.5], ["burr", 1]]);
  assert.deepEqual(modifiedKeys({ sit_angle: 80 }, ov, fields), ["sit_angle", "burr"].sort((a, b) => fields.findIndex((f) => f.key === a) - fields.findIndex((f) => f.key === b)));
  assert.deepEqual(modifiedKeys({ clearance: 0.9 }, new Map([["clearance", 0.5]]), fields), [], "el cambio pendiente gana sobre el valor del proyecto");
});
t("clampValue: coma decimal, rango y decimales; basura = null", () => {
  assert.equal(clampValue(F("clearance"), "0,35"), 0.35);
  assert.equal(clampValue(F("clearance"), "9"), 1.5);
  assert.equal(clampValue(F("clearance"), -3), 0.1);
  assert.equal(clampValue(F("clearance"), "abc"), null);
  assert.equal(clampValue(F("clearance"), ""), null);
});
t("withParams: un pasador incompleto se completa con los valores por defecto", () => {
  const base = { symmetry: null, params: { ref_height: 100, hip_pin: { shaft_d: 5 } } };
  const out = withParams(base, new Map([["hip_pin.head_h", 3]]), fields);
  assert.deepEqual(out.params.hip_pin, { shaft_d: 5, shaft_len: F("hip_pin.shaft_len").default, head_d: F("hip_pin.head_d").default, head_h: 3 });
  assert.equal(out.params.ref_height, 100);
  assert.equal(base.params.hip_pin.head_h, undefined, "no toca el proyecto original");
});
t("withParams: sin `params` en el proyecto, y claves de primer nivel o booleanas", () => {
  const out = withParams({ limbs: [] }, new Map([["clearance", 0.3], ["torso_mirror", false], ["waist_pin.shaft_d", 7]]), fields);
  assert.equal(out.params.clearance, 0.3);
  assert.equal(out.params.torso_mirror, false);
  assert.deepEqual(Object.keys(out.params.waist_pin).sort(), ["head_d", "head_h", "shaft_d", "shaft_len"]);
  assert.equal(out.params.waist_pin.shaft_d, 7);
  assert.deepEqual(withParams({ a: 1 }, new Map(), fields), { a: 1 });
});
t("withParams: el bloque del clic acepta un solo campo (el motor completa el resto)", () => {
  const out = withParams({ params: {} }, new Map([["detent.n_notches", 6]]), fields);
  assert.equal(out.params.detent.n_notches, 6);
  assert.ok(Object.keys(out.params.detent).length >= 1);
});
t("matches: sin mayúsculas ni acentos, todas las palabras", () => {
  assert.equal(matches("HOLGURA", F("clearance")), true);
  assert.equal(matches("cabeza cadera", F("hip_pin.head_d")), true);
  assert.equal(matches("cabeza hombro", F("hip_pin.head_d")), false);
  assert.equal(matches("", F("clearance")), true);
  assert.equal(matches("pasador cadera", F("hip_pin.shaft_d")), true, "también busca en el nombre del grupo");
});
t("formatValue", () => {
  assert.equal(formatValue(F("clearance"), 0.5), "0.50");
  assert.equal(formatValue(F("sit_angle"), 90), "90");
  assert.equal(formatValue(F("torso_mirror"), true), "sí");
});
console.log(`params_node: OK (${n} pruebas)`);
