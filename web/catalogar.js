// «Catalogar esta figura» (CAT-2/CAT-3): lógica pura, sin DOM, para probarla con Node. Espeja `window._on_catalog_add` del escritorio
// sobre lo que devuelve `EngineSession.catalog_add_options` ({prefijo, lugares: [{lugar, disponible, nota, existentes}], cabeza_reemplazo}).

export const LUGARES = ["cabeza", "torso", "brazo", "pierna"];

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// El texto de cada casilla: «Brazo — nota  (ya está: brazo-x-01@1)».
export function placeLabel(row) {
  let t = cap(row.lugar) + (row.nota ? ` — ${row.nota}` : "");
  if (row.existentes?.length) t += `  (ya está: ${row.existentes.join(", ")})`;
  return t;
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
  if (running) return "hay una acción en curso";
  if (!hasStl) return "falta cargar el STL";
  if (!hasProject) return "falta cargar el proyecto";
  if (!hasCatalog) return "falta abrir un catálogo o crear uno nuevo";
  return "";
}

// Una línea por pieza guardada.
export function summarize(res) {
  const piezas = res.piezas ?? [];
  return { piezas: piezas.map((p) => `${p.ref} (${p.tipo})`), avisos: res.avisos ?? [] };
}
