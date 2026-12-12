// Corre `armar` de una receta con color y 3MF de Bambu bajo Pyodide en Node, por el mismo camino que la página (addCatalog, armar).
// Uso: node --max-old-space-size=6144 tools/g2c_color.mjs <carpeta-pyodide> <CATALOGO> <RECETA> <OUT>
// Escribe OUT/wasm.json ({informe, archivos}) y OUT/wasm.zip. Requiere web/wheels/ (scripts/build_web.sh). Lo compara `python tools/g2c_color.py comparar OUT`.
import { pathToFileURL } from "node:url";
import { resolve, join, relative } from "node:path";
import { readFileSync, writeFileSync, readdirSync, mkdirSync } from "node:fs";
import { createEngine } from "../web/engine.js";
import { PYODIDE_PACKAGES, MICROPIP_PACKAGES } from "../web/config.js";

const [dir, cat, receta, out] = process.argv.slice(2);
if (!dir || !cat || !receta || !out) { console.error("uso: node g2c_color.mjs <carpeta-pyodide> <catalogo> <receta> <OUT>"); process.exit(2); }
const base = resolve(dir);
const { loadPyodide } = await import(pathToFileURL(resolve(base, "pyodide.mjs")).href);
const wheelsDir = resolve(import.meta.dirname, "../web/wheels");
const man = JSON.parse(readFileSync(resolve(wheelsDir, "manifest.json")));
const files = [...man.extra, man.engine];
const eng = await createEngine({
  loadPyodide, indexURL: base + "/", pyodidePackages: PYODIDE_PACKAGES, pypiPackages: MICROPIP_PACKAGES,
  wheelUrls: files.map((f) => `emfs:/tmp/${f}`),
  prepare: (py) => files.forEach((f) => py.FS.writeFile(`/tmp/${f}`, readFileSync(resolve(wheelsDir, f)))),
  progress: () => {},
});
const catFiles = {};
const walk = (d) => { for (const e of readdirSync(d, { withFileTypes: true })) {
  if (e.name === ".git" || e.name === "previews") continue;                  // las vistas previas no las usa el motor
  const p = join(d, e.name);
  if (e.isDirectory()) walk(p); else catFiles[relative(resolve(cat), p).split("\\").join("/")] = new Uint8Array(readFileSync(p)); } };
walk(resolve(cat));
const ci = eng.addCatalog(catFiles);
console.log(`catálogo: línea ${ci.linea?.nombre}, ${ci.archivos} archivos, ${(ci.bytes / 1048576).toFixed(1)} MB`);
const t0 = performance.now();
const r = eng.armar(readFileSync(resolve(receta), "utf-8"), { bambu: { max_colors: 8, min_area_pct: 0.5 }, onMessage: () => {} });
mkdirSync(out, { recursive: true });
writeFileSync(join(out, "wasm.json"), JSON.stringify({ informe: JSON.parse(r.informe), archivos: r.archivos }));
writeFileSync(join(out, "wasm.zip"), r.zip);
console.log(`armar: ${((performance.now() - t0) / 1000).toFixed(1)} s, ${r.archivos.length} archivos, zip ${(r.zip.byteLength / 1048576).toFixed(1)} MB, memoria WASM ${Math.round(eng.py._module.HEAP8.length / 1048576)} MB`);
