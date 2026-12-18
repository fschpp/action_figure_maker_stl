// «Catalogar esta figura» (CAT-2/CAT-3): lógica pura, sin DOM, para probarla con Node. Espeja `window._on_catalog_add` del escritorio
// sobre lo que devuelve `EngineSession.catalog_add_options` ({prefijo, lugares: [{lugar, disponible, nota, existentes}], cabeza_reemplazo}).

import { t } from "./i18n.js";

export const LUGARES = ["cabeza", "torso", "brazo", "pierna"];

const LUGAR_KEY = { cabeza: "js.lugar_cabeza", torso: "js.lugar_torso", brazo: "js.lugar_brazo", pierna: "js.lugar_pierna" };
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// El texto de cada casilla: «Brazo — nota  (ya está: brazo-x-01@1)».
export function placeLabel(row) {
  const nombre = LUGAR_KEY[row.lugar] ? t(LUGAR_KEY[row.lugar]) : cap(row.lugar);
  let txt = nombre + (row.nota ? t("js.lugar_nota", { nota: row.nota }) : "");
  if (row.existentes?.length) txt += t("js.lugar_existe", { lista: row.existentes.join(", ") });
  return txt;
}

// Lo que viene marcado: lo disponible que todavía no salió de esta figura (la cabeza se marca también si hay cabeza de reemplazo).
export function defaultPlaces(opts) {
  return opts.lugares.filter((r) => r.disponible && (!r.existentes?.length || (r.lugar === "cabeza" && !!opts.cabeza_reemplazo))).map((r) => r.lugar);
}

// Guardar otra vez algo que ya está pide «versión nueva»: si alguno de los lugares elegidos ya tiene piezas, la casilla se marca sola.
export function needsNewVersion(opts, selected) {
  const sel = new Set(selected);
  return opts.lugares.some((r) => sel.has(r.lugar) && r.existentes?.length > 0);
}

// El nombre (sin .stl) con el que se catalogan las piezas: lo da la página; el motor lo vuelve prefijo de los ids.
export function figureName(fileName) {
  const base = String(fileName ?? "").replace(/^.*[\\/]/, "").replace(/\.stl$/i, "").trim();
  return base || "figura";
}

// Por qué no se puede catalogar ahora ("" si se puede).
export function catalogProblem({ hasStl, hasProject, hasCatalog, running }) {
  if (running) return t("js.accion_en_curso");
  if (!hasStl) return t("js.falta_stl");
  if (!hasProject) return t("js.falta_proyecto");
  if (!hasCatalog) return t("js.falta_catalogo");
  return "";
}

// Una línea por pieza guardada.
export function summarize(res) {
  const piezas = res.piezas ?? [];
  return { piezas: piezas.map((p) => `${p.ref} (${p.tipo})`), avisos: res.avisos ?? [] };
}
