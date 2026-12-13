// «Cancelar» con Pyodide REAL en Chrome headless: web/tests/browser_dom.mjs lo prueba con un motor simulado; aquí el worker es el de
// verdad (web/worker.js + Pyodide + los wheels). Flujo: cargar la figura sintética y su proyecto → «Generar» → «Cancelar» a mitad de
// la corrida → la página queda libre enseguida → «Generar» otra vez: el worker nuevo inicia el motor, recibe de nuevo el STL y termina.
//
// Uso:   node web/tests/browser_cancel_real.mjs <muneco.stl> <muneco.proyecto>
// Env:   PW_DIR       carpeta con node_modules/playwright-core (por defecto, la raíz del repo)
//        THREE_DIR    carpeta de `three` (node_modules/three); sin ella se usa el CDN
//        BROWSER      «chromium» (por defecto, Chrome) o «firefox» (el navegador del dueño; hay que instalarlo: npx playwright-core install firefox)
//        CHROME       ejecutable de Chrome (por defecto /usr/bin/google-chrome o el canal «chrome»)
//        PYODIDE_DIR  distribución local de Pyodide (la carpeta con pyodide.mjs); sin ella se usa el CDN
//        WHEELS_DIR   carpeta con manifest.json y los wheels (por defecto web/wheels)
// PyPI (micropip) se pide desde Node: el navegador del sandbox no tiene red directa.
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, "..");
const [stlPath, projPath] = process.argv.slice(2);
if (!stlPath || !projPath) { console.error("uso: node browser_cancel_real.mjs <figura.stl> <proyecto>"); process.exit(2); }
const { chromium, firefox } = createRequire(path.join(process.env.PW_DIR ?? path.resolve(webDir, ".."), "x.js"))("playwright-core");
const wheelsDir = process.env.WHEELS_DIR ? path.resolve(process.env.WHEELS_DIR) : path.join(webDir, "wheels");
const pyodideDir = process.env.PYODIDE_DIR ? path.resolve(process.env.PYODIDE_DIR) : null;

const MIME = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".whl": "application/octet-stream" };
const server = http.createServer((req, res) => {
  const p = new URL(req.url, "http://x").pathname;
  const f = p.startsWith("/wheels/") ? path.join(wheelsDir, p.slice(8)) : path.join(webDir, p === "/" ? "index.html" : p);
  if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end("no"); }
  res.writeHead(200, { "content-type": MIME[path.extname(f)] ?? "application/octet-stream", "cache-control": "no-store" });
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${server.address().port}/`;

const useFirefox = (process.env.BROWSER ?? "chromium") === "firefox";
const exe = process.env.CHROME ?? (fs.existsSync("/usr/bin/google-chrome") ? "/usr/bin/google-chrome" : undefined);
const browser = useFirefox
  ? await firefox.launch({ headless: true, timeout: 60000 })
  : await chromium.launch({
    headless: true, ...(exe ? { executablePath: exe } : { channel: "chrome" }),
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-sandbox",
      "--disable-background-networking", "--proxy-server=direct://", "--proxy-bypass-list=*"],
    timeout: 30000,
  });
console.log(`navegador: ${useFirefox ? "Firefox" : "Chrome"} ${browser.version()}`);
const page = await (await browser.newContext({ viewport: { width: 1000, height: 1400 } })).newPage();
page.setDefaultTimeout(30000);
const errors = [];
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (m) => { if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errors.push("console: " + m.text()); });
page.on("response", (r) => { if (r.status() >= 400 && !/\/(version\.json|build-info\.js)/.test(r.url())) errors.push(`HTTP ${r.status()}: ${r.url()}`); });   // el 404 de version.json es el sitio sin estampar

await page.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
  const dir = process.env.THREE_DIR; if (!dir) return r.continue();
  const f = path.join(dir, r.request().url().match(/three@[^/]+\/(.*)$/)[1]);
  return fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.fulfill({ status: 404, body: "" });
});
await page.route(/cdn\.jsdelivr\.net\/pyodide\/v[^/]+\/full\/(.*)$/, (r) => {
  if (!pyodideDir) return r.continue();
  const f = path.join(pyodideDir, r.request().url().match(/\/full\/([^?#]*)/)[1]);
  if (!fs.existsSync(f)) return r.fulfill({ status: 404, body: "" });
  const ext = path.extname(f);
  return r.fulfill({ contentType: ext === ".wasm" ? "application/wasm" : MIME[ext] ?? "application/octet-stream", body: fs.readFileSync(f),
    headers: { "access-control-allow-origin": "*" } });
});
await page.route(/^https:\/\/(pypi\.org|files\.pythonhosted\.org)\//, async (r) => {          // micropip: se baja con Node y se entrega a la página
  const resp = await fetch(r.request().url(), { headers: { accept: r.request().headers()["accept"] ?? "*/*" } });
  await r.fulfill({ status: resp.status, body: Buffer.from(await resp.arrayBuffer()),
    headers: { "content-type": resp.headers.get("content-type") ?? "application/octet-stream", "access-control-allow-origin": "*" } });
});
await page.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));

let passed = 0;
const step = async (name, fn) => {
  try { await fn(); passed++; console.log("  ✓ " + name); }
  catch (e) {
    console.error("  ✗ " + name + "\n    " + (e.stack ?? e).toString().split("\n").slice(0, 6).join("\n    "));
    console.error("    log de la página: " + (await page.locator("#log").innerText().catch(() => "")).trim().split("\n").slice(-5).join(" | "));
    if (errors.length) console.error("    errores: " + errors.slice(-3).join(" | "));
    process.exitCode = 1;
  }
};
const logText = () => page.locator("#log").innerText();
const waitLog = (needle, ms) => page.waitForFunction((n) => document.querySelector("#log").textContent.includes(n), needle, { timeout: ms });

await page.goto(base);
const irA = (paso) => page.locator(`.paso[data-step="${paso}"]`).click();   // cada control vive en el panel de su paso (armazón del escritorio)
await page.locator("#stl").setInputFiles(stlPath);
await page.locator("#proj").setInputFiles(projPath);
await page.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent, null, { timeout: 360000 });   // el STL ya pasó por el motor

let tCancel = 0;
await step("«Generar» arranca el motor real y entra en las etapas; «Cancelar» corta a mitad de la corrida", async () => {
  await irA("generar");
  await page.locator("#build").click();
  await waitLog("Separando", 360000);                                       // Pyodide cargó y la corrida va por la primera etapa
  assert.equal(await page.locator("#cancel").isVisible(), true);
  tCancel = Date.now();
  await page.locator("#cancel").click();
  await waitLog("Cancelado", 15000);
});

await step("la página queda libre enseguida (menos de 5 s) y sin error", async () => {
  await page.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#cancel").hidden);
  const libre = (Date.now() - tCancel) / 1000;
  assert.ok(libre < 5, `tardó ${libre.toFixed(1)} s en quedar libre`);
  assert.doesNotMatch(await logText(), /Error:/);
  console.log(`    libre a los ${libre.toFixed(1)} s`);
});

await step("«Generar» otra vez: el motor nuevo recibe de nuevo el STL y termina la figura", async () => {
  await irA("generar");
  await page.locator("#build").click();
  await page.waitForFunction(() => /Listo en|Error:/.test(document.querySelector("#log").textContent), null, { timeout: 600000 });
  const lg = await logText();
  assert.doesNotMatch(lg, /Error:/, "la corrida de después de cancelar dio error: " + lg.slice(-300));
  assert.match(lg, /Motor cargado en/, "el worker nuevo no volvió a iniciar el motor");
  assert.equal(await page.locator("#result").isVisible(), true);
  assert.match(await page.locator("#download").getAttribute("href"), /^blob:/, "no hay ZIP para descargar");
});

await step("ningún error de JavaScript ni de consola", async () => {
  assert.deepEqual(errors, []);
});

await browser.close(); server.close();
console.log(process.exitCode ? "browser_cancel_real: FALLÓ" : `browser_cancel_real: OK (${passed} pasos)`);
