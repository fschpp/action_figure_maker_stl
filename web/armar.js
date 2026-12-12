// «Armar desde un catálogo» (fase F): lo que la página decide SIN cargar el motor: qué archivos de la carpeta elegida se mandan,
// dónde está la raíz del catálogo, qué figuras (recetas) y qué roles de color tiene, y qué cambios de color / opciones de Bambu se piden.
// El motor (afm.webapi.EngineSession.add_catalog / armar) vuelve a encontrar la raíz; acá solo hace falta para mostrar la lista.

export const MAX_CATALOG_BYTES = 300 * 1024 * 1024;     // = afm.webapi.MAX_CATALOG_BYTES
export const MAX_FILE_BYTES = 75 * 1024 * 1024;         // = MAX_STL_BYTES: una pieza más grande que esto no entra en el navegador
const WANTED = /\.(json|stl|npz)$/i;                    // piezas (stl), fichas, recetas, paleta y color (npz); no sirven las vistas previas, ni los README
const SKIP = /(^|\/)(\.git|\.github|previews|\.papelera|node_modules)(\/|$)/;
const HEX = /^#[0-9a-f]{6}$/i;

export const wantedFile = (rel) => WANTED.test(rel) && !SKIP.test(rel);

// Raíz del catálogo: la carpeta menos profunda con `linea.json`. → "" (la propia carpeta elegida), "x/y/" o null si no hay ninguna.
export function catalogRootOf(paths) {
  let best = null;
  for (const p of paths) {
    if (p !== "linea.json" && !p.endsWith("/linea.json")) continue;
    const dir = p.slice(0, p.length - "linea.json".length);
    if (best === null || dir.split("/").length < best.split("/").length) best = dir;
  }
  return best;
}

// → { root, linea: {nombre, altura_mm}, roles: [{id, nombre, hex}], recetas: [{archivo, personaje, receta}], avisos: [texto] }.
// `paths`: rutas relativas de la carpeta elegida (ya filtradas con `wantedFile`); `readText(ruta)`: promesa del texto del archivo.
export async function describeCatalog(paths, readText) {
  const root = catalogRootOf(paths);
  if (root === null) throw new Error("la carpeta no tiene un linea.json: elegí la carpeta de un catálogo (la que contiene linea.json, piezas/ y figuras/ o recetas/)");
  const avisos = [];
  const json = async (p) => { try { return JSON.parse(await readText(p)); } catch { avisos.push(`no se pudo leer «${p}» (JSON no válido)`); return null; } };
  const l = await json(root + "linea.json");
  const linea = { nombre: l?.nombre ?? "(sin nombre)", altura_mm: l?.altura_mm ?? null };
  const pal = paths.includes(root + "paleta.json") ? await json(root + "paleta.json") : null;
  const roles = (pal?.roles ?? []).filter((r) => r?.id && HEX.test(r.hex ?? "")).map((r) => ({ id: r.id, nombre: r.nombre ?? r.id, hex: r.hex.toUpperCase() }));
  const recetas = [];
  const re = new RegExp("^" + root.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(figuras|recetas)/([^/]+)\\.receta\\.json$");
  for (const p of [...paths].sort()) {
    const m = re.exec(p); if (!m) continue;
    const receta = await json(p);
    if (receta) recetas.push({ archivo: `${m[1]}/${m[2]}.receta.json`, personaje: receta.personaje ?? m[2], receta });
  }
  return { root, linea, roles, recetas, avisos };
}

// Colores base de una receta: el de la paleta, pisado por el `paleta_override` de la receta (lo que el motor usa si la persona no cambia nada).
export const baseColors = (roles, receta) => Object.fromEntries(roles.map((r) => [r.id, String(receta?.paleta_override?.[r.id] ?? r.hex).toUpperCase()]));

// Solo lo que la persona cambió respecto de los colores base → {rol: "#RRGGBB"} (lo que pide `armar(color_overrides)`).
export function colorChanges(base, chosen) {
  const out = {};
  for (const [id, hex] of Object.entries(chosen)) {
    if (!(id in base)) continue;
    if (!HEX.test(hex)) throw new Error(`el color de «${id}» no es #RRGGBB: ${hex}`);
    if (hex.toUpperCase() !== base[id]) out[id] = hex.toUpperCase();
  }
  return out;
}

// Opciones del 3MF de Bambu → objeto para el motor, o null si no se pide. Mismos límites que afm.bambu.BambuOptions.coerce.
export function bambuOptions(enabled, maxColors, minAreaPct) {
  if (!enabled) return null;
  const n = Number(maxColors), pct = Number(minAreaPct);
  if (!Number.isInteger(n) || n < 1 || n > 16) throw new Error("Bambu: la cantidad de colores tiene que ser un entero de 1 a 16");
  if (!Number.isFinite(pct) || pct < 0 || pct >= 100) throw new Error("Bambu: el área mínima tiene que estar entre 0 y 100 %");
  return { max_colors: n, min_area_pct: pct };
}

// Lotes de archivos para mandar al worker sin duplicar todo el catálogo en memoria: [[nombre, bytes], …] de hasta `maxBytes` cada uno.
export function batches(entries, maxBytes = 16 * 1024 * 1024) {
  const out = []; let cur = [], size = 0;
  for (const e of entries) {
    if (cur.length && size + e[1].byteLength > maxBytes) { out.push(cur); cur = []; size = 0; }
    cur.push(e); size += e[1].byteLength;
  }
  if (cur.length) out.push(cur);
  return out;
}
