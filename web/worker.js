// Web Worker: carga Pyodide y atiende mensajes {id, type, ...}.
// Protocolo: init, bench, load_stl, add_file, project_files, decimate_stl, frame, new_project, new_limb, new_limb_sym, new_head, new_waist, new_joint, joint_profile, limb_editor, apply_limb_cut, pin_editor, joint_pin_editor, pin_aim, pin_fix, pivot_preview, pivot_flex, trim_editor, preview_pose, make_test_coupons, build, demo, add_catalog, new_catalog, catalog_add_options, catalog_add, catalog_changed, catalog_read, catalog_zip, armar → progress / result / error.
import { PYODIDE_BASE, PYODIDE_PACKAGES, MICROPIP_PACKAGES, WHEELS_MANIFEST } from "./config.js";
import { createEngine } from "./engine.js";
import { loadLang } from "./i18n.js";

// Worker de tipo "module" (ver app.js): Pyodide se importa con su build ESM.
const { loadPyodide } = await import(PYODIDE_BASE + "pyodide.mjs");
let engine = null;

const post = (msg, transfer = []) => self.postMessage(msg, transfer);
const progress = (stage, pct) => post({ type: "progress", stage, pct });

let lang = "es";
async function init() {
  await loadLang(lang);
  const man = await (await fetch(new URL(WHEELS_MANIFEST, import.meta.url))).json();
  const wheelUrls = [...(man.extra ?? []), man.engine].map((f) => new URL(`./wheels/${f}`, import.meta.url).href);
  engine = await createEngine({
    loadPyodide, indexURL: PYODIDE_BASE, pyodidePackages: PYODIDE_PACKAGES, pypiPackages: MICROPIP_PACKAGES,
    wheelUrls, progress, lang,
  });
}

// Convierte el resultado Python (objeto JS con PyProxy) en algo transferible y libera los proxies.
function unpack(r) {
  const zip = r.zip.slice();        // copia a un ArrayBuffer propio, transferible
  const out = { zip, archivos: r.archivos.toJs ? r.archivos.toJs() : r.archivos, informe: JSON.parse(r.informe),
                 avisos: r.avisos ? (r.avisos.toJs ? r.avisos.toJs() : r.avisos) : [] };
  return out;
}

self.onmessage = async (ev) => {
  const { id, type } = ev.data;
  try {
    if (type === "set_lang") {         // el idioma de la página: los textos del worker (etapas) y los del motor, si ya está cargado
      lang = ev.data.lang ?? "es"; await loadLang(lang); engine?.setLanguage(lang); post({ id, type: "result", value: lang });
    }
    else if (type === "init") { if (ev.data.lang) lang = ev.data.lang; await init(); post({ id, type: "result", value: "ok" }); }
    else if (type === "bench") { post({ id, type: "result", value: engine.bench() }); }
    else if (type === "load_stl") { post({ id, type: "result", value: engine.loadStl(ev.data.bytes) }); }
    else if (type === "add_file") { post({ id, type: "result", value: engine.addFile(ev.data.name, ev.data.bytes) }); }
    else if (type === "add_catalog") { post({ id, type: "result", value: engine.addCatalog(ev.data.files) }); }
    else if (type === "new_catalog") { post({ id, type: "result", value: engine.newCatalog(ev.data.nombre, ev.data.altura_mm) }); }
    else if (type === "catalog_add_options") { post({ id, type: "result", value: engine.catalogAddOptions(ev.data.project, ev.data.name) }); }
    else if (type === "catalog_add") {
      post({ id, type: "result", value: engine.catalogAdd(ev.data.project, { onMessage: (m) => post({ type: "progress", stage: String(m), pct: null }),
        name: ev.data.name, places: ev.data.places, newVersion: ev.data.new_version }) });
    }
    else if (type === "catalog_changed") { post({ id, type: "result", value: engine.catalogChanged() }); }
    else if (type === "catalog_read") { const b = engine.catalogRead(ev.data.rel); post({ id, type: "result", value: b }, [b.buffer]); }
    else if (type === "catalog_zip") { const v = engine.catalogZip(); post({ id, type: "result", value: v }, [v.zip.buffer]); }
    else if (type === "armar") {
      const v = unpack(engine.armar(ev.data.receta, { onMessage: (m) => post({ type: "progress", stage: String(m), pct: null }),
        name: ev.data.name, colorOverrides: ev.data.color_overrides, bambu: ev.data.bambu,
        orient: ev.data.orient, flat: ev.data.flat, fillHip: ev.data.fill_hip }));
      post({ id, type: "result", value: v }, [v.zip.buffer]);
    }
    else if (type === "project_files") { post({ id, type: "result", value: engine.projectFiles(ev.data.project) }); }
    else if (type === "decimate_stl") {
      const v = engine.decimateStl(ev.data.target);
      post({ id, type: "result", value: v }, v.stl ? [v.stl.buffer] : []);
    }
    else if (type === "frame") { post({ id, type: "result", value: engine.figureFrame(ev.data.crown_z, ev.data.ref_height) }); }
    else if (type === "scale_project") { post({ id, type: "result", value: engine.scaleProject(ev.data.project, ev.data.ref_height) }); }
    else if (type === "new_project") { post({ id, type: "result", value: engine.newProject() }); }
    else if (type === "new_limb") { post({ id, type: "result", value: engine.newLimb(ev.data.name, ev.data.kind, ev.data.points) }); }
    else if (type === "new_limb_sym") { post({ id, type: "result", value: engine.newLimbOnSymmetry(ev.data.name, ev.data.kind, ev.data.offset) }); }
    else if (type === "new_head") { post({ id, type: "result", value: engine.newHead(ev.data.points) }); }
    else if (type === "new_waist") { post({ id, type: "result", value: engine.newWaist(ev.data.points) }); }
    else if (type === "new_joint") { post({ id, type: "result", value: engine.newJoint(ev.data.project, ev.data.limb, ev.data.points) }); }
    else if (type === "joint_profile") { post({ id, type: "result", value: engine.jointProfile(ev.data.params ?? null) }); }
    else if (type === "limb_editor") { post({ id, type: "result", value: engine.limbEditor(ev.data.project, ev.data.name, ev.data.propose !== false, ev.data.which ?? 1) }); }
    else if (type === "apply_limb_cut") { post({ id, type: "result", value: engine.applyLimbCut(ev.data.project, ev.data.name, ev.data.which, ev.data.polygon, ev.data.plane ?? null) }); }
    else if (type === "pin_editor") { post({ id, type: "result", value: engine.pinEditor(ev.data.project, ev.data.name, ev.data.figure ?? null) }); }
    else if (type === "joint_pin_editor") { post({ id, type: "result", value: engine.jointPinEditor(ev.data.project, ev.data.lugar, ev.data.figure ?? null) }); }
    else if (type === "pin_aim") { post({ id, type: "result", value: engine.pinAim(ev.data.op, ev.data.uv ?? null, ev.data.shaft_d ?? null, ev.data.head_d ?? null, ev.data.pre ?? "") }); }
    else if (type === "pin_fix") { post({ id, type: "result", value: engine.pinFix(ev.data.face, ev.data.uv, ev.data.shaft_d, ev.data.head_d, ev.data.min_wall, ev.data.lo_shaft ?? 0, ev.data.lo_head ?? 0) }); }
    else if (type === "trim_editor") { post({ id, type: "result", value: engine.trimEditor(ev.data.project, ev.data.plane) }); }
    else if (type === "preview_pose") {
      const v = engine.previewPose(ev.data.angle, ev.data.collisions !== false);
      post({ id, type: "result", value: v }, Object.values(v.piezas).flatMap((p) => [p.v.buffer, p.i.buffer]));
    }
    else if (type === "pivot_preview" || type === "pivot_flex") {
      const v = type === "pivot_flex" ? engine.pivotFlex(ev.data.flex)
        : engine.pivotPreview(ev.data.project, ev.data.name, { flex: ev.data.flex, figure: ev.data.figure, onMessage: (m) => post({ type: "progress", stage: String(m), pct: null }) });
      post({ id, type: "result", value: v }, Object.values(v.piezas).flatMap((p) => [p.v.buffer, p.i.buffer]));
    }
    else if (type === "make_test_coupons") {
      const v = unpack(engine.makeTestCoupons(ev.data.opts ?? {}));
      post({ id, type: "result", value: v }, [v.zip.buffer]);
    }
    else if (type === "build" || type === "demo") {
      const onMessage = (m) => post({ type: "progress", stage: String(m), pct: null });
      const r = type === "demo" ? engine.demo({ onMessage }) : engine.build(ev.data.project, { onMessage, name: ev.data.name, orient: ev.data.orient, flat: ev.data.flat, fillHip: ev.data.fill_hip });
      const v = unpack(r);
      post({ id, type: "result", value: v }, [v.zip.buffer]);
    } else throw new Error(`mensaje desconocido: ${type}`);
  } catch (e) {
    post({ id, type: "error", message: String((e && e.message) || e) });
  }
};
