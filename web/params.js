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

// ------------------------------------------------------------------------------------------------------------------
// Tipo de articulación por lugar (PAR-3): `params.joints = { lugar: { type: id, params: { campo: valor } } }`. Lo que se cambia en la
// página es `overrides` (Map lugar → entrada | null): null = «el de siempre» (se quita el lugar del perfil). Sin DOM.

/** Perfil de articulaciones vigente: el del proyecto con los cambios `overrides` encima (objeto nuevo). */
export function jointsOf(params, overrides) {
  const out = structuredClone(isObj(params?.joints) ? params.joints : {});
  for (const [slot, entry] of overrides ?? []) { if (entry == null) delete out[slot]; else out[slot] = structuredClone(entry); }
  return out;
}

/** Proyecto (objeto) con el perfil de articulaciones cambiado; un perfil vacío quita la clave (las líneas viejas no cambian). */
export function withJoints(project, overrides) {
  const p = structuredClone(project);
  if (!overrides || overrides.size === 0) return p;
  p.params = isObj(p.params) ? p.params : {};
  const j = jointsOf(p.params, overrides);
  if (Object.keys(j).length) p.params.joints = j; else delete p.params.joints;
  return p;
}

/** Entrada del lugar al elegir un tipo: `{type}` (las medidas del tipo anterior se descartan, como en el escritorio); "" o null → null. */
export const jointEntryOfType = (entry, typeId) => (!typeId ? null : entry?.type === typeId ? structuredClone(entry) : { type: typeId });

/** Valor que usará el motor para un campo del tipo: el pisado en la entrada o el de por defecto. */
export const jointValue = (entry, field) => {
  const v = entry?.params?.[field.name];
  return typeof v === "boolean" ? v : typeof v === "number" && Number.isFinite(v) ? v : field.default;
};

/** Lleva lo escrito al rango del campo (null si no es un número) y al tipo del campo: bool → booleano, int → entero. */
export function coerceJoint(field, raw) {
  if (field.kind === "bool") return !!raw;
  const v = typeof raw === "string" ? (raw.trim() ? Number(raw.trim().replace(",", ".")) : NaN) : raw;
  if (!Number.isFinite(v)) return null;
  const c = Math.min(field.hi, Math.max(field.lo, v));
  return field.kind === "int" ? Math.round(c) : Number(c.toFixed(Math.max(field.decimals, 0) + 2));
};

/** Entrada con una medida cambiada. Un valor igual al de por defecto borra la pisada (como `set_joint_param`); sin medidas, la clave `params` desaparece. */
export function jointEntryWithParam(entry, field, value) {
  const e = structuredClone(entry);
  const own = { ...(e.params ?? {}) };
  const same = field.kind === "bool" ? !!value === !!field.default : Math.abs(Number(value) - field.default) < 1e-9;
  if (same) delete own[field.name]; else own[field.name] = field.kind === "bool" ? !!value : field.kind === "int" ? Math.round(value) : Number(value);
  if (Object.keys(own).length) e.params = own; else delete e.params;
  return e;
}

/** Aplica el cambio de un lugar a `overrides`: si deja el lugar igual que en el proyecto, el cambio se borra. */
export function setJointEdit(overrides, baseParams, slot, entry) {
  const base = isObj(baseParams?.joints) ? baseParams.joints[slot] : undefined;
  const same = JSON.stringify(entry ?? null) === JSON.stringify(base ?? null);
  if (same) overrides.delete(slot); else overrides.set(slot, entry ?? null);
}
