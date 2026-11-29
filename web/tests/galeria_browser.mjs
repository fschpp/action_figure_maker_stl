// Prueba de la galería de catálogos en línea (web/catalogo/, D27) en un navegador REAL (Chrome headless + playwright-core).
// Complementa a galeria_node.mjs (jsdom): acá corre el módulo ES de verdad, con CSS, `fetch`, el hash de la URL, imágenes y el
// bloqueo de lo que no sea del origen del índice. Un servidor local sirve web/ y un `data/index.json` de prueba.
//
// Uso:   node web/tests/galeria_browser.mjs
// Env:   PW_DIR           carpeta con node_modules/playwright-core (por defecto, la raíz del repo)
//        CHROME           ejecutable de Chrome (por defecto /usr/bin/google-chrome o el canal «chrome»)
//        GALERIA_SERVIR=1 no corre las pruebas: deja el servidor en marcha y escribe la URL para probar a mano en tu navegador
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import zlib from "node:zlib";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, "..");
const sha = (c) => c.repeat(64);

// ---------- PNG mínimo (portada de prueba, 8 × 6 px) ----------
function png(w, h, rgb) {
  const crc = (buf) => { let c, t = []; for (let n = 0; n < 256; n++) { c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    let x = 0xffffffff; for (const b of buf) x = t[(x ^ b) & 255] ^ (x >>> 8); return (x ^ 0xffffffff) >>> 0; };
  const chunk = (type, data) => { const len = Buffer.alloc(4); len.writeUInt32BE(data.length); const td = Buffer.concat([Buffer.from(type), data]); const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([len, td, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  const raw = Buffer.concat(Array.from({ length: h }, () => Buffer.concat([Buffer.from([0]), Buffer.from(Array.from({ length: w }, () => rgb).flat())])));
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", zlib.deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}

// ---------- Índice de prueba ----------
const rel = (version, c, extra = {}) => ({ version, tag: "v" + version, prerelease: false, publicado: "2026-11-20T10:00:00Z",
  zip: { nombre: `x-${version}.zip`, url: `https://github.com/o/r/releases/download/v${version}/x-${version}.zip`, tamano: 18_000_000, sha256: sha(c) }, ...extra });
const E = (id, o = {}) => ({ folder: `Ana@${id}`, id, nombre: id.toUpperCase(), autor: "Ana", categorias: ["heroes"], etiquetas: [], licencia: "CC-BY-4.0", origen: "propia",
  tipo: "heroe", linea: { nombre: "proceres-127", altura_mm: 127 }, update_check: "ok", descargas: { total: 10, reciente: 2, ventana_dias: 30, as_of: "2026-11-28" }, latest: rel("1.0.0", "a"), ...o });
const INDEX = {
  schema_version: 1, generado: "2026-11-28T03:00:00Z", cantidad: 6, categorias: ["heroes", "lineas"], clave_nueva: { x: 1 },
  paquetes: [
    E("guemes", { nombre: "Güemes", etiquetas: ["prócer"], descargas: { total: 120, reciente: 9, ventana_dias: 30, as_of: "x" }, latest: rel("1.2.0", "b"),
      portada: "paquetes/Ana@guemes/portada.png", descripcion_url: "paquetes/Ana@guemes/descripcion.md", github: "ana/guemes", descripcion: "Héroe completo." }),
    E("base", { nombre: "Base 127", tipo: "linea", categorias: ["lineas"], descargas: null, licencia: "CC0-1.0" }),
    E("armas", { nombre: "Armas de época", tipo: "piezas", licencia: "CC-BY-NC-4.0", experimental: true }),
    E("caido", { nombre: "Caído", update_check: "inaccesible" }),
    E("malo", { nombre: "Malo", folder: "Mala@malo", autor: "Mala" }),
    E("trampa", { nombre: "Trampa", portada: "https://evil.example.com/x.png", latest: rel("1.0.0", "e", { zip: { nombre: "t.zip", url: "javascript:alert(1)", tamano: 5, sha256: sha("e") } }) }),
  ],
  bloqueados: [{ autor: "Mala", motivo: "reclamo", fecha: "2026-11-01" }],
};
// La descripción trae HTML a propósito: tiene que verse como texto, nunca ejecutarse.
const DESCRIPCION = 'Héroe de prueba.\n<img src="x" onerror="window.__pwned=1"><script>window.__pwned=1</script>\n';

// ---------- Servidor: web/ + /data/… ----------
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png", ".md": "text/plain; charset=utf-8" };
let currentIndex = () => JSON.stringify(INDEX), indexStatus = 200;
const hits = [];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://x"); hits.push(url.pathname);
  const send = (code, type, body) => { res.writeHead(code, { "content-type": type }); res.end(body); };
  if (url.pathname === "/data/index.json") return indexStatus === 200 ? send(200, MIME[".json"], currentIndex()) : send(indexStatus, "text/plain", "x");
  if (url.pathname === "/data/paquetes/Ana@guemes/portada.png") return send(200, MIME[".png"], png(8, 6, [200, 80, 40]));
  if (url.pathname === "/data/paquetes/Ana@guemes/descripcion.md") return send(200, MIME[".md"], DESCRIPCION);
  const f = path.join(webDir, decodeURIComponent(url.pathname.endsWith("/") ? url.pathname + "index.html" : url.pathname));
  if (!f.startsWith(webDir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return send(404, "text/plain", "no");
  send(200, MIME[path.extname(f)] ?? "application/octet-stream", fs.readFileSync(f));
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${server.address().port}`;
const INDEX_URL = `${base}/data/index.json`;
const PAGE = `${base}/catalogo/index.html?indice=${encodeURIComponent(INDEX_URL)}`;

if (process.env.GALERIA_SERVIR) {
  console.log(`Galería de prueba:  ${PAGE}\n(Ctrl+C para cerrar)`);
  await new Promise(() => {});
}

// ---------- Navegador ----------
const pwDir = process.env.PW_DIR ?? path.resolve(webDir, "..");
const { chromium } = createRequire(path.join(pwDir, "x.js"))("playwright-core");
const exe = process.env.CHROME ?? (fs.existsSync("/usr/bin/google-chrome") ? "/usr/bin/google-chrome" : undefined);
const browser = await chromium.launch({ headless: true, ...(exe ? { executablePath: exe } : { channel: "chrome" }),
  args: ["--no-sandbox", "--disable-background-networking", "--proxy-server=direct://", "--proxy-bypass-list=*"], timeout: 30000 });

let failures = 0;
async function test(name, fn, ctxOpts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1100, height: 900 }, ...ctxOpts });
  const page = await ctx.newPage(); page.setDefaultTimeout(8000);
  const errors = [], foreign = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 404/.test(m.text())) errors.push("console: " + m.text()); });   // los 404 se cuentan aparte (con su URL); el favicon no importa
  page.on("request", (r) => { if (!r.url().startsWith(base)) foreign.push(r.url()); });
  page.on("response", (r) => { if (r.status() === 404 && !r.url().endsWith("/favicon.ico")) errors.push("404: " + r.url()); });
  hits.length = 0;
  try { await fn(page, { errors, foreign }); console.log("ok   " + name); }
  catch (err) { failures++; console.log("FAIL " + name + "\n     " + String(err.stack ?? err).split("\n").slice(0, 14).join("\n     ")); }
  await ctx.close();
}
const names = (page) => page.$$eval("#lista .tit", (n) => n.map((x) => x.textContent));

await test("carga el índice, oculta lo inaccesible y lo bloqueado, y no pide nada fuera del origen", async (page, { errors, foreign }) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  assert.deepEqual((await names(page)).sort(), ["Armas de época", "Base 127", "Güemes", "Trampa"]);   // sin Caído (inaccesible) ni Malo (autor bloqueado)
  assert.equal(await page.textContent("#cuenta"), "4 paquetes");
  assert.deepEqual((await names(page))[0], "Güemes");                         // «Más descargados»: 120 primero; null (Base) al final
  assert.equal((await names(page)).at(-1), "Base 127");
  assert.deepEqual(errors, []); assert.deepEqual(foreign, []);                 // ni un pedido a evil.example.com ni a otro host
  assert.ok(!hits.some((h) => h.includes("evil")));
});

await test("filtros y búsqueda", async (page) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  await page.fill("#f-texto", "güemes"); assert.deepEqual(await names(page), ["Güemes"]);
  await page.fill("#f-texto", "zzz"); assert.match(await page.textContent("#lista"), /Ningún paquete coincide/);
  await page.fill("#f-texto", ""); await page.selectOption("#f-tipo", "linea"); assert.deepEqual(await names(page), ["Base 127"]);
  await page.selectOption("#f-tipo", ""); await page.selectOption("#f-licencia", "CC-BY-NC-4.0"); assert.deepEqual(await names(page), ["Armas de época"]);
  await page.selectOption("#f-licencia", ""); await page.selectOption("#f-orden", "nombre"); assert.equal((await names(page))[0], "Armas de época");
});

await test("ficha: portada real, descarga como enlace, comando, hash en la URL", async (page, { errors, foreign }) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  await page.click("#lista .tarjeta >> text=Güemes");
  await page.waitForSelector("#detalle img.portada");
  assert.ok(await page.$eval("#detalle img.portada", (i) => i.complete && i.naturalWidth === 8), "la portada del propio índice se carga");
  assert.equal(await page.$eval("#detalle a.boton", (a) => a.href), "https://github.com/o/r/releases/download/v1.2.0/x-1.2.0.zip");   // enlace directo: no necesita CORS
  assert.equal(await page.$eval("#detalle a.boton", (a) => a.rel), "noopener noreferrer");
  assert.match(await page.textContent("#detalle .cmd"), /afm catalogo remoto instalar .*guemes/);
  assert.match(await page.textContent("#detalle"), /Listado no verificado/);
  assert.equal(new URL(page.url()).hash, "#Ana@guemes");
  await page.goto(PAGE + "#Ana@base"); await page.waitForSelector("#detalle h2");               // enlace directo a una ficha
  assert.equal(await page.textContent("#detalle h2"), "Base 127");
  assert.deepEqual(errors, []); assert.deepEqual(foreign, []);
});

await test("la descripción larga se muestra como TEXTO (el HTML del autor no se ejecuta)", async (page, { errors }) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  await page.click("#lista .tarjeta >> text=Güemes");
  await page.click("#detalle summary");
  await page.waitForFunction(() => document.querySelector("#detalle pre.descripcion")?.dataset.listo === "1");
  assert.match(await page.textContent("#detalle pre.descripcion"), /<script>window\.__pwned=1<\/script>/);   // visible como texto
  assert.equal(await page.$$eval("#detalle pre.descripcion img, #detalle pre.descripcion script", (n) => n.length), 0);
  assert.equal(await page.evaluate(() => window.__pwned), undefined);
  assert.deepEqual(errors, []);
});

await test("entradas hostiles: sin portada ajena ni descarga con javascript:", async (page, { foreign }) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  await page.click("#lista .tarjeta >> text=Trampa");
  assert.equal(await page.$$eval("#detalle img", (n) => n.length), 0);
  assert.equal(await page.$$eval("#detalle a.boton", (n) => n.filter((a) => a.href.startsWith("javascript:")).length), 0);
  assert.deepEqual(foreign, []);
});

await test("sin índice configurado (DEFAULT_INDEX vacío): mensaje claro, sin filtros", async (page) => {
  await page.goto(`${base}/catalogo/index.html`);
  await page.waitForSelector("#estado:not([hidden])");
  assert.match(await page.textContent("#estado"), /Todavía no hay un índice/);
  assert.equal(await page.$eval("#filtros", (f) => f.hidden), true);
});

await test("índice inválido, caído o de formato futuro: error legible, sin romper la página", async (page, { errors }) => {
  const say = async () => { await page.goto(PAGE); await page.waitForSelector("#estado:not([hidden])"); return page.textContent("#estado"); };
  indexStatus = 503; assert.match(await say(), /No se pudo leer el índice \(HTTP 503\)/); indexStatus = 200;
  currentIndex = () => JSON.stringify({ ...INDEX, schema_version: 2 }); assert.match(await say(), /schema_version|versión|actualiz/i);
  currentIndex = () => "no es json"; assert.match(await say(), /No se pudo leer el índice/);
  currentIndex = () => JSON.stringify(INDEX);
  assert.ok(errors.every((e) => /503|Failed to load resource/.test(e)), errors.join("\n"));        // el 503 que provocamos; nada más
});

await test("http a un host que no es localhost se rechaza (solo https)", async (page) => {
  await page.goto(`${base}/catalogo/index.html?indice=${encodeURIComponent("http://evil.example.com/data/index.json")}`);
  await page.waitForSelector("#estado:not([hidden])");
  assert.match(await page.textContent("#estado"), /no es válida/);
});

await test("celular: sin scroll horizontal; modo oscuro legible", async (page) => {
  await page.goto(PAGE); await page.waitForSelector("#lista .tarjeta");
  await page.click("#lista .tarjeta >> text=Güemes"); await page.waitForSelector("#detalle h2");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "scrollWidth > ancho de la ventana");
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor), fg = await page.evaluate(() => getComputedStyle(document.body).color);
  const lum = (c) => { const [r, g, b] = c.match(/\d+/g).map(Number); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  assert.ok(lum(bg) < lum(fg), `modo oscuro: fondo ${bg} debería ser más oscuro que el texto ${fg}`);
}, { viewport: { width: 375, height: 800 }, colorScheme: "dark" });

await browser.close(); server.close();
if (failures) { console.error(`\n${failures} prueba(s) fallaron`); process.exit(1); }
console.log("\nGalería en navegador real: todo ok");
