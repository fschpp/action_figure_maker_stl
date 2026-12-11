// Corre UNA figura de la puerta G2b bajo Pyodide en Node, por el mismo camino que la página (load_stl, adjuntos, build).
// Uso: node --max-old-space-size=4096 tools/g2b_figuras.mjs <carpeta-pyodide> <OUT> <figura>
// Lee OUT/manifest.json (lo escribe `python tools/g2b_figuras.py preparar OUT`) y escribe OUT/<figura>_wasm.json (el `validacion` del informe).
// Requiere web/wheels/ (scripts/build_web.sh).
import { pathToFileURL } from "node:url";
import { resolve, join } from "node:path";
import { readFileSync, writeFileSync } from "node:fs";
import { createEngine } from "../web/engine.js";
import { PYODIDE_PACKAGES, MICROPIP_PACKAGES } from "../web/config.js";

const [dir, out, fig] = process.argv.slice(2);
if (!dir || !out || !fig) { console.error("uso: node g2b_figuras.mjs <carpeta-pyodide> <OUT> <figura>"); process.exit(2); }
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
const { stl, proyecto } = JSON.parse(readFileSync(join(out, "manifest.json")))[fig];
const t0 = performance.now();
const info = eng.loadStl(new Uint8Array(readFileSync(stl)));
const project = readFileSync(proyecto, "utf-8");
const faltan = eng.projectFiles(project);
console.log(`${fig}: ${info.triangulos} triángulos; archivos que cita: ${JSON.stringify(faltan.archivos ?? faltan).slice(0, 200)}`);
const r = eng.build(project, { name: fig, onMessage: () => {} });
const val = JSON.parse(r.informe).validacion;
writeFileSync(join(out, `${fig}_wasm.json`), JSON.stringify(val));
console.log(`${fig}: listo en ${((performance.now() - t0) / 1000).toFixed(1)} s, ok=${val.ok}, memoria WASM ${Math.round(eng.py._module.HEAP8.length / 1048576)} MB`);
