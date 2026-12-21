// Puente JS ↔ motor Python (afm.webapi.EngineSession). Lo usan el Worker y la prueba en Node.
// No toca el DOM ni `self`: recibe `loadPyodide` y las URLs por parámetro.

import { t } from "./i18n.js";

// `lang`: idioma de los textos del motor (progreso, avisos, errores); se puede cambiar después con `setLanguage`.
export async function createEngine({ loadPyodide, indexURL, pyodidePackages, pypiPackages, wheelUrls, progress = () => {}, prepare = null, lang = "es" }) {
  progress(t("js.etapa_pyodide"), 5);
  const py = await loadPyodide({ indexURL });
  progress(t("js.etapa_paquetes"), 25);
  await py.loadPackage(pyodidePackages);
  progress(t("js.etapa_pypi"), 55);
  const micropip = py.pyimport("micropip");
  if (pypiPackages.length) await micropip.install(pypiPackages);
  progress(t("js.etapa_motor"), 80);
  if (prepare) await prepare(py);   // gancho (pruebas en Node): copiar wheels locales al FS virtual
  // Desde JS los kwargs de Python se pasan con callKwargs (un objeto como 2.º argumento NO se convierte).
  for (const url of wheelUrls) await micropip.install.callKwargs(url, { deps: false });
  py.runPython(`
import json
from pyodide.ffi import to_js
from afm.webapi import EngineSession
_s = EngineSession()
def _pack(r):
    return to_js({"zip": to_js(r["zip"]), "archivos": r["archivos"], "informe": json.dumps(r["informe"]), "avisos": r.get("avisos", [])},
                 dict_converter=__import__("js").Object.fromEntries)
def _pack_cz(r):
    return to_js({"zip": to_js(r["zip"]), "nombre": r["nombre"]}, dict_converter=__import__("js").Object.fromEntries)
def _pack_stl(r):
    stl = r.pop("stl")
    return to_js({"info": json.dumps(r), "stl": to_js(stl) if stl is not None else None},
                 dict_converter=__import__("js").Object.fromEntries)
def _bench():
    import time
    import numpy as np
    a = np.random.RandomState(0).rand(250, 250)
    a @ a                                                    # la primera pasada paga la carga de las rutinas
    t = time.perf_counter()
    for _ in range(4): a @ a
    m = (time.perf_counter() - t) * 1000
    t = time.perf_counter(); s = 0
    for i in range(200000): s += i * i
    return json.dumps({"numpy_ms": round(m), "python_ms": round((time.perf_counter() - t) * 1000)})
def _build(proj, cb, name, every=40.0, **opts):
    """Genera y, cada «every» s de generación, mide la velocidad del CPU y la anota en el log (el CPU baja la velocidad con el calor al
    encadenar corridas: la calibración del principio es una ráfaga corta y no lo ve). Se mide solo al llegar un mensaje de etapa."""
    import time
    last = [time.perf_counter()]
    def pcb(msg):
        cb(msg)
        if time.perf_counter() - last[0] >= every:
            b = json.loads(_bench())
            last[0] = time.perf_counter()
            from afm.i18n import tr
            cb(tr("web.calibracion_mitad", np=b['numpy_ms'], py=b['python_ms']))
    return _pack(_s.build(proj, progress_cb=pcb, name=name, **opts))
def _set_language(code):
    from afm.i18n import set_language
    return set_language(code)
def _pack_pv(r):
    return to_js({"info": json.dumps({k: v for k, v in r.items() if k != "piezas"}),
                  "piezas": {k: {"v": to_js(v["v"]), "i": to_js(v["i"])} for k, v in r["piezas"].items()}},
                 dict_converter=__import__("js").Object.fromEntries)
def _pack_pose(r):
    return to_js({"angulo": r["angulo"], "colisiones": json.dumps(r["colisiones"]),
                  "piezas": {k: {"v": to_js(v["v"]), "i": to_js(v["i"])} for k, v in r["piezas"].items()}},
                 dict_converter=__import__("js").Object.fromEntries)
`);
  progress(t("js.etapa_listo"), 100);

  const g = py.globals;
  const unmesh = (r) => {         // {info, piezas: {nombre: {v: bytes, i: bytes}}} de Python → números + arrays tipados propios (copias)
    const f32 = (u8) => new Float32Array(u8.slice().buffer), u32 = (u8) => new Uint32Array(u8.slice().buffer), piezas = {};
    for (const [n, p] of Object.entries(r.piezas)) piezas[n] = { v: f32(p.v), i: u32(p.i) };
    return { ...JSON.parse(r.info), piezas };
  };
  const setLanguage = (code) => { g.set("_arg", String(code ?? "es")); return py.runPython("_set_language(_arg)"); };
  setLanguage(lang);
  const withProgress = (cb) => { g.set("_pcb", cb ?? (() => {})); };
  return {
    py,
    // Idioma de los textos que arma el motor (avisos, errores, etapas): «es», «en» o «pt».
    setLanguage,
    // Calibración: cuánto tarda hoy una cuenta fija (numpy y un bucle de Python) y cuánta memoria WASM tiene el motor. Va al log de la
    // página: así un tiempo largo se puede leer (¿iba lenta la máquina? la calibración también) sin adivinar.
    bench() {
      const r = JSON.parse(py.runPython("_bench()"));
      try { r.heap_mb = Math.round(py._module.HEAP8.length / 1048576); } catch { r.heap_mb = null; }
      return r;
    },
    // Catálogo de piezas (fase F): {ruta relativa: bytes} de la carpeta que elige la persona. Devuelve la línea, las recetas y si hay paleta.
    addCatalog(files) {
      let info = null;                   // un archivo por llamada: el puente ya sabe pasar bytes así (como `addFile`) y no junta copias de todo el catálogo
      for (const [name, bytes] of Object.entries(files)) {
        g.set("_arg", name); g.set("_data", bytes);
        info = JSON.parse(py.runPython("json.dumps(_s.add_catalog({_arg: _data.to_py().tobytes()}))"));
      }
      return info ?? this.catalogInfo();
    },
    catalogInfo() { return JSON.parse(py.runPython("json.dumps(_s.catalog_info())")); },
    // Catalogar la figura cortada (afm.webapi: new_catalog, catalog_add_options, catalog_add, catalog_changed, catalog_read, catalog_zip).
    newCatalog(nombre, alturaMm) {
      g.set("_arg", JSON.stringify({ nombre, altura_mm: alturaMm }));
      return JSON.parse(py.runPython("json.dumps(_s.new_catalog(**json.loads(_arg)))"));
    },
    catalogAddOptions(projectText, name) {
      g.set("_proj", projectText); g.set("_name", name);
      return JSON.parse(py.runPython("json.dumps(_s.catalog_add_options(_proj, _name))"));
    },
    catalogAdd(projectText, { onMessage, name = "figura", places = null, newVersion = false } = {}) {
      g.set("_proj", projectText); g.set("_name", name); g.set("_opts", JSON.stringify({ places, new_version: newVersion })); withProgress(onMessage);
      return JSON.parse(py.runPython("json.dumps(_s.catalog_add(_proj, _name, progress_cb=_pcb, **json.loads(_opts)))"));
    },
    catalogChanged() { return JSON.parse(py.runPython("json.dumps(_s.catalog_changed())")); },
    catalogRead(rel) { g.set("_arg", rel); return py.runPython("to_js(_s.catalog_read(_arg))").slice(); },
    catalogZip() { const r = py.runPython("_pack_cz(_s.catalog_zip())"); return { zip: r.zip.slice(), nombre: r.nombre }; },
    // Arma la figura de una receta con piezas del catálogo (`afm armar`): color de las piezas y, con `bambu`, el 3MF. = mismo resultado que `build`.
    armar(receta, { onMessage, name = null, colorOverrides = null, bambu = null, orient = false, flat = false, fillHip = false } = {}) {
      g.set("_rec", typeof receta === "string" ? receta : JSON.stringify(receta)); g.set("_name", name);
      g.set("_opts", JSON.stringify({ color_overrides: colorOverrides, bambu, orient, flat, fill_hip: fillHip })); withProgress(onMessage);
      return py.runPython("_pack(_s.armar(_rec, progress_cb=_pcb, name=_name, **json.loads(_opts)))");
    },
    loadStl(bytes) {
      g.set("_data", bytes);
      return JSON.parse(py.runPython("json.dumps(_s.load_stl(_data.to_py().tobytes()))"));
    },
    // Reduce el STL cargado a ~target triángulos (afm.webapi.decimate_loaded). `stl` = bytes nuevos, o null si no cambió.
    decimateStl(target) {
      g.set("_arg", JSON.stringify({ target }));
      const r = py.runPython("_pack_stl(_s.decimate_loaded(**json.loads(_arg)))");
      return { info: JSON.parse(r.info), stl: r.stl ? r.stl.slice() : null };
    },
    // Archivos que el proyecto cita por ruta (cabeza de reemplazo, mano, pie): se adjuntan por nombre (afm.webapi.add_files).
    addFile(name, bytes) {
      g.set("_arg", name); g.set("_data", bytes);
      return JSON.parse(py.runPython("json.dumps(_s.add_files({_arg: _data.to_py().tobytes()}))"));
    },
    // Qué archivos cita el proyecto, cuáles están adjuntos y qué no soporta la web (afm.webapi.project_files).
    projectFiles(projectText) {
      g.set("_proj", projectText);
      return JSON.parse(py.runPython("json.dumps(_s.project_files(_proj))"));
    },
    // `orient`: false | true (apoyar en la cama) | "auto"; `flat`: imprimir sin soportes; `fillHip`: rellenar los muslos (ver EngineSession.build).
    build(projectText, { onMessage, name = "figura", orient = false, flat = false, fillHip = false } = {}) {
      g.set("_proj", projectText); g.set("_name", name); g.set("_opts", JSON.stringify({ orient, flat, fill_hip: fillHip })); withProgress(onMessage);
      return py.runPython("_build(_proj, _pcb, _name, **json.loads(_opts))");
    },
    // Transformación del STL crudo al marco de la figura: figura = k·archivo + offset (afm.webapi.figure_frame).
    figureFrame(crownZ, refHeight) {
      g.set("_arg", JSON.stringify({ crown_z: crownZ ?? null, ref_height: refHeight ?? 100 }));
      return JSON.parse(py.runPython("json.dumps(_s.figure_frame(**json.loads(_arg)))"));
    },
    // Proyecto nuevo con los valores por defecto del escritorio (afm.webapi.new_project).
    newProject() { return py.runPython("json.dumps(_s.new_project())"); },
    // «Altura de la figura»: el proyecto con la geometría reescalada y `params.ref_height` nuevo (afm.webapi.scale_project). Devuelve el texto.
    scaleProject(projectText, refHeight) {
      g.set("_proj", projectText); g.set("_arg", String(refHeight));
      return py.runPython("json.dumps(_s.scale_project(_proj, float(_arg)))");
    },
    // «Tipo de articulación por lugar»: lugares, tipos y campos con sus rangos y textos (afm.webapi.joint_profile); `params` = bloque params del proyecto.
    jointProfile(params = null) {
      g.set("_arg", JSON.stringify({ params: params ?? null }));
      return JSON.parse(py.runPython("json.dumps(_s.joint_profile(**json.loads(_arg)))"));
    },
    // Rodilla / codo de un miembro del proyecto, con el plano por 3 puntos YA en el marco de la figura (afm.webapi.new_joint).
    newJoint(projectText, limb, points) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ limb, p0: points[0], p1: points[1], p2: points[2] }));
      return JSON.parse(py.runPython("json.dumps(_s.new_joint(_proj, **json.loads(_arg)))"));
    },
    // Miembro (brazo/pierna) con el plano por 3 puntos YA en el marco de la figura (afm.webapi.new_limb).
    newLimb(name, kind, points) {
      g.set("_arg", JSON.stringify({ name, kind, p0: points[0], p1: points[1], p2: points[2] }));
      return JSON.parse(py.runPython("json.dumps(_s.new_limb(**json.loads(_arg)))"));
    },
    // Miembro cuyo plano es el de simetría, cortado `offset` mm hacia afuera (afm.webapi.new_limb_on_symmetry); offset = null: el de su tipo.
    newLimbOnSymmetry(name, kind, offset = null) {
      g.set("_arg", JSON.stringify({ name, kind, offset }));
      return JSON.parse(py.runPython("json.dumps(_s.new_limb_on_symmetry(**json.loads(_arg)))"));
    },
    // Datos del editor de polígonos 2D de un miembro (afm.webapi.limb_editor): plano, fondo, polígono actual y propuesta.
    limbEditor(projectText, name, propose = true, which = 1) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ name, propose, which }));
      return JSON.parse(py.runPython("json.dumps(_s.limb_editor(_proj, **json.loads(_arg)))"));
    },
    // 2.ª / 3.ª silueta de un miembro (afm.webapi.apply_limb_cut): devuelve el miembro completo (LimbSpec) para ponerlo en `project.limbs`.
    applyLimbCut(projectText, name, which, polygon, plane = null) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ name, which, polygon, plane }));
      return JSON.parse(py.runPython("json.dumps(_s.apply_limb_cut(_proj, **json.loads(_arg)))"));
    },
    // Cara de contacto de un miembro para colocar su pasador (afm.webapi.pin_editor): plano, huella, centro, medidas y punto más ancho.
    pinEditor(projectText, name, figure = null) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ name, figure }));
      return JSON.parse(py.runPython("json.dumps(_s.pin_editor(_proj, **json.loads(_arg)))"));
    },
    // Pasador del cuello o de la cintura (afm.webapi.joint_pin_editor): la cara del plano y la recta x = 0 por la que se mueve.
    jointPinEditor(projectText, lugar, figure = null) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ lugar, figure }));
      return JSON.parse(py.runPython("json.dumps(_s.joint_pin_editor(_proj, **json.loads(_arg)))"));
    },
    // La mira del catálogo del pasador abierto (afm.webapi.pin_aim): op = "read" | "snap" (el imán) | "heat" (mapa de calor).
    pinAim(op, uv = null, shaftD = null, headD = null, pre = "") {
      g.set("_arg", JSON.stringify({ op, uv, shaft_d: shaftD, head_d: headD, pre }));
      return JSON.parse(py.runPython("json.dumps(_s.pin_aim(**json.loads(_arg)))"));
    },
    // «Achicar» (afm.webapi.pin_fix): el pasador más chico que entra cerca de `uv`; solo geometría, no necesita el STL.
    pinFix(face, uv, shaftD, headD, minWall, loShaft = 0, loHead = 0) {
      g.set("_arg", JSON.stringify({ face, uv, shaft_d: shaftD, head_d: headD, min_wall: minWall, lo_shaft: loShaft, lo_head: loHead }));
      return JSON.parse(py.runPython("json.dumps(_s.pin_fix(**json.loads(_arg)))"));
    },
    // Plano y fondo para dibujar un recorte manual (afm.webapi.trim_editor): "simetria" o el nombre de un miembro.
    trimEditor(projectText, plane) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ plane }));
      return JSON.parse(py.runPython("json.dumps(_s.trim_editor(_proj, **json.loads(_arg)))"));
    },
    // Cabeza (plano del cuello) y cintura por 3 puntos YA en el marco de la figura (afm.webapi.new_head / new_waist).
    newHead(points) { return this._plane3("new_head", points); },
    newWaist(points) { return this._plane3("new_waist", points); },
    _plane3(fn, points) {
      g.set("_arg", JSON.stringify({ p0: points[0], p1: points[1], p2: points[2] }));
      return JSON.parse(py.runPython(`json.dumps(_s.${fn}(**json.loads(_arg)))`));
    },
    // Figura generada con la cadera en `angle` grados (afm.webapi.preview_pose). Devuelve arrays tipados propios (copias).
    previewPose(angle, collisions = true) {
      g.set("_arg", JSON.stringify({ angle, collisions }));
      const r = py.runPython("_pack_pose(_s.preview_pose(**json.loads(_arg)))");
      const f32 = (u8) => new Float32Array(u8.slice().buffer), u32 = (u8) => new Uint32Array(u8.slice().buffer);
      const piezas = {};
      for (const [n, p] of Object.entries(r.piezas)) piezas[n] = { v: f32(p.v), i: u32(p.i) };
      return { angulo: r.angulo, colisiones: JSON.parse(r.colisiones), piezas };
    },
    // «Simular el giro» del hombro o la cadera (afm.webapi.pivot_preview, MIE-10): lo caro; deja el resultado para pivotFlex. Devuelve {…números, piezas: {torso, brazo | pierna}}.
    pivotPreview(projectText, name, { flex = null, figure = null, onMessage } = {}) {
      g.set("_proj", projectText); g.set("_arg", JSON.stringify({ name, flex, figure })); withProgress(onMessage);
      return unmesh(py.runPython("_pack_pv(_s.pivot_preview(_proj, progress_cb=_pcb, **json.loads(_arg)))"));
    },
    // Gira el miembro de la simulación abierta (afm.webapi.pivot_flex): barato; solo trae el miembro.
    pivotFlex(flex) {
      g.set("_arg", JSON.stringify({ flex }));
      return unmesh(py.runPython("_pack_pv(_s.pivot_flex(**json.loads(_arg)))"));
    },
    // Probetas de calibración (afm.webapi.make_test_coupons): ZIP con STL + tabla de lo que lleva cada celda.
    makeTestCoupons(opts) {
      g.set("_arg", JSON.stringify(opts));
      return py.runPython("(lambda r: _pack({**r, 'informe': {'texto': r.pop('texto')}}))(_s.make_test_coupons(**json.loads(_arg)))");
    },
    demo({ onMessage } = {}) {
      withProgress(onMessage);
      return py.runPython("_pack(_s.demo(progress_cb=_pcb))");
    },
  };
}
