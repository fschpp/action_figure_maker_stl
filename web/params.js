// Parámetros de la figura (pestaña «Parámetros» del escritorio): lectura y escritura de `project.params` a partir de la lista
// `param_fields.json` (generada con `python -m afm.webparams`: clave con puntos, rango, paso, grupo y valor por defecto). Sin DOM: se prueba en Node.
const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);

/** Valor de una clave con puntos («hip_pin.shaft_d») en un bloque `params`, o undefined si no está. */
export function getPath(params, key) {
  let v = params;
  for (const k of key.split(".")) { if (!isObj(v) || !(k in v)) return undefined; v = v[k]; }
  return v;
}

/** Valor que usará el motor: el del proyecto si lo trae; si no, el de por defecto. */
export function effective(params, field) {
  const v = getPath(params, field.key);
  if (field.bool) return typeof v === "boolean" ? v : typeof v === "number" ? v !== 0 : field.default;
  return typeof v === "number" && Number.isFinite(v) ? v : field.default;
}

export const sameValue = (field, a, b) => field.bool ? !!a === !!b : Math.abs(a - b) < 1e-9;
export const isModified = (field, value) => !sameValue(field, value, field.default);

/** Lleva un número escrito al rango y al paso del campo (el escritorio rechaza lo que cae fuera; la página lo corrige). */
export function clampValue(field, raw) {
  if (typeof raw === "string" && !raw.trim()) return null;
  let v = typeof raw === "string" ? Number(raw.trim().replace(",", ".")) : raw;
  if (!Number.isFinite(v)) return null;
  v = Math.min(field.max, Math.max(field.min, v));
  return Number(v.toFixed(Math.max(field.dec, 0) + 2));
}

/**
 * Proyecto (objeto) con los cambios `overrides` (Map clave → valor) dentro de `params`. Un pasador es `PinSpec` en el motor y
 * pide sus cuatro medidas: si el proyecto traía solo algunas (o ninguna), las que faltan se completan con las de por defecto.
 */
export function withParams(project, overrides, fields) {
  const p = structuredClone(project);
  if (!overrides || overrides.size === 0) return p;
  p.params = isObj(p.params) ? p.params : {};
  for (const [key, value] of overrides) {
    const path = key.split("."), last = path.pop();
    let obj = p.params;
    for (const k of path) {
      if (!isObj(obj[k])) obj[k] = {};
      obj = obj[k];
      const prefix = path.slice(0, path.indexOf(k) + 1).join(".") + ".";
      for (const f of fields) if (f.key.startsWith(prefix) && !f.key.slice(prefix.length).includes(".") && !(f.key.slice(prefix.length) in obj)) obj[f.key.slice(prefix.length)] = f.default;
    }
    obj[last] = value;
  }
  return p;
}

/** Claves cuyo valor efectivo no es el de por defecto (con los cambios `overrides` ya aplicados sobre el proyecto). */
export function modifiedKeys(params, overrides, fields) {
  return fields.filter((f) => isModified(f, overrides?.has(f.key) ? overrides.get(f.key) : effective(params, f))).map((f) => f.key);
}

const fold = (t) => t.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "");
/** Búsqueda sin mayúsculas ni acentos, por palabras sueltas (todas tienen que aparecer) en la etiqueta, la clave y el grupo. */
export function matches(query, field) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  const hay = fold(`${field.label} ${field.key} ${field.group}`);
  return words.every((w) => hay.includes(w));
}

/** Formato del valor para mostrarlo: tantos decimales como el campo. */
export const formatValue = (field, v) => field.bool ? (v ? "sí" : "no") : Number(v).toFixed(field.dec);
