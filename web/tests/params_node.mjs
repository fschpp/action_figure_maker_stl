// Pruebas de web/params.js y de web/param_fields.json (sin navegador): node web/tests/params_node.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { clampValue, effective, formatValue, getPath, isModified, matches, modifiedKeys, withParams, jointsOf, withJoints, jointEntryOfType, jointValue, coerceJoint, jointEntryWithParam, setJointEdit } from "../params.js";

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
const BALL = { name: "ball_d", kind: "float", default: 7, lo: 4, hi: 12, step: 0.1, decimals: 1 };
const TILT = { name: "half_angle", kind: "float", default: 20, lo: 5, hi: 45, step: 1, decimals: 0 };
const NOTCH = { name: "n_notches", kind: "int", default: 4, lo: 2, hi: 12, step: 1, decimals: 0 };
const ON = { name: "on", kind: "bool", default: false, lo: 0, hi: 1, step: 1, decimals: 0 };
t("PAR-3 jointsOf / withJoints: el perfil del proyecto con los cambios encima; null quita el lugar; vacío quita la clave", () => {
  const proj = { params: { clearance: 0.3, joints: { hombro: { type: "ball", params: { ball_d: 8 } }, codo: { type: "hinge" } } }, limbs: [] };
  assert.deepEqual(jointsOf(proj.params, new Map()), proj.params.joints);
  const o = new Map([["hombro", null], ["tobillo", { type: "swivel" }]]);
  assert.deepEqual(jointsOf(proj.params, o), { codo: { type: "hinge" }, tobillo: { type: "swivel" } });
  const out = withJoints(proj, o);
  assert.deepEqual(out.params.joints, { codo: { type: "hinge" }, tobillo: { type: "swivel" } });
  assert.equal(out.params.clearance, 0.3);
  assert.equal(proj.params.joints.hombro.type, "ball", "no toca el original");
  assert.equal("joints" in withJoints({ params: { joints: { codo: { type: "hinge" } } } }, new Map([["codo", null]])).params, false);
  assert.deepEqual(withJoints({ a: 1 }, new Map([["codo", { type: "hinge" }]])), { a: 1, params: { joints: { codo: { type: "hinge" } } } });
  assert.deepEqual(withJoints(proj, new Map()), proj);
});
t("PAR-3 elegir tipo: cambiar de tipo descarta las medidas; el mismo tipo las conserva; «el de siempre» da null", () => {
  const e = { type: "ball", params: { ball_d: 9 } };
  assert.deepEqual(jointEntryOfType(e, "detent"), { type: "detent" });
  assert.deepEqual(jointEntryOfType(e, "ball"), e);
  assert.notEqual(jointEntryOfType(e, "ball"), e);
  assert.equal(jointEntryOfType(e, ""), null); assert.equal(jointEntryOfType(undefined, null), null);
  assert.deepEqual(jointEntryOfType(undefined, "ball"), { type: "ball" });
});
t("PAR-3 medidas: rango, tipo del campo y «igual al de fábrica» borra la pisada", () => {
  assert.equal(coerceJoint(BALL, "99"), 12); assert.equal(coerceJoint(BALL, "1"), 4); assert.equal(coerceJoint(BALL, "7,5"), 7.5);
  assert.equal(coerceJoint(BALL, ""), null); assert.equal(coerceJoint(BALL, "abc"), null);
  assert.equal(coerceJoint(NOTCH, "5.6"), 6); assert.equal(coerceJoint(ON, 1), true);
  let e = jointEntryWithParam({ type: "ball" }, BALL, 9);
  assert.deepEqual(e, { type: "ball", params: { ball_d: 9 } });
  e = jointEntryWithParam(e, TILT, 30); assert.deepEqual(e.params, { ball_d: 9, half_angle: 30 });
  e = jointEntryWithParam(e, BALL, 7); assert.deepEqual(e, { type: "ball", params: { half_angle: 30 } });
  e = jointEntryWithParam(e, TILT, 20); assert.deepEqual(e, { type: "ball" });
  assert.deepEqual(jointEntryWithParam({ type: "detent" }, NOTCH, 6.4), { type: "detent", params: { n_notches: 6 } });
  assert.deepEqual(jointEntryWithParam({ type: "x" }, ON, true), { type: "x", params: { on: true } });
  assert.equal(jointValue({ type: "ball", params: { ball_d: 9 } }, BALL), 9); assert.equal(jointValue({ type: "ball" }, BALL), 7); assert.equal(jointValue(undefined, TILT), 20);
  assert.equal(jointValue({ type: "x", params: { on: true } }, ON), true);
});
t("PAR-3 setJointEdit: volver a lo del proyecto borra el cambio", () => {
  const base = { joints: { codo: { type: "hinge" } } }, o = new Map();
  setJointEdit(o, base, "codo", { type: "double_hinge" }); assert.deepEqual([...o], [["codo", { type: "double_hinge" }]]);
  setJointEdit(o, base, "codo", { type: "hinge" }); assert.equal(o.size, 0);
  setJointEdit(o, base, "codo", null); assert.deepEqual([...o], [["codo", null]]);
  setJointEdit(o, base, "hombro", null); assert.equal(o.has("hombro"), false, "quitar lo que no estaba no es un cambio");
  setJointEdit(o, undefined, "hombro", { type: "ball" }); assert.equal(o.get("hombro").type, "ball");
});
console.log(`params_node: OK (${n} pruebas)`);
