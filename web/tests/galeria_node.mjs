// Prueba de la galería de catálogos en línea (web/catalogo/, D27): lógica pura (siempre) e interfaz con jsdom (si está instalado).
// Uso:   node web/tests/galeria_node.mjs        Env: JSDOM_DIR  carpeta con node_modules/jsdom (por defecto, la raíz del repo)
import assert from "node:assert/strict";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { IndexError, badges, categoryFacet, downloadsText, facets, fmtSize, fromHash, hostAllowed, installCommand, isVisible, parseIndex, safeUrl, sameOrigin, search } from "../catalogo/galeria.js";
import { chooseIndexUrl, mount } from "../catalogo/catalogo.js";

const IDX = "https://indice.example.org/data/index.json";
const sha = (c) => c.repeat(64);
const rel = (version, c, extra = {}) => ({ version, tag: "v" + version, prerelease: false, publicado: "2026-11-20T10:00:00Z",
  zip: { nombre: `x-${version}.zip`, url: `https://github.com/o/r/releases/download/v${version}/x-${version}.zip`, tamano: 18_000_000, sha256: sha(c) }, ...extra });
const E = (id, o = {}) => ({ folder: `Ana@${id}`, id, nombre: id.toUpperCase(), autor: "Ana", categorias: ["heroes"], etiquetas: [], licencia: "CC-BY-4.0", origen: "propia",
  tipo: "heroe", linea: { nombre: "proceres-127", altura_mm: 127 }, update_check: "ok", descargas: { total: 10, reciente: 2, ventana_dias: 30, as_of: "2026-11-28" }, latest: rel("1.0.0", "a"), ...o });
const DATA = () => ({ schema_version: 1, generado: "2026-11-28T03:00:00Z", cantidad: 8, categorias: ["heroes", "cuerpos"], clave_nueva: { x: 1 }, paquetes: [
  E("guemes", { nombre: "Güemes", etiquetas: ["prócer", "histórico"], descargas: { total: 120, reciente: 9, ventana_dias: 30, as_of: "x" }, latest: rel("1.2.0", "b", { publicado: "2026-11-25T00:00:00Z" }), portada: "paquetes/Ana@guemes/portada.png", descripcion_url: "paquetes/Ana@guemes/descripcion.md", github: "ana/guemes" }),
  E("base", { nombre: "Base 127", tipo: "linea", categorias: ["lineas"], descargas: null, licencia: "CC0-1.0", latest: rel("1.0.0", "c", { publicado: "2026-11-27T00:00:00Z" }) }),
  E("armas", { nombre: "Armas de época", tipo: "piezas", categorias: ["armas-accesorios", "heroes"], descargas: { total: 0, reciente: 0, ventana_dias: 30, as_of: "x" }, licencia: "CC-BY-NC-4.0", experimental: true }),
  E("caido", { nombre: "Caído", update_check: "inaccesible" }),
  E("malo", { nombre: "Malo", folder: "Mala@malo", autor: "Mala" }),
  E("sha-malo", { nombre: "ShaMalo", latest: rel("1.0.0", "d") }),
  E("trampa", { nombre: "Trampa", portada: "https://evil.example.com/x.png", descripcion_url: "https://evil.example.com/d.md",
    latest: rel("1.0.0", "e", { zip: { nombre: "t.zip", url: "javascript:alert(1)", tamano: 5, sha256: sha("e") } }) }),
  E("sinsha", { nombre: "Sin sha", latest: { version: "1.0.0", zip: { url: "https://github.com/o/r/x.zip", sha256: "xyz" } } }),
  { folder: 7 }, "raro",
], bloqueados: [{ autor: "Mala", motivo: "reclamo", fecha: "2026-11-01" }, { sha256: sha("d"), motivo: "copia" }, { id: "x", autor: "y" }, 5] });

// ---------- URLs ----------
assert.equal(safeUrl("javascript:alert(1)", IDX), null);
assert.equal(safeUrl("data:text/html,x", IDX), null);
assert.equal(safeUrl("http://evil.example.com/a", IDX), null);
assert.equal(safeUrl("http://localhost:8000/a", IDX).hostname, "localhost");
assert.equal(safeUrl("a/b.png", IDX).href, "https://indice.example.org/data/a/b.png");
assert.ok(hostAllowed("https://github.com/o/r/x.zip", IDX)); assert.ok(hostAllowed("https://release-assets.githubusercontent.com/x", IDX));
assert.ok(hostAllowed("https://indice.example.org/z.zip", IDX)); assert.ok(!hostAllowed("https://evil.example.com/z.zip", IDX)); assert.ok(!hostAllowed("javascript:1", IDX));
assert.ok(sameOrigin("data/x.png", IDX)); assert.ok(!sameOrigin("https://github.com/x.png", IDX));

// ---------- parseIndex: tolerante ----------
const idx = parseIndex(DATA(), IDX);
assert.equal(idx.entries.length, 8);                               // las dos entradas raras se saltan
assert.equal(idx.avisos.length, 4);                                // 2 entradas + 2 líneas de «bloqueados»
assert.throws(() => parseIndex({ schema_version: 2, paquetes: [] }, IDX), IndexError);
assert.throws(() => parseIndex({ paquetes: [] }, IDX), /schema_version/);
assert.throws(() => parseIndex({ schema_version: 1 }, IDX), /paquetes/);
assert.throws(() => parseIndex([], IDX), IndexError);
const by = Object.fromEntries(idx.entries.map((e) => [e.id, e]));
assert.equal(by.guemes.portada, "https://indice.example.org/data/paquetes/Ana@guemes/portada.png");
assert.equal(by.trampa.portada, ""); assert.equal(by.trampa.descripcionUrl, ""); assert.equal(by.trampa.latest.url, "");   // otro origen / javascript: no entran
assert.equal(by.sinsha.latest, null);                              // sin sha256 válido no se ofrece descarga
assert.equal(by.base.descargas, null); assert.equal(by.armas.descargas.total, 0);      // null (sin contador) ≠ 0

// ---------- visibilidad ----------
assert.ok(!isVisible(by.caido)); assert.ok(!isVisible(by.malo));
assert.ok(isVisible(by["sha-malo"]));                                         // un bloqueo por sha256 es de una versión, no del paquete
assert.match(by["sha-malo"].latest.bloqueo, /sha256 dddddddddddd….*copia/); assert.deepEqual(badges(by["sha-malo"]).map((b) => b.clave), ["bloqueada"]); assert.equal(by.guemes.latest.bloqueo, "");
assert.match(by.malo.bloqueos[0], /autor «Mala».*reclamo.*2026-11-01/);
assert.ok(isVisible(by.guemes) && isVisible(by.trampa));
assert.deepEqual(search(idx.entries).map((e) => e.id).sort(), ["armas", "base", "guemes", "sha-malo", "sinsha", "trampa"]);

// ---------- búsqueda, filtros y orden ----------
const ids = (o) => search(idx.entries, o).map((e) => e.id);
assert.deepEqual(ids({ orden: "descargas" }), ["guemes", "sha-malo", "sinsha", "trampa", "armas", "base"]);   // 120, 10 ×3 (por nombre), 0 y sin contador al final
assert.equal(ids({ orden: "descargas" }).at(-1), "base");
assert.equal(ids({ orden: "reciente" })[0], "base"); assert.equal(ids({ orden: "reciente" })[1], "guemes");
assert.deepEqual(ids({ orden: "nombre" }), ["armas", "base", "guemes", "sha-malo", "sinsha", "trampa"]);
assert.deepEqual(ids({ texto: "prócer" }), ["guemes"]); assert.deepEqual(ids({ texto: "ANA histórico" }), ["guemes"]);
assert.deepEqual(ids({ texto: "histórico zzz" }), []);
assert.deepEqual(ids({ tipo: "linea" }), ["base"]); assert.deepEqual(ids({ categoria: "heroes", orden: "nombre" }), ["armas", "guemes", "sha-malo", "sinsha", "trampa"]);
assert.deepEqual(ids({ licencia: "cc0-1.0" }), ["base"]); assert.deepEqual(ids({ linea: "otra" }), []);
assert.throws(() => search(idx.entries, { orden: "azar" }), /orden/);
const f = facets(idx.entries);
assert.deepEqual(f.tipos, ["heroe", "linea", "piezas"]); assert.deepEqual(f.lineas, ["proceres-127"]);
assert.ok(f.licencias.includes("CC0-1.0") && !f.licencias.includes("x"));
assert.deepEqual(categoryFacet(idx.entries), ["armas-accesorios", "heroes", "lineas"]);

// ---------- textos ----------
assert.equal(fmtSize(0), "tamaño desconocido"); assert.equal(fmtSize(512), "512 B"); assert.equal(fmtSize(2048), "2,0 KB"); assert.equal(fmtSize(18_000_000), "17,2 MB");
assert.equal(downloadsText(by.base), "sin contador"); assert.match(downloadsText(by.armas), /^0 descargas$/); assert.match(downloadsText(by.guemes), /120 descargas/);
assert.deepEqual(badges(by.armas).map((b) => b.clave), ["experimental"]);
const ret = parseIndex({ schema_version: 1, paquetes: [E("r", { retiradas: ["1.0.0"], update_check: "error: HTTP 500", latest: rel("1.0.0", "a", { prerelease: true }) })] }, IDX).entries[0];
assert.deepEqual(badges(ret).map((b) => b.clave), ["prerelease", "retirada", "error"]);
assert.equal(installCommand(by.guemes, IDX), `afm catalogo remoto instalar Ana@guemes --indice ${IDX}`);
assert.equal(fromHash(idx.entries, "#Ana@guemes").id, "guemes"); assert.equal(fromHash(idx.entries, "#Mala@malo"), null); assert.equal(fromHash(idx.entries, ""), null);

// ---------- elección del índice ----------
assert.equal(chooseIndexUrl(new URLSearchParams(""), "https://s.io/catalogo/"), null);
assert.equal(chooseIndexUrl(new URLSearchParams("indice=javascript:1"), "https://s.io/catalogo/"), null);
assert.equal(chooseIndexUrl(new URLSearchParams("indice=https://x.io/i.json"), "https://s.io/catalogo/"), "https://x.io/i.json");

console.log("galeria_node: lógica OK");

// ---------- interfaz con jsdom (opcional) ----------
let JSDOM;
try { JSDOM = createRequire(path.join(process.env.JSDOM_DIR ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", ".."), "x.js"))("jsdom").JSDOM; }
catch { console.log("galeria_node: jsdom no está instalado; se omite la prueba de la interfaz (npm install --no-save jsdom)"); process.exit(0); }

const html = (await import("node:fs")).readFileSync(path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../catalogo/index.html"), "utf8");
const page = async (qs, fetchFn, hash = "") => {
  const dom = new JSDOM(html, { url: `https://s.io/catalogo/${qs}${hash}`, pretendToBeVisual: true });
  const loc = dom.window.location;
  const idx2 = await mount(dom.window.document.body, { fetchFn, searchParams: new URLSearchParams(loc.search), base: loc.href, location: loc });
  return { dom, d: dom.window.document, idx: idx2 };
};
const served = (data, calls = []) => async (u, o) => { calls.push([u, o]); return u.endsWith("index.json") ? { ok: true, text: async () => JSON.stringify(data) }
  : u.endsWith("descripcion.md") ? { ok: true, text: async () => "<img src=x onerror=alert(1)> Texto largo" } : { ok: false, status: 404 }; };

{ // sin índice configurado: mensaje claro y filtros ocultos
  const { d } = await page("", served(DATA()));
  assert.match(d.getElementById("estado").textContent, /no hay un índice configurado/); assert.ok(d.getElementById("filtros").hidden);
}
{ // índice caído / formato futuro / JSON roto
  for (const [fx, re] of [[async () => ({ ok: false, status: 503 }), /HTTP 503/], [served({ schema_version: 9, paquetes: [] }), /formato 9/], [async () => ({ ok: true, text: async () => "no es json" }), /No se pudo leer/]]) {
    const { d } = await page("?indice=" + encodeURIComponent(IDX), fx);
    assert.match(d.getElementById("estado").textContent, re); assert.ok(d.getElementById("estado").classList.contains("aviso-error"));
  }
}
{ // flujo normal
  const calls = [];
  const { dom, d } = await page("?indice=" + encodeURIComponent(IDX), served(DATA(), calls));
  const q = (s) => [...d.querySelectorAll(s)];
  assert.equal(calls[0][1].credentials, "omit"); assert.equal(calls[0][1].referrerPolicy, "no-referrer");
  assert.equal(d.getElementById("cuenta").textContent, "6 paquetes");
  assert.equal(q(".tarjeta .tit")[0].textContent, "Güemes");                       // más descargado primero
  assert.ok(!q(".tarjeta .tit").some((n) => ["Caído", "Malo"].includes(n.textContent)));
  assert.equal(d.querySelectorAll("#f-tipo option").length, 4);
  // buscar
  const box = d.getElementById("f-texto"); box.value = "prócer"; box.dispatchEvent(new dom.window.Event("input"));
  assert.equal(d.getElementById("cuenta").textContent, "1 paquete");
  box.value = "nada"; box.dispatchEvent(new dom.window.Event("input")); assert.match(d.querySelector(".vacio").textContent, /Ningún paquete/);
  box.value = ""; box.dispatchEvent(new dom.window.Event("input"));
  // detalle
  assert.ok(d.getElementById("detalle").hidden);
  q(".tarjeta")[0].click();
  const det = d.getElementById("detalle");
  assert.ok(!det.hidden); assert.equal(dom.window.location.hash, "#Ana@guemes");
  assert.equal(det.querySelector("h2").textContent, "Güemes");
  const dl = det.querySelector("a.boton"); assert.match(dl.textContent, /Descargar \.zip \(17,2 MB\)/); assert.equal(dl.rel, "noopener noreferrer");
  assert.equal(dl.href, "https://github.com/o/r/releases/download/v1.2.0/x-1.2.0.zip");
  assert.equal(det.querySelector(".cmd").textContent, `afm catalogo remoto instalar Ana@guemes --indice ${IDX}`);
  assert.match(det.textContent, /Listado no verificado/); assert.match(det.textContent, new RegExp(sha("b")));
  assert.equal(det.querySelector("img.portada").src, "https://indice.example.org/data/paquetes/Ana@guemes/portada.png");
  // la descripción larga entra como texto, nunca como HTML
  const dt = det.querySelector("details"); dt.open = true; dt.dispatchEvent(new dom.window.Event("toggle")); await new Promise((r) => setTimeout(r, 10));
  assert.match(dt.querySelector("pre").textContent, /<img src=x onerror=alert\(1\)> Texto largo/); assert.equal(dt.querySelectorAll("img").length, 0);
  // una versión bloqueada por sha256 no ofrece descarga
  box.value = "shamalo"; box.dispatchEvent(new dom.window.Event("input")); q(".tarjeta")[0].click();
  assert.equal(d.querySelectorAll("#detalle a.boton").length, 0); assert.match(d.querySelector("#detalle .aviso-error").textContent, /no se puede instalar: bloqueado por sha256/);
  // la entrada de la trampa no ofrece descarga ni imágenes ajenas
  box.value = "trampa"; box.dispatchEvent(new dom.window.Event("input")); q(".tarjeta")[0].click();
  assert.equal(d.querySelectorAll("#detalle a.boton").length, 0); assert.equal(d.querySelectorAll("#detalle img").length, 0); assert.equal(d.querySelectorAll("details").length, 0);
}
{ // enlace directo a un paquete y a uno oculto
  const { d } = await page("?indice=" + encodeURIComponent(IDX), served(DATA()), "#Ana@armas");
  assert.equal(d.querySelector("#detalle h2").textContent, "Armas de época"); assert.ok(d.querySelector(".etiqueta.experimental"));
  const { d: d2 } = await page("?indice=" + encodeURIComponent(IDX), served(DATA()), "#Mala@malo"); assert.ok(d2.getElementById("detalle").hidden);
}
console.log("galeria_node: interfaz OK");
