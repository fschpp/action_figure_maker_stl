import "./_es.mjs";
// Prueba del puente web/engine.js bajo Pyodide en Node: node web/tests/engine_node.mjs <carpeta-pyodide> <figura.stl>
// Verifica: instalación del motor con callKwargs, paso de bytes JS→Python (load_stl), el puente de planos (frame, new_limb,
// new_head, new_waist), la conversión del ZIP Python→JS (_pack) y la vista previa de la pose (previewPose).
// `demo`/`build` necesitan manifold3d: sin su wheel de Pyodide se espera el fallo de import (se informa, no se oculta).
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { createEngine } from "../engine.js";
import { planeFromPoints, planeToJson, toFigure, autoSymmetryPoints } from "../planes.js";
import { referencedFiles } from "../refs.js";
import { PYODIDE_PACKAGES, MICROPIP_PACKAGES } from "../config.js";           // las mismas listas (y versiones fijas) que usa el sitio

const [dir, stlPath, zipOut] = process.argv.slice(2);
const base = resolve(dir);
const { loadPyodide } = await import(pathToFileURL(resolve(base, "pyodide.mjs")).href);
const wheelsDir = resolve(import.meta.dirname, "../wheels");
const man = JSON.parse(readFileSync(resolve(wheelsDir, "manifest.json")));
const files = [...man.extra, man.engine];
// micropip dentro de Node no lee rutas del disco anfitrión: se copian al FS virtual y se instalan con emfs:
const eng = await createEngine({
  loadPyodide, indexURL: base + "/",
  pyodidePackages: PYODIDE_PACKAGES,
  pypiPackages: MICROPIP_PACKAGES,
  wheelUrls: files.map((f) => `emfs:/tmp/${f}`),
  prepare: (py) => files.forEach((f) => py.FS.writeFile(`/tmp/${f}`, readFileSync(resolve(wheelsDir, f)))),
  progress: (s, p) => console.log(`  [${p}%] ${s}`),
});
let fails = 0;
const check = (ok, msg) => { console.log(`${ok ? "✓" : "✗"} ${msg}`); if (!ok) fails++; };

const stl = new Uint8Array(readFileSync(resolve(stlPath)));
const r = eng.loadStl(stl);
check(r.triangulos > 100 && r.alto_mm > 90 && r.alto_mm < 110, `load_stl: ${r.triangulos} triángulos, alto ${r.alto_mm.toFixed(1)} mm, estanca=${r.estanca}`);

// Las versiones de PyPI son las fijadas en web/config.js (el sitio no cambia sin un commit).
const vers = JSON.parse(eng.py.runPython(`import json, importlib.metadata as m\njson.dumps({d: m.version(d) for d in ("trimesh", "python-i18n")})`));
check(MICROPIP_PACKAGES.every((spec) => { const [name, v] = spec.split("=="); return vers[name] === v; }),
  `versiones de PyPI fijas: ${Object.entries(vers).map(([k, v]) => `${k} ${v}`).join(", ")}`);

// Calibración del motor (la página la pone en el log de «Generar»): milisegundos de una cuenta fija y memoria WASM.
const bn = eng.bench();
check(bn.numpy_ms > 0 && bn.python_ms > 0 && bn.heap_mb > 16, `bench: numpy ${bn.numpy_ms} ms, Python ${bn.python_ms} ms, memoria WASM ${bn.heap_mb} MB`);

// Idioma del motor (HDR-7): el mismo error sale en el idioma pedido, el aviso de STL pesado no depende de una palabra y vuelve al español.
const msgIn = (code, bytes) => { eng.setLanguage(code); try { eng.loadStl(bytes); } catch (e) { return String(e.message || e); } return ""; };
const basura = new Uint8Array([1, 2, 3]);
const last = (m) => m.trim().split("\n").pop();            // la última línea del traceback de Python: «ValueError: el texto»
const m_es = last(msgIn("es", basura)), m_en = last(msgIn("en", basura)), m_pt = last(msgIn("pt", basura));
check(/no se pudo leer el STL|no contiene una malla/.test(m_es) && /could not be read|does not contain a triangle mesh/.test(m_en) && /não foi possível ler o STL|não contém uma malha/.test(m_pt),
  `setLanguage: el error de load_stl sale en es / en / pt (${JSON.stringify([m_es, m_en, m_pt]).slice(0, 220)})`);
check(eng.setLanguage("xx") === "es", "setLanguage: un idioma desconocido deja el español");

// Reparar una malla abierta SIN pymeshfix (Pyodide no lo tiene): debe cerrarse en Python, no caer en la voxelización. La cabeza de
// Sucre (4 bordes abiertos y aristas de 3 caras) salía deformada, al 0 % contra el cuello, y esta prueba habría saltado.
const rp = JSON.parse(eng.py.runPython(`
import json, importlib.util, trimesh
from afm import meshio
_sph = trimesh.creation.icosphere(subdivisions=4, radius=10.0)
_c = _sph.triangles_center / 10.0
_m = trimesh.Trimesh(_sph.vertices, _sph.faces[~((_c[:, 2] > 0.93) | (_c[:, 0] > 0.97))], process=False)
_rep = meshio.LoadReport(); _out = meshio.repair(_m, _rep)
json.dumps({"meshfix": importlib.util.find_spec("pymeshfix") is not None, "repaired": _rep.repaired, "remeshed": _rep.remeshed,
            "watertight": bool(_out.is_watertight), "vol": abs(_out.volume) / abs(_sph.volume), "tris": len(_out.faces)})
`));
check(rp.repaired && !rp.remeshed && rp.watertight && Math.abs(rp.vol - 1) < 0.02,
  `reparar una malla abierta (pymeshfix ${rp.meshfix ? "sí" : "no"}): reparada=${rp.repaired}, voxelizada=${rp.remeshed}, estanca=${rp.watertight}, volumen ${(rp.vol * 100).toFixed(2)} %, ${rp.tris} triángulos`);

// Puente de planos (los usa web/app.js al generar): marco archivo→figura y miembros / cabeza / cintura por 3 puntos.
const fr = eng.figureFrame(null, 100);
check(Math.abs(fr.k - 1) < 1e-6 && fr.offset.length === 3 && fr.offset.every(Number.isFinite), `figure_frame: k = ${fr.k.toFixed(4)} (la figura ya mide 100 mm), offset = ${fr.offset.map((x) => x.toFixed(2))}`);
// El caso que importa: un STL en otras unidades y fuera del origen (÷100 y +[5, 3, 2]) → k = 100 y offset = -k·[5, 3, 2] + el centrado.
const odd = eng.py.runPython(`
from afm.testfigure import make_doll
_m = make_doll(); _m.apply_scale(0.01); _m.apply_translation([5, 3, 2])
_m.export(file_type="stl")`).toJs();
eng.loadStl(new Uint8Array(odd));
const fr2 = eng.figureFrame(null, 100);
check(Math.abs(fr2.k - 100) < 1e-6 && [-500, -300, -200].every((v, i) => Math.abs(fr2.offset[i] - v) < 1e-3), `figure_frame con un STL fuera de escala y del origen: k = ${fr2.k.toFixed(3)}, offset = ${fr2.offset.map((x) => x.toFixed(2))}`);
eng.loadStl(stl);       // vuelve a la figura normal para el resto de las pruebas
const arm = eng.newLimb("brazo", "arm", [[0, 3, 0], [1, 3, 0], [0, 3, 1]]);
const leg = eng.newLimb("pierna", "leg", [[0, 3, 0], [1, 3, 0], [0, 3, 1]]);
check(arm.extrude === "outward" && Math.abs(arm.thickness - 12 * 1.653) < 1e-9 && arm.polygon.length === 0 && arm.auto === true
  && leg.extrude === "symmetric" && leg.thickness === 100, "new_limb: brazo «outward» de 12 × 1,653 mm y pierna simétrica de 100 mm, sin polígono");
const head = eng.newHead([[-5, -10, 75], [5, -10, 75], [0, 10, 72]]);
const waist = eng.newWaist([[0, 0, 50], [10, 0, 50], [0, 10, 50]]);
check(head.name === "cabeza" && head.plane.normal[2] > 0.9 && waist.name === "cintura" && waist.plane.normal[2] === 1, "new_head / new_waist: planos válidos con la normal hacia arriba");
const rejects = (f, re) => { try { f(); return false; } catch (e) { return re.test(String(e.message || e)); } };
check(rejects(() => eng.newLimb("x", "leg", [[0, 0, 0], [1, 1, 1], [2, 2, 2]]), /colineales/), "new_limb: 3 puntos alineados → error legible en JS (colineales)");
const symArm = eng.newLimbOnSymmetry("brazo", "arm", null), symLeg = eng.newLimbOnSymmetry("pierna", "leg", 9);
check(symArm.cut_offset === 12 && symLeg.cut_offset === 9 && symArm.plane.normal[0] === 1 && symArm.extrude === "outward", "new_limb_on_symmetry: brazo 12 mm por defecto, pierna a 9 mm, plano x = 0 con normal +X");
check(rejects(() => eng.newLimbOnSymmetry("x", "leg", 999), /entre 0,5 y 200/), "new_limb_on_symmetry: corte fuera de 0,5–200 mm → error legible en JS");
check(rejects(() => eng.newWaist([[0, 0, 0], [1, 0, 0], [0, 0, 1]]), /casi vertical/) && rejects(() => eng.newHead([[0, 0, 0], [1, 0, 0], [0, 0, 1]]), /casi vertical/), "new_head / new_waist: plano vertical → error legible en JS");

// decimateStl (botón «Reducir el STL…» de la página): STL pesado → bytes nuevos como Uint8Array, mismo alto, menos triángulos.
const heavy = eng.py.runPython(`
from afm.testfigure import make_doll
make_doll().subdivide().subdivide().export(file_type="stl")`).toJs();
const hi = eng.loadStl(new Uint8Array(heavy));
const dec = eng.decimateStl(5000);
check(hi.pesado === true && dec.stl instanceof Uint8Array && dec.info.reducido === true && dec.info.triangulos < hi.triangulos / 2
  && Math.abs(dec.info.alto_mm - hi.alto_mm) < 0.005 * hi.alto_mm,
  `decimate_stl: ${hi.triangulos} → ${dec.info.triangulos} triángulos, STL de ${dec.stl?.length} bytes (${dec.stl?.constructor?.name}), alto ${dec.info.alto_mm?.toFixed(2)} mm`);
const noop = eng.decimateStl(10 ** 6);
check(noop.stl === null && noop.info.reducido === false, "decimate_stl: ya por debajo del objetivo → no toca nada (stl = null)");
eng.loadStl(stl);       // vuelve a la figura normal para el resto de las pruebas

const packed = eng.py.runPython(`_pack({"zip": b"PK-prueba", "archivos": ["a.stl"], "informe": {"ok": True}})`);
check(packed.zip instanceof Uint8Array && packed.zip.length === 9, `_pack: zip llega como ${packed.zip?.constructor?.name} de ${packed.zip?.length} bytes`);
check(Array.isArray(packed.archivos) && packed.archivos[0] === "a.stl" && JSON.parse(packed.informe).ok === true, "_pack: archivos e informe");

try {
  const t0 = performance.now();
  const laps = []; let last = performance.now(), cur = "inicio";
  const d = eng.demo({ onMessage: (m) => { const n = performance.now(); laps.push([cur, (n - last) / 1000]); cur = String(m); last = n; } });
  laps.push([cur, (performance.now() - last) / 1000]);
  console.log("  etapas (s):"); laps.sort((a, b) => b[1] - a[1]).slice(0, 8).forEach(([k, v]) => console.log(`    ${v.toFixed(1).padStart(6)}  ${k}`));
  if (zipOut) writeFileSync(zipOut, d.zip);
  const seg = ((performance.now() - t0) / 1000).toFixed(1);
  check(true, `demo: terminó en ${seg} s con manifold3d → ${d.archivos.length} archivos, zip ${d.zip.length} bytes`);
  const inf = JSON.parse(d.informe);
  check(d.archivos.some((a) => a.endsWith(".stl")), "demo: el ZIP trae STL");
  console.log("  informe (claves):", Object.keys(inf).join(", "));
  // preview_pose: arrays tipados desde el resultado en memoria de la demo (slider de cadera de la página)
  const t1 = performance.now();
  const p90 = eng.previewPose(90, true), p0 = eng.previewPose(0, false);
  const f = p90.piezas.pierna_izq;
  check(f?.v instanceof Float32Array && f.i instanceof Uint32Array && f.v.length % 3 === 0 && f.i.length % 3 === 0 && Math.max(...f.i.subarray(0, 3000)) < f.v.length / 3,
    `preview_pose: pierna_izq llega como Float32Array(${f?.v.length}) y Uint32Array(${f?.i.length}) con índices válidos (${((performance.now() - t1) / 1000).toFixed(1)} s para 2 poses)`);
  check(Object.keys(p90.colisiones).length === 0 && p90.angulo === 90 && eng.previewPose(500, false).angulo === 95, "preview_pose: sin choques a 90° y el ángulo se acota a 95°");
  const mean = (a) => { let s = 0; for (let k = 1; k < a.length; k += 3) s += a[k]; return s / (a.length / 3); };
  check(Math.abs(mean(p0.piezas.pierna_izq.v) - mean(p90.piezas.pierna_izq.v)) > 5, "preview_pose: la pierna se mueve entre 0° y 90°");

  // Probetas de calibración: ZIP con STL + tabla, idéntico al de la CLI (probes.probe_files)
  const pc = eng.makeTestCoupons({ tipo: "hongo", clearances: [0.4], deltas: [0] });
  check(pc.zip instanceof Uint8Array && pc.zip.length > 1000 && ["probetas.stl", "probetas.txt"].every((n) => [...pc.archivos].includes(n)) && /0[.,]4/.test(JSON.parse(pc.informe).texto),
    `make_test_coupons: ZIP de ${pc.zip.length} bytes con ${[...pc.archivos].join(", ")}`);

  // Recorte manual: plano de simetría (x = 0, normal +X) y fondo, sobre la figura de la demo ya cargada
  const demoProj = eng.py.runPython("import json\nfrom afm.project import demo_project\njson.dumps(demo_project().to_dict())");
  const te = eng.trimEditor(demoProj, "simetria");
  check(te.plano === "simetria" && te.normal[0] === 1 && te.silueta.length > 0 && te.silueta[0].exterior.length >= 3,
    `trim_editor: plano de simetría (normal ${te.normal}) con ${te.silueta.length} polígono(s) de fondo`);

  // Punta a punta, como lo hace web/app.js: STL fuera de escala y del origen + planos elegidos con 3 puntos del STL crudo,
  // llevados al marco de la figura con `frame` → «Generar» debe dar las mismas piezas que la demo (planos escritos a mano).
  eng.loadStl(new Uint8Array(odd));
  const fr3 = eng.figureFrame(null, 100);
  const proj = JSON.parse(eng.py.runPython("import json\nfrom afm.project import demo_project\njson.dumps(demo_project().to_dict())"));
  proj.symmetry = planeToJson(planeFromPoints(...toFigure([[5, 0, 0], [5, 1, 0], [5, 0, 1]], fr3), "simetría"));
  const cut = planeToJson(planeFromPoints(...toFigure([[0, 3, 0], [1, 3, 0], [0, 3, 1]], fr3), "corte al medio"));
  proj.limbs.forEach((l) => { l.plane = cut; });
  const t2 = performance.now();
  const e2e = JSON.parse(eng.build(JSON.stringify(proj), {}).informe);
  const vr = inf.validacion.pieces, ve = e2e.validacion.pieces;
  const dif = Object.keys(vr).map((k) => [k, Math.abs(ve[k].volumen - vr[k].volumen) / vr[k].volumen]);
  check(dif.every(([, d]) => d < 0.01), `punta a punta: «Generar» con planos de 3 puntos crudos == demo (${((performance.now() - t2) / 1000).toFixed(1)} s; dif. de volumen por pieza: ${dif.map(([k, d]) => `${k} ${(d * 100).toFixed(2)} %`).join(", ")})`);

  // «Simetría automática (x = 0)» con el marco real del STL fuera de escala: tiene que dar el mismo plano que la demo (x = 0, +X).
  const projAuto = JSON.parse(JSON.stringify(proj));
  projAuto.symmetry = planeToJson(planeFromPoints(...toFigure(autoSymmetryPoints(fr3, 100, "+Y"), fr3, "+Y"), "simetría"));
  check(Math.abs(projAuto.symmetry.normal[0] - 1) < 1e-9 && projAuto.symmetry.origin.every((x) => Math.abs(x) < 1e-6), `simetría automática con el marco real: normal ${projAuto.symmetry.normal}, origen ${projAuto.symmetry.origin.map((x) => x.toFixed(6))}`);
  const eAuto = JSON.parse(eng.build(JSON.stringify(projAuto), {}).informe);
  check(Object.keys(vr).every((k) => Math.abs(eAuto.validacion.pieces[k].volumen - vr[k].volumen) / vr[k].volumen < 0.01), "simetría automática: «Generar» da las piezas de la demo");

  // «Altura de la figura»: el motor reescala la geometría del proyecto como el escritorio (scale_project).
  const sc = JSON.parse(eng.scaleProject(demoProj, 150));
  const d0 = JSON.parse(demoProj);
  check(sc.params.ref_height === 150 && Math.abs(sc.limbs[0].polygon[0][2] - 1.5 * d0.limbs[0].polygon[0][2]) < 1e-9 && Math.abs(sc.head.plane.origin[2] - 1.5 * d0.head.plane.origin[2]) < 1e-9, `scale_project: altura 150 mm, el polígono del brazo pasa de z = ${d0.limbs[0].polygon[0][2]} a ${sc.limbs[0].polygon[0][2]} y el plano de la cabeza de ${d0.head.plane.origin[2]} a ${sc.head.plane.origin[2]}`);
  check(rejects(() => eng.scaleProject(demoProj, 500), /entre 20 y 400/), "scale_project: fuera de rango → error legible en JS");

  // «Corregir tolerancias automáticamente»: con la casilla en el proyecto el motor la mira y deja el informe/proyecto coherentes.
  const projTol = JSON.parse(JSON.stringify(proj)); projTol.params = { ...projTol.params, auto_fix_tolerances: true };
  const tol = eng.build(JSON.stringify(projTol), {}), tolInf = JSON.parse(tol.informe);
  check(tolInf.validacion.ok === true && (!tolInf.auto_fix || typeof tolInf.auto_fix.resuelto === "boolean"), `auto_fix_tolerances bajo Pyodide: ${tolInf.auto_fix ? JSON.stringify(tolInf.auto_fix) : "la cadera ya deja la holgura (nada que corregir)"}`);

  // Archivos que el proyecto cita por ruta (cabeza de reemplazo): se adjuntan por nombre y el build usa la copia adjunta.
  // La lista de web/refs.js (la que ve la página) tiene que coincidir con la del motor.
  eng.loadStl(stl);
  const sphere = eng.py.runPython(`
import io, trimesh
_b = io.BytesIO(); trimesh.creation.icosphere(subdivisions=2, radius=7.0).export(_b, file_type="stl"); _b.getvalue()`).toJs();
  const withHead = JSON.parse(eng.py.runPython("import json\nfrom afm.project import demo_project\njson.dumps(demo_project().to_dict())"));
  withHead.head.replacement_path = "/home/sa/Desktop/sucre/sucre_cabeza.stl";
  withHead.color = { source_path: "/home/sa/Desktop/sucre/sucre.fbx" };
  const pf = eng.projectFiles(JSON.stringify(withHead)), rf = referencedFiles(withHead);
  check(JSON.stringify(pf.archivos.map((a) => [a.archivo, a.opcional])) === JSON.stringify(rf.archivos.map((a) => [a.archivo, a.opcional]))
    && pf.archivos[0].adjunto === false && JSON.stringify(pf.avisos) === JSON.stringify(rf.avisos) && pf.bloqueos.length === 0,
    `project_files: el motor y web/refs.js listan lo mismo (${pf.archivos.map((a) => a.archivo)}; ${pf.avisos.length} aviso)`);
  check(rejects(() => eng.build(JSON.stringify(withHead), {}), /adjuntar.*sucre_cabeza\.stl/), "build sin el archivo adjunto → error legible en JS (dice cuál adjuntar)");
  const ad = eng.addFile("sucre_cabeza.stl", new Uint8Array(sphere));
  check(ad.adjuntos.includes("sucre_cabeza.stl") && eng.projectFiles(JSON.stringify(withHead)).archivos[0].adjunto === true, "add_file: el STL llega como bytes y queda adjunto");
  const t4 = performance.now();
  const hb = eng.build(JSON.stringify(withHead), {});
  check(JSON.parse(hb.informe).validacion.ok === true && Array.isArray(hb.avisos) && hb.avisos.length === 1 && /color/.test(hb.avisos[0]),
    `build con la cabeza adjunta: valida y avisa que no hay color (${((performance.now() - t4) / 1000).toFixed(1)} s, avisos: ${[...hb.avisos]})`);

  // Pie y mano estándar (fase D): se extraen dentro de Pyodide, se adjuntan por nombre y el motor los pega. Referencias: el mismo
  // escenario en nativo (manifold3d 3.5.5, Python 3.14). Pie: «solape» y «giro» del muñeco con el pie adjunto a la pierna.
  eng.loadStl(stl);
  const footStd = JSON.parse(eng.py.runPython(`
import json
from afm import solids as S
from afm.hand import extract_standard_hand, hand_meta, save_standard_hand
from afm.testfigure import make_doll
_ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]
_foot, _sp = extract_standard_hand(S.to_manifold(make_doll()).trim_by_plane((1, 0, 0), 0.0), _ANKLE)
save_standard_hand("/tmp/pie_std.stl", _foot, hand_meta(_sp, height_mm=100.0, source="muneco"))
json.dumps({"vol": float(_foot.volume())})`));
  const readFs = (f) => new Uint8Array(eng.py.FS.readFile(f));
  const footProj = (union) => { const q = JSON.parse(eng.py.runPython("import json\nfrom afm.project import demo_project\njson.dumps(demo_project().to_dict())"));
    q.foot = { path: "C:\\pies\\pie_std.stl", points: [[12, 0, 6], [7, 2, 6], [7, -2, 6]], yaw: 0, invert: false, join: union, overlap: 0.5, kind: "pie" }; q.version = 2; return JSON.stringify(q); };
  check(Math.abs(footStd.vol - 922.145) < 1, `pie estándar extraído bajo Pyodide: ${footStd.vol.toFixed(1)} mm³ (nativo 922,1)`);
  check(rejects(() => eng.build(footProj("solape"), {}), /adjuntar.*pie_std\.stl/), "build con pie estándar sin adjuntar → error legible (dice cuál adjuntar)");
  eng.addFile("pie_std.stl", readFs("/tmp/pie_std.stl")); eng.addFile("pie_std.mano.json", readFs("/tmp/pie_std.mano.json"));
  const pfs = eng.projectFiles(footProj("giro"));
  check(pfs.archivos.length === 2 && pfs.archivos.every((a) => a.adjunto) && JSON.stringify(pfs.archivos.map((a) => [a.archivo, a.opcional])) === JSON.stringify(referencedFiles(JSON.parse(footProj("giro"))).archivos.map((a) => [a.archivo, a.opcional])),
    "project_files: el pie estándar y su .mano.json quedan adjuntos y coinciden con web/refs.js");
  const REF = { solape: { pierna_izq: 7724.27, torso: 13752.75 }, giro: { pierna_izq: 6734.18, pie_izq: 1011.22, torso: 13661.66 } };
  for (const union of ["solape", "giro"]) {
    const tf = performance.now();
    const mm = [];
    const fb = JSON.parse(eng.build(footProj(union), { onMessage: (m) => mm.push(String(m)) }).informe).validacion;
    if (union === "giro") check(mm.some((m) => /^Calibración a mitad: numpy \d+ ms, Python \d+ ms$/.test(m)), `calibración a mitad de la generación: ${mm.filter((m) => /Calibración a mitad/.test(m)).join(" | ") || "(ninguna)"}`);
    const dv = Object.entries(REF[union]).map(([k, v]) => [k, Math.abs(fb.pieces[k]?.volumen - v) / v]);
    check(fb.ok === true && fb.problems.length === 0 && dv.every(([, d]) => d < 0.01) && Object.values(fb.pieces).every((x) => x.componentes === 1)
      && (union === "solape" ? !("pie_izq" in fb.pieces) : fb.pie.giro_libre && fb.pie.cautiva),
      `pie estándar «${union}» bajo Pyodide: valida y coincide con nativo (${((performance.now() - tf) / 1000).toFixed(1)} s; Δ volumen ${dv.map(([k, d]) => `${k} ${(d * 100).toFixed(2)} %`).join(", ")})`);
  }
  // Mano: el muñeco no deja cortar la muñeca (el brazo cuelga pegado al torso), así que se prueba `apply_hand` con la figura de brazos
  // horizontales de tests/test_hand_place.py: extraer, guardar con su .mano.json, pegar en otro modelo, estanca y soldada.
  const hs = JSON.parse(eng.py.runPython(`
import json, os, tempfile
from afm import solids as S
from afm.hand import HandSpec, apply_hand, extract_standard_hand, hand_meta, save_standard_hand
_M = S.Manifold
_PTS = [(36.0, 0.0, 72.0), (36.0, -2.5, 68.5), (36.0, 2.5, 68.5)]
def _fig(arm_r, hand_r):
    parts = [_M.cube((30, 16, 50), center=True).translate((0, 0, 55)), _M.cube((24, 14, 30), center=True).translate((0, 0, 15)), _M.sphere(10, 48).translate((0, 0, 90))]
    for sx in (+1, -1):
        arm = _M.cylinder(30.0, arm_r, arm_r, 32).rotate((0, 90, 0)).translate((15, 0, 70))
        parts.append(arm.mirror((1, 0, 0)) if sx < 0 else arm)
        parts.append(_M.sphere(hand_r, 32).translate((sx * 42.0, 0, 70)))
    return S.union(*parts)
_hand, _split = extract_standard_hand(_fig(3.0, 5.0), _PTS)
_path = os.path.join(tempfile.mkdtemp(), "estandar.stl")
save_standard_hand(_path, _hand, hand_meta(_split, height_mm=130.0, source="origen.stl"))
_half = _fig(2.5, 3.5).trim_by_plane((1.0, 0.0, 0.0), 0.0)
_hb = apply_hand(_half, HandSpec(_path, tuple(_PTS)))
json.dumps({"mano_std": float(_hand.volume()), "cuerpo": float(_hb.body.volume()), "xmax": float(_hb.body.bounding_box()[3]),
            "estanca": bool(S.to_trimesh(_hb.body).is_watertight), "soldada": len(_hb.body.decompose()) == len(_half.decompose())})`));
  check(Math.abs(hs.mano_std - 554.538) / 554.538 < 0.005 && Math.abs(hs.cuerpo - 20067.903) / 20067.903 < 0.005 && Math.abs(hs.xmax - 46.5) < 0.2 && hs.estanca && hs.soldada,
    `mano estándar bajo Pyodide: extraer, guardar y pegar en otro modelo (mano ${hs.mano_std.toFixed(1)} mm³, cuerpo ${hs.cuerpo.toFixed(1)} mm³, x máx. ${hs.xmax.toFixed(2)}; estanca y soldada; nativo 554,5 / 20067,9 / 46,50)`);

  // Catálogo de piezas (fase F): la página copia la carpeta del catálogo y el motor arma la figura de una receta (`afm armar`) sin STL de origen.
  // Se usa el catálogo de ejemplo del repo (muñeco: 5 piezas, sin color); el color con el catálogo real lo prueba tools/g2c_color.mjs en la CI.
  const catDir = resolve(import.meta.dirname, "../../catalogo/ejemplo");
  const catFiles = {};
  const walkCat = (d, rel) => { for (const e of readdirSync(d, { withFileTypes: true })) { const p = resolve(d, e.name), r = `${rel}/${e.name}`;
    if (e.isDirectory()) walkCat(p, r); else catFiles[r] = new Uint8Array(readFileSync(p)); } };
  walkCat(catDir, "ejemplo");
  const ci = eng.addCatalog(catFiles);
  check(ci.linea?.nombre === "ejemplo-100" && ci.recetas.length === 1 && ci.recetas[0].personaje === "muneco" && ci.archivos === Object.keys(catFiles).length,
    `catálogo copiado bajo Pyodide: línea ${ci.linea?.nombre}, ${ci.recetas.length} receta, ${ci.archivos} archivos (${(ci.bytes / 1024).toFixed(0)} KB)`);
  const tc = performance.now(), cmsgs = [];
  const ar = eng.armar(ci.recetas[0].receta, { onMessage: (m) => cmsgs.push(String(m)), name: "muneco" });
  const av = JSON.parse(ar.informe).validacion;
  check(av.ok === true && av.problems.length === 0 && ar.archivos.some((a) => a.endsWith(".stl")) && ar.zip.byteLength > 10000 && cmsgs.includes("Comprimiendo el ZIP…"),
    `armar desde el catálogo bajo Pyodide: valida, ${ar.archivos.length} archivos, zip de ${(ar.zip.byteLength / 1024).toFixed(0)} KB (${((performance.now() - tc) / 1000).toFixed(1)} s)`);
  check(rejects(() => eng.armar({ ...ci.recetas[0].receta, lugares: { ...ci.recetas[0].receta.lugares, cabeza: "no-existe@1" } }, {}), /no-existe/),
    "armar con una pieza que no está en el catálogo → error legible (nombra la pieza)");

  // Catalogar la figura cortada (CAT-2/CAT-3): `Session.catalog_add` del escritorio (extract_all + Catalog.add_piece) bajo Pyodide.
  eng.loadStl(stl);
  check(rejects(() => eng.newCatalog("otra", 100), /ya hay un catálogo abierto/), "crear catálogo con otro abierto → error legible");
  const co = eng.catalogAddOptions(demoProj, "otro");
  check(co.prefijo === "otro" && co.lugares.length === 4 && co.lugares.every((l) => l.disponible && l.existentes.length === 0), "catalogar: opciones de los 4 lugares, todos disponibles");
  eng.catalogChanged().forEach((r) => eng.catalogRead(r));       // lo copiado con addCatalog ya lo tiene la página
  const tk = performance.now(), kmsgs = [];
  const ca = eng.catalogAdd(demoProj, { name: "otro", places: ["cabeza", "pierna"], onMessage: (m) => kmsgs.push(String(m)) });
  check(ca.piezas.map((p) => p.ref).sort().join() === "cabeza-otro-01@1,pierna-otro-01@1" && ca.catalogo.piezas.length === ci.piezas.length + 2 && kmsgs.length > 0,
    `catalogar la figura bajo Pyodide: ${ca.piezas.map((p) => p.ref).join(", ")} (${((performance.now() - tk) / 1000).toFixed(1)} s)`);
  const nuevos = eng.catalogChanged();
  const stlNuevo = nuevos.find((r) => /cabeza-otro-01@1\.stl$/.test(r));
  const bytesNuevo = stlNuevo ? eng.catalogRead(stlNuevo) : null;
  check(nuevos.length >= 4 && bytesNuevo?.byteLength > 1000 && eng.catalogChanged().length === nuevos.length - 1, `catalogar: la página recibe ${nuevos.length} archivos nuevos (ficha y STL de cada pieza) y quedan anotados al leerlos`);
  check(rejects(() => eng.catalogAdd(demoProj, { name: "otro", places: ["cabeza"] }), /ya están en el catálogo/), "catalogar dos veces lo mismo → pide versión nueva");
  const cz = eng.catalogZip();
  check(cz.nombre === "ejemplo" && cz.zip.byteLength > 5000, `catálogo en ZIP: ${cz.nombre}.zip de ${(cz.zip.byteLength / 1024).toFixed(0)} KB`);

  // Silueta automática (`_fill_silhouettes` → `afm.gui.session`, módulo del motor sin GTK): miembros creados en el visor con
  // 3 puntos llegan sin polígono. Pierna: el motor la propone y construye; brazo del muñeco: no tiene tramo libre → error legible.
  eng.loadStl(stl);
  const noPoly = (kind) => { const q = JSON.parse(JSON.stringify(JSON.parse(eng.py.runPython("import json\nfrom afm.project import demo_project\njson.dumps(demo_project().to_dict())")))); q.limbs.forEach((l) => { if (l.kind === kind) l.polygon = []; }); return JSON.stringify(q); };
  check(rejects(() => eng.build(noPoly("arm"), {}), /no se pudo proponer la silueta de «brazo»/), "silueta automática: el brazo del muñeco no tiene tramo libre → error legible en JS («Dibujala a mano»)");
  const t3 = performance.now(), msgs3 = [];
  const sil = eng.build(noPoly("leg"), { onMessage: (m) => msgs3.push(String(m)) });
  check(msgs3.some((m) => /Proponiendo siluetas/.test(m)) && sil.archivos.some((a) => a.endsWith("pierna_izq.stl")),
    `silueta automática: pierna sin polígono → el motor la propone y construye bajo Pyodide (${((performance.now() - t3) / 1000).toFixed(1)} s, ${sil.archivos.length} archivos)`);

  // Rodilla con 3 puntos (PLA-8): el motor arma la articulación (`new_joint`) y «Generar» parte la pierna en muslo y pantorrilla
  const kj = JSON.parse(noPoly("leg")), knee = eng.newJoint(JSON.stringify(kj), "pierna", [[4, 0, 30], [12, 0, 30], [8, 6, 30]]);
  check(knee.name === "rodilla" && knee.limb === "pierna" && knee.kind === "knee" && knee.axis_center[2] > 30 && rejects(() => eng.newJoint(JSON.stringify(kj), "alas", [[4, 0, 30], [12, 0, 30], [8, 6, 30]]), /no tiene un miembro/),
    `new_joint: rodilla de la pierna con el eje a ${knee.axis_center[2].toFixed(1)} mm; miembro inexistente → error legible en JS`);
  kj.joints = [knee];
  const tkn = performance.now(), kb = eng.build(JSON.stringify(kj), {});
  check(kb.archivos.some((a) => a.endsWith("pantorrilla_izq.stl")) && kb.archivos.some((a) => a.endsWith("muslo_izq.stl")),
    `rodilla con 3 puntos: la pierna se parte en muslo y pantorrilla bajo Pyodide (${((performance.now() - tkn) / 1000).toFixed(1)} s)`);

  // 2.ª y 3.ª silueta (MIE-7): el editor las sirve sobre su plano, `apply_limb_cut` las arma como `Session.set_limb_cross` y «Generar» las usa
  const c2 = eng.limbEditor(noPoly("leg"), "pierna", true, 2), c3 = eng.limbEditor(noPoly("leg"), "pierna", true, 3);
  const w2 = c2.propuesta.map(([a, b]) => [0, 1, 2].map((k) => c2.origin[k] + a * c2.u[k] + b * c2.v[k]));
  const kc = JSON.parse(noPoly("leg")), legCut = eng.applyLimbCut(JSON.stringify(kc), "pierna", 2, w2, { origin: c2.origin, normal: c2.normal, name: c2.plane_name });
  kc.limbs = kc.limbs.map((l) => (l.name === "pierna" ? legCut : l));
  const tcr = performance.now(), cb = eng.build(JSON.stringify(kc), {});
  check(c2.which === 2 && c3.which === 3 && c3.plane_name === "arriba" && /silueta de costado/.test(c3.aviso ?? "") && legCut.cross.polygon.length === w2.length && legCut.extrude === "symmetric"
    && cb.archivos.some((a) => a.endsWith("pierna_izq.stl")) && rejects(() => eng.applyLimbCut(JSON.stringify(kc), "pierna", 1, w2), /which/),
    `2.ª silueta: limb_editor (plano «${c2.plane_name}», ${c2.propuesta.length} vértices propuestos) → apply_limb_cut → «Generar» bajo Pyodide (${((performance.now() - tcr) / 1000).toFixed(1)} s); la 3.ª avisa que falta la principal`);

  // Pasador sobre la cara de contacto (MIE-9): `pin_editor` sirve la cara y el centro; un centro elegido llega a «Generar»; `pin_fix` propone un pasador más chico sin STL
  const pinE = eng.pinEditor(noPoly("leg"), "pierna");
  const pinPt = [0, 1, 2].map((k) => pinE.origin[k] + (pinE.center[0] + 0.3) * pinE.u[k] + pinE.center[1] * pinE.v[k]);
  const pinJ = JSON.parse(noPoly("leg")); pinJ.limbs = pinJ.limbs.map((l) => (l.name === "pierna" ? { ...l, pin_center: pinPt } : l));
  const pinE2 = eng.pinEditor(JSON.stringify(pinJ), "pierna"), tpin = performance.now(), pinB = eng.build(JSON.stringify(pinJ), {});
  const pinFx = eng.pinFix([{ exterior: [[0, 0], [6, 0], [6, 6], [0, 6], [0, 0]], holes: [] }], [3, 3], 5, 9, 0.8, 1, 2);
  check(pinE.face.length > 0 && pinE.auto === true && pinE.keys.shaft_d === "hip_pin.shaft_d" && pinE.widest.d > 0 && pinE2.auto === false && Math.abs(pinE2.center[0] - (pinE.center[0] + 0.3)) < 1e-6
    && pinB.archivos.some((a) => a.endsWith("pierna_izq.stl")) && pinFx.proposal && pinFx.proposal.shaft_d < 5 && rejects(() => eng.pinEditor(noPoly("leg"), "alas"), /no tiene un miembro/),
    `pin_editor: cara de ${pinE.area.toFixed(0)} mm², centro (${pinE.center.map((x) => x.toFixed(1))}) automático → elegido; «Generar» con pin_center (${((performance.now() - tpin) / 1000).toFixed(1)} s); pin_fix propone Ø${pinFx.proposal?.shaft_d}`);

  // La mira del catálogo del pasador (imán y mapa de calor): con el catálogo abierto el editor trae la lectura y `pin_aim` lee, imanta y barre
  const aimE = eng.pinEditor(noPoly("leg"), "pierna", "otra"), aimR = eng.pinAim("read", aimE.center), aimS = eng.pinAim("snap", aimE.center), aimH = eng.pinAim("heat"), aimZ = eng.pinAim("read", aimE.center, aimE.pin.shaft_d / 2, aimE.pin.head_d / 2, "hip_pin");
  check(/ejemplo/.test(aimE.aim?.catalogo) && ["ok", "aviso", "no"].includes(aimE.aim.lectura.nivel) && aimR.lectura.nivel === aimE.aim.lectura.nivel && (aimS.lectura === null || aimS.lectura.uv.length === 2)
    && Object.values(aimH.puntos).flat().length > 0 && ["ok", "aviso", "no"].includes(aimZ.lectura.nivel) && rejects(() => eng.pinAim("zzz", aimE.center), /op tiene que ser/),
    `pin_aim: catálogo «${aimE.aim?.catalogo}», lectura ${aimE.aim?.lectura.nivel} «${aimE.aim?.lectura.contador}», imán ${aimS.lectura ? aimS.lectura.nivel : "sin punto"}, mapa de calor de ${Object.values(aimH.puntos).flat().length} puntos`);

  // Pasador del cuello y de la cintura (PLA-11 / PLA-15): la cara se sirve con su recta x = 0; el imán y el mapa de calor miden sobre esa recta
  const jwp = JSON.parse(demoProj); jwp.waist = eng.newWaist([[-5, -5, 60], [5, -5, 60], [0, 5, 60]]);
  const jwText = JSON.stringify(jwp), jwE = {};
  for (const lugar of ["cuello", "cintura"]) jwE[lugar] = eng.jointPinEditor(jwText, lugar, "otra");
  const jwOn = (e, uv) => Math.abs(e.origin[0] + uv[0] * e.u[0] + uv[1] * e.v[0]) < 1e-6;
  const jwH = eng.pinAim("heat"), jwS = eng.pinAim("snap", jwE.cintura.center), jwN = Object.values(jwH.puntos).flat();
  check(Object.values(jwE).every((e) => e.face.length && e.auto === true && e.line && e.span[1] > e.span[0] && jwOn(e, e.center) && jwOn(e, e.widest.uv) && e.reach === null)
    && jwE.cuello.keys.shaft_d === "neck_pin.shaft_d" && jwE.cintura.keys.shaft_d === "waist_pin.shaft_d" && /ejemplo/.test(jwE.cintura.aim?.catalogo)
    && jwN.length > 0 && jwN.every((uv) => Math.abs((uv[0] - jwE.cintura.line.p0[0]) * jwE.cintura.line.d[1] - (uv[1] - jwE.cintura.line.p0[1]) * jwE.cintura.line.d[0]) < 1e-3)
    && (jwS.lectura === null || jwOn(jwE.cintura, jwS.lectura.uv)) && rejects(() => eng.jointPinEditor(noPoly("leg"), "cintura"), /plano de la cintura/) && rejects(() => eng.jointPinEditor(JSON.stringify({ ...JSON.parse(noPoly("leg")), waist: jwp.waist }), "cintura"), /silueta de cada miembro/) && rejects(() => eng.jointPinEditor(jwText, "mano"), /./),
    `joint_pin_editor: cuello (${jwE.cuello.area.toFixed(0)} mm²) y cintura (${jwE.cintura.area.toFixed(0)} mm²) sobre su recta x = 0; mapa de calor de ${jwN.length} puntos sobre la recta, imán ${jwS.lectura ? jwS.lectura.nivel : "sin punto"}`);

  // Simular el giro (MIE-10): el torso o la pelvis tallados y el miembro girando alrededor del pasador, con los números del escritorio
  const pvMsgs = [], pvT0 = Date.now();
  const pvP = eng.pivotPreview(demoProj, "pierna", { figure: "otra", onMessage: (m) => pvMsgs.push(m) }), pvS = ((Date.now() - pvT0) / 1000).toFixed(1);
  const pvF = eng.pivotFlex(pvP.rango[0]), pvA = eng.pivotPreview(demoProj, "brazo");
  check(pvP.tipo === "leg" && pvP.tallado_mm3 > 100 && pvP.rango[1] > pvP.rango[0] && pvP.flex === pvP.rango[1] && pvMsgs.length > 0
    && pvP.piezas.torso.v instanceof Float32Array && pvP.piezas.torso.v.length > 30 && pvP.piezas.pierna.i instanceof Uint32Array
    && pvF.flex === pvP.rango[0] && pvF.colision_mm3 === 0 && Object.keys(pvF.piezas).join() === "pierna"
    && pvA.tipo === "arm" && pvA.margen != null && Object.keys(pvA.piezas).sort().join() === "brazo,torso" && rejects(() => eng.pivotPreview(demoProj, "cola"), /no existe/),
    `pivot_preview: cadera ${pvP.mecanismo} (${pvS} s; el hueco se lleva ${pvP.tallado_mm3.toFixed(0)} mm³ = ${pvP.tallado_pct.toFixed(0)} %, barrido ${pvP.rango.join("…")}°, choque ${pvP.colision_mm3.toFixed(1)} mm³), pivot_flex y hombro (margen ${pvA.margen.toFixed(1)} mm)`);

  // Editor de polígonos 2D (limb_editor): plano ortonormal, fondo, propuesta de la pierna y aviso legible del brazo.
  const ed = eng.limbEditor(noPoly("leg"), "pierna", true);
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  check(Math.abs(dot(ed.u, ed.v)) < 1e-9 && Math.abs(dot(ed.u, ed.normal)) < 1e-9 && ed.silueta.length > 0 && ed.silueta[0].exterior.length >= 3
    && ed.polygon.length === 0 && ed.propuesta?.length >= 3 && ed.aviso === null,
    `limb_editor (pierna sin polígono): plano ortonormal, fondo de ${ed.silueta.length} polígono(s) y propuesta de ${ed.propuesta?.length} vértices`);
  const ea = eng.limbEditor(noPoly("arm"), "brazo", true);
  check(ea.propuesta === null && /a mano/.test(ea.aviso ?? "") && ea.silueta.length > 0, "limb_editor (brazo del muñeco): sin propuesta y con el aviso «dibujala a mano»");
  check(rejects(() => eng.limbEditor(noPoly("leg"), "alas", false), /no tiene un miembro/), "limb_editor: miembro inexistente → error legible en JS");
  // Tipo de articulación por lugar (PAR-3): lugares, tipos y campos del panel de escritorio, también bajo Pyodide
  const jp = eng.jointProfile(null), jl = eng.jointProfile({ allow_loose_pieces: true, joints: { hombro: { type: "ball" } } });
  check(jp.slots.map((x) => x.slot).join() === "hombro,cadera,codo,rodilla,biceps,muslo,canilla,tobillo" && jp.slots[0].types.some((x) => x.id === "ball" && x.fields.some((f) => f.name === "ball_d" && f.default === 7))
    && !jp.slots[2].types.some((x) => x.id === "pin_hinge") && jl.slots[2].types.some((x) => x.id === "pin_hinge") && jp.default_label,
    `joint_profile: ${jp.slots.length} lugares, ${jp.slots.reduce((n, x) => n + x.types.length, 0)} tipos; «pin_hinge» solo con piezas sueltas`);
  // Miembro «desde la simetría» (PLA-4): el plano es x = 0 con normal +X y el editor de siluetas lo abre como a cualquier otro
  const symProj = (() => { const q = JSON.parse(noPoly("leg")); q.limbs = q.limbs.map((l) => (l.kind === "leg" ? eng.newLimbOnSymmetry(l.name, "leg", 7) : l)); return JSON.stringify(q); })();
  const esym = eng.limbEditor(symProj, "pierna", true);
  check(Math.abs(esym.normal[0] - 1) < 1e-9 && Math.abs(esym.origin[0]) < 1e-9 && esym.silueta.length > 0 && esym.polygon.length === 0,
    `limb_editor (pierna desde la simetría, corte a 7 mm): plano x = 0 con normal +X, fondo de ${esym.silueta.length} polígono(s), propuesta ${esym.propuesta ? esym.propuesta.length + " vértices" : "ninguna (" + esym.aviso + ")"}`);
} catch (e) { check(/manifold3d/.test(String(e)), `demo: falla esperada sin manifold3d → ${String(e.message || e).split("\n").filter(Boolean).pop()}`); }
process.exit(fails ? 1 : 0);
