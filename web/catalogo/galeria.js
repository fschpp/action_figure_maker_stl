// Galería estática de catálogos en línea (plan §5.10 / D27): lógica pura, sin DOM, para probarla con Node.
// Espeja lo que hace la app de escritorio con el mismo `index.json` (afm.remoto: Entry, search, Block, SORTS):
// lectura tolerante (claves desconocidas se ignoran; solo una `schema_version` mayor se rechaza), entradas
// `inaccesible` o bloqueadas ocultas, `null` ≠ 0 en las descargas y solo HTTPS a hosts permitidos.

export const SUPPORTED_SCHEMA = 1;
export const SORTS = ["descargas", "reciente", "nombre"];
// Mismos hosts base que afm.remoto.BASE_ALLOWED_HOSTS (más el del propio índice, que se agrega aparte).
export const BASE_ALLOWED_HOSTS = ["github.com", "raw.githubusercontent.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"];
export const TIPOS = { linea: "Línea", piezas: "Piezas", heroe: "Héroe", coleccion: "Colección" };
export const ORIGENES = { propia: "propia", derivada: "derivada", "dominio-publico": "dominio público", "con-permiso": "con permiso", referencia: "por referencia" };

export class IndexError extends Error {}

const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const str = (x) => (typeof x === "string" ? x : "");
const strs = (x) => (Array.isArray(x) ? x.filter((s) => typeof s === "string") : []);
const int = (x) => (Number.isInteger(x) && x >= 0 ? x : null);

/** URL absoluta https (o http solo en loopback, para probar en local) o null. Nunca `javascript:` ni `data:`. */
export function safeUrl(text, base) {
  try {
    const u = new URL(text, base);
    if (u.protocol === "https:") return u;
    if (u.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname)) return u;
  } catch { /* cae al null */ }
  return null;
}

/** `https://…/data/index.json` → origen del índice (el único host, además de GitHub, de donde se toma algo). */
export function indexHost(indexUrl) {
  const u = safeUrl(indexUrl, "https://invalid.invalid/");
  return u ? u.hostname.toLowerCase() : "";
}

export function hostAllowed(url, indexUrl) {
  const u = safeUrl(url, indexUrl);
  if (!u) return false;
  const h = u.hostname.toLowerCase();
  return h === indexHost(indexUrl) || BASE_ALLOWED_HOSTS.includes(h);
}

/** Solo las imágenes y descripciones que sirve el propio índice (el bot reencoda la portada): nada del repo del autor. */
export function sameOrigin(url, indexUrl) {
  const u = safeUrl(url, indexUrl), b = safeUrl(indexUrl, "https://invalid.invalid/");
  return !!(u && b && u.origin === b.origin);
}

function release(r, indexUrl) {
  if (!isObj(r)) return null;
  const z = isObj(r.zip) ? r.zip : {};
  const sha = str(z.sha256);
  if (!/^[0-9a-f]{64}$/.test(sha)) return null;           // sin sha256 del índice no se ofrece descarga
  const url = safeUrl(str(z.url), indexUrl);
  return {
    version: str(r.version), tag: str(r.tag), prerelease: r.prerelease === true, publicado: str(r.publicado),
    nombre: str(z.nombre), url: url && hostAllowed(url.href, indexUrl) ? url.href : "", tamano: int(z.tamano) ?? 0, sha256: sha, bloqueo: "",
  };
}

function block(b) {
  if (!isObj(b)) return null;
  const keys = ["id", "autor", "sha256"].filter((k) => typeof b[k] === "string" && b[k]);
  if (keys.length !== 1) return null;                     // exactamente una de las tres claves (como el cliente)
  return { id: str(b.id), autor: str(b.autor), sha256: str(b.sha256), motivo: str(b.motivo), fecha: str(b.fecha) };
}

export function blockMatches(b, e) {
  if (b.id) return e.id === b.id;
  if (b.autor) return !!e.autor && e.autor.toLowerCase() === b.autor.toLowerCase();
  const rels = [e.latest, ...e.versiones].filter(Boolean);
  return rels.some((r) => r.sha256 === b.sha256);
}

function entry(raw, indexUrl, blocks) {
  if (!isObj(raw) || typeof raw.folder !== "string" || typeof raw.id !== "string") return null;
  const d = isObj(raw.descargas) ? raw.descargas : null;
  const e = {
    folder: raw.folder, id: raw.id, nombre: str(raw.nombre) || raw.id, autor: str(raw.autor), version: str(raw.version),
    descripcion: str(raw.descripcion), tipo: str(raw.tipo), licencia: str(raw.licencia), origen: str(raw.origen), github: str(raw.github),
    categorias: strs(raw.categorias), etiquetas: strs(raw.etiquetas), motor: str(raw.motor), requiere: strs(raw.requiere),
    conflicts: strs(raw.conflicts), experimental: raw.experimental === true, retiradas: strs(raw.retiradas),
    linea: isObj(raw.linea) && typeof raw.linea.nombre === "string" ? { nombre: raw.linea.nombre, altura_mm: Number(raw.linea.altura_mm) || 0 } : null,
    update_check: str(raw.update_check), descargas: d ? { total: int(d.total), reciente: int(d.reciente), ventana_dias: int(d.ventana_dias), as_of: str(d.as_of) } : null,
    latest: release(raw.latest, indexUrl), versiones: (Array.isArray(raw.versiones) ? raw.versiones : []).map((r) => release(r, indexUrl)).filter(Boolean),
    portada: "", descripcionUrl: "",
  };
  const cover = raw.portada ? safeUrl(str(raw.portada), indexUrl) : null;
  if (cover && sameOrigin(cover.href, indexUrl) && /\.(png|jpe?g)$/i.test(cover.pathname)) e.portada = cover.href;
  const desc = raw.descripcion_url ? safeUrl(str(raw.descripcion_url), indexUrl) : null;
  if (desc && sameOrigin(desc.href, indexUrl)) e.descripcionUrl = desc.href;
  e.bloqueos = blocks.filter((b) => (b.id || b.autor) && blockMatches(b, e)).map(describeBlock);
  // Un bloqueo por sha256 es de una versión (el zip): el paquete sigue listado, pero esa versión no se ofrece (como Entry.block_of).
  for (const r of [e.latest, ...e.versiones]) {
    const hit = r && blocks.find((b) => b.sha256 && b.sha256 === r.sha256);
    if (hit) r.bloqueo = describeBlock(hit);
  }
  return e;
}

export function describeBlock(b) {
  const what = b.id ? `id «${b.id}»` : b.autor ? `autor «${b.autor}»` : `sha256 ${b.sha256.slice(0, 12)}…`;
  return `bloqueado por ${what}` + (b.motivo ? ` (${b.motivo})` : "") + (b.fecha ? `, ${b.fecha}` : "");
}

/** `index.json` ya parseado → {entries, categorias, generado, avisos}. Tolerante: una entrada rara se salta con aviso. */
export function parseIndex(data, indexUrl) {
  if (!isObj(data)) throw new IndexError("el índice no es un objeto JSON");
  const sv = data.schema_version;
  if (!Number.isInteger(sv) || sv < 1) throw new IndexError("el índice no trae schema_version");
  if (sv > SUPPORTED_SCHEMA) throw new IndexError(`el índice usa el formato ${sv} y esta página entiende hasta el ${SUPPORTED_SCHEMA}: actualizá la página o la app`);
  if (!Array.isArray(data.paquetes)) throw new IndexError("el índice no trae la lista «paquetes»");
  const avisos = [];
  const blocks = [];
  for (const b of Array.isArray(data.bloqueados) ? data.bloqueados : []) {
    const k = block(b);
    if (k) blocks.push(k); else avisos.push("una línea de «bloqueados» no se entiende y se ignoró");
  }
  const entries = [];
  data.paquetes.forEach((raw, i) => {
    const e = entry(raw, indexUrl, blocks);
    if (e) entries.push(e); else avisos.push(`la entrada ${i + 1} del índice no se entiende y se ignoró`);
  });
  const cats = new Set(strs(data.categorias));
  entries.forEach((e) => e.categorias.forEach((c) => cats.add(c)));
  return { entries, categorias: [...cats].sort(), generado: str(data.generado), avisos };
}

/** `inaccesible` o bloqueado se oculta (no se borra del índice: vuelve solo si el repo se recupera). */
export const isVisible = (e) => e.update_check !== "inaccesible" && e.bloqueos.length === 0;

const total = (e) => (e.descargas && e.descargas.total !== null ? e.descargas.total : -1);   // sin contador va al final, no como «poco popular»

export function facets(entries) {
  const uniq = (f) => [...new Set(entries.filter(isVisible).map(f).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  return { tipos: uniq((e) => e.tipo), lineas: uniq((e) => e.linea && e.linea.nombre), licencias: uniq((e) => e.licencia) };
}

export function categoryFacet(entries) {
  return [...new Set(entries.filter(isVisible).flatMap((e) => e.categorias))].sort((a, b) => a.localeCompare(b, "es"));
}

/** Mismo criterio que afm.remoto.search: todas las palabras en id, nombre, descripción, autor, etiquetas o categorías. */
export function search(entries, { texto = "", tipo = "", linea = "", licencia = "", categoria = "", orden = "descargas" } = {}) {
  if (!SORTS.includes(orden)) throw new Error(`orden «${orden}» desconocido (usá: ${SORTS.join(", ")})`);
  const words = texto.toLowerCase().split(/\s+/).filter(Boolean);
  const out = entries.filter((e) => {
    if (!isVisible(e)) return false;
    if (tipo && e.tipo !== tipo) return false;
    if (licencia && e.licencia.toLowerCase() !== licencia.toLowerCase()) return false;
    if (categoria && !e.categorias.includes(categoria)) return false;
    if (linea && (!e.linea || e.linea.nombre !== linea)) return false;
    const hay = [e.id, e.nombre, e.descripcion, e.autor, ...e.etiquetas, ...e.categorias].join(" ").toLowerCase();
    return words.every((w) => hay.includes(w));
  });
  const byName = (a, b) => a.nombre.localeCompare(b.nombre, "es", { sensitivity: "base" });
  if (orden === "descargas") out.sort((a, b) => total(b) - total(a) || byName(a, b));
  else if (orden === "reciente") out.sort((a, b) => ((b.latest && b.latest.publicado) || "").localeCompare((a.latest && a.latest.publicado) || "") || byName(a, b));
  else out.sort(byName);
  return out;
}

export function fmtSize(n) {
  if (!n) return "tamaño desconocido";
  for (const [unit, k] of [["GB", 2 ** 30], ["MB", 2 ** 20], ["KB", 2 ** 10]]) if (n >= k) return `${(n / k).toFixed(1).replace(".", ",")} ${unit}`;
  return `${n} B`;
}

/** `null` ≠ 0: una fuente fija no tiene contador. */
export function downloadsText(e) {
  const t = e.descargas && e.descargas.total;
  return typeof t === "number" ? `${t.toLocaleString("es-AR")} descarga${t === 1 ? "" : "s"}` : "sin contador";
}

/** Etiquetas de estado de la tarjeta (el índice no sabe qué hay instalado: eso lo ve la app). */
export function badges(e) {
  const b = [];
  if (e.experimental) b.push({ clave: "experimental", texto: "experimental" });
  if (e.latest && e.latest.prerelease) b.push({ clave: "prerelease", texto: "prelanzamiento" });
  if (e.latest && e.retiradas.includes(e.latest.version)) b.push({ clave: "retirada", texto: "versión retirada" });
  if (e.latest && e.latest.bloqueo) b.push({ clave: "bloqueada", texto: "versión bloqueada" });
  if (e.update_check.startsWith("error")) b.push({ clave: "error", texto: "no se pudo actualizar" });
  return b;
}

/** Lo que se pega en la terminal: la app de escritorio no tiene un esquema de URL, así que «Abrir en la app» es este comando. */
export const installCommand = (e, indexUrl) => `afm catalogo remoto instalar ${e.folder} --indice ${indexUrl}`;

/** `Autor@id` de la URL (`#Autor@id`) → entrada visible o null. */
export function fromHash(entries, hash) {
  const f = decodeURIComponent((hash || "").replace(/^#/, ""));
  return f ? entries.find((e) => e.folder === f && isVisible(e)) ?? null : null;
}
