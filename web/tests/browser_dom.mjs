// Prueba de navegador (Chrome headless + playwright-core) del DOM, el visor three.js, los clics y el slider de pose.
// El motor Python NO se carga: `worker.js` se reemplaza por un stub con el mismo protocolo (init, load_stl, frame, new_limb,
// new_head, new_waist, limb_editor, preview_pose, build, demo). Pyodide real ya lo cubre web/tests/engine_node.mjs; aquí se prueba
// todo lo que hace la página salvo el motor.
//
// Uso:   node web/tests/browser_dom.mjs
// Env:   PW_DIR     carpeta con node_modules/playwright-core (por defecto, la raíz del repo)
//        THREE_DIR  carpeta de `three` (node_modules/three): si está, las peticiones al CDN se sirven de ahí (sin red)
//        CHROME     ejecutable de Chrome (por defecto, el canal «chrome» de Playwright o /usr/bin/google-chrome)
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import zlib from "node:zlib";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { bounds, fitView, toScreen } from "../polygon-editor.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, "..");
const pwDir = process.env.PW_DIR ?? path.resolve(webDir, "..");
const { chromium } = createRequire(path.join(pwDir, "x.js"))("playwright-core");

// ---------- Archivos de prueba ----------
// Caja 40 × 20 × 100 mm (STL ASCII, 12 triángulos), con Z arriba y el frente hacia −Y.
function boxStl(x = 20, y = 10, z = 50) {
  const v = (sx, sy, sz) => [sx * x, sy * y, sz * z + z];
  const quads = [[[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1]], [[-1, 1, -1], [-1, 1, 1], [1, 1, 1], [1, 1, -1]],
    [[-1, -1, -1], [-1, -1, 1], [-1, 1, 1], [-1, 1, -1]], [[1, -1, -1], [1, 1, -1], [1, 1, 1], [1, -1, 1]],
    [[-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], [[-1, -1, -1], [-1, 1, -1], [1, 1, -1], [1, -1, -1]]];
  let s = "solid caja\n";
  for (const q of quads) for (const t of [[0, 1, 2], [0, 2, 3]]) {
    s += "facet normal 0 0 0\nouter loop\n" + t.map((i) => `vertex ${v(...q[i]).join(" ")}\n`).join("") + "endloop\nendfacet\n";
  }
  return Buffer.from(s + "endsolid caja\n");
}
const PROJECT = JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100 }, limbs: [] });

// Worker de mentira: misma interfaz que web/worker.js. `build` devuelve el proyecto recibido dentro del informe.
const STUB_WORKER = `
let stlCargado = false;   // ¿este worker ya recibió un STL? (un worker nuevo, tras «Cancelar», arranca vacío)
const catalogo = [];   // rutas recibidas con add_catalog (un worker nuevo, tras «Cancelar», arranca sin catálogo)
const nuevos = new Map(), leidos = new Set();   // archivos que «crea» este worker (new_catalog, catalog_add) y los que la página ya leyó
let ultimoAdd = null;
const adjuntos = [];   // nombres recibidos con add_file (el build los devuelve en «avisos» para poder comprobarlos)
self.onmessage = (ev) => {
  const { id, type } = ev.data;
  const post = (value, transfer = []) => self.postMessage({ id, type: "result", value }, transfer);
  if (type === "init") return post("ok");
  if (type === "load_stl") stlCargado = true;
  if (type === "load_stl") {   // el STL «pesado» tarda 1500 ms (margen para un navegador lento con el visor dibujando por software): da tiempo a intentar otras acciones mientras carga
    const heavy = ev.data.bytes.length > 5000;
    return setTimeout(() => post({ triangulos: heavy ? 20000 : 12, alto_mm: 100, estanca: true, avisos: [], z_arriba: true, pesado: heavy }), heavy ? 1500 : 0);
  }
  if (type === "add_file") { adjuntos.push(ev.data.name + ":" + ev.data.bytes.length); return post({ adjuntos: [ev.data.name], guardados: [ev.data.name] }); }
  if (type === "decimate_stl") return post({ info: { triangulos: 10000, triangulos_antes: 20000, reducido: true, alto_mm: 100, estanca: true, avisos: [], z_arriba: true, pesado: false }, stl: new TextEncoder().encode("solid t\\nfacet normal 0 0 0\\nouter loop\\nvertex 0 0 0\\nvertex 10 0 0\\nvertex 0 0 10\\nendloop\\nendfacet\\nendsolid t\\n") });
  if (type === "make_test_coupons") return post({ zip: new Uint8Array([80, 75, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]), archivos: ["probetas.stl", "probetas.txt"], informe: { texto: "tipo=" + ev.data.opts.tipo + " b=" + ev.data.opts.boquilla } });
  if (type === "scale_project") { const p = JSON.parse(ev.data.project); const antes = p.params.ref_height; p.params.ref_height = ev.data.ref_height; p.escalado = { de: antes, a: ev.data.ref_height }; return post(JSON.stringify(p)); }
  if (type === "joint_profile") return post({ title: "Tipo de articulación por lugar", help: "Ayuda de prueba", default_label: "El de siempre", visto: ev.data.params, slots: [
    { slot: "hombro", label: "Hombro", types: [
      { id: "ball", label: "Rótula", fields: [{ name: "ball_d", label: "Ø de la bola", kind: "float", default: 7, lo: 4, hi: 12, step: 0.1, decimals: 1 }, { name: "half_angle", label: "Semiángulo", kind: "float", default: 20, lo: 5, hi: 45, step: 1, decimals: 0 }] },
      { id: "detent", label: "Clic", fields: [{ name: "n_notches", label: "Muescas", kind: "int", default: 4, lo: 2, hi: 12, step: 1, decimals: 0 }] }] },
    { slot: "codo", label: "Codo", types: [{ id: "hinge", label: "Bisagra", fields: [] }, { id: "double_hinge", label: "Doble pivote", fields: [] }] }] });
  if (type === "new_joint") { const l = JSON.parse(ev.data.project).limbs.find((x) => x.name === ev.data.limb); if (!l) throw new Error("sin miembro"); return post({ name: l.kind === "leg" ? "rodilla" : "codo", limb: ev.data.limb, kind: l.kind === "leg" ? "knee" : "elbow", stub: true, points: ev.data.points }); }
  if (type === "frame") return post({ k: 1, offset: [0, 0, 0], ref_height: 100 });
  if (type === "new_limb") return post({ name: ev.data.name, kind: ev.data.kind, stub: true, points: ev.data.points });
  if (type === "new_limb_sym") return post({ name: ev.data.name, kind: ev.data.kind, stub: true, sym: true, offset: ev.data.offset });
  if (type === "new_head" || type === "new_waist") return post({ plane: { name: type, origin: ev.data.points[0], normal: [0, 0, 1] } });
  if (type === "limb_editor" && (ev.data.which ?? 1) > 1) { const w = ev.data.which; return post({ nombre: ev.data.name, tipo: "arm", which: w, plane_name: w === 2 ? "frente" : "arriba", origin: [0, 5, 0], u: [1, 0, 0], v: w === 2 ? [0, 0, 1] : [0, 1, 0], normal: w === 2 ? [0, 1, 0] : [0, 0, 1], thickness: null,
    silueta: [{ exterior: [[-5, -5], [30, -5], [30, 70], [-5, 70]], holes: [] }], polygon: [], propuesta: [[0, 0], [20, 0], [20, 60], [0, 60]], aviso: null }); }
  if (type === "apply_limb_cut") { const l = JSON.parse(ev.data.project).limbs.find((x) => x.name === ev.data.name); if (!l) throw new Error("sin miembro"); return post({ ...l, [ev.data.which === 2 ? "cross" : "cross2"]: { plane: ev.data.plane, polygon: ev.data.polygon, thickness: 5 } }); }
  if (type === "limb_editor") return post({ nombre: ev.data.name, tipo: "arm", origin: [0, 0, 0], u: [1, 0, 0], v: [0, 0, 1], normal: [0, -1, 0],
    silueta: [{ exterior: [[-5, -5], [30, -5], [30, 70], [-5, 70]], holes: [] }], polygon: [], propuesta: [[0, 0], [20, 0], [20, 60], [0, 60]], aviso: null });
  if (type === "pin_editor") { const l = JSON.parse(ev.data.project).limbs.find((x) => x.name === ev.data.name); if (!l) throw new Error("sin miembro"); const pc = l.pin_center ? [l.pin_center[0], l.pin_center[2]] : [10, 15];
    return post({ nombre: ev.data.name, tipo: "arm", origin: [0, 0, 0], u: [1, 0, 0], v: [0, 0, 1], normal: [0, 1, 0], outward: [0, -1, 0], face: [{ exterior: [[0, 0], [20, 0], [20, 30], [0, 30], [0, 0]], holes: [] }], area: 600, auto: !l.pin_center,
      center: pc, default: [10, 15], pin: { shaft_d: JSON.parse(ev.data.project).params?.shoulder_pin?.shaft_d ?? 4, shaft_len: 3, head_d: JSON.parse(ev.data.project).params?.shoulder_pin?.head_d ?? 8, head_h: 2 }, clearance: 0.3, min_wall: 0.8, widest: { uv: [10, 15], d: 20 }, reach: null,
      keys: { shaft_d: "shoulder_pin.shaft_d", head_d: "shoulder_pin.head_d" }, lo_shaft: 1, lo_head: 2,
      aim: catalogo.length ? { catalogo: "ejemplo", lectura: { uv: pc, nivel: "ok", contador: "torsos 3/4 · brazos 17/21", motivo: null } } : null }); }
  if (type === "joint_pin_editor") { const sp = JSON.parse(ev.data.project)[ev.data.lugar === "cuello" ? "head" : "waist"]; if (!sp) throw new Error("sin plano"); const pc = sp.pin_center ? [-sp.pin_center[0], sp.pin_center[1]] : [0, 1];
    return post({ nombre: ev.data.lugar, tipo: "arm", origin: [0, 0, 60], u: [-1, 0, 0], v: [0, 1, 0], normal: [0, 0, 1], outward: [0, 0, 1], face: [{ exterior: [[-10, -6], [10, -6], [10, 6], [-10, 6], [-10, -6]], holes: [] }], area: 240, auto: !sp.pin_center,
      center: pc, default: [0, 1], pin: { shaft_d: 4, shaft_len: 3, head_d: 8, head_h: 2 }, clearance: 0.3, min_wall: 0.8, widest: { uv: [0, 0], d: 12 }, reach: null,
      keys: { shaft_d: "neck_pin.shaft_d", head_d: "neck_pin.head_d" }, lo_shaft: 0, lo_head: 0, line: { p0: [0, 0], d: [0, 1] }, span: [-6, 6],
      aim: catalogo.length ? { catalogo: "ejemplo", lectura: { uv: pc, nivel: "ok", contador: "torsos 3/4 · cabezas 2/2", motivo: null } } : null }); }
  if (type === "pin_aim") { if (!catalogo.length) throw new Error("sin catálogo"); const op = ev.data.op;
    if (op === "heat") return post({ puntos: { ok: [[8, 10], [9, 10], [8, 11], [9, 11], [10, 10], [10, 11]], aviso: [[8, 12]], no: [[1, 1], [2, 1]] } });
    return post({ lectura: { uv: op === "snap" ? [12, 15] : ev.data.uv, nivel: "ok", contador: op === "snap" ? "torsos 4/4 · brazos 21/21" : "torsos 3/4 · brazos 17/21", motivo: null }, pedido: ev.data }); }
  if (type === "pin_fix") return post({ proposal: { uv: [6, 15], shaft_d: 2, head_d: 4, room: 12, moved_mm: 0 }, reason: "", room: 12 });
  if (type === "trim_editor") return post({ plano: ev.data.plane, name: "simetría", origin: [0, 0, 0], u: [0, 1, 0], v: [0, 0, 1], normal: [1, 0, 0],
    silueta: [{ exterior: [[-10, 0], [40, 0], [40, 100], [-10, 100]], holes: [] }] });
  if (type === "pivot_preview" || type === "pivot_flex") {
    const f = Math.min(95, Math.max(0, ev.data.flex ?? 95)), pc = type === "pivot_preview" ? JSON.parse(ev.data.project).limbs.find((l) => l.name === ev.data.name)?.pin_center : undefined;
    const mk = (dx) => ({ v: new Float32Array([dx, 0, 0, dx, 10, 0, dx, 0, 30]), i: new Uint32Array([0, 1, 2]) });
    const piezas = type === "pivot_preview" ? { torso: mk(0), brazo: mk(15) } : { brazo: mk(15 + f / 10) };
    return post({ limb: "brazo", tipo: "arm", mecanismo: "hongo", tallado_mm3: 244.6, tallado_pct: 1.4, rango: [0, 95], margen: 0.57, flex: f, colision_mm3: f > 90 ? 3.2 : 0,
      avisos: ["pared de 0.57 mm" + (pc !== undefined ? " pin_center=" + JSON.stringify(pc) : "")], piezas }, Object.values(piezas).flatMap((p) => [p.v.buffer, p.i.buffer]));
  }
  if (type === "preview_pose") {
    const a = ev.data.angle;
    const mk = (dx) => ({ v: new Float32Array([dx, 0, 0, dx, 10, 0, dx, 0, 30])   /* plano x = dx: se ve desde «Costado» */, i: new Uint32Array([0, 1, 2]) });
    const piezas = { torso: mk(0), pierna_izq: mk(15) };
    return post({ angulo: a, colisiones: a > 92 ? { pierna_izq: 1.5 } : {}, piezas },
      Object.values(piezas).flatMap((p) => [p.v.buffer, p.i.buffer]));
  }
  if (type === "bench") return post({ numpy_ms: 41, python_ms: 18, heap_mb: 120 });
  if (type === "new_project") return post(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100 }, limbs: [] }));
  if (type === "add_catalog") { catalogo.push(...Object.keys(ev.data.files)); return post({ archivos: catalogo.length }); }
  // Catalogar la figura cortada: el motor de mentira crea los archivos nuevos y la página los trae con catalog_changed / catalog_read.
  if (type === "new_catalog") {
    if (catalogo.some((r) => r.endsWith("linea.json"))) return self.postMessage({ id, type: "error", message: "ya hay un catálogo abierto" });
    nuevos.set(ev.data.nombre + "/linea.json", JSON.stringify({ nombre: ev.data.nombre, altura_mm: ev.data.altura_mm }));
    catalogo.push(ev.data.nombre + "/linea.json");
    return post({ linea: { nombre: ev.data.nombre, altura_mm: ev.data.altura_mm }, piezas: [] });
  }
  if (type === "catalog_add_options") return post({ prefijo: ev.data.name, cabeza_reemplazo: null, lugares: [
    { lugar: "cabeza", disponible: true, nota: "", existentes: [] },
    { lugar: "torso", disponible: true, nota: "", existentes: ["torso-" + ev.data.name + "-01@1"] },
    { lugar: "brazo", disponible: false, nota: "el proyecto no define un brazo", existentes: [] },
    { lugar: "pierna", disponible: true, nota: "", existentes: [] }] });
  if (type === "catalog_add") {
    if (!stlCargado) return self.postMessage({ id, type: "error", message: "el motor no tiene STL cargado" });
    self.postMessage({ type: "progress", stage: "Catalogando con " + catalogo.length + " archivos en el catálogo", pct: null });
    if (ev.data.project.includes("__colgar__")) return;            // nunca termina: para probar «Cancelar»
    ultimoAdd = { places: ev.data.places, new_version: ev.data.new_version, name: ev.data.name, catalogo: catalogo.length, project: ev.data.project.length };
    const piezas = ev.data.places.map((l) => ({ ref: l + "-" + ev.data.name + "-01@1", id: l + "-" + ev.data.name + "-01", version: 1, tipo: l }));
    for (const p of piezas) nuevos.set("prueba/piezas/" + p.tipo + "/" + p.ref + ".stl", "solid x\\nendsolid x\\n");
    for (const k of nuevos.keys()) if (!catalogo.includes(k)) catalogo.push(k);
    return post({ piezas, avisos: ["aviso de prueba"], catalogo: { linea: { nombre: "prueba", altura_mm: 100 }, piezas } });
  }
  if (type === "catalog_changed") return post([...nuevos.keys()].filter((k) => !leidos.has(k)).sort());
  if (type === "catalog_read") { leidos.add(ev.data.rel); const b = new TextEncoder().encode(nuevos.get(ev.data.rel)); return post(b.buffer, [b.buffer]); }
  if (type === "catalog_zip") { const b = new Uint8Array([80, 75, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]); return post({ zip: b, nombre: "prueba", ultimo: ultimoAdd }, [b.buffer]); }
  if (type === "armar") {
    self.postMessage({ type: "progress", stage: "Armando la figura…", pct: null });
    if (JSON.stringify(ev.data.receta).includes("__colgar__")) return;            // una figura que nunca termina: para probar «Cancelar»
    const zip = new Uint8Array([80, 75, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
    return post({ zip, archivos: ["piezas/torso.stl", "sucre_bambu.3mf"], informe: { validacion: { ok: true, armar: {
      personaje: ev.data.name, color_overrides: ev.data.color_overrides, bambu: ev.data.bambu, catalogo: [...catalogo].sort(), opciones: { orient: ev.data.orient, flat: ev.data.flat, fill_hip: ev.data.fill_hip } } } }, avisos: [] }, [zip.buffer]);
  }
  if (type === "build" || type === "demo") {
    self.postMessage({ type: "progress", stage: "Separando la cabeza…", pct: null });
    if (String(ev.data.project).includes("__colgar__")) return;   // una generación que nunca termina: para probar «Cancelar»
    if (type === "build" && !stlCargado) return self.postMessage({ id, type: "error", message: "el motor no tiene STL cargado" });
    const zip = new Uint8Array([80, 75, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
    return post({ zip, archivos: ["torso.stl", "brazo_izq.stl"], informe: { validacion: { ok: true, proyecto: ev.data.project ?? null, opciones: { orient: ev.data.orient, flat: ev.data.flat, fill_hip: ev.data.fill_hip } },
        ...(String(ev.data.project).includes('"auto_fix_tolerances": true') ? { auto_fix: { resuelto: true, antes: { shaft_len: 4.1, head_d: 6.6 }, despues: { shaft_len: 3.6, head_d: 6.6 }, separacion_despues: 1.2 } } : {}) },
      avisos: String(ev.data.project).includes("__estado__") ? ["estado: stl=" + stlCargado + " adjuntos=" + adjuntos.length]
        : adjuntos.length ? ["recibidos: " + adjuntos.join(",")] : [] }, [zip.buffer]);
  }
  self.postMessage({ id, type: "error", message: "mensaje desconocido: " + type });
};`;

// ---------- Servidor estático de web/ ----------
const MIME = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json" };
const server = http.createServer((req, res) => {
  const p = new URL(req.url, "http://x").pathname;
  const f = path.join(webDir, p === "/" ? "index.html" : p);
  if (!f.startsWith(webDir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end("no"); }
  res.writeHead(200, { "content-type": MIME[path.extname(f)] ?? "application/octet-stream", "cache-control": "no-store" });
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${server.address().port}/`;

const exe = process.env.CHROME ?? (fs.existsSync("/usr/bin/google-chrome") ? "/usr/bin/google-chrome" : undefined);
const browser = await chromium.launch({
  headless: true, ...(exe ? { executablePath: exe } : { channel: "chrome" }),
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-sandbox",
    "--disable-background-networking", "--proxy-server=direct://", "--proxy-bypass-list=*"],   // sin tráfico de fondo de Chrome
  timeout: 30000,
});
// Playwright emula `en-US` por defecto y la página elige el idioma del navegador: las pruebas leen la página en español (el selector de idioma tiene su propio paso).
{ const nc = browser.newContext.bind(browser); browser.newContext = (o = {}) => nc({ locale: "es-AR", ...o }); }
// La página tiene el armazón del escritorio: cada control vive en el panel de su paso y solo el paso activo se ve. Para que las
// pruebas lean como lo haría una persona, cada acción sobre un control de un panel oculto primero «hace clic» en su paso del riel.
const PANEL_METHODS = ["click", "dblclick", "fill", "check", "uncheck", "selectOption", "setInputFiles", "innerText", "isVisible", "isHidden", "isDisabled", "isEnabled", "inputValue", "hover", "focus", "press", "boundingBox", "allInnerTexts", "waitFor", "screenshot"];
async function reveal(pg, sel) {
  if (typeof sel !== "string") return;
  await pg.evaluate((s) => {
    let el = null; try { el = document.querySelector(s); } catch { return; }
    const panel = el?.closest?.(".panel");
    if (panel?.hidden) document.querySelector(`.paso[data-step="${panel.dataset.panel}"]`)?.click();
    for (let d = el?.closest?.("details"); d; d = d.parentElement?.closest("details")) d.open = true;
  }, sel).catch(() => {});
}
function withPanels(pg) {
  const loc = pg.locator.bind(pg);
  pg.locator = (sel, ...rest) => {
    const l = loc(sel, ...rest);
    if (typeof sel !== "string") return l;
    return new Proxy(l, { get(t, k) {
      const v = t[k];
      if (PANEL_METHODS.includes(k)) return async (...a) => { await reveal(pg, sel); return t[k](...a); };
      return typeof v === "function" ? v.bind(t) : v;
    } });
  };
  for (const m of ["click", "fill", "check", "uncheck", "selectOption", "setInputFiles", "hover", "press", "isVisible", "isHidden", "isDisabled", "innerText", "inputValue"]) {
    const o = pg[m].bind(pg);
    pg[m] = async (sel, ...a) => { await reveal(pg, sel); return o(sel, ...a); };
  }
  return pg;
}
const page = withPanels(await (await browser.newContext({ viewport: { width: 1000, height: 1400 } })).newPage());
page.setDefaultTimeout(15000);
const errors = [];
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });

await page.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: STUB_WORKER }));
// Sin fallos si el CDN no responde: three se sirve de THREE_DIR cuando está (CI y sandbox sin red).
await page.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
  const rel = r.request().url().match(/three@[^/]+\/(.*)$/)[1];
  const dir = process.env.THREE_DIR;
  if (!dir) return r.continue();
  const f = path.join(dir, rel);
  return fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.fulfill({ status: 404, body: "" });
});
await page.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));   // sin build estampado

let passed = 0;
const step = async (name, fn) => {
  if (process.env.ONLY && !name.includes(process.env.ONLY)) return;      // ONLY=texto: corre solo los pasos cuyo nombre lo contiene (para depurar)
  try { await fn(); passed++; console.log("  ✓ " + name); }
  catch (e) { console.error("  ✗ " + name + "\n    " + (e.stack ?? e).toString().split("\n").slice(0, 6).join("\n    ")); process.exitCode = 1;
    const log = await page.locator("#log").innerText().catch(() => "");
    if (log.trim()) console.error("    log de la página: " + log.trim().split("\n").slice(-4).join(" | "));
    if (errors.length) console.error("    errores: " + errors.slice(-3).join(" | ")); }
};
const text = (sel) => page.locator(sel).innerText();
// Cuenta los píxeles de la captura que no son el fondo del visor (0x15181c): 0 = canvas vacío. Decodifica el PNG con zlib.
function litPixels(png) {
  let o = 8, w = 0, h = 0, ct = 0; const idat = [];
  while (o < png.length) {
    const len = png.readUInt32BE(o), type = png.toString("ascii", o + 4, o + 8), d = png.subarray(o + 8, o + 8 + len);
    if (type === "IHDR") { w = d.readUInt32BE(0); h = d.readUInt32BE(4); ct = d[9]; assert.equal(d[8], 8); assert.equal(d[12], 0, "PNG entrelazado"); }
    if (type === "IDAT") idat.push(d);
    o += 12 + len;
  }
  const bpp = ct === 6 ? 4 : 3, raw = zlib.inflateSync(Buffer.concat(idat)), stride = w * bpp;
  const out = Buffer.alloc(h * stride);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)];
    for (let x = 0; x < stride; x++) {
      const v = raw[y * (stride + 1) + 1 + x], a = x >= bpp ? out[y * stride + x - bpp] : 0, b = y ? out[(y - 1) * stride + x] : 0, c = x >= bpp && y ? out[(y - 1) * stride + x - bpp] : 0;
      const pa = Math.abs(b - c), pb = Math.abs(a - c), pc = Math.abs(a + b - 2 * c);
      out[y * stride + x] = (v + (f === 0 ? 0 : f === 1 ? a : f === 2 ? b : f === 3 ? (a + b) >> 1 : (pa <= pb && pa <= pc ? a : pb <= pc ? b : c))) & 255;
    }
  }
  let n = 0;
  for (let i = 0; i < out.length; i += bpp) if (Math.abs(out[i] - 0x15) + Math.abs(out[i + 1] - 0x18) + Math.abs(out[i + 2] - 0x1c) > 12) n++;
  return n;
}
const shot = async (sel) => litPixels(await page.locator(sel).screenshot());
const canvasPoint = async (sel, fx, fy) => { const b = await page.locator(sel).boundingBox(); return { x: b.x + b.width * fx, y: b.y + b.height * fy }; };
const clickAt = async (sel, fx, fy) => { const p = await canvasPoint(sel, fx, fy); await page.mouse.click(p.x, p.y); };

console.log("browser_dom:");
try {
  await page.goto(base);

  await step("la página carga sin errores y las secciones del visor y la pose empiezan ocultas", async () => {
    assert.match(await page.title(), /Action Figure Maker/);
    assert.equal(await page.locator("#vista").isHidden(), true);
    assert.equal(await page.locator("#pose").isHidden(), true);
    assert.equal(await page.locator("#build").isDisabled(), true);
  });

  await step("al abrir un STL aparece el visor, dibuja la figura y el worker informa del STL", async () => {
    await page.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await page.locator("#vista").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Visor: 12"));
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    assert.match(await text("#stlinfo"), /100\.0 mm de alto, estanca/);
    await page.waitForTimeout(300);
    assert.ok(await shot("#canvas") > 3000, "el canvas parece vacío (sin figura dibujada)");
  });

  await step("un STL pesado ofrece «Reducir»; al pulsarlo se informa la reducción y el botón desaparece", async () => {
    assert.equal(await page.locator("#decimate").isHidden(), true);
    const heavy = Buffer.concat([boxStl(), Buffer.alloc(6000, 32)]);      // el stub lo trata como de 20 000 triángulos
    await page.locator("#stl").setInputFiles({ name: "pesado.stl", mimeType: "model/stl", buffer: heavy });
    await page.locator("#decimate").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("20000 triángulos"));
    await page.locator("#decimate").click();
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("reducido de 20000"));
    assert.equal(await page.locator("#decimate").isHidden(), true);
    await page.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });   // vuelve al estado normal
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    assert.equal(await page.locator("#decimate").isHidden(), true);
  });

  await step("con solo el STL ya se puede generar (proyecto nuevo, como el escritorio); un JSON inválido se avisa y bloquea hasta abrir uno bueno", async () => {
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
    assert.match(await text("#projinfo"), /Proyecto nuevo con los valores por defecto/);
    await page.locator("#proj").setInputFiles({ name: "malo.proyecto", mimeType: "application/json", buffer: Buffer.from("{no es json") });
    await page.waitForFunction(() => document.querySelector("#log").textContent.includes("no es un JSON válido"));
    assert.equal(await page.locator("#build").isDisabled(), true);
    assert.match(await text("#projinfo"), /«malo\.proyecto» no es un proyecto válido/);
    await page.locator("#proj").setInputFiles({ name: "fig.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
    assert.equal(await text("#projinfo"), "Proyecto: fig.proyecto.");
  });

  await step("con una acción en curso «Generar» queda bloqueado y dice por qué; las marcas de etapa salen en «Generar»", async () => {
    const heavy = Buffer.concat([boxStl(), Buffer.alloc(6000, 32)]);
    await page.locator("#stl").setInputFiles({ name: "pesado.stl", mimeType: "model/stl", buffer: heavy });
    await page.waitForFunction(() => document.querySelector("#buildhint").textContent.includes("acción en curso"), null, { timeout: 2000 });
    assert.equal(await page.locator("#build").isDisabled(), true, "«Generar» no debe estar habilitado mientras carga el STL");
    assert.equal(await page.locator("#demo").isDisabled(), true, "la demo sí se bloquea durante una acción");
    assert.equal(await page.locator("#check-update").isDisabled(), false, "«Buscar actualización» nunca se deshabilita, ni con una acción en curso");
    // el proyecto se puede elegir durante la carga (solo guarda datos) pero «Generar» espera; otro STL se ignora con aviso
    await page.locator("#proj").setInputFiles({ name: "fig2.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await page.locator("#stl").setInputFiles({ name: "otro.stl", mimeType: "model/stl", buffer: boxStl() });
    await page.waitForFunction(() => document.querySelector("#log").textContent.includes("otra acción en curso"));
    assert.equal(await page.locator("#build").isDisabled(), true);
    await page.waitForFunction(() => !document.querySelector("#build").disabled);                          // terminó la carga
    assert.equal(await text("#buildhint"), "");
    assert.match(await text("#stlinfo"), /20000 triángulos/);
    await page.locator("#build").click();
    await page.waitForFunction(() => document.querySelector("#log").textContent.includes("Listo en"));
    const lg = await text("#log");
    assert.match(lg, /^\+[\d.]+ s {2}Separando la cabeza/m, "faltan las marcas de etapa en el log de «Generar»");
    assert.equal(lg.match(/Listo en/g).length, 1, "una sola acción en el log");
    assert.match(lg, /Calibración antes: numpy 41 ms, Python 18 ms .*memoria WASM 120 MB/, "falta la calibración previa en el log");
    assert.match(lg, /Calibración después: numpy 41 ms/, "falta la calibración posterior en el log");
    assert.ok(lg.indexOf("Calibración antes") < lg.indexOf("Separando la cabeza") && lg.indexOf("Separando la cabeza") < lg.indexOf("Calibración después"), "la calibración va antes y después de las etapas");
    await page.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });   // vuelve al estado normal
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
  });

  await step("«Buscar actualización» se puede pulsar varias veces; botones que el navegador restauró apagados se rehabilitan", async () => {
    await page.waitForFunction(() => !document.querySelector("#demo").disabled);
    for (let i = 0; i < 3; i++) {
      await page.click("#check-update");
      await page.waitForFunction(() => document.querySelector("#update-status").textContent.includes("No se pudo comprobar"));
      assert.equal(await page.locator("#check-update").isDisabled(), false, `tras el clic ${i + 1}`);
      await page.evaluate(() => { document.querySelector("#update-status").textContent = ""; });
    }
    // Firefox conserva `disabled` al recargar una página que estaba ocupada: se simula y se dispara `pageshow`
    await page.evaluate(() => { for (const id of ["#check-update", "#demo", "#decimate", "#pf-export"]) document.querySelector(id).disabled = true; window.dispatchEvent(new Event("pageshow")); });
    assert.equal(await page.locator("#check-update").isDisabled(), false);
    assert.equal(await page.locator("#demo").isDisabled(), false);
    assert.equal(await page.locator("#decimate").isDisabled(), false);
  });

  await step("tras «Reducir» se puede generar, con el proyecto cargado antes o después", async () => {
    const heavy = Buffer.concat([boxStl(), Buffer.alloc(6000, 32)]);
    const reducir = async () => {
      await page.locator("#decimate").waitFor({ state: "visible" });
      await page.locator("#decimate").click();
      await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("reducido de"));
      await page.waitForFunction(() => !document.querySelector("#demo").disabled);
    };
    // 1) proyecto ya cargado → STL pesado → Reducir → Generar habilitado
    await page.locator("#stl").setInputFiles({ name: "pesado.stl", mimeType: "model/stl", buffer: heavy });
    await reducir();
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
    assert.equal(await text("#buildhint"), "");
    await page.locator("#build").click();
    await page.waitForFunction(() => document.querySelector("#log").textContent.includes("Listo en"));
    // 2) STL pesado → Reducir → recién después el proyecto → Generar habilitado
    await page.reload();
    await page.locator("#stl").setInputFiles({ name: "pesado.stl", mimeType: "model/stl", buffer: heavy });
    await reducir();
    assert.equal(await page.locator("#build").isDisabled(), false, "con el STL alcanza: se creó un proyecto nuevo");
    await page.locator("#proj").setInputFiles({ name: "fig.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
    await page.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });   // vuelve al estado normal
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
  });

  await step("archivos que el navegador restaura al recargar (sin evento `change`) se toman igual", async () => {
    await page.reload();
    assert.match(await text("#buildhint"), /falta cargar el STL/);
    // se simula la restauración de Firefox: los archivos quedan en los <input> sin que se dispare `change`
    await page.evaluate(([stl, proj]) => {
      const set = (sel, name, body) => { const dt = new DataTransfer(); dt.items.add(new File([body], name)); document.querySelector(sel).files = dt.files; };
      set("#stl", "caja.stl", stl); set("#proj", "fig.proyecto", proj);
      window.dispatchEvent(new Event("pageshow"));
    }, [boxStl().toString("latin1"), PROJECT]);
    await page.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    await page.waitForFunction(() => !document.querySelector("#build").disabled);
    assert.equal(await text("#buildhint"), "");
  });

  await step("los botones de vista cambian la cámara (la imagen cambia)", async () => {
    const front = await (await page.locator("#canvas").screenshot()).toString("base64");
    await page.click('[data-view="right"]'); await page.waitForTimeout(200);
    const right = await (await page.locator("#canvas").screenshot()).toString("base64");
    assert.notEqual(front, right);
    await page.click('[data-view="front"]'); await page.waitForTimeout(200);
  });

  await step("cubo de vista: sigue a la cámara, un clic en una cara lleva a esa vista y «Encuadrar» deshace el zoom", async () => {
    const frente = () => page.locator('.viewcube-cara[data-frente="1"]').evaluateAll((l) => l.map((e) => e.dataset.cara));
    await page.click('[data-view="front"]'); await page.waitForTimeout(200);
    assert.deepEqual(await frente(), ["front"], "de frente solo se ve la cara «Frente»");
    // Girar la cámara con el ratón (órbita): el cubo muestra más caras.
    const a = await canvasPoint("#canvas", 0.5, 0.5);
    await page.mouse.move(a.x, a.y); await page.mouse.down(); await page.mouse.move(a.x + 80, a.y - 40, { steps: 6 }); await page.mouse.up();
    await page.waitForTimeout(200);
    const girado = await frente();
    assert.ok(girado.length >= 2, "al girar el cubo muestra al menos dos caras: " + girado);
    // Clic en una cara visible que no es el frente: la cámara queda exactamente en esa vista.
    const destino = girado.find((n) => n !== "front");
    await page.click(`.viewcube-cara[data-cara="${destino}"]`); await page.waitForTimeout(250);
    assert.deepEqual(await frente(), [destino], "tras el clic solo se ve la cara elegida");
    // Zoom con la rueda y «Encuadrar»: vuelve a la misma imagen.
    // (el ratón se aparta antes de cada captura: el resaltado de un botón bajo el puntero cambiaría la imagen)
    const foto = async () => { await page.mouse.move(2, 2); await page.waitForTimeout(100); return (await page.locator("#canvas").screenshot()).toString("base64"); };
    try {
      const antes = await foto();
      await page.mouse.move(a.x, a.y); await page.mouse.wheel(0, -600); await page.waitForTimeout(250);
      assert.notEqual(antes, await foto(), "la rueda cambia el zoom");
      await page.click("#fit"); await page.waitForTimeout(250);
      assert.equal(await foto(), antes, "«Encuadrar» devuelve el zoom y el centro sin cambiar la dirección");
      assert.deepEqual(await frente(), [destino], "«Encuadrar» no cambia desde dónde se mira");
    } finally { await page.click('[data-view="front"]'); await page.waitForTimeout(200); }
  });

  await step("plano de simetría: 3 clics sobre la figura marcan puntos y definen el plano", async () => {
    await page.click("#pick-sym");
    await clickAt("#canvas", 0.42, 0.3); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 1 de 3"));
    await clickAt("#canvas", 0.58, 0.3); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 2 de 3"));
    await clickAt("#canvas", 0.5, 0.75);
    await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano de simetría definido"));
  });

  await step("un arrastre (órbita) no cuenta como clic", async () => {
    await page.click("#pick-crown");
    const a = await canvasPoint("#canvas", 0.4, 0.4);
    await page.mouse.move(a.x, a.y); await page.mouse.down(); await page.mouse.move(a.x + 40, a.y + 5, { steps: 4 }); await page.mouse.up();
    assert.doesNotMatch(await text("#pickinfo"), /Coronilla en Z/);
    await clickAt("#canvas", 0.5, 0.2);
    await page.waitForFunction(() => /Coronilla en Z = /.test(document.querySelector("#pickinfo").textContent));
    await page.click('[data-view="front"]'); await page.waitForTimeout(200);
  });

  await step("tres clics alineados dan un error legible y no definen el plano", async () => {
    await page.click("#pick-waist");
    for (const fy of [0.3, 0.5, 0.7]) await clickAt("#canvas", 0.5, fy);
    await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("colineales"));
  });

  await step("teclas del visor: Retroceso/Supr quita el último punto marcado, Esc cancela la selección (y los clics ya no suman)", async () => {
    await page.evaluate(() => document.activeElement?.blur());
    await page.click("#pick-arm");
    await clickAt("#canvas", 0.42, 0.3); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 1 de 3"));
    await clickAt("#canvas", 0.58, 0.3); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 2 de 3"));
    await page.evaluate(() => document.activeElement?.blur());
    await page.keyboard.press("Backspace");
    assert.match(await text("#pickinfo"), /Punto quitado: quedan 1 de 3/);
    await page.keyboard.press("Delete");
    assert.match(await text("#pickinfo"), /Punto quitado: marcá 3 puntos/);
    await page.keyboard.press("Backspace");                       // sin puntos no pasa nada raro
    assert.match(await text("#pickinfo"), /marcá 3 puntos/);
    await clickAt("#canvas", 0.5, 0.5); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 1 de 3"));
    await page.keyboard.press("Escape");
    assert.equal(await text("#pickinfo"), "Selección cancelada.");
    await clickAt("#canvas", 0.55, 0.55); await page.waitForTimeout(150);
    assert.equal(await text("#pickinfo"), "Selección cancelada.", "cancelado: un clic ya no marca puntos");
    // en un campo de texto Retroceso es del campo, no del visor
    await page.click("#pick-arm");
    await clickAt("#canvas", 0.42, 0.3); await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Punto 1 de 3"));
    await page.evaluate(() => document.querySelector("#fig-h").dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", bubbles: true })));
    assert.match(await text("#pickinfo"), /^Punto 1 de 3/);
    await page.evaluate(() => document.activeElement?.blur()); await page.keyboard.press("Escape");
  });

  await step("planos del brazo y de la pierna; el plano se dibuja (la imagen cambia)", async () => {
    const before = await (await page.locator("#canvas").screenshot()).toString("base64");
    await page.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickAt("#canvas", fx, fy);
    await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del brazo definido"));
    await page.click("#pick-leg");
    for (const [fx, fy] of [[0.4, 0.65], [0.6, 0.65], [0.5, 0.45]]) await clickAt("#canvas", fx, fy);
    await page.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del pierna definido"));
    await page.waitForTimeout(200);
    assert.notEqual(before, await (await page.locator("#canvas").screenshot()).toString("base64"));
  });

  await step("barra contextual del visor (VIS-4): dice qué se marca y cuántos faltan; «Quitar punto», «Más» y «Cancelar» funcionan; al completar se va", async () => {
    await page.evaluate(() => document.activeElement?.blur());
    assert.equal(await page.locator("#modebar").isHidden(), true, "sin selección no hay barra");
    await page.click("#pick-leg");
    assert.equal(await page.locator("#modebar").isVisible(), true);
    assert.equal(await text("#modebar .mb-title"), "Plano de la pierna");
    assert.equal(await text("#modebar .mb-prog"), "Punto 1 de 3");
    assert.equal(await page.locator("#modebar .mb-undo").isDisabled(), true, "sin puntos no hay nada que quitar");
    await clickAt("#canvas", 0.42, 0.62); await page.waitForFunction(() => document.querySelector("#modebar .mb-prog").textContent === "Punto 2 de 3");
    assert.equal(await page.locator("#modebar .mb-undo").isDisabled(), false);
    await page.click("#modebar .mb-undo");
    assert.equal(await text("#modebar .mb-prog"), "Punto 1 de 3");
    assert.match(await text("#pickinfo"), /Punto quitado/);
    assert.equal(await page.locator("#modebar .mb-help").isHidden(), true);
    await page.click("#modebar .mb-more");
    assert.match(await text("#modebar .mb-help"), /sección donde se corta la pierna/);
    assert.equal(await page.getAttribute("#modebar .mb-more", "aria-expanded"), "true");
    await page.click("#modebar .mb-cancel");
    assert.equal(await page.locator("#modebar").isHidden(), true, "Cancelar cierra la barra");
    assert.equal(await text("#pickinfo"), "Selección cancelada.");
    await page.click("#pick-crown");                                   // un solo clic: no hay «Punto 1 de 1»
    assert.equal(await text("#modebar .mb-title"), "Coronilla"); assert.equal(await text("#modebar .mb-prog"), "Un clic sobre la figura");
    await page.keyboard.press("Escape");                                // las teclas también cierran la barra
    assert.equal(await page.locator("#modebar").isHidden(), true);
    await page.click("#pick-waist");
    for (const fy of [0.3, 0.5, 0.7]) await clickAt("#canvas", 0.5, fy);
    await page.waitForFunction(() => document.querySelector("#modebar").hidden);   // al completar (aunque el plano falle) la barra se va
  });

  await step("lista de planos (PLA-22/VIS-10): ojo, tachito y «Mostrar todos los planos»; quitar un plano se deshace", async () => {
    const names = () => page.locator("#pl-list li label span:last-child").allInnerTexts();
    assert.deepEqual(await names(), ["Simetría", "brazo", "pierna"]);
    assert.equal(await page.locator("#pl-empty").isHidden(), true);
    assert.equal(await page.isChecked("#pl-all"), true);
    await page.click("#pick-crown"); await page.keyboard.press("Escape");      // quita los puntos que dejó el paso anterior (deshacer también los quita)
    const visto = async () => (await page.locator("#canvas").screenshot()).toString("base64");
    await page.mouse.move(2, 2);
    const todos = await visto();
    await page.uncheck('#pl-list li:nth-child(2) .pl-eye');                  // oculta el plano del brazo
    await page.mouse.move(2, 2); await page.waitForTimeout(150);
    assert.notEqual(await visto(), todos, "ocultar un plano cambia la imagen");
    assert.equal(await page.isChecked("#pl-all"), false, "«Mostrar todos» se apaga si falta alguno");
    assert.deepEqual(await names(), ["Simetría", "brazo", "pierna"], "ocultar no quita el plano de la lista");
    await page.check("#pl-all");
    assert.equal(await page.isChecked('#pl-list li:nth-child(2) .pl-eye'), true);
    await page.mouse.move(2, 2); await page.waitForTimeout(150);
    assert.equal(await visto(), todos, "mostrar todos devuelve la imagen");
    await page.uncheck("#pl-all");
    assert.deepEqual(await page.locator(".pl-eye").evaluateAll((l) => l.map((x) => x.checked)), [false, false, false]);
    await page.check("#pl-all");
    // quitar el plano del brazo: sale de la lista y de lo elegido; Ctrl+Z lo trae de vuelta
    await page.click('#pl-list li:nth-child(2) .pl-del');
    assert.deepEqual(await names(), ["Simetría", "pierna"]);
    assert.match(await text("#pickinfo"), /Plano «brazo» quitado/);
    await page.mouse.move(2, 2); await page.waitForTimeout(150);
    assert.notEqual(await visto(), todos, "el plano quitado ya no se dibuja");
    await page.evaluate(() => document.activeElement?.blur());
    await page.keyboard.press("Control+z");
    await page.waitForFunction(() => document.querySelectorAll("#pl-list li").length === 3);
    assert.deepEqual(await names(), ["Simetría", "brazo", "pierna"]);
    await page.mouse.move(2, 2); await page.waitForTimeout(150);
    assert.equal(await visto(), todos, "tras deshacer el plano vuelve a dibujarse");
    await page.selectOption("#sil-limb", "brazo");      // al quitar el brazo el selector de miembros pasó a «pierna»; deshacer no lo devuelve solo
  });

  await step("editor de siluetas: abre con la propuesta del motor, agrega un vértice, rechaza un polígono cruzado y guarda", async () => {
    assert.equal(await page.locator("#siluetas").isVisible(), true);
    await page.selectOption("#front", "-Y");     // el frente mueve el marco de la figura: se fija ANTES de guardar la silueta
    assert.deepEqual(await page.locator("#sil-limb option").allInnerTexts(), ["brazo", "pierna"]);
    await page.click("#sil-open");
    await page.locator("#sil-editor").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("Silueta propuesta para «brazo»"));
    assert.ok(await shot("#sil-canvas") > 500, "el editor de siluetas está vacío");
    // Misma vista que el editor (encuadra la figura de fondo + el polígono): los vértices se ubican en pantalla desde acá.
    const bg = [[-5, -5], [30, -5], [30, 70], [-5, 70]], poly = [[0, 0], [20, 0], [20, 60], [0, 60]];
    const view = fitView(bounds([...bg, ...poly]), 640, 480);
    const at = (p) => { const [x, y] = toScreen(view, p); return [x / 640, y / 480]; };
    const drag = async (from, to) => {
      const a = await canvasPoint("#sil-canvas", ...at(from)), b = await canvasPoint("#sil-canvas", ...at(to));
      await page.mouse.move(a.x, a.y); await page.mouse.down(); await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2); await page.mouse.move(b.x, b.y); await page.mouse.up();
    };
    // 1) un clic sobre una arista agrega un vértice
    await clickAt("#sil-canvas", ...at([10, 1.5]));
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("5 vértices"));
    await page.click("#sil-undo");
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("4 vértices"));
    // 2) arrastrar el vértice (20, 0) a (10, 66) cruza dos aristas: no se puede guardar
    await drag([20, 0], [10, 66]);
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("se cruza"));
    await page.click("#sil-save");
    assert.match(await text("#sil-info"), /se cruza/);
    assert.equal(await page.locator("#sil-editor").isVisible(), true, "un polígono inválido no debe cerrar el editor");
    // 3) deshacer el movimiento y guardar
    await page.click("#sil-undo");
    await page.waitForFunction(() => !document.querySelector("#sil-info").textContent.includes("se cruza"));
    await page.click("#sil-save");
    await page.locator("#sil-editor").waitFor({ state: "hidden" });
    assert.match(await text("#sil-info"), /Silueta de «brazo» guardada \(4 vértices\)/);
    assert.deepEqual(await page.locator("#sil-limb option").allInnerTexts(), ["brazo (corregida)", "pierna"]);
  });

  await step("«Empezar desde el contorno» (MIE-4): el polígono arranca del contorno de la figura proyectada y se puede descartar", async () => {
    await page.click("#sil-open");
    await page.locator("#sil-editor").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("corregida por vos"));
    await page.click("#sil-outline");
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("Contorno de la figura usado como base"));
    assert.ok(await shot("#sil-canvas") > 500, "el editor está vacío");
    await page.click("#sil-undo");                                   // deshacer vuelve a la silueta corregida (4 vértices)
    await page.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("4 vértices"));
    await page.click("#sil-discard");
    await page.locator("#sil-editor").waitFor({ state: "hidden" });
    assert.deepEqual(await page.locator("#sil-limb option").allInnerTexts(), ["brazo (corregida)", "pierna"], "descartar no toca la silueta guardada");
  });

  await step("«Atenuar una mitad» recorre no → lado + → lado − → no", async () => {
    const t = [];
    for (let i = 0; i < 3; i++) { await page.click("#half"); t.push(await text("#half")); }
    assert.deepEqual(t, ["Atenuar una mitad: lado +", "Atenuar una mitad: lado −", "Atenuar una mitad: no"]);
  });

  await step("«Generar» manda al motor el proyecto con simetría, coronilla y miembros elegidos en el visor", async () => {
    await page.click("#front");  // select
    await page.selectOption("#front", "-Y");
    await page.click("#build");
    await page.waitForFunction(() => document.querySelector("#result") && !document.querySelector("#result").hidden);
    assert.match(await text("#download"), /Descargar ZIP \(2 archivos/);
    const rep = await text("#report");
    assert.match(rep, /✓ validación correcta/);
    let proj = JSON.parse(await page.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto;
    assert.equal(typeof proj, "string");
    proj = JSON.parse(proj);
    assert.ok(Math.abs(proj.symmetry.normal[1]) > 0.999, "la normal del plano de simetría debía ser ±Y (3 puntos sobre la cara frontal)");
    assert.equal(proj.front, "-Y");
    assert.ok(typeof proj.crown_z === "number");
    assert.deepEqual(proj.limbs.map((l) => l.name).sort(), ["brazo", "pierna"]);
    assert.ok(proj.limbs.every((l) => l.stub));
    const arm = proj.limbs.find((l) => l.name === "brazo");
    assert.deepEqual(arm.polygon, [[0, 0, 0], [20, 0, 0], [20, 0, 60], [0, 0, 60]], "la silueta corregida llega al proyecto en 3D sobre el plano");
    assert.equal(arm.auto, false);
    assert.equal(proj.limbs.find((l) => l.name === "pierna").polygon, undefined, "la pierna no se editó: sigue sin polígono (la propone el motor)");
    assert.match(await text("#log"), /Separando la cabeza/);
  });

  await step("tras generar aparece la pose: segundo visor dibujado y slider que llama al motor", async () => {
    await page.locator("#pose").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#poseinfo").textContent.includes("Sin choques a 90°"));
    await page.waitForTimeout(300);
    assert.ok(await shot("#pose-canvas") > 200, "el visor de la pose está vacío");
    await page.locator("#angle").fill("95");
    await page.waitForFunction(() => document.querySelector("#poseinfo").textContent.includes("Choque con el torso a 95°: pierna_izq (1.5 mm³)"));
    assert.equal(await text("#angle-out"), "95°");
    await page.locator("#angle").fill("30");
    await page.waitForFunction(() => document.querySelector("#poseinfo").textContent.includes("Sin choques a 30°"));
    for (const v of ["right", "back", "top"]) await page.click(`[data-pview="${v}"]`);
  });

  await step("una silueta guardada se descarta (con aviso) si después cambia el marco de la figura (el frente)", async () => {
    await page.selectOption("#front", "+Y");
    await page.click("#build");
    await page.waitForFunction(() => document.querySelector("#result") && !document.querySelector("#result").hidden);
    assert.match(await text("#log"), /la silueta de «brazo» se descartó/);
    const proj = JSON.parse(JSON.parse(await page.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    assert.equal(proj.front, "+Y");
    assert.equal(proj.limbs.find((l) => l.name === "brazo").polygon, undefined, "sin la silueta descartada, el brazo vuelve a quedar sin polígono");
    assert.deepEqual(await page.locator("#sil-limb option").allInnerTexts(), ["brazo", "pierna"]);
  });

  await step("la demo funciona sin cargar ningún archivo", async () => {
    const p2 = withPanels(await (await browser.newContext()).newPage());
    await p2.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: STUB_WORKER }));
    await p2.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));
    await p2.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
      const f = path.join(process.env.THREE_DIR ?? "", r.request().url().match(/three@[^/]+\/(.*)$/)[1]);
      return process.env.THREE_DIR && fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.continue();
    });
    await p2.goto(base);
    await p2.click("#demo");
    await p2.waitForFunction(() => !document.querySelector("#result").hidden);
    assert.match(await p2.locator("#report").innerText(), /✓ validación correcta/);
    await p2.close();
  });

  // ---- el worker falla: la página tiene que decirlo y no quedar «ocupada» para siempre ----
  const pageWith = async (workerBody, ctxOpts = {}, url = base) => {
    const pg = withPanels(await (await browser.newContext(ctxOpts)).newPage());
    pg.setDefaultTimeout(8000);
    await pg.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: workerBody }));
    await pg.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));
    await pg.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
      const f = path.join(process.env.THREE_DIR ?? "", r.request().url().match(/three@[^/]+\/(.*)$/)[1]);
      return process.env.THREE_DIR && fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.continue();
    });
    pg.errs = [];
    pg.on("pageerror", (e) => pg.errs.push("pageerror: " + e.message));
    await pg.goto(url);
    return pg;
  };
  // Espera una condición y, si no se cumple, dice qué mostraba ESA página (el log y los errores), no la principal.
  const waitOn = async (pg, fn, what) => {
    try { await pg.waitForFunction(fn); }
    catch (e) { throw new Error(`${what}: no ocurrió. log de la página: ${JSON.stringify(await pg.locator("#log").innerText())} | errores: ${JSON.stringify(pg.errs)}`); }
  };

  // ---------- Perfiles de línea (§8.12) ----------
  // Un contexto propio (localStorage limpio) que se conserva entre pasos; `goto` de nuevo = recargar la página.
  const pfCtx = await browser.newContext({ acceptDownloads: true });
  const pf = withPanels(await pfCtx.newPage());
  const pfErrors = [];
  pf.on("pageerror", (e) => pfErrors.push(e.message));
  await pf.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: STUB_WORKER }));
  await pf.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));
  await pf.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
    const f = path.join(process.env.THREE_DIR ?? "", r.request().url().match(/three@[^/]+\/(.*)$/)[1]);
    return process.env.THREE_DIR && fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.continue();
  });
  pf.setDefaultTimeout(15000);
  const projFile = (params, name = "fig.proyecto") => ({ name, mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", limbs: [], ...(params ? { params } : {}) })) });
  const pfInfo = () => pf.locator("#pf-info").innerText();
  const LINEA = { ref_height: 130, gap: 0.5, pin: { head_d: 6.6 } };

  await step("perfiles: sin proyecto cargado no se puede guardar ni aplicar; sin perfiles no se exporta", async () => {
    await pf.goto(base);
    for (const id of ["#pf-save", "#pf-apply", "#pf-del", "#pf-export"]) assert.equal(await pf.locator(id).isDisabled(), true, id);
    assert.equal(await pf.locator("#pf-list option").count(), 0);
  });

  await step("perfiles: nombre vacío y proyecto sin parámetros dan un aviso legible y no guardan nada", async () => {
    await pf.locator("#proj").setInputFiles(projFile(null));
    await pf.waitForFunction(() => !document.querySelector("#pf-save").disabled);
    await pf.click("#pf-save");
    assert.match(await pfInfo(), /necesita un nombre/);
    await pf.fill("#pf-name", "Sin params"); await pf.click("#pf-save");
    assert.match(await pfInfo(), /no tiene parámetros/);
    assert.equal(await pf.locator("#pf-list option").count(), 0);
  });

  await step("perfiles: guardar los parámetros del proyecto cargado; aparece en la lista y en localStorage", async () => {
    await pf.locator("#proj").setInputFiles(projFile(LINEA, "heroes.proyecto"));
    await pf.fill("#pf-name", "  Héroes   13 cm "); await pf.click("#pf-save");
    assert.match(await pfInfo(), /Perfil «Héroes 13 cm» guardado \(3 parámetros\)/);
    assert.deepEqual(await pf.locator("#pf-list option").allInnerTexts(), ["Héroes 13 cm"]);
    const saved = JSON.parse(await pf.evaluate(() => localStorage.getItem("afm.perfiles.v1")));
    assert.deepEqual(saved["Héroes 13 cm"], LINEA);
    await pf.click("#pf-save");   // mismo nombre: se actualiza
    assert.match(await pfInfo(), /actualizado/);
  });

  await step("perfiles: aplicado a otro proyecto, «Generar» manda al motor los parámetros del perfil y el resto intacto", async () => {
    await pf.locator("#proj").setInputFiles(projFile({ ref_height: 100, gap: 0.3, margin: 5 }, "otro.proyecto"));
    await pf.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pf.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    await pf.click("#pf-apply");
    assert.match(await pfInfo(), /Perfil «Héroes 13 cm» aplicado .*altura de referencia 130 mm/);
    await pf.waitForFunction(() => !document.querySelector("#build").disabled);
    await pf.click("#build");
    await pf.waitForFunction(() => !document.querySelector("#result").hidden);
    const proj = JSON.parse(JSON.parse(await pf.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    assert.deepEqual(proj.params, LINEA, "los params son exactamente los del perfil (no mezclados con los del proyecto)");
    assert.equal(proj.front, "+Y");
  });

  await step("perfiles: sobreviven a recargar la página", async () => {
    await pf.goto(base);
    assert.deepEqual(await pf.locator("#pf-list option").allInnerTexts(), ["Héroes 13 cm"]);
    assert.equal(await pf.locator("#pf-export").isDisabled(), false);
    assert.equal(await pf.locator("#pf-apply").isDisabled(), true, "sin proyecto cargado no se puede aplicar");
  });

  await step("perfiles: exportar da un JSON con formato; eliminar vacía la lista; importar lo devuelve", async () => {
    const [dl] = await Promise.all([pf.waitForEvent("download"), pf.click("#pf-export")]);
    assert.equal(dl.suggestedFilename(), "perfiles-de-linea.json");
    const file = JSON.parse(fs.readFileSync(await dl.path(), "utf8"));
    assert.equal(file.format, "afm-perfiles"); assert.deepEqual(file.profiles["Héroes 13 cm"], LINEA);
    await pf.click("#pf-del");
    assert.match(await pfInfo(), /eliminado/);
    assert.equal(await pf.locator("#pf-list option").count(), 0);
    assert.equal(await pf.locator("#pf-export").isDisabled(), true);
    assert.deepEqual(JSON.parse(await pf.evaluate(() => localStorage.getItem("afm.perfiles.v1"))), {});
    await pf.locator("#pf-import").setInputFiles({ name: "perfiles.json", mimeType: "application/json", buffer: fs.readFileSync(await dl.path()) });
    await pf.waitForFunction(() => document.querySelector("#pf-list").options.length === 1);
    assert.match(await pfInfo(), /Importados: 1 nuevos, 0 reemplazados/);
    // el mismo archivo otra vez: se reemplaza, no se duplica
    await pf.locator("#pf-import").setInputFiles({ name: "perfiles.json", mimeType: "application/json", buffer: fs.readFileSync(await dl.path()) });
    await pf.waitForFunction(() => document.querySelector("#pf-info").textContent.includes("0 nuevos, 1 reemplazados"));
    assert.equal(await pf.locator("#pf-list option").count(), 1);
  });

  await step("perfiles: un archivo que no es de perfiles se rechaza con un mensaje y no toca los guardados", async () => {
    await pf.locator("#pf-import").setInputFiles({ name: "malo.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ hola: 1 })) });
    await pf.waitForFunction(() => document.querySelector("#pf-info").textContent.includes("No es un archivo de perfiles"));
    await pf.locator("#pf-import").setInputFiles({ name: "roto.json", mimeType: "application/json", buffer: Buffer.from("{no") });
    await pf.waitForFunction(() => document.querySelector("#pf-info").textContent.includes("no es un JSON válido"));
    assert.deepEqual(await pf.locator("#pf-list option").allInnerTexts(), ["Héroes 13 cm"]);
  });

  await step("perfiles: el linea.json de un catálogo de escritorio se importa como perfil (nombre y params de la línea)", async () => {
    const linea = { formato: "afm-linea-1", nombre: "proceres-127", altura_mm: 127, boquilla: 0.4, params: { ref_height: 127, nozzle: 0.4, gap: 0.5 }, lugares: ["brazo"], motor: "0.9" };
    await pf.locator("#pf-import").setInputFiles({ name: "linea.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(linea)) });
    await pf.waitForFunction(() => document.querySelector("#pf-info").textContent.includes("Importados: 1 nuevos"));
    assert.deepEqual(await pf.locator("#pf-list option").allInnerTexts(), ["Héroes 13 cm", "proceres-127"]);
    assert.deepEqual(JSON.parse(await pf.evaluate(() => localStorage.getItem("afm.perfiles.v1")))["proceres-127"], linea.params);
  });

  await step("perfiles: con localStorage bloqueado la página no se rompe y los perfiles viven en la sesión", async () => {
    const ctx = await browser.newContext();
    await ctx.addInitScript(() => { Object.defineProperty(window, "localStorage", { get() { throw new DOMException("bloqueado", "SecurityError"); } }); });
    const q = withPanels(await ctx.newPage()); const qerr = [];
    q.on("pageerror", (e) => qerr.push(e.message));
    await q.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: STUB_WORKER }));
    await q.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));
    await q.goto(base);
    await q.locator("#proj").setInputFiles(projFile(LINEA));
    await q.fill("#pf-name", "Solo sesión"); await q.click("#pf-save");
    assert.match(await q.locator("#pf-info").innerText(), /guardado/);
    assert.deepEqual(await q.locator("#pf-list option").allInnerTexts(), ["Solo sesión"]);
    assert.deepEqual(qerr, []);
    await ctx.close();
  });
  await step("perfiles: sin errores de JavaScript", async () => { assert.deepEqual(pfErrors, []); await pfCtx.close(); });

  await step("si el worker no carga, la página muestra el error y no queda ocupada", async () => {
    const pg = await pageWith('throw new Error("no se pudo cargar Pyodide (simulado)");');
    await pg.click("#demo");
    await waitOn(pg, () => { const e = document.querySelector("#workererror"); return e && !e.hidden; }, "el aviso del worker caído");
    const msg = await pg.locator("#workererror").innerText();
    assert.match(msg, /no se pudo cargar Pyodide \(simulado\)/);
    assert.match(msg, /Recarg/);                                              // dice qué hacer
    assert.equal(await pg.locator("#demo").isDisabled(), false, "«Probar con la demo» quedó bloqueado");
    await pg.click("#demo");                                                  // un segundo intento no se cuelga: falla al instante
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Error: "), "el error del segundo intento");
    assert.equal(await pg.locator("#demo").isDisabled(), false);
    assert.equal(await pg.locator("#result").isHidden(), true);
    await pg.close();
  });

  await step("un init que falla con un error normal se puede reintentar (no se memoriza el fallo)", async () => {
    const flaky = 'let intentos = 0;\n' + STUB_WORKER.replace('if (type === "init") return post("ok");',
      'if (type === "init") { if (intentos++ === 0) return self.postMessage({ id, type: "error", message: "fallo de red simulado" }); return post("ok"); }');
    assert.notEqual(flaky, 'let intentos = 0;\n' + STUB_WORKER, "el reemplazo del stub no se aplicó");
    const pg = await pageWith(flaky);
    await pg.click("#demo");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Error: fallo de red simulado"), "el error de init en el log");
    assert.equal(await pg.locator("#demo").isDisabled(), false);
    assert.equal(await pg.locator("#workererror").isHidden(), true, "un error de init no es un worker caído");
    await pg.click("#demo");                                                  // el segundo intento sí carga el motor
    await waitOn(pg, () => !document.querySelector("#result").hidden, "el resultado del segundo intento");
    assert.match(await pg.locator("#report").innerText(), /✓ validación correcta/);
    await pg.close();
  });

  await step("si el worker muere a mitad de una acción, esa acción termina con error y la página se libera", async () => {
    const dies = STUB_WORKER.replace('if (type === "build" || type === "demo") {',
      'if (type === "demo") { self.postMessage({ type: "progress", stage: "Separando la cabeza…", pct: null }); setTimeout(() => { throw new Error("se cayó a mitad de la corrida (simulado)"); }, 80); return; }\n  if (type === "build" || type === "demo") {');
    assert.notEqual(dies, STUB_WORKER, "el reemplazo del stub no se aplicó");
    const pg = await pageWith(dies);
    await pg.click("#demo");
    await waitOn(pg, () => { const e = document.querySelector("#workererror"); return e && !e.hidden; }, "el aviso del worker caído a mitad de la corrida");
    assert.match(await pg.locator("#workererror").innerText(), /se cayó a mitad de la corrida \(simulado\)/);
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Error: El motor dejó de responder"), "el error de la acción en el log");
    assert.equal(await pg.locator("#demo").isDisabled(), false, "la página quedó ocupada");
    assert.equal(await pg.locator("#bar").isHidden(), true, "la barra de progreso quedó a medias");
    await pg.close();
  });

  await step("probetas de calibración: se elige el tipo, se generan y aparece la descarga con la tabla", async () => {
    const pg = await pageWith(STUB_WORKER);
    assert.equal(await pg.locator("#pb-boq-l").isHidden(), true);
    await pg.selectOption("#pb-tipo", "clic");
    assert.equal(await pg.locator("#pb-boq-l").isHidden(), false, "la boquilla solo aplica al tipo clic");
    await pg.fill("#pb-boq", "0.6");
    await pg.click("#pb-gen");
    await waitOn(pg, () => !document.querySelector("#pb-res").hidden, "la descarga de las probetas");
    assert.match(await pg.locator("#pb-txt").innerText(), /tipo=clic b=0\.6/);
    assert.match(await pg.locator("#pb-dl").innerText(), /2 archivos/);
    assert.match(await pg.locator("#pb-dl").getAttribute("href"), /^blob:/);
    assert.equal(await pg.locator("#pb-gen").isDisabled(), false);
    await pg.close();
  });

  await step("deshacer / rehacer (botones y Ctrl+Z / Ctrl+Mayús+Z), guardar proyecto y proyecto nuevo desde la barra superior", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    const dis = (id) => pg.evaluate((i) => document.querySelector(i).disabled, id);
    assert.deepEqual([await dis("#undo"), await dis("#redo"), await dis("#save-proj")], [true, true, false], "sin cambios no hay qué deshacer; el proyecto nuevo ya se puede guardar");
    await pg.selectOption("#front", "-Y");
    await pg.waitForFunction(() => !document.querySelector("#undo").disabled);
    assert.match(await pg.getAttribute("#undo", "title"), /Deshacer: frente/);
    await pg.click("#undo");
    assert.equal(await pg.inputValue("#front"), "+Y");
    assert.match(await pg.locator("#pickinfo").innerText(), /Deshecho: frente/);
    assert.deepEqual([await dis("#undo"), await dis("#redo")], [true, false]);
    assert.match(await pg.getAttribute("#redo", "title"), /Rehacer: frente/);
    await pg.click("#redo");
    assert.equal(await pg.inputValue("#front"), "-Y");
    // teclado: con el foco fuera de los campos (en un <select> Ctrl+Z es del propio campo)
    await pg.evaluate(() => document.activeElement.blur());
    await pg.keyboard.press("Control+z");
    assert.equal(await pg.inputValue("#front"), "+Y");
    await pg.keyboard.press("Control+Shift+Z");
    assert.equal(await pg.inputValue("#front"), "-Y");
    await pg.keyboard.press("Control+z"); await pg.keyboard.press("Control+y");
    assert.equal(await pg.inputValue("#front"), "-Y", "Ctrl+Y también rehace");
    // guardar: lo elegido en el visor entra en el archivo, con el nombre del STL
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    assert.equal(dl.suggestedFilename(), "caja.proyecto");
    const saved = JSON.parse(fs.readFileSync(await dl.path(), "utf8"));
    assert.equal(saved.front, "-Y");
    assert.equal(saved.version, 1);
    // abrir un proyecto empieza de cero: lo elegido y el historial se borran
    await pg.selectOption("#front", "+Y"); await pg.selectOption("#front", "-Y");
    await pg.locator("#proj").setInputFiles({ name: "otro.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await pg.waitForFunction(() => document.querySelector("#projinfo").textContent === "Proyecto: otro.proyecto.");
    assert.deepEqual([await dis("#undo"), await dis("#redo")], [true, true]);
    // «Proyecto nuevo» del menú «Abrir»
    await pg.selectOption("#front", "-Y");
    await pg.waitForFunction(() => !document.querySelector("#undo").disabled);
    pg.once("dialog", (d) => d.accept());        // hay cambios sin guardar: pide confirmar
    await pg.click("#menu-abrir summary");
    await pg.click('[data-menu="proj-new"]');
    await pg.waitForFunction(() => document.querySelector("#projinfo").textContent.startsWith("Proyecto nuevo"));
    assert.equal(await pg.inputValue("#front"), "+Y");
    assert.deepEqual([await dis("#undo"), await dis("#redo")], [true, true]);
    // sin figura cargada no hay nada que guardar
    const pg2 = await pageWith(STUB_WORKER);
    assert.equal(await pg2.evaluate(() => document.querySelector("#save-proj").disabled), true);
    assert.deepEqual(pg.errs, []);
    await pg2.close(); await pg.close();
  });

  await step("Parámetros: la lista del escritorio por grupos, cambios con ↺, búsqueda, historial y proyecto guardado con ellos", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await pg.waitForFunction(() => document.querySelectorAll("#pm-list .pm-fila").length === 49);
    assert.equal(await pg.locator("#pm-list .pm-grupo").count(), 9);
    assert.equal(await pg.locator("#pm-list .pm-grupo summary").first().innerText(), "Generales");
    const estado = () => pg.evaluate(() => document.querySelector('.paso[data-step="parametros"]').dataset.estado);
    assert.equal(await estado(), "pend", "con los valores por defecto no hay nada cambiado");
    assert.equal(await pg.inputValue("#pm-clearance"), "0.50");
    assert.equal(await pg.locator("#pm-torso_mirror").isChecked(), true);
    // un cambio: marca «modificado», avisa, cuenta en el grupo y queda en el historial
    await pg.fill("#pm-clearance", "0.8");
    await pg.waitForFunction(() => document.querySelector('.pm-fila[data-key="clearance"]').classList.contains("mod"));
    assert.match(await pg.locator("#pm-info").innerText(), /1 parámetro distinto del valor por defecto/);
    assert.match(await pg.locator('.pm-grupo[data-group="Generales"] summary').innerText(), /1 cambiado/);
    assert.equal(await estado(), "ok");
    await pg.waitForFunction(() => /Deshacer: parámetro «Holgura miembro–cavidad \(mm\)»/.test(document.querySelector("#undo").title));
    // fuera de rango: no se aplica hasta salir del campo, donde se lleva al máximo
    await pg.fill("#pm-clearance", "99");
    assert.equal(await pg.getAttribute("#pm-clearance", "aria-invalid"), "true");
    assert.equal(await pg.evaluate(() => document.querySelector('.pm-fila[data-key="clearance"]').classList.contains("mod")), true, "sigue valiendo 0,8");
    await pg.locator("#pm-clearance").blur();
    assert.equal(await pg.inputValue("#pm-clearance"), "1.50");
    await pg.fill("#pm-clearance", "0.8");
    // el valor llega al motor y al archivo guardado; un pasador incompleto se completa
    await pg.fill("#pm-hip_pin-head_d", "7.5");
    await pg.click("#pm-torso_mirror");
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const sent = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto).params;
    assert.equal(sent.clearance, 0.8);
    assert.equal(sent.torso_mirror, false);
    assert.deepEqual(Object.keys(sent.hip_pin).sort(), ["head_d", "head_h", "shaft_d", "shaft_len"]);
    assert.equal(sent.hip_pin.head_d, 7.5);
    assert.equal(await pg.locator("#stale").isHidden(), true, "recién generada");
    await pg.fill("#pm-burr", "1");
    await pg.waitForFunction(() => !document.querySelector("#stale").hidden);        // cambiar un parámetro deja la figura desactualizada
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    const saved = JSON.parse(fs.readFileSync(await dl.path(), "utf8")).params;
    assert.deepEqual([saved.clearance, saved.burr, saved.torso_mirror, saved.hip_pin.head_d], [0.8, 1, false, 7.5]);
    // ↺ de una fila y «Restablecer todos»
    await pg.click('.pm-fila[data-key="burr"] .pm-rev');
    assert.equal(await pg.inputValue("#pm-burr"), "0.66");
    assert.equal(await pg.evaluate(() => document.querySelector('.pm-fila[data-key="burr"]').classList.contains("mod")), false);
    await pg.click("#pm-reset");
    assert.equal(await pg.inputValue("#pm-clearance"), "0.50");
    assert.equal(await pg.locator("#pm-torso_mirror").isChecked(), true);
    assert.equal(await estado(), "pend");
    assert.match(await pg.locator("#pm-info").innerText(), /Todos los parámetros tienen su valor por defecto/);
    // deshacer devuelve lo restablecido (un solo paso para el lote)
    await pg.evaluate(() => document.activeElement?.blur());
    await pg.waitForFunction(() => !document.querySelector("#undo").disabled);
    await pg.click("#undo");
    assert.equal(await pg.inputValue("#pm-clearance"), "0.80");
    assert.equal(await pg.locator("#pm-torso_mirror").isChecked(), false);
    // búsqueda sin acentos ni mayúsculas, por palabras sueltas
    await pg.fill("#pm-q", "CABEZA cadera");
    assert.deepEqual(await pg.evaluate(() => [...document.querySelectorAll("#pm-list .pm-fila:not([hidden])")].map((r) => r.dataset.key)), ["hip_pin.head_d", "hip_pin.head_h"]);
    await pg.fill("#pm-q", "zzzz");
    assert.match(await pg.locator("#pm-info").innerText(), /Ningún parámetro coincide/);
    await pg.fill("#pm-q", "");
    assert.equal(await pg.locator("#pm-list .pm-fila:not([hidden])").count(), 49);
    // abrir un proyecto con sus propios valores: son la base (no cuentan como cambios) y lo cambiado antes se descarta
    pg.once("dialog", (d) => d.accept());      // hay parámetros cambiados sin guardar: pide confirmar
    await pg.locator("#proj").setInputFiles({ name: "linea.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100, clearance: 0.35, hip_pin: { shaft_d: 4.5 } }, limbs: [] })) });
    await pg.waitForFunction(() => document.querySelector("#pm-clearance").value === "0.35");
    assert.equal(await pg.inputValue("#pm-hip_pin-shaft_d"), "4.5");
    assert.equal(await pg.inputValue("#pm-hip_pin-head_d"), "6.6", "lo que el proyecto no trae vale el valor por defecto");
    assert.match(await pg.locator("#pm-info").innerText(), /2 parámetros distintos/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("Parámetros: tipo de articulación por lugar (PAR-3): desplegable por lugar, medidas, historial, proyecto guardado y tipos que la línea no ofrece", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    const estado = () => pg.evaluate(() => document.querySelector('.paso[data-step="parametros"]').dataset.estado);
    const lastProj = async () => JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto).params;
    await pg.click('.paso[data-step="parametros"]');
    await pg.evaluate(() => { document.querySelector("#pm-joints").open = true; });      // (el click del arnés ya abre los <details>: un click en el resumen lo cerraría)
    await pg.waitForSelector("#pj-hombro");
    assert.deepEqual(await pg.locator("#pj-hombro option").allInnerTexts(), ["El de siempre", "Rótula", "Clic"]);
    assert.equal(await pg.inputValue("#pj-hombro"), "");
    assert.equal(await pg.locator("#pj-help").innerText(), "Ayuda de prueba");
    assert.match(await pg.locator("#pj-resumen").innerText(), /Ningún lugar fija un tipo/);
    assert.equal(await estado(), "pend");
    // elegir un tipo muestra sus medidas con los valores de fábrica
    await pg.selectOption("#pj-hombro", "ball");
    await pg.waitForSelector("#pj-hombro-ball_d");
    assert.equal(await pg.inputValue("#pj-hombro-ball_d"), "7.0"); assert.equal(await pg.inputValue("#pj-hombro-half_angle"), "20");
    assert.match(await pg.locator("#pj-resumen").innerText(), /Fija: Hombro: Rótula\./);
    assert.equal(await estado(), "ok");
    assert.match(await pg.locator("#pm-joints summary").innerText(), /1 cambiado/);
    // una medida: marca «modificado», habilita ↺; fuera de rango no se aplica hasta salir del campo
    await pg.fill("#pj-hombro-ball_d", "9");
    await pg.waitForFunction(() => document.querySelector('.pj-campo[data-field="ball_d"]').classList.contains("mod"));
    await pg.fill("#pj-hombro-ball_d", "99");
    assert.equal(await pg.getAttribute("#pj-hombro-ball_d", "aria-invalid"), "true");
    await pg.locator("#pj-hombro-ball_d").blur();
    assert.equal(await pg.inputValue("#pj-hombro-ball_d"), "12.0");
    await pg.fill("#pj-hombro-ball_d", "9");
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    assert.deepEqual((await lastProj()).joints, { hombro: { type: "ball", params: { ball_d: 9 } } });
    // cambiar de tipo descarta las medidas del anterior y muestra las del nuevo
    await pg.selectOption("#pj-hombro", "detent");
    await pg.waitForSelector("#pj-hombro-n_notches");
    assert.equal(await pg.locator("#pj-hombro-ball_d").count(), 0);
    await pg.fill("#pj-hombro-n_notches", "6.4"); await pg.locator("#pj-hombro-n_notches").blur();
    assert.equal(await pg.inputValue("#pj-hombro-n_notches"), "6");
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    assert.deepEqual(JSON.parse(fs.readFileSync(await dl.path(), "utf8")).params.joints, { hombro: { type: "detent", params: { n_notches: 6 } } });
    // deshacer devuelve el tipo anterior con su medida; ↺ vuelve al valor de fábrica y borra la pisada
    await pg.waitForFunction(() => !document.querySelector("#undo").disabled && /articulaciones por lugar/.test(document.querySelector("#undo").title));
    for (let i = 0; i < 6 && await pg.inputValue("#pj-hombro") !== "ball"; i++) {        // cada pulsación deshace un paso del historial (cuántos hay depende de los 250 ms de agrupado)
      await pg.waitForFunction(() => !document.querySelector("#undo").disabled); await pg.click("#undo"); await pg.waitForTimeout(350);
    }
    assert.equal(await pg.inputValue("#pj-hombro"), "ball");
    assert.equal(await pg.inputValue("#pj-hombro-ball_d"), "9.0");
    await pg.click('.pj-campo[data-field="ball_d"] .pm-rev');
    assert.equal(await pg.inputValue("#pj-hombro-ball_d"), "7.0");
    await pg.click("#build");
    await pg.waitForFunction(() => { const r = document.querySelector("#report").textContent; return r.includes("joints") && !r.includes("ball_d"); });
    assert.deepEqual((await lastProj()).joints, { hombro: { type: "ball" } });
    await pg.selectOption("#pj-hombro", "");
    assert.match(await pg.locator("#pj-resumen").innerText(), /Ningún lugar fija un tipo/);
    assert.equal(await estado(), "pend");
    assert.deepEqual(pg.errs, []);
    await pg.close();

    // un proyecto que ya fija tipos: son la base (no cuentan como cambios), uno que la línea no ofrece se ve y se conserva; «el de siempre» lo quita al guardar
    const pg2 = await pageWith(STUB_WORKER);
    await pg2.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg2.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await pg2.locator("#proj").setInputFiles({ name: "linea.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y",
      params: { ref_height: 100, joints: { hombro: { type: "zzz", params: { k: 1 } }, codo: { type: "hinge" } } }, limbs: [], trims: [] })) });
    await pg2.waitForFunction(() => document.querySelector("#projinfo").innerText.length > 0);
    await pg2.click('.paso[data-step="parametros"]');
    await pg2.evaluate(() => { document.querySelector("#pm-joints").open = true; });
    await pg2.waitForSelector("#pj-codo");
    assert.equal(await pg2.inputValue("#pj-codo"), "hinge");
    assert.equal(await pg2.inputValue("#pj-hombro"), "zzz");
    assert.match(await pg2.locator("#pj-hombro option:checked").innerText(), /zzz \(no disponible\)/);
    assert.equal(await pg2.locator("#pm-joints summary .pm-n").innerText(), "");
    assert.match(await pg2.locator("#pj-resumen").innerText(), /Fija: Hombro: zzz · Codo: Bisagra\./);
    await pg2.selectOption("#pj-codo", "");
    const [dl2] = await Promise.all([pg2.waitForEvent("download"), pg2.click("#save-proj")]);
    assert.deepEqual(JSON.parse(fs.readFileSync(await dl2.path(), "utf8")).params.joints, { hombro: { type: "zzz", params: { k: 1 } } });
    assert.deepEqual(pg2.errs, []);
    await pg2.close();
  });

  await step("rodilla y codo con 3 puntos (PLA-8): se marcan sobre el miembro, aparecen en la lista de planos, se generan con la articulación y se pueden quitar y deshacer", async () => {
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#pickinfo").innerText();
    const names = () => pg.locator("#pl-list li label span:last-child").allInnerTexts();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    // sin miembro de ese tipo no hay rodilla que marcar
    await pg.click("#pick-knee");
    assert.match(await info(), /No hay una pierna sin articulación/);
    assert.equal(await pg.locator("#modebar").isHidden(), true);
    // con el brazo y la pierna elegidos: el codo, luego la rodilla
    await pg.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.click("#pick-leg");
    for (const [fx, fy] of [[0.4, 0.65], [0.6, 0.65], [0.5, 0.45]]) await clickCanvas(fx, fy);
    await pg.click("#pick-elbow");
    assert.equal(await pg.locator("#modebar .mb-title").innerText(), "Plano del codo");
    assert.match(await info(), /Codo de «brazo»/);
    for (const [fx, fy] of [[0.4, 0.4], [0.6, 0.4], [0.5, 0.55]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del codo de «brazo» definido"));
    await pg.click("#pick-knee");
    assert.equal(await pg.locator("#modebar .mb-title").innerText(), "Plano de la rodilla");
    for (const [fx, fy] of [[0.4, 0.7], [0.6, 0.7], [0.5, 0.52]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano de la rodilla de «pierna» definido"));
    assert.deepEqual(await names(), ["brazo", "pierna", "Codo (brazo)", "Rodilla (pierna)"]);
    // otra vez el codo: el único brazo ya tiene articulación elegida acá → se vuelve a marcar el mismo
    await pg.click("#pick-elbow"); assert.match(await info(), /Codo de «brazo»/); await pg.keyboard.press("Escape");
    // llega al motor con el proyecto que ya trae los miembros
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const sent = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    assert.deepEqual(sent.joints.map((j) => [j.name, j.limb, j.kind, j.points.length]).sort(), [["codo", "brazo", "elbow", 3], ["rodilla", "pierna", "knee", 3]]);
    // quitar de la lista y deshacer
    await pg.click('.paso[data-step="planos"]');
    await pg.click('#pl-list li:has-text("Rodilla (pierna)") .pl-del');
    assert.deepEqual(await names(), ["brazo", "pierna", "Codo (brazo)"]);
    await pg.waitForFunction(() => !document.querySelector("#undo").disabled);
    await pg.waitForTimeout(350);
    await pg.click("#undo");
    await pg.waitForFunction(() => document.querySelectorAll("#pl-list li").length === 4);
    assert.deepEqual(await names(), ["brazo", "pierna", "Codo (brazo)", "Rodilla (pierna)"]);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("2.ª y 3.ª silueta por miembro (MIE-7): el selector, un color por silueta, guardado y llegada al motor", async () => {
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#sil-info").innerText();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    await pg.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del brazo definido"));
    assert.deepEqual(await pg.locator("#sil-which option").allInnerTexts(), ["1.ª silueta (plano del miembro)", "2.ª silueta (plano perpendicular, de frente)", "3.ª silueta (vista desde arriba)"]);
    // la 2.ª: se abre sobre su plano, con su color, y se guarda aparte de la principal
    await pg.selectOption("#sil-which", "2");
    await pg.click("#sil-open");
    await pg.locator("#sil-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("Silueta propuesta para «brazo, 2.ª silueta»"));
    const colorFor = async () => pg.evaluate(() => { const c = document.querySelector("#sil-canvas"); const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; const n = {}; for (let i = 0; i < d.length; i += 4) if (d[i + 3] === 255) { const k = d[i] + "," + d[i + 1] + "," + d[i + 2]; n[k] = (n[k] || 0) + 1; } return n; });
    assert.ok((await colorFor())["51,217,255"] > 20, "el trazo de la 2.ª silueta es celeste");
    await pg.click("#sil-save");
    await pg.locator("#sil-editor").waitFor({ state: "hidden" });
    assert.match(await info(), /Silueta de «brazo, 2\.ª silueta» guardada \(4 vértices\)/);
    assert.equal(await pg.inputValue("#sil-which"), "2");
    assert.match((await pg.locator("#sil-which option").allInnerTexts())[1], /\(corregida\)$/);
    assert.doesNotMatch((await pg.locator("#sil-which option").allInnerTexts())[0], /corregida/);
    assert.doesNotMatch((await pg.locator("#sil-limb option").allInnerTexts())[0], /corregida/, "la principal sigue sin tocar");
    // la 3.ª
    await pg.selectOption("#sil-which", "3");
    await pg.click("#sil-open");
    await pg.locator("#sil-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#sil-info").textContent.includes("Silueta propuesta para «brazo, 3.ª silueta»"));
    assert.ok((await colorFor())["153,102,255"] > 20, "el trazo de la 3.ª silueta es violeta");
    await pg.click("#sil-save");
    await pg.locator("#sil-editor").waitFor({ state: "hidden" });
    // llegan al motor: el proyecto trae el miembro con las dos siluetas, armadas por el motor sobre el plano en que se dibujaron
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const sent = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    const arm = sent.limbs.find((l) => l.name === "brazo");
    assert.deepEqual(arm.cross.polygon, [[0, 5, 0], [20, 5, 0], [20, 5, 60], [0, 5, 60]]);
    assert.deepEqual([arm.cross.plane.name, arm.cross.plane.normal], ["frente", [0, 1, 0]]);
    assert.deepEqual(arm.cross2.polygon, [[0, 5, 0], [20, 5, 0], [20, 65, 0], [0, 65, 0]]);
    assert.equal(arm.cross2.plane.name, "arriba");
    // volver a marcar el plano del brazo invalida sus siluetas (el plano cambió)
    await pg.click('.paso[data-step="planos"]');
    await pg.click("#sym-auto");
    await pg.click("#pick-arm-sym");                       // el brazo pasa a tomar el plano de simetría: sus siluetas ya no valen
    await pg.click('.paso[data-step="miembros"]');
    assert.doesNotMatch((await pg.locator("#sil-which option").allInnerTexts()).join("|"), /corregida/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("pasador del hombro (MIE-9): clic, flechas, el más ancho, achicar, guardar, deshacer y llegada al motor", async () => {
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#pin-info").innerText();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    await pg.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del brazo definido"));
    await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición automática: entra"));
    assert.match(await info(), /Pasador de brazo: cara de 600 mm²\./);
    assert.equal(await pg.locator("#vista").isHidden(), true, "el editor del pasador ocupa el lugar del visor");
    const canvas = async (fx, fy) => { const b = await pg.locator("#pin-canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    // la cara de 20×30 mm se encuadra con 36 px de margen en 640×480: 13,6 px/mm, el centro (10; 15) en el medio del lienzo
    await canvas(0.18, 0.5);                                           // 5 mm por fuera del borde: el vástago de Ø4 ni lo roza
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("No se movió: el vástago no toca la cara."));
    await canvas(0.33, 0.5);                                           // a unos 1 mm del borde: sobresale
    await pg.waitForFunction(() => /Posición elegida: no entra: el vástago de Ø4 mm sobresale/.test(document.querySelector("#pin-info").textContent));
    await pg.waitForFunction(() => !document.querySelector("#pin-shrink").hidden);
    assert.equal(await pg.locator("#pin-shrink").innerText(), "Achicar a Ø2 mm (cabeza Ø4 mm)");
    await pg.keyboard.press("Shift+ArrowRight");                       // 1 mm hacia adentro
    await pg.waitForFunction(() => /Posición elegida: (entra justo|entra:)/.test(document.querySelector("#pin-info").textContent));
    assert.equal(await pg.locator("#pin-shrink").isHidden(), true);
    await pg.click("#pin-widest");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Punto más ancho de la cara: cabe un vástago de Ø20 mm."));
    assert.match(await info(), /entra: 8 mm de borde/);
    await canvas(0.33, 0.5);
    await pg.waitForFunction(() => !document.querySelector("#pin-shrink").hidden);
    await pg.click("#pin-shrink");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Pasador achicado a Ø2 mm (cabeza Ø4 mm), entra en un círculo de Ø12 mm."));
    await pg.click("#pin-save");
    await pg.locator("#pin-editor").waitFor({ state: "hidden" });
    assert.equal(await pg.locator("#vista").isVisible(), true);
    assert.equal(await info(), "Pasador de brazo guardado.");
    assert.match((await pg.locator("#pin-limb option").allInnerTexts())[0], /\(pasador elegido\)$/);
    // llega al motor: el centro (6; 15) de la cara y los parámetros del pasador achicados
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const sent = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    assert.deepEqual(sent.limbs.find((l) => l.name === "brazo").pin_center, [6, 0, 15]);
    assert.deepEqual([sent.params.shoulder_pin.shaft_d, sent.params.shoulder_pin.head_d], [2, 4]);
    // al volver a abrirlo trae el centro elegido y los tamaños nuevos (ya no es «automático»)
    await pg.click('.paso[data-step="miembros"]'); await pg.click("#pin-open");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición elegida: entra"));
    // «Posición automática» lo suelta: el proyecto sale con pin_center = null
    await pg.click("#pin-reset");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Vuelve la posición que propone el programa."));
    await pg.click("#pin-save");
    assert.equal(await info(), "Pasador de brazo: vuelve a la posición automática.");
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const sent2 = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    assert.equal(sent2.limbs.find((l) => l.name === "brazo").pin_center, null);
    // deshacer: el miembro vuelve a «sin pasador elegido» paso a paso
    for (let i = 0; i < 6 && /pasador elegido|automática/.test(await pg.locator("#pin-limb option").first().innerText()) && /elegido/.test(await pg.locator("#pin-limb option").first().innerText()); i++) { await pg.waitForTimeout(350); await pg.click("#undo"); }
    assert.doesNotMatch(await pg.locator("#pin-limb option").first().innerText(), /elegido/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("simular el giro del hombro (MIE-10): el visor al costado, el deslizador de la flexión, el choque en rojo y la simulación vieja", async () => {
    const pg = await pageWith(STUB_WORKER);
    const sim = () => pg.locator("#pin-sim-info").innerText();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    await pg.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del brazo definido"));
    await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición automática: entra"));
    assert.equal(await pg.locator("#pin-sim-panel").isHidden(), true);
    await pg.click("#pin-sim");
    await pg.locator("#pin-sim-panel").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-sim-info").textContent.includes("Hombro (hongo)"));
    assert.match(await sim(), /el hueco se lleva 245 mm³ del torso \(1 %\) · barrido 0° … 95°.*margen del vástago al borde de la cara 0\.6 mm.*a 95° el brazo se mete 3 mm³ en el torso \(ampliá el barrido\)/s);
    assert.match(await sim(), /pared de 0\.57 mm pin_center=null/, "pasador automático: el proyecto va sin pin_center");
    assert.equal(await pg.locator("#pin-sim-flex").getAttribute("max"), "95");
    await pg.locator("#pin-sim-flex").evaluate((el) => { el.value = 40; el.dispatchEvent(new Event("input", { bubbles: true })); });
    await pg.waitForFunction(() => document.querySelector("#pin-sim-out").textContent === "40°");
    assert.match(await sim(), /a 40° el brazo gira libre/);
    // al mover el pasador la simulación queda vieja; simular de nuevo manda el centro elegido
    await pg.locator("#pin-canvas").focus(); await pg.keyboard.press("ArrowRight");
    await pg.waitForFunction(() => document.querySelector("#pin-sim-info").textContent.includes("La simulación es del pasador anterior"));
    await pg.click("#pin-sim");
    await pg.waitForFunction(() => /pin_center=\[/.test(document.querySelector("#pin-sim-info").textContent));
    assert.match(await sim(), /pin_center=\[[-\d.]+,[-\d.]+,[-\d.]+\]/);
    await pg.click("#pin-discard");
    await pg.locator("#pin-editor").waitFor({ state: "hidden" });
    await pg.click("#pin-open");                                       // al volver a abrir el editor no queda la simulación anterior
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    assert.equal(await pg.locator("#pin-sim-panel").isHidden(), true);
    assert.equal(await pg.locator("#pin-sim").isHidden(), false);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("pasador del cuello (MIE-9, PLA-11): se pega a la recta x = 0, flechas adelante / atrás, el más ancho, guardar, restablecer y deshacer", async () => {
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#pin-info").innerText();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    const buildSent = async () => { await pg.click("#build"); await pg.waitForFunction(() => !document.querySelector("#result").hidden); return JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    assert.deepEqual(await pg.locator("#pin-limb option").allInnerTexts(), [], "sin miembros ni cuello no hay a qué ponerle pasador");
    await pg.click("#pick-head");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del cuello definido"));
    assert.deepEqual(await pg.locator("#pin-limb option").allInnerTexts(), ["Cuello (cabeza)"]);
    await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición automática: entra"));
    assert.match(await info(), /Pasador de cuello \(cabeza\): cara de 240 mm²\./);
    // la cara de 20×12 mm se encuadra con 36 px de margen en 640×480: 28,8 px/mm; la recta es el eje vertical del medio y «adelante» es hacia arriba
    const canvas = async (fx, fy) => { const b = await pg.locator("#pin-canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await canvas(0.3, 0.3);                                            // un clic fuera de la recta cae sobre ella: ni se mueve hacia los costados
    await pg.waitForFunction(() => /Posición elegida: \d+(\.\d)? mm adelante de la automática/.test(document.querySelector("#pin-info").textContent));
    await pg.keyboard.press("ArrowLeft");                              // atrás, 0,1 mm
    await pg.keyboard.press("Shift+ArrowDown");                        // atrás, 1 mm
    await pg.keyboard.press("ArrowUp");                                // adelante
    await pg.click("#pin-widest");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Punto más ancho de la cara"));
    assert.match(await info(), /atrás de la automática|igual a la automática/);                       // el más ancho está en v = 0; el automático en v = 1
    await canvas(0.5, 0.5);
    await pg.click("#pin-save");
    await pg.locator("#pin-editor").waitFor({ state: "hidden" });
    assert.equal(await info(), "Pasador de cuello (cabeza) guardado.");
    assert.match((await pg.locator("#pin-limb option").first().innerText()), /\(pasador elegido\)$/);
    const sent = await buildSent();
    assert.equal(sent.head.pin_center[0], 0, "el pasador del cuello va siempre en x = 0");
    assert.equal(sent.head.pin_center[2], 60);
    assert.ok(Math.abs(sent.head.pin_center[1]) < 0.4, "elegido en el medio de la cara: " + sent.head.pin_center);
    await pg.click('.paso[data-step="miembros"]'); await pg.click("#pin-open");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición elegida:"));
    await pg.click("#pin-reset");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Vuelve la posición que propone el programa."));
    await pg.click("#pin-save");
    assert.equal(await info(), "Pasador de cuello (cabeza): vuelve a la posición automática.");
    assert.equal((await buildSent()).head.pin_center, null);
    // un cuello nuevo deja sin efecto lo elegido sobre el anterior
    await pg.click('.paso[data-step="miembros"]'); await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await canvas(0.5, 0.3); await pg.click("#pin-save");
    assert.match((await pg.locator("#pin-limb option").first().innerText()), /\(pasador elegido\)$/);
    await pg.click('.paso[data-step="planos"]'); await pg.click("#pick-head");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6], [0.5, 0.5], [0.45, 0.55], [0.55, 0.45]]) { if ((await pg.locator("#pickinfo").innerText()).includes("definido")) break; await clickCanvas(fx, fy); await pg.waitForTimeout(100); }
    await pg.waitForFunction(() => !/pasador elegido/.test(document.querySelector("#pin-limb option")?.textContent ?? ""));
    assert.equal((await buildSent()).head.pin_center, null);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("pasador con catálogo (MIE-9): contador del catálogo, imán (botón y M), mapa de calor (botón y H) y aviso sin catálogo", async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "afm-cat-"));
    fs.mkdirSync(path.join(dir, "cat"), { recursive: true });
    fs.writeFileSync(path.join(dir, "cat", "linea.json"), JSON.stringify({ nombre: "ejemplo-100", altura_mm: 100 }));
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#pin-info").innerText();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    await pg.click("#pick-arm");
    for (const [fx, fy] of [[0.4, 0.3], [0.6, 0.3], [0.5, 0.6]]) await clickCanvas(fx, fy);
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("Plano del brazo definido"));
    // sin catálogo: el editor anda igual y el imán / el mapa de calor lo explican
    await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Posición automática: entra"));
    assert.doesNotMatch(await info(), /Catálogo:/);
    await pg.click("#pin-snap");
    assert.equal(await info(), "El imán necesita un catálogo abierto.");
    await pg.click("#pin-heat");
    assert.equal(await info(), "El mapa de calor necesita un catálogo abierto.");
    await pg.click("#pin-discard");
    // con catálogo
    await pg.locator("#cat-dir").setInputFiles(path.join(dir, "cat"));
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("ejemplo-100"), "el catálogo leído");
    await pg.click('.paso[data-step="miembros"]'); await pg.click("#pin-open");
    await pg.locator("#pin-editor").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.includes("Catálogo: torsos 3/4 · brazos 17/21."));
    await pg.click("#pin-snap");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.startsWith("Imán: Posición elegida: entra"));
    assert.match(await info(), /Catálogo: torsos 3\/4 · brazos 17\/21\./);
    // el mapa de calor: se pinta con el color de cada nivel y se apaga con el mismo botón
    const green = () => pg.evaluate(() => { const c = document.querySelector("#pin-canvas"); const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 1] - d[i] > 50 && d[i + 1] - d[i + 2] > 30 && d[i + 3] > 60) n++; return n; });
    const before = await green();
    await pg.click("#pin-heat");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.startsWith("Mapa de calor del pasador: visible"));
    assert.equal(await pg.locator("#pin-heat").getAttribute("aria-pressed"), "true");
    assert.ok((await green()) > before + 300, "los puntos verdes del mapa de calor se ven");
    await pg.click("#pin-heat");
    assert.equal(await info(), "Mapa de calor del pasador: oculto.");
    assert.ok(Math.abs((await green()) - before) < 100, "sin el mapa de calor vuelve a verse como antes");
    // teclas M y H con el lienzo enfocado
    await pg.focus("#pin-canvas");
    await pg.keyboard.press("h");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.startsWith("Mapa de calor del pasador: visible"));
    await pg.keyboard.press("m");
    await pg.waitForFunction(() => document.querySelector("#pin-info").textContent.startsWith("Imán: "));
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("opciones de exportación de «Generar»: apoyar en la cama (como el escritorio), sin soportes y rellenar muslos llegan al motor", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    const st = () => pg.evaluate(() => ["#opt-orient", "#opt-flat", "#opt-fill"].map((i) => [document.querySelector(i).checked, document.querySelector(i).disabled]));
    assert.deepEqual(await st(), [[true, false], [false, false], [false, true]], "como el escritorio: apoyar en la cama viene activada; «rellenar» espera a «sin soportes»");
    const enviado = async () => {
      await pg.click("#build");
      await pg.waitForFunction(() => !document.querySelector("#result").hidden && !document.querySelector("#build").disabled);
      return JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).opciones;
    };
    assert.deepEqual(await enviado(), { orient: true, flat: false, fill_hip: false });
    assert.equal(await pg.locator("#stale").isHidden(), true);
    await pg.check("#opt-flat");
    await pg.waitForFunction(() => !document.querySelector("#stale").hidden);        // las opciones cambian el ZIP: hay que generar de nuevo
    assert.equal(await pg.isDisabled("#opt-fill"), false);
    await pg.check("#opt-fill");
    assert.deepEqual(await enviado(), { orient: true, flat: true, fill_hip: true });
    await pg.uncheck("#opt-orient");                       // sin apoyar en la cama no hay «sin soportes»
    await pg.waitForFunction(() => document.querySelector("#opt-flat").disabled);     // la página lo actualiza con el aviso de «desactualizada», no en el mismo instante
    assert.deepEqual(await st(), [[false, false], [true, true], [true, true]]);
    assert.deepEqual(await enviado(), { orient: false, flat: false, fill_hip: false });
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("planos paralelos al piso (PLA-7) y miembros desde la simetría con «Corte a» (PLA-4, PLA-12)", async () => {
    const pg = await pageWith(STUB_WORKER);
    const info = () => pg.locator("#pickinfo").innerText();
    const names = () => pg.locator("#pl-list li label span:last-child").allInnerTexts();
    const clickCanvas = async (fx, fy) => { const b = await pg.locator("#canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });                    // caja de 100 mm de alto: el motor de mentira usa k = 1
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#pickinfo").textContent.includes("triángulos"));
    // altura escrita: cuello a 40 mm
    await pg.fill("#fl-head", "40"); await pg.click("#fl-head-set");
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent === "Cuello: plano paralelo al piso a 40 mm.");
    assert.deepEqual(await names(), ["Cuello"]);
    // fuera de rango: de 0,5 mm del piso a 0,5 mm de la coronilla
    await pg.fill("#fl-head", "150"); await pg.click("#fl-head-set");
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent === "La altura tiene que estar entre 0.5 y 99.5 mm sobre el piso.");
    assert.deepEqual(await names(), ["Cuello"], "un valor fuera de rango no cambia nada");
    // sin escribir nada: la altura por defecto (cintura al 50 % de la altura de la figura)
    await pg.fill("#fl-waist", ""); await pg.click("#fl-waist-set");
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent === "Cintura: plano paralelo al piso a 50 mm.");
    assert.deepEqual(await names(), ["Cuello", "Cintura"]);
    // un clic sobre la figura: la barra del visor lo dice y la altura sale del punto
    await pg.click("#fl-head-pick");
    await pg.waitForFunction(() => !document.querySelector("#modebar").hidden);
    assert.equal(await pg.locator("#modebar .mb-title").innerText(), "Cuello paralelo al piso");
    await clickCanvas(0.5, 0.5);
    await pg.waitForFunction(() => /^Cuello: plano paralelo al piso a [\d.]+ mm\.$/.test(document.querySelector("#pickinfo").textContent) && document.querySelector("#modebar").hidden);
    assert.notEqual(await info(), "Cuello: plano paralelo al piso a 40 mm.", "el clic movió el plano");
    // brazo y pierna desde la simetría: antes hay que definir la simetría
    await pg.click("#pick-arm-sym");
    assert.equal(await info(), "Primero definí el plano de simetría.");
    assert.equal(await pg.locator("#cut-box").isHidden(), true);
    await pg.click("#sym-auto"); await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.startsWith("Plano de simetría automático"));
    await pg.click("#pick-arm-sym"); await pg.click("#pick-leg-sym");
    assert.match(await info(), /Plano del pierna tomado de la simetría; se corta a 7 mm/);
    assert.ok((await names()).includes("brazo") && (await names()).includes("pierna"));
    assert.equal(await pg.locator("#cut-box").isVisible(), true);
    assert.deepEqual(await pg.locator("#cut-limb option").allInnerTexts(), ["brazo", "pierna"]);
    assert.equal(await pg.inputValue("#cut-mm"), "12", "el brazo parte de 12 mm");
    await pg.selectOption("#cut-limb", "pierna");
    assert.equal(await pg.inputValue("#cut-mm"), "7", "la pierna parte de 7 mm");
    // «Corte a»: el brazo a 9 mm; fuera de 0,5–200 no se acepta
    await pg.selectOption("#cut-limb", "brazo");
    await pg.fill("#cut-mm", "500"); await pg.click("#cut-set");
    assert.equal(await info(), "El corte tiene que estar entre 0.5 y 200 mm del plano de simetría.");
    await pg.fill("#cut-mm", "9,5"); await pg.click("#cut-set");
    assert.equal(await info(), "«brazo» se corta a 9.5 mm del plano de simetría.");
    // llega al motor: el brazo con su desplazamiento y sin pasador fijo; la pierna con el de su tipo (sin pisar); cuello y cintura horizontales
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden && !document.querySelector("#build").disabled);
    const proj = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
    const arm = proj.limbs.find((l) => l.name === "brazo"), leg = proj.limbs.find((l) => l.name === "pierna");
    assert.ok(arm.sym && arm.cut_offset === 9.5 && arm.pin_center === null, JSON.stringify(arm));
    assert.ok(leg.sym && leg.cut_offset === undefined, "la pierna no cambió el corte: el motor usa el suyo (7 mm)");
    assert.equal(proj.waist.plane.origin[2], 50); assert.deepEqual(proj.waist.plane.normal, [0, 0, 1]);
    // quitar un miembro de la lista: sale también de «Corte a»; y todo se deshace
    const fila = (await names()).indexOf("brazo") + 1;
    await pg.click(`#pl-list li:nth-child(${fila}) .pl-del`);
    assert.deepEqual(await pg.locator("#cut-limb option").allInnerTexts(), ["pierna"]);
    await pg.evaluate(() => document.activeElement?.blur());
    await pg.keyboard.press("Control+z");
    await pg.waitForFunction(() => document.querySelectorAll("#cut-limb option").length === 2);
    await pg.selectOption("#cut-limb", "brazo");
    assert.equal(await pg.inputValue("#cut-mm"), "9.5", "deshacer devuelve el corte del brazo");
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("recortes manuales: se dibuja sobre el plano de simetría, se agrega a la lista y «Generar» lo manda al motor", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.locator("#proj").setInputFiles({ name: "fig.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100 }, limbs: [{ name: "brazo" }] })) });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);   // el STL ya pasó por el motor
    assert.deepEqual(await pg.locator("#rc-target option").allInnerTexts(), ["torso", "brazo"]);
    assert.deepEqual(await pg.locator("#rc-plane option").allInnerTexts(), ["plano de simetría", "plano de «brazo»"]);
    await pg.click("#rc-open");
    await pg.locator("#rc-editor").waitFor({ state: "visible" });
    // vista del editor: fondo [-10..40]x[0..100]; tres clics = un triángulo
    const view = fitView(bounds([[-10, 0], [40, 0], [40, 100], [-10, 100]]), 640, 480);
    const at = (p) => { const [x, y] = toScreen(view, p); return [x / 640, y / 480]; };
    const click = async (p) => { const [fx, fy] = at(p); await pg.locator("#rc-canvas").scrollIntoViewIfNeeded(); const b = await pg.locator("#rc-canvas").boundingBox(); await pg.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
    await click([5, 20]);
    await pg.click("#rc-add");
    assert.match(await pg.locator("#rc-info").innerText(), /al menos 3 vértices/, "con 1 vértice no se puede agregar");
    assert.equal(await pg.locator("#rc-list li").count(), 0);
    await click([25, 20]); await click([15, 60]);
    await pg.waitForFunction(() => document.querySelector("#rc-info").textContent.includes("3 vértices"));
    await pg.fill("#rc-dist", "12"); await pg.selectOption("#rc-op", "union");
    await pg.click("#rc-add");
    await pg.locator("#rc-editor").waitFor({ state: "hidden" });
    assert.match(await pg.locator("#rc-list li").innerText(), /torso · unir · plano de simetría · 3 vértices · 12 mm/);
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const proj = JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto;
    const t = JSON.parse(proj).trims;
    assert.equal(t.length, 1);
    assert.deepEqual([t[0].target, t[0].op, t[0].distance, t[0].symmetric, t[0].shape], ["torso", "union", 12, true, "polygon"]);
    assert.deepEqual(t[0].plane.normal, [1, 0, 0]);
    assert.equal(t[0].polygon.length, 3);
    assert.ok(t[0].polygon.every((q) => q[0] === 0), "el polígono tiene que quedar sobre el plano x = 0 (u, v → 3D)");
    // quitar
    await pg.click("#rc-list li button");
    assert.equal(await pg.locator("#rc-list li").count(), 0);
    await pg.close();
  });

  await step("un STL de más de 75 MB se rechaza antes de leerlo, con un mensaje claro, y la página sigue libre", async () => {
    const pg = await pageWith(STUB_WORKER);
    const big = path.join(os.tmpdir(), `afm_enorme_${process.pid}.stl`);     // Playwright no acepta buffers de más de 50 MB: va por ruta
    fs.writeFileSync(big, Buffer.alloc(76 * 1024 * 1024));
    try {
      await pg.locator("#stl").setInputFiles(big);
      await waitOn(pg, () => document.querySelector("#log").textContent.includes("el máximo en el navegador es 75 MB"), "el mensaje de límite");
    } finally { fs.rmSync(big, { force: true }); }
    assert.equal(await pg.locator("#stlinfo").innerText(), "");
    assert.equal(await pg.locator("#demo").isDisabled(), false);
    await pg.close();
  });

  await step("un proyecto que cita archivos del escritorio: lista lo que falta, bloquea Generar y manda lo adjuntado al motor", async () => {
    const pg = await pageWith(STUB_WORKER);
    const proj = (extra) => ({ name: "sucre.proyecto", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ version: 1, limbs: [], head: { replacement_path: "/home/sa/Desktop/sucre/sucre_cabeza.stl" }, ...extra })) });
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    assert.equal(await pg.locator("#refs").isHidden(), true, "sin proyecto no hay nada que adjuntar");
    await pg.locator("#proj").setInputFiles(proj({}));
    await pg.locator("#refs").waitFor({ state: "visible" });
    assert.match(await pg.locator("#reflist").innerText(), /✗ sucre_cabeza\.stl \(cabeza de reemplazo\)/);
    assert.equal(await pg.locator("#build").isDisabled(), true);
    assert.match(await pg.locator("#buildhint").innerText(), /falta adjuntar «sucre_cabeza\.stl»/);
    await pg.locator("#refsel").setInputFiles({ name: "otra.stl", mimeType: "model/stl", buffer: boxStl() });   // otro nombre: no sirve
    assert.equal(await pg.locator("#build").isDisabled(), true);
    await pg.locator("#refsel").setInputFiles({ name: "sucre_cabeza.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled);
    assert.match(await pg.locator("#reflist").innerText(), /✓ sucre_cabeza\.stl/);
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    const log = await pg.locator("#log").innerText();
    assert.match(log, /Aviso: recibidos: .*sucre_cabeza\.stl:\d+/, "el adjunto llegó al motor antes de generar");
    assert.match(log, /otra\.stl:/, "los adjuntos sobrantes también se mandan (no estorban)");
    // Lo que la web no soporta: el catálogo bloquea; el color solo avisa.
    await pg.locator("#proj").setInputFiles(proj({ parts: { brazo_izq: { ref: "x" } } }));
    await pg.waitForFunction(() => document.querySelector("#buildhint").textContent.includes("no soporta"));
    assert.equal(await pg.locator("#build").isDisabled(), true);
    await pg.locator("#proj").setInputFiles(proj({ color: { source_path: "/home/sa/sucre.fbx" } }));
    await pg.waitForFunction(() => document.querySelector("#reflist").innerText.includes("Aviso: el proyecto tiene color"));
    assert.equal(await pg.locator("#build").isDisabled(), false, "el color solo avisa");
    await pg.close();
  });

  await step("«Cancelar»: corta una generación colgada, la página queda libre y el motor nuevo recibe de nuevo el STL y los adjuntos", async () => {
    const pg = await pageWith(STUB_WORKER);
    const proj = (extra) => ({ name: "p.proyecto", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ version: 1, limbs: [], head: { replacement_path: "/home/sa/sucre_cabeza.stl" }, ...extra })) });
    assert.equal(await pg.locator("#cancel").isHidden(), true, "sin acción en curso no hay nada que cancelar");
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => document.querySelector("#stlinfo").textContent.includes("12 triángulos"));
    await pg.locator("#refsel").setInputFiles({ name: "sucre_cabeza.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.locator("#proj").setInputFiles(proj({ marca: "__colgar__" }));
    await pg.waitForFunction(() => !document.querySelector("#build").disabled);
    await pg.click("#build");
    await pg.locator("#cancel").waitFor({ state: "visible" });
    await pg.waitForFunction(() => document.querySelector("#stage").textContent.includes("Separando la cabeza"));
    assert.equal(await pg.locator("#build").isDisabled(), true, "mientras corre, lo demás sigue deshabilitado");
    await pg.click("#cancel");
    await pg.waitForFunction(() => document.querySelector("#log").textContent.includes("Cancelado"));
    assert.equal(await pg.locator("#cancel").isHidden(), true);
    assert.equal(await pg.locator("#bar").isHidden(), true, "la barra de progreso se apaga");
    assert.equal(await pg.locator("#stage").innerText(), "");
    assert.equal(await pg.locator("#workererror").isHidden(), true, "cancelar no es un fallo del motor");
    await pg.waitForFunction(() => !document.querySelector("#build").disabled);
    // El worker nuevo está vacío: generar otra vez tiene que recargarle el STL y los adjuntos solo.
    await pg.locator("#proj").setInputFiles(proj({ marca: "__estado__" }));
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    assert.match(await pg.locator("#log").innerText(), /Aviso: estado: stl=true adjuntos=1/);
    assert.equal(await pg.locator("#cancel").isHidden(), true);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("«Armar desde un catálogo»: elegir la carpeta, cambiar un color, 3MF de Bambu, errores y «Cancelar» con reenvío del catálogo", async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "afm-cat-"));
    const put = (rel, data) => { const f = path.join(dir, "mi-catalogo", rel); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, typeof data === "string" ? data : JSON.stringify(data)); };
    put("linea.json", { nombre: "proceres-127", altura_mm: 127 });
    put("paleta.json", { roles: [{ id: "piel", nombre: "piel", hex: "#EABF97" }, { id: "rojo", nombre: "rojo", hex: "#E01B24" }] });
    put("figuras/belgrano.receta.json", { personaje: "belgrano" });
    put("figuras/colgada.receta.json", { personaje: "colgada", marca: "__colgar__" });
    put("figuras/sucre.receta.json", { personaje: "sucre", paleta_override: { rojo: "#112233" } });
    put("piezas/cabeza/a@1.stl", "solid x\nendsolid x\n");
    put("piezas/cabeza/a@1.colorrgb.npz", "npz");
    put("previews/sucre.png", "png"); put("README.md", "x"); put(".git/HEAD", "ref");
    const pg = await pageWith(STUB_WORKER);
    assert.equal(await pg.locator("#cat-opts").isHidden(), true, "sin carpeta no hay opciones");
    await pg.locator("#cat-dir").setInputFiles(path.join(dir, "mi-catalogo"));
    await waitOn(pg, () => !document.querySelector("#cat-opts").hidden, "las opciones del catálogo");
    assert.match(await pg.locator("#cat-info").innerText(), /Línea «proceres-127» de 127 mm: 3 figuras, 2 colores de paleta, 7 archivos/);
    assert.deepEqual(await pg.locator("#cat-recipe option").allInnerTexts(), ["belgrano (figuras/belgrano.receta.json)", "colgada (figuras/colgada.receta.json)", "sucre (figuras/sucre.receta.json)"]);
    // Sucre: el rojo de la receta (#112233) es el color base; cambiar solo la piel.
    await pg.locator("#cat-recipe").selectOption({ label: "sucre (figuras/sucre.receta.json)" });
    assert.deepEqual(await pg.locator("#cat-roles input").evaluateAll((l) => l.map((i) => [i.dataset.role, i.value])), [["piel", "#eabf97"], ["rojo", "#112233"]]);
    await pg.locator('#cat-roles input[data-role="piel"]').fill("#00ff00");
    await pg.click("#cat-build");
    await waitOn(pg, () => !document.querySelector("#result").hidden, "el resultado del armado");
    const rep = await pg.locator("#report").innerText();
    const echo = JSON.parse(rep.slice(rep.indexOf("{"))).armar;
    assert.equal(echo.personaje, "sucre");
    assert.deepEqual(echo.color_overrides, { piel: "#00FF00" }, "solo viaja lo que se cambió");
    assert.deepEqual(echo.bambu, { max_colors: 8, min_area_pct: 0.5 });
    assert.deepEqual(echo.catalogo, ["mi-catalogo/figuras/belgrano.receta.json", "mi-catalogo/figuras/colgada.receta.json", "mi-catalogo/figuras/sucre.receta.json",
      "mi-catalogo/linea.json", "mi-catalogo/paleta.json", "mi-catalogo/piezas/cabeza/a@1.colorrgb.npz", "mi-catalogo/piezas/cabeza/a@1.stl"].sort(), "se mandan solo piezas, fichas, recetas, paleta y color (nada de vistas previas, README ni .git)");
    assert.equal(await pg.locator("#pose").isHidden(), true, "el armado desde catálogo no tiene la vista de pose");
    assert.match(await pg.locator("#download").innerText(), /Descargar ZIP \(2 archivos/);
    // Sin 3MF y con opciones de Bambu inválidas.
    await pg.locator("#cat-bambu").uncheck();
    await pg.click("#cat-build");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Listo en") && document.querySelector("#report").textContent.includes('"bambu": null'), "el armado sin 3MF");
    await pg.locator("#cat-bambu").check(); await pg.locator("#cat-bambu-n").fill("0");
    await pg.click("#cat-build");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Error: Bambu: la cantidad de colores"), "el aviso de opciones de Bambu inválidas");
    await pg.locator("#cat-bambu-n").fill("8");
    // «Cancelar» a mitad de un armado: el worker nuevo no tiene el catálogo y la página se lo vuelve a mandar.
    await pg.locator("#cat-recipe").selectOption({ label: "colgada (figuras/colgada.receta.json)" });
    await pg.click("#cat-build");
    await pg.locator("#cancel").waitFor({ state: "visible" });
    await waitOn(pg, () => document.querySelector("#stage").textContent.includes("Armando la figura"), "la etapa de armado");
    await pg.click("#cancel");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Cancelado"), "la cancelación");
    await waitOn(pg, () => !document.querySelector("#cat-build").disabled, "la página libre");
    await pg.locator("#cat-recipe").selectOption({ label: "belgrano (figuras/belgrano.receta.json)" });
    await pg.click("#cat-build");
    await waitOn(pg, () => document.querySelector("#report").textContent.includes('"personaje": "belgrano"'), "el armado tras cancelar");
    const rep2 = await pg.locator("#report").innerText();
    assert.equal(JSON.parse(rep2.slice(rep2.indexOf("{"))).armar.catalogo.length, 7, "el worker nuevo recibió de nuevo todo el catálogo");
    // Una carpeta sin linea.json no sirve y lo dice.
    const vacia = path.join(dir, "otra"); fs.mkdirSync(vacia); fs.writeFileSync(path.join(vacia, "piezas.stl"), "x");
    await pg.locator("#cat-dir").setInputFiles(vacia);
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("linea.json"), "el aviso de la carpeta sin línea");
    assert.equal(await pg.locator("#cat-opts").isHidden(), true);
    assert.equal(await pg.locator("#cat-build").isDisabled(), true);
    assert.deepEqual(pg.errs, []);
    await pg.close();
    fs.rmSync(dir, { recursive: true, force: true });
  });

  await step("«Altura de la figura»: rango, se aplica al generar y al guardar, se deshace y deja la figura desactualizada", async () => {
    const pg = await pageWith(STUB_WORKER);
    assert.equal(await pg.locator("#fig-h").isDisabled(), true, "sin proyecto no se cambia la altura");
    await pg.locator("#stl").setInputFiles({ name: "alto.stl", mimeType: "model/stl", buffer: boxStl() });
    await waitOn(pg, () => document.querySelector("#stlinfo").textContent !== "" && !document.querySelector("#build").disabled, "el STL y el proyecto nuevo");
    assert.equal(await pg.locator("#fig-h").inputValue(), "100");
    const hecho = () => pg.locator("#fig-h-info").innerText();
    await pg.locator("#fig-h").fill("500"); await pg.click("#fig-h-apply");
    assert.match(await hecho(), /entre 20 y 400 mm/);
    assert.equal(await pg.locator("#fig-h").inputValue(), "100", "un valor fuera de rango no queda escrito");
    await pg.click("#build");
    await waitOn(pg, () => !document.querySelector("#result").hidden, "la primera generación");
    assert.doesNotMatch(await pg.locator("#report").innerText(), /escalado/, "sin cambiar la altura el proyecto viaja tal cual");
    await pg.locator("#fig-h").fill("150"); await pg.locator("#fig-h").press("Enter");
    assert.match(await hecho(), /Altura de la figura: 150 mm/);
    assert.equal(await pg.locator("#stale").isVisible(), true, "cambiar la altura deja la figura desactualizada");
    await pg.click("#build");
    await waitOn(pg, () => document.querySelector("#report").textContent.includes("escalado"), "la generación con la altura nueva");
    const rep = (await pg.locator("#report").innerText()).replace(/\\"/g, '"').replace(/\\n\s*/g, " ");     // el proyecto viaja como texto dentro del informe
    assert.match(rep, /"ref_height": 150/); assert.match(rep, /"de": 100/);
    // «Guardar proyecto» lleva la misma altura.
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    assert.match(fs.readFileSync(await dl.path(), "utf8"), /"ref_height": 150/);
    // Deshacer y rehacer: la altura es una edición más.
    await pg.click("#undo");
    assert.equal(await pg.locator("#fig-h").inputValue(), "100");
    assert.match(await pg.locator("#pickinfo").innerText(), /Deshecho: altura de la figura/);
    await pg.click("#redo");
    assert.equal(await pg.locator("#fig-h").inputValue(), "150");
    // Volver al valor del proyecto no es un cambio.
    await pg.locator("#fig-h").fill("100"); await pg.click("#fig-h-apply");
    assert.equal(await pg.evaluate(() => document.querySelector("#undo").disabled), false);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("«Simetría automática (x = 0)»: sin proyecto avisa; con proyecto define el plano x = 0 con cualquier frente y se deshace", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.click("#sym-auto");
    assert.match(await pg.locator("#pickinfo").innerText(), /Cargá un STL/);
    await pg.locator("#stl").setInputFiles({ name: "sim.stl", mimeType: "model/stl", buffer: boxStl() });
    await waitOn(pg, () => document.querySelector("#stlinfo").textContent !== "" && !document.querySelector("#build").disabled, "el STL y el proyecto nuevo");
    for (const front of ["+Y", "-Y"]) {
      await pg.selectOption("#front", front);
      await pg.click("#sym-auto");
      await waitOn(pg, () => document.querySelector("#pickinfo").textContent.includes("Plano de simetría automático"), "el plano automático");
      await pg.click("#build");
      await pg.waitForFunction((f) => document.querySelector("#report").textContent.replace(/\\"/g, '"').includes(`"front":"${f}"`), front);
      const proj = JSON.parse(JSON.parse(await pg.evaluate(() => document.querySelector("#report").textContent.replace(/^[^\n]*\n/, ""))).proyecto);
      assert.equal(proj.front, front);
      const n = proj.symmetry.normal;
      assert.ok(Math.abs(n[0] - 1) < 1e-9 && Math.abs(n[1]) < 1e-9 && Math.abs(n[2]) < 1e-9, `normal +X con frente ${front}: ${n}`);
    }
    await pg.click("#undo");
    assert.match(await pg.locator("#pickinfo").innerText(), /Deshecho/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("cambios sin guardar: título con «*», aviso al cerrar y confirmación antes de abrir otro STL, proyecto o uno nuevo; guardar limpia", async () => {
    const pg = await pageWith(STUB_WORKER);
    const title = () => pg.title();
    const unload = () => pg.evaluate(() => { const ev = new Event("beforeunload", { cancelable: true }); window.dispatchEvent(ev); return ev.defaultPrevented; });
    assert.match(await title(), /^Action Figure Maker/, "sin figura el título es el de siempre");
    await pg.locator("#stl").setInputFiles({ name: "cambios.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    assert.match(await title(), /^cambios — Action Figure Maker/);
    assert.equal(await unload(), false, "recién abierto no hay nada que perder");
    await pg.locator("#fig-h").fill("150"); await pg.click("#fig-h-apply");
    await pg.waitForFunction(() => document.title.startsWith("*cambios — "));
    assert.equal(await unload(), true, "con cambios el navegador avisa al cerrar");
    // «Proyecto nuevo»: cancelar deja todo como estaba; aceptar descarta
    let msg = null;
    pg.once("dialog", (d) => { msg = d.message(); d.dismiss(); });
    await pg.click("#menu-abrir summary"); await pg.click('[data-menu="proj-new"]');
    await pg.waitForTimeout(200);
    assert.match(msg, /cambios sin guardar.*«Proyecto nuevo»/s);
    assert.equal(await pg.inputValue("#fig-h"), "150"); assert.match(await title(), /^\*cambios/);
    pg.once("dialog", (d) => d.accept());
    await pg.click("#menu-abrir summary"); await pg.click('[data-menu="proj-new"]');
    await pg.waitForFunction(() => document.querySelector("#fig-h").value === "100" && !document.title.startsWith("*"));
    // guardar limpia el «*»
    await pg.locator("#fig-h").fill("120"); await pg.click("#fig-h-apply");
    await pg.waitForFunction(() => document.title.startsWith("*"));
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    await dl.path();
    await pg.waitForFunction(() => !document.title.startsWith("*"));
    assert.equal(await unload(), false);
    // otro STL: cancelar no lo carga y deja el campo libre; aceptar lo carga
    await pg.locator("#fig-h").fill("130"); await pg.click("#fig-h-apply");
    await pg.waitForFunction(() => document.title.startsWith("*"));
    pg.once("dialog", (d) => d.dismiss());
    await pg.locator("#stl").setInputFiles({ name: "otro.stl", mimeType: "model/stl", buffer: boxStl(30, 10, 50) });
    await pg.waitForTimeout(300);
    assert.match(await title(), /^\*cambios/, "cancelado: sigue el STL de antes");
    assert.equal(await pg.locator("#stl").evaluate((i) => i.value), "", "cancelado: el campo queda libre");
    pg.once("dialog", (d) => d.accept());
    await pg.locator("#stl").setInputFiles({ name: "otro.stl", mimeType: "model/stl", buffer: boxStl(30, 10, 50) });
    await pg.waitForFunction(() => document.title.startsWith("otro — "));
    // abrir un proyecto con cambios pendientes también pregunta
    await pg.locator("#fig-h").fill("140"); await pg.click("#fig-h-apply");
    await pg.waitForFunction(() => document.title.startsWith("*"));
    pg.once("dialog", (d) => d.dismiss());
    await pg.locator("#proj").setInputFiles({ name: "p.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await pg.waitForTimeout(300);
    assert.equal(await pg.inputValue("#fig-h"), "140");
    pg.once("dialog", (d) => d.accept());
    await pg.locator("#proj").setInputFiles({ name: "p.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await pg.waitForFunction(() => document.title.startsWith("p.proyecto — "));
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("autoguardado: al ocultar la pestaña se guarda la sesión; al volver se ofrece recuperarla (STL, proyecto y lo elegido), descartarla, y guardar el proyecto la borra", async () => {
    const pg = await pageWith(STUB_WORKER);
    const banner = () => pg.locator("#recover");
    const reabrir = async () => { await pg.evaluate(() => window.dispatchEvent(new Event("pagehide"))); await pg.waitForTimeout(400); await pg.reload(); await pg.waitForTimeout(500); };
    assert.equal(await banner().isHidden(), true, "sin sesión anterior no hay aviso");
    await pg.locator("#stl").setInputFiles({ name: "sesion.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await reabrir();
    assert.equal(await banner().isHidden(), true, "sin cambios no se guarda nada");
    // con cambios: se guarda y se ofrece
    await pg.locator("#stl").setInputFiles({ name: "sesion.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await pg.locator("#fig-h").fill("150"); await pg.click("#fig-h-apply");
    await pg.selectOption("#front", "-Y");
    await pg.waitForFunction(() => document.title.startsWith("*"));
    await reabrir();
    assert.equal(await banner().isVisible(), true);
    assert.match(await pg.locator("#recover-txt").innerText(), /sesión anterior con cambios sin guardar.*sesion/s);
    await pg.click("#recover-yes");
    await pg.waitForFunction(() => document.querySelector("#stlinfo").textContent && document.querySelector("#fig-h").value === "150");
    assert.equal(await pg.inputValue("#front"), "-Y");
    assert.equal(await banner().isHidden(), true);
    assert.match(await pg.title(), /^\*sesion — /, "lo recuperado sigue siendo «sin guardar»");
    assert.equal(await pg.locator("#build").isDisabled(), false, "el STL recuperado ya está en el motor: se puede generar");
    // descartar: no vuelve a ofrecerse
    await reabrir();
    assert.equal(await banner().isVisible(), true);
    await pg.click("#recover-no");
    await reabrir();
    assert.equal(await banner().isHidden(), true);
    // guardar el proyecto limpia lo guardado en el navegador
    await pg.locator("#stl").setInputFiles({ name: "sesion.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await pg.locator("#fig-h").fill("130"); await pg.click("#fig-h-apply");
    await pg.evaluate(() => window.dispatchEvent(new Event("pagehide"))); await pg.waitForTimeout(400);
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    await dl.path();
    await pg.waitForFunction(() => !document.title.startsWith("*"));
    await reabrir();
    assert.equal(await banner().isHidden(), true, "tras guardar no hay nada que recuperar");
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("autoguardado: con IndexedDB bloqueada la página funciona igual, sin aviso de sesión", async () => {
    const pg = await pageWith(STUB_WORKER);
    await pg.close();
    const ctx = await browser.newContext();
    const p2 = withPanels(await ctx.newPage());
    p2.setDefaultTimeout(8000); p2.errs = [];
    p2.on("pageerror", (e) => p2.errs.push("pageerror: " + e.message));
    await p2.addInitScript(() => { Object.defineProperty(window, "indexedDB", { get() { throw new Error("bloqueada (simulado)"); } }); });
    await p2.route("**/worker.js", (r) => r.fulfill({ contentType: "text/javascript", body: STUB_WORKER }));
    await p2.route(/\/(version\.json|build-info\.js)/, (r) => r.fulfill({ status: 404, body: "" }));
    await p2.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)$/, (r) => {
      const f = path.join(process.env.THREE_DIR ?? "", r.request().url().match(/three@[^/]+\/(.*)$/)[1]);
      return process.env.THREE_DIR && fs.existsSync(f) ? r.fulfill({ contentType: "text/javascript", body: fs.readFileSync(f) }) : r.continue();
    });
    await p2.goto(base);
    await p2.locator("#stl").setInputFiles({ name: "x.stl", mimeType: "model/stl", buffer: boxStl() });
    await p2.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await p2.locator("#fig-h").fill("150"); await p2.click("#fig-h-apply");
    await p2.evaluate(() => window.dispatchEvent(new Event("pagehide")));
    await p2.waitForTimeout(300);
    assert.equal(await p2.locator("#recover").isHidden(), true);
    assert.deepEqual(p2.errs, []);
    await ctx.close();
  });

  await step("«Siguiente pendiente»: salta al primer paso que pide atención (parámetros y recortes no), con el botón y con Alt+→", async () => {
    const pg = await pageWith(STUB_WORKER);
    const btn = pg.locator("#next-pending");
    const paso = () => pg.locator('.paso[aria-current="step"]').getAttribute("data-step");
    await pg.waitForTimeout(200);
    assert.equal(await paso(), "figura");
    assert.equal(await btn.getAttribute("aria-disabled"), "false", "sin nada cargado todo está pendiente");
    await pg.locator("#stl").setInputFiles({ name: "sig.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    await btn.click();
    assert.equal(await paso(), "planos", "figura ya está lista: sigue «Planos» (falta la simetría)");
    await pg.click("#sym-auto");
    await pg.waitForFunction(() => document.querySelector("#pickinfo").textContent.includes("simetría automático"));
    await btn.click();
    assert.equal(await paso(), "miembros", "con la simetría, falta algún miembro");
    await btn.click();
    assert.equal(await paso(), "generar", "parámetros y recortes no piden atención: se salta a «Generar»");
    await pg.keyboard.press("Alt+ArrowRight");
    assert.equal(await paso(), "miembros", "da la vuelta: «Miembros» sigue con el aviso");
    await pg.click("#build");
    await pg.waitForFunction(() => !document.querySelector("#result").hidden);
    await pg.click('.paso[data-step="figura"]');
    await btn.click();
    assert.equal(await paso(), "miembros");
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("idioma: se elige por el navegador (?lang= manda), el selector cambia textos fijos y parámetros, se recuerda al recargar y la búsqueda sigue el idioma", async () => {
    const pg = await pageWith(STUB_WORKER, { locale: "pt-BR" });
    await pg.waitForFunction(() => document.documentElement.lang === "pt");
    assert.equal(await pg.inputValue("#lang"), "pt");
    assert.equal(await pg.locator("#build").innerText(), "Gerar");
    assert.match(await pg.title(), /^Action Figure Maker — articule sua figura/);
    assert.match(await pg.locator('.paso[data-step="miembros"]').innerText(), /○\s+Membros$/);
    // a mano: inglés. Cambia lo fijo, los atributos (title, placeholder) y los parámetros
    await pg.selectOption("#lang", "en");
    await pg.waitForFunction(() => document.documentElement.lang === "en");
    assert.equal(await pg.locator("#build").innerText(), "Generate");
    assert.match(await pg.locator('.paso[data-step="miembros"]').innerText(), /○\s+Limbs$/);
    assert.match(await pg.title(), /^Action Figure Maker — articulate your figure/);
    assert.equal(await pg.getAttribute("#pm-q", "placeholder"), "e.g. clearance, hip, click");
    assert.equal(await pg.getAttribute("#redo", "aria-label"), "Redo");
    await pg.click('.paso[data-step="parametros"]');
    await pg.waitForFunction(() => document.querySelectorAll("#pm-list .pm-fila").length === 49);
    assert.match(await pg.locator("#pm-list .pm-fila").first().innerText(), /Limb–cavity clearance \(mm\)/);
    assert.equal(await pg.locator("#pm-list .pm-grupo summary").first().innerText(), "General");
    await pg.fill("#pm-q", "hip pin");
    assert.ok((await pg.locator("#pm-list .pm-fila:not([hidden])").count()) >= 4, "la búsqueda usa las palabras del idioma elegido");
    await pg.fill("#pm-q", "");
    // se recuerda al recargar; ?lang= manda sobre lo recordado
    await pg.reload(); await pg.waitForFunction(() => document.documentElement.lang === "en");
    assert.equal(await pg.inputValue("#lang"), "en");
    await pg.goto(`${base}?lang=es`); await pg.waitForFunction(() => document.querySelector("#build").innerText === "Generar");
    assert.equal(await pg.inputValue("#lang"), "es");
    await pg.click('.paso[data-step="parametros"]');
    await pg.waitForFunction(() => document.querySelectorAll("#pm-list .pm-fila").length === 49);
    assert.match(await pg.locator("#pm-list .pm-fila").first().innerText(), /Holgura miembro–cavidad \(mm\)/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
    // sin almacenamiento y con un idioma que no existe: español
    const pg2 = await pageWith(STUB_WORKER, { locale: "ja-JP" });
    assert.equal(await pg2.locator("#build").innerText(), "Generar");
    assert.equal(await pg2.inputValue("#lang"), "es");
    await pg2.close();
  });

  await step("idioma de lo que arma el código: avisos y errores salen en el idioma elegido, lo que sigue en su texto inicial se traduce al cambiar y el motor recibe el idioma", async () => {
    const pg = await pageWith(STUB_WORKER);          // es-AR
    await pg.waitForFunction(() => document.documentElement.lang === "es");
    await pg.evaluate(() => { window.__msgs = []; const P = Worker.prototype.postMessage; Worker.prototype.postMessage = function (m, t) { window.__msgs.push(`${m.type}:${m.lang ?? ""}`); return P.call(this, m, t); }; });
    assert.match(await pg.locator("#projinfo").innerText(), /^Sin proyecto: /);
    await pg.selectOption("#lang", "en");
    await pg.waitForFunction(() => document.querySelector("#projinfo").innerText.startsWith("No project: "));
    assert.equal(await pg.locator("#half").innerText(), "Dim one half: no");
    assert.equal(await pg.locator("#log-toggle").innerText(), "Log ▴");
    assert.equal(await pg.getAttribute("#undo", "title"), "Undo (Ctrl+Z)");
    assert.equal(await pg.getAttribute('.paso[data-step="miembros"]', "title"), "pending");
    assert.equal(await pg.locator("#buildhint").innerText(), "(the STL is missing)");
    // un error de la página en inglés (y el nombre del archivo en el aviso)
    await pg.locator("#proj").setInputFiles({ name: "malo.proyecto", mimeType: "application/json", buffer: Buffer.from("{no es json") });
    await pg.waitForFunction(() => document.querySelector("#projinfo").innerText.includes("is not a valid project"));
    assert.match(await pg.locator("#log").innerText(), /The project is not valid JSON\./);
    // cargar un STL inicia el motor con el idioma elegido, y cambiar de idioma después se lo avisa
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => document.querySelector("#stlinfo").innerText.includes("triangles"));
    assert.match(await pg.locator("#stlinfo").innerText(), /^12 triangles, 100\.0 mm tall, watertight$/);
    await pg.waitForSelector("#fit");
    assert.equal(await pg.locator("#fit").innerText(), "Fit", "el cubo de vista se rotula en el idioma elegido");
    assert.equal(await pg.getAttribute('[data-cara="front"]', "title"), "View: Front");
    await pg.selectOption("#lang", "pt");
    await pg.waitForFunction(() => document.documentElement.lang === "pt");
    const msgs = await pg.evaluate(() => window.__msgs);
    assert.ok(msgs.includes("init:en"), `init lleva el idioma: ${msgs}`);
    assert.ok(msgs.includes("set_lang:en") && msgs.includes("set_lang:pt"), `set_lang en cada cambio: ${msgs}`);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("«Corregir tolerancias automáticamente»: casilla de «Generar», se deshace, llega al proyecto (y al guardado) y el informe dice qué se corrigió", async () => {
    const pg = await pageWith(STUB_WORKER);
    assert.equal(await pg.isDisabled("#opt-autotol"), true, "sin proyecto no se puede marcar");
    await pg.locator("#stl").setInputFiles({ name: "tol.stl", mimeType: "model/stl", buffer: boxStl() });
    await pg.waitForFunction(() => !document.querySelector("#build").disabled && document.querySelector("#stlinfo").textContent);
    assert.equal(await pg.isChecked("#opt-autotol"), false, "como el escritorio: viene apagada");
    const generar = async () => {
      await pg.click("#build");
      await pg.waitForFunction(() => !document.querySelector("#result").hidden && !document.querySelector("#build").disabled);
      return pg.locator("#report").innerText();
    };
    assert.doesNotMatch(await generar(), /Tolerancias corregidas|auto_fix_tolerances/);
    await pg.check("#opt-autotol");
    await pg.waitForFunction(() => !document.querySelector("#stale").hidden);          // cambia el ZIP: hay que generar de nuevo
    const rep = await generar();
    assert.match(rep, /Tolerancias corregidas en los pasadores de cadera: vástago 4\.10 → 3\.60 mm, cabeza 6\.60 → 6\.60 mm \(separación entre cabezas 1\.20 mm\)/);
    assert.match(rep.replace(/\\"/g, '"'), /"auto_fix_tolerances": true/);
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    assert.match(fs.readFileSync(await dl.path(), "utf8"), /"auto_fix_tolerances": true/);
    await pg.click("#undo");
    assert.equal(await pg.isChecked("#opt-autotol"), false);
    assert.match(await pg.locator("#pickinfo").innerText(), /Deshecho: corregir tolerancias/);
    await pg.click("#redo");
    assert.equal(await pg.isChecked("#opt-autotol"), true);
    // un proyecto que ya la trae encendida la muestra encendida y apagarla la saca del proyecto
    await pg.locator("#proj").setInputFiles({ name: "con.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100, auto_fix_tolerances: true }, limbs: [] })) });
    await pg.waitForFunction(() => document.querySelector("#projinfo").textContent.includes("con.proyecto"));
    assert.equal(await pg.isChecked("#opt-autotol"), true);
    await pg.uncheck("#opt-autotol");
    const [dl2] = await Promise.all([pg.waitForEvent("download"), pg.click("#save-proj")]);
    assert.doesNotMatch(fs.readFileSync(await dl2.path(), "utf8"), /auto_fix_tolerances/);
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("«Catalogar la figura cortada»: crear la línea, elegir lugares, versión nueva sola, el ZIP y el catálogo sobrevive a «Cancelar»", async () => {
    const pg = await pageWith(STUB_WORKER);
    const hint = () => pg.locator("#cn-hint").innerText();
    assert.match(await hint(), /falta cargar el STL/);
    await pg.locator("#stl").setInputFiles({ name: "Mi Muñeco.stl", mimeType: "model/stl", buffer: boxStl() });
    await waitOn(pg, () => document.querySelector("#stlinfo").textContent !== "", "el STL cargado");
    await waitOn(pg, () => !document.querySelector("#build").disabled, "el proyecto nuevo");
    assert.match(await hint(), /falta abrir un catálogo o crear uno nuevo/);
    assert.equal(await pg.locator("#cn-open").isDisabled(), true);
    // Crear la línea: nombre obligatorio y válido para el motor; la página trae el linea.json y lo adopta.
    await pg.click("#cn-create");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Escribí el nombre de la línea nueva"), "el aviso de nombre vacío");
    await pg.locator("#cn-name").fill("prueba"); await pg.locator("#cn-h").fill("100");
    await pg.click("#cn-create");
    await waitOn(pg, () => document.querySelector("#cn-open") && !document.querySelector("#cn-open").disabled, "catalogar habilitado");
    assert.match(await pg.locator("#cat-info").innerText(), /Línea «prueba» de 100 mm: todavía no trae figuras/);
    assert.equal(await pg.locator("#cat-opts").isHidden(), true, "sin recetas no hay «Armar»");
    assert.equal(await pg.locator("#cn-create").isDisabled(), true, "ya hay un catálogo: no se crea otro");
    // Abrir el diálogo: el nombre sale del STL; lo disponible y no existente viene marcado; el brazo no está disponible.
    await pg.click("#cn-open");
    await waitOn(pg, () => !document.querySelector("#cn-opts").hidden, "las opciones de catalogar");
    assert.match(await pg.locator("#cn-prefix").innerText(), /tipo-Mi Muñeco-01/);
    assert.deepEqual(await pg.locator("#cn-places input").evaluateAll((l) => l.map((i) => [i.dataset.lugar, i.checked, i.disabled])),
      [["cabeza", true, false], ["torso", false, false], ["brazo", false, true], ["pierna", true, false]]);
    assert.match(await pg.locator("#cn-places").innerText(), /Torso\s+\(ya está: torso-Mi Muñeco-01@1\)/);
    assert.match(await pg.locator("#cn-places").innerText(), /Brazo — el proyecto no define un brazo/);
    assert.equal(await pg.locator("#cn-newv").isChecked(), false);
    await pg.locator('#cn-places input[data-lugar="torso"]').check();
    assert.equal(await pg.locator("#cn-newv").isChecked(), true, "elegir algo que ya está marca «versión nueva»");
    await pg.locator('#cn-places input[data-lugar="torso"]').uncheck();
    await pg.locator("#cn-newv").uncheck();
    // Catalogar: viajan los lugares marcados, la página trae las piezas nuevas y muestra el resultado.
    await pg.click("#cn-go");
    await waitOn(pg, () => !document.querySelector("#cn-result").hidden, "el resultado de catalogar");
    assert.deepEqual(await pg.locator("#cn-list li").allInnerTexts(), ["cabeza-Mi Muñeco-01@1 (cabeza)", "pierna-Mi Muñeco-01@1 (pierna)"]);
    assert.match(await pg.locator("#cn-done").innerText(), /Catalogadas 2 piezas en la línea «prueba» \(ahora tiene 2\)/);
    assert.match(await pg.locator("#log").innerText(), /Aviso: aviso de prueba/);
    assert.equal(await pg.locator("#cn-opts").isHidden(), true);
    // El ZIP: se baja y el motor sabe lo último que se catalogó.
    const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click("#cn-zip")]);
    assert.equal(dl.suggestedFilename(), "prueba.zip");
    // «Cancelar» a mitad de catalogar: el worker nuevo arranca vacío y la página le manda lo catalogado (línea + 2 piezas = 3 archivos).
    await pg.locator("#proj").setInputFiles({ name: "colgada.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ version: 1, symmetry: null, crown_z: null, front: "+Y", params: { ref_height: 100 }, limbs: [], marca: "__colgar__" })) });
    await pg.click("#cn-open");
    await waitOn(pg, () => !document.querySelector("#cn-opts").hidden, "las opciones otra vez");
    await pg.click("#cn-go");
    await pg.locator("#cancel").waitFor({ state: "visible" });
    await waitOn(pg, () => document.querySelector("#stage").textContent.includes("Catalogando con 3 archivos"), "la etapa de catalogar");
    await pg.click("#cancel");
    await waitOn(pg, () => document.querySelector("#log").textContent.includes("Cancelado"), "la cancelación");
    await pg.locator("#proj").setInputFiles({ name: "buena.proyecto", mimeType: "application/json", buffer: Buffer.from(PROJECT) });
    await waitOn(pg, () => !document.querySelector("#cn-open").disabled, "la página libre");
    await pg.click("#cn-open");
    await waitOn(pg, () => !document.querySelector("#cn-opts").hidden, "las opciones tras cancelar");
    await pg.click("#cn-go");
    await waitOn(pg, () => !document.querySelector("#cn-result").hidden, "catalogar tras cancelar");
    assert.match(await pg.locator("#log").innerText(), /Catalogando con 3 archivos en el catálogo/, "el worker nuevo recibió de nuevo la línea y las piezas");
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("«Bajar de GitHub»: lista con la API, baja solo lo que usa el motor, arma, y los errores de GitHub se explican", async () => {
    const files = {
      "linea.json": JSON.stringify({ nombre: "proceres-127", altura_mm: 127 }),
      "paleta.json": JSON.stringify({ roles: [{ id: "piel", nombre: "piel", hex: "#EABF97" }] }),
      "figuras/sucre.receta.json": JSON.stringify({ personaje: "sucre" }),
      "piezas/cabeza/a@1.stl": "solid x\nendsolid x\n",
      "README.md": "x", "previews/sucre.png": "png",
    };
    const cors = { "access-control-allow-origin": "*" };
    const pedidos = [];
    let modo = "ok";
    const pg = await pageWith(STUB_WORKER);
    await pg.route("https://api.github.com/**", (r) => {
      const u = new URL(r.request().url()); pedidos.push(u.pathname + u.search);
      if (modo === "limite") return r.fulfill({ status: 403, headers: { ...cors, "access-control-expose-headers": "X-RateLimit-Remaining", "x-ratelimit-remaining": "0" }, body: "{}" });
      if (u.pathname.startsWith("/repos/nadie/")) return r.fulfill({ status: 404, headers: cors, body: "{}" });
      if (u.pathname === "/repos/fschpp/action_figures") return r.fulfill({ headers: cors, contentType: "application/json", body: JSON.stringify({ default_branch: "main" }) });
      const sin = modo === "sin-linea";
      return r.fulfill({ headers: cors, contentType: "application/json", body: JSON.stringify({ truncated: false, tree:
        [{ path: "piezas", type: "tree" }, ...Object.entries(files).filter(([k]) => !(sin && k === "linea.json")).map(([path, c]) => ({ path, type: "blob", size: Buffer.byteLength(c) }))] }) });
    });
    await pg.route("https://raw.githubusercontent.com/**", (r) => {
      const u = new URL(r.request().url()); pedidos.push(u.pathname);
      const rel = decodeURIComponent(u.pathname.replace("/fschpp/action_figures/main/", ""));
      return rel in files ? r.fulfill({ headers: cors, body: files[rel] }) : r.fulfill({ status: 404, headers: cors, body: "" });
    });
    assert.equal(await pg.locator("#cat-gh").inputValue(), "fschpp/action_figures", "el repositorio del dueño viene escrito");
    await pg.click("#cat-gh-load");
    await waitOn(pg, () => !document.querySelector("#cat-opts").hidden, "las opciones del catálogo bajado");
    assert.match(await pg.locator("#cat-info").innerText(), /Línea «proceres-127» de 127 mm: 1 figuras, 1 colores de paleta, 4 archivos/);
    assert.deepEqual(pedidos.filter((u) => u.startsWith("/repos")), ["/repos/fschpp/action_figures", "/repos/fschpp/action_figures/git/trees/main?recursive=1"]);
    assert.deepEqual(pedidos.filter((u) => !u.startsWith("/repos")).sort(), ["/fschpp/action_figures/main/figuras/sucre.receta.json", "/fschpp/action_figures/main/linea.json",
      "/fschpp/action_figures/main/paleta.json", "/fschpp/action_figures/main/piezas/cabeza/a%401.stl"], "no se bajan ni el README ni las vistas previas");
    assert.match(await pg.locator("#log").innerText(), /GitHub: 4 archivos .* de fschpp\/action_figures, rama main/);
    await pg.click("#cat-build");
    await waitOn(pg, () => !document.querySelector("#result").hidden, "el resultado del armado");
    const rep = await pg.locator("#report").innerText();
    assert.deepEqual(JSON.parse(rep.slice(rep.indexOf("{"))).armar.catalogo, ["figuras/sucre.receta.json", "linea.json", "paleta.json", "piezas/cabeza/a@1.stl"]);
    // Errores: cada uno se dice en la página y no deja el catálogo anterior a medias.
    await pg.locator("#cat-gh").fill("hola"); await pg.click("#cat-gh-load");
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("dueño/nombre"), "el aviso de dirección inválida");
    await pg.locator("#cat-gh").fill("nadie/nada"); await pg.click("#cat-gh-load");
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("no encontró"), "el aviso de repositorio inexistente");
    modo = "limite"; await pg.locator("#cat-gh").fill("fschpp/action_figures"); await pg.click("#cat-gh-load");
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("60 por hora"), "el aviso del límite de GitHub");
    modo = "sin-linea"; await pg.click("#cat-gh-load");
    await waitOn(pg, () => document.querySelector("#cat-info").textContent.includes("no parece un catálogo"), "el aviso de repositorio sin linea.json");
    assert.equal(await pg.locator("#cat-opts").isHidden(), true); assert.equal(await pg.locator("#cat-build").isDisabled(), true);
    assert.equal(await pg.locator("#cat-gh-load").isDisabled(), false, "el botón queda libre");
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("armazón del escritorio: riel de pasos con su estado, menú «Abrir», «Exportar», aviso de figura desactualizada y editor 2D en lugar del visor", async () => {
    const pg = await pageWith(STUB_WORKER);
    const estado = (n) => pg.locator(`.paso[data-step="${n}"]`).getAttribute("data-estado");
    const visibles = () => pg.locator(".panel:not([hidden])").evaluateAll((l) => l.map((p) => p.dataset.panel));
    assert.deepEqual(await pg.locator(".paso").evaluateAll((l) => l.map((b) => b.dataset.step)), ["figura", "planos", "miembros", "parametros", "recortes", "generar", "catalogo", "probetas", "perfiles"]);
    assert.deepEqual(await visibles(), ["figura"], "arranca en «Figura» y solo se ve el panel de ese paso");
    assert.equal(await pg.locator('.paso[aria-current="step"]').getAttribute("data-step"), "figura");
    assert.equal(await pg.locator("#vacio").isVisible(), true, "sin STL el visor explica qué hacer");
    assert.equal(await pg.locator("#export-top").getAttribute("aria-disabled"), "true", "sin figura generada no hay qué exportar");
    assert.equal(await pg.locator("#stale").isHidden(), true);
    // Navegación: el riel cambia el panel y deja el paso en la dirección (recargar vuelve al mismo paso).
    await pg.click('.paso[data-step="planos"]');
    assert.deepEqual(await visibles(), ["planos"]);
    assert.equal(new URL(pg.url()).hash, "#planos");
    await pg.reload();
    assert.deepEqual(await visibles(), ["planos"], "al recargar se abre el paso de la dirección");
    // Menú «Abrir»: sus atajos llevan al paso y se cierra solo.
    await pg.click("#menu-abrir summary");
    assert.equal(await pg.locator('[data-menu="catalogo"]').isVisible(), true);
    await pg.click('[data-menu="catalogo"]');
    assert.deepEqual(await visibles(), ["catalogo"]);
    assert.equal(await pg.locator("#menu-abrir").getAttribute("open"), null, "el menú se cierra al elegir");
    await pg.click('.paso[data-step="figura"]');
    // Íconos de estado: ○ pendiente → ⚠ falta algo → ✓ listo → ▶ listo para generar.
    assert.equal(await estado("figura"), "pend");
    await pg.locator("#stl").setInputFiles({ name: "caja.stl", mimeType: "model/stl", buffer: boxStl() });
    await waitOn(pg, () => document.querySelector("#stlinfo").textContent.length > 0, "la información del STL");
    await waitOn(pg, () => document.querySelector("#projinfo").textContent.startsWith("Proyecto nuevo"), "el proyecto nuevo");
    assert.equal(await estado("figura"), "ok", "con solo el STL se crea un proyecto nuevo");
    await waitOn(pg, () => document.querySelector("#vacio").hidden && !document.querySelector("#vista").hidden, "el visor en lugar del aviso");
    assert.equal(await estado("miembros"), "aviso", "con STL y sin miembros falta algo");
    await pg.locator("#proj").setInputFiles({ name: "fig.proyecto", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ ...JSON.parse(PROJECT), limbs: [{ name: "brazo" }] })) });
    await waitOn(pg, () => !document.querySelector("#build").disabled, "«Generar» habilitado");
    assert.equal(await estado("figura"), "ok");
    assert.equal(await estado("miembros"), "ok", "el proyecto trae un miembro");
    assert.equal(await estado("generar"), "listo");
    assert.match(await pg.locator('.paso[data-step="generar"] .st').innerText(), /▶/);
    // Generar → ✓ y «Exportar» queda listo con el mismo ZIP.
    await pg.click('.paso[data-step="generar"]'); await pg.click("#build");
    await waitOn(pg, () => !document.querySelector("#result").hidden, "el resultado");
    await waitOn(pg, () => document.querySelector(".paso[data-step=generar]").dataset.estado === "ok", "el paso «Generar» en ✓");
    assert.equal(await pg.locator("#export-top").getAttribute("aria-disabled"), "false");
    assert.match(await pg.locator("#export-top").getAttribute("href"), /^blob:/);
    assert.equal(await pg.locator("#stale").isHidden(), true, "recién generada no está desactualizada");
    // Un cambio después de generar: aviso amarillo y ⟳; «Generar de nuevo» lo resuelve.
    await pg.selectOption("#front", "-Y");
    await waitOn(pg, () => !document.querySelector("#stale").hidden, "el aviso de figura desactualizada");
    assert.equal(await estado("generar"), "viejo");
    await pg.click("#rebuild");
    await waitOn(pg, () => document.querySelector("#stale").hidden && document.querySelector(".paso[data-step=generar]").dataset.estado === "ok", "figura al día");
    // El editor 2D ocupa el lugar del visor 3D y lo devuelve al cerrar.
    await pg.click('.paso[data-step="miembros"]'); await pg.click("#sil-open");
    await waitOn(pg, () => !document.querySelector("#sil-editor").hidden, "el editor de siluetas");
    assert.equal(await pg.locator("#vista").isHidden(), true, "el visor 3D deja su lugar al editor");
    await pg.click("#sil-discard");
    await pg.locator("#vista").waitFor({ state: "visible" });
    assert.deepEqual(pg.errs, []);
    await pg.close();
  });

  await step("ningún error de JavaScript ni de consola durante toda la prueba", async () => {
    assert.deepEqual(errors.filter((e) => !/Failed to load resource.*404/.test(e)), []);
  });
} finally {
  await browser.close();
  server.close();
}
console.log(process.exitCode ? "browser_dom: FALLÓ" : `browser_dom: OK (${passed} pasos)`);
