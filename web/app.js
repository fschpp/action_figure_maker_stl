import { planeFromPoints, mergeProject, toFigure, autoSymmetryPoints, floorPlanePoints, floorRange, floorDefault, floorHeightOf, symLimbPlane, planeOnSymmetry, cutOffsetOf, DEFAULT_CUT_MM, CUT_RANGE_MM } from "./planes.js";
import { referencedFiles, refsProblem, baseName } from "./refs.js";
import { initVersionUI } from "./version.js";
import { downloadCatalog, listCatalog, parseRepo } from "./github.js";
import { nextPending } from "./steps.js";
import { initI18n, setLang, getLang, isReady, whenReady, t, tn } from "./i18n.js";
import { guardarSesion, leerSesion, borrarSesion, hace } from "./sesion.js";
import { LUGARES, catalogProblem, defaultPlaces, figureName, needsNewVersion, placeLabel, summarize } from "./catalogar.js";
import { wantedFile, describeCatalog, baseColors, colorChanges, bambuOptions, batches, MAX_CATALOG_BYTES, MAX_FILE_BYTES } from "./armar.js";
import { offsetOnLine, pinFit, touchesFace, uvToPoint } from "./pin-editor.js";
import { clampValue, effective, formatValue, isModified, matches, modifiedKeys, sameValue, withParams, jointsOf, withJoints, jointEntryOfType, jointValue, coerceJoint, jointEntryWithParam, setJointEdit } from "./params.js";
import { cleanName, extractProfile, applyProfile, loadProfiles, storeProfiles, exportProfiles, importProfiles } from "./profiles.js";
const $ = (s) => document.querySelector(s);
const log = (t) => { $("#log").textContent += t + "\n"; };

// Worker de tipo module (import dinámico de pyodide.mjs); sin bundler, ver plan §9.
let worker = spawnWorker();
let nextId = 1;
const pending = new Map();
let ready = null;          // promesa de init (se inicia con el primer uso)
const MAX_STL_BYTES = 75 * 1024 * 1024;   // = webapi.MAX_STL_BYTES
let stlBytes = null, projText = null;
let savedSnap = null;       // lo elegido (`snapEdits`) la última vez que se abrió, se empezó o se guardó el proyecto: null = todavía no hay nada que perder
const edits = { symPts: null, crown_z: null, front: null, limbs: new Map(), cuts: new Map(), headPts: null, waistPts: null, polys: new Map(), trims: [], params: new Map(), joints: new Map(), jointPts: new Map(), crosses: new Map(), pins: new Map(), refHeight: null, autoTol: null };   // lo elegido en el visor (puntos crudos) y los parámetros cambiados (clave → valor)
const refFiles = new Map();   // archivos que cita el proyecto (cabeza, mano, pie): nombre → { bytes, sent }; `sent` = ya está en el motor
const catFiles = new Map();   // carpeta del catálogo: ruta relativa → { bytes, sent } (como `refFiles`: `sent` = ya está en el motor)
let catBusy = false;       // bajando un catálogo de GitHub
let cat = null;            // lo que describe `describeCatalog` de esa carpeta (línea, roles de color, figuras), o null
let runT0 = null;          // inicio de la acción en curso (tras cargar Pyodide), para cronometrar etapas

// Si el worker muere (no se pudo cargar el script o Pyodide, excepción sin capturar), las promesas pendientes no se
// resolverían nunca: `running` quedaba en true y la página «ocupada» para siempre, con el error solo en la consola.
// Se rechaza todo lo pendiente, se muestra el motivo en un aviso fijo (el log lo limpia cada acción) y las acciones
// siguientes fallan al instante. Un worker muerto no se recupera: hay que recargar la página.
let workerFatal = null;
function failWorker(detail) {
  if (!isReady()) { whenReady().then(() => failWorker(detail)); return; }       // el worker puede morir antes de que lleguen los textos: sin ellos el aviso saldría como una clave
  workerFatal ??= t("js.motor_dejo", { detail });
  const err = new Error(workerFatal);
  for (const p of pending.values()) p.reject(err);
  pending.clear();
  const box = $("#workererror");
  box.textContent = "⚠ " + workerFatal; box.hidden = false;
  $("#bar").hidden = true; $("#stage").textContent = "";
}
function spawnWorker() {
  const w = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  w.onmessage = onWorkerMessage;
  w.onerror = (e) => { e.preventDefault?.(); if (w === worker) failWorker(e.message || t("js.worker_no_carga")); };
  w.onmessageerror = () => { if (w === worker) failWorker(t("js.worker_ilegible")); };
  return w;
}

function onWorkerMessage({ data }) {
  if (data.type === "progress") {
    $("#bar").hidden = false;
    if (data.pct != null) $("#bar").value = data.pct;
    $("#stage").textContent = data.stage;
    // Mensajes del motor (pct == null): se anota el instante de cada etapa para ver dónde se va el tiempo (G3).
    if (data.pct == null && runT0 != null) log(`+${((performance.now() - runT0) / 1000).toFixed(1)} s  ${data.stage}`);
    return;
  }
  const p = pending.get(data.id);
  if (!p) return;
  pending.delete(data.id);
  data.type === "error" ? p.reject(new Error(data.message)) : p.resolve(data.value);
}

const send = (type, extra = {}, transfer = []) => new Promise((resolve, reject) => {
  if (workerFatal) return reject(new Error(workerFatal));
  const id = nextId++;
  pending.set(id, { resolve, reject });
  worker.postMessage({ id, type, ...extra }, transfer);
});
// Tras «Cancelar» el worker nuevo arranca vacío: antes de la primera acción que necesita el STL se vuelve a cargar el que tiene
// la página (`stlBytes`, que ya incluye una reducción si se hizo). Los adjuntos se reenvían al generar (`sendRefs`).
const NEEDS_STL = new Set(["build", "pivot_preview", "catalog_add", "catalog_add_options", "decimate_stl", "preview_pose", "frame", "new_limb", "new_limb_sym", "new_head", "new_waist", "limb_editor", "apply_limb_cut", "pin_editor", "joint_pin_editor", "trim_editor"]);
let stlStale = false;
const call = async (type, extra = {}, transfer = []) => {
  if (stlStale && stlBytes && NEEDS_STL.has(type)) {
    await init();
    stlStale = false;
    try { await send("load_stl", { bytes: stlBytes.slice() }); } catch (e) { stlStale = true; throw e; }
  }
  return send(type, extra, transfer);
};
// Un `init` que falla con un error normal (p. ej. se cortó la red al bajar un paquete) no se memoriza: el próximo intento reintenta.
const init = () => (ready ??= send("init", { lang: getLang() }).catch((e) => { ready = null; throw e; }));

// Una sola acción a la vez (carga del STL, reducir, generar). «Generar» depende SOLO de los datos cargados y de si hay una
// acción en curso, y dice por qué está deshabilitado. Los selectores de archivo no se bloquean (el proyecto solo guarda datos);
// el STL, que dispara una acción, se ignora con un aviso si hay otra en curso. Antes `sync()` ignoraba la acción en curso:
// cargar el proyecto con el STL procesándose habilitaba «Generar», corrían dos acciones y se pisaban `runT0` (sin marcas de etapa).
let running = false;
// «Buscar actualización» NUNCA se deshabilita: una generación dura minutos y es justo cuando se quiere actualizar; con el botón
// apagado la única salida era Shift+F5, que además borra los archivos elegidos. Además Firefox conserva el estado `disabled`
// de los botones al recargar: si se recargaba con una acción en curso, la página nueva arrancaba con los botones apagados y
// `busy(false)` nunca llegaba a rehabilitarlos. Por eso `applyBusy()` también corre al cargar y en `pageshow`.
const ALWAYS_ON = new Set(["check-update", "cancel", "log-toggle", "next-pending"]);
function applyBusy() {
  for (const b of document.querySelectorAll("button")) b.disabled = ALWAYS_ON.has(b.id) || b.matches(".paso, #log-toggle") ? false : running;
  $("#cancel").hidden = !running;
  sync();
}
function busy(on) { if (on) recordEdits(); running = on; if (!on) rebaseline(); applyBusy(); }
window.addEventListener("pageshow", applyBusy);
// El proyecto cargado con los parámetros cambiados en el paso «Parámetros» ya aplicados (sin lo elegido en el visor).
function projectWithParams() {
  const withP = edits.params.size && paramFields;
  if (!projText || !(withP || edits.joints.size)) return projText;
  let p = JSON.parse(projText);
  if (withP) p = withParams(p, edits.params, paramFields);
  return JSON.stringify(withJoints(p, edits.joints));
}
function parsedProject() { try { return projText ? JSON.parse(projText) : null; } catch { return null; } }
// Lista lo que el proyecto cita por ruta y si ya está adjunto (se calcula en la página: no hace falta cargar el motor).
function renderRefs() {
  const p = parsedProject(), { archivos, bloqueos, avisos } = referencedFiles(p);
  $("#refs").hidden = !archivos.length && !bloqueos.length && !avisos.length;
  const ul = $("#reflist"); ul.textContent = "";
  const add = (t) => { const li = document.createElement("li"); li.textContent = t; ul.append(li); };
  for (const a of archivos) add(`${refFiles.has(a.archivo) ? "✓" : a.opcional ? "·" : "✗"} ${a.archivo} (${a.campo}${a.opcional ? t("js.opcional_coma") : ""})`);
  for (const b of bloqueos) add("✗ " + b);
  for (const a of avisos) add(t("js.aviso", { texto: a }));
}
function sync() {
  const falta = !stlBytes ? t("js.falta_stl") : !projText ? t("js.falta_proyecto") : refsProblem(parsedProject(), new Set(refFiles.keys())) || (running ? t("js.accion_en_curso") : "");
  $("#build").disabled = !!falta;
  $("#buildhint").textContent = falta ? `(${falta})` : "";
  renderRefs();
  renderProfiles();
  renderParams();
  $("#cat-build").disabled = running || !cat?.recetas.length;
  $("#cat-gh-load").disabled = running || catBusy;
  renderCatalogar();
  renderShell();
}

// --- Perfiles de línea (plan §8.12): los `params` del proyecto, con nombre, en localStorage + exportar/importar ---
let store = null;
try { store = window.localStorage; } catch { /* sin almacenamiento (p. ej. cookies bloqueadas): los perfiles viven solo en esta sesión */ }
let profiles = store ? loadProfiles(store) : {};
const pfInfo = (t) => { $("#pf-info").textContent = t; };
function renderProfiles() {
  const sel = $("#pf-list"), keep = sel.value, names = Object.keys(profiles).sort((a, b) => a.localeCompare(b, "es"));
  if (sel.options.length !== names.length || names.some((n, i) => sel.options[i].value !== n)) {
    sel.replaceChildren(...names.map((n) => new Option(n, n)));
    sel.value = names.includes(keep) ? keep : (names[0] ?? "");
  }
  sel.disabled = !names.length;
  $("#pf-save").disabled = running || !projText;
  $("#pf-apply").disabled = running || !projText || !names.length;
  $("#pf-del").disabled = running || !names.length;
  $("#pf-export").disabled = running || !names.length;
}
function persistProfiles() {
  renderProfiles();
  if (store && !storeProfiles(store, profiles)) pfInfo(t("js.perfil_no_guardado"));
}
function pfAction(fn) { try { fn(); } catch (e) { pfInfo(e.message); } }
$("#pf-save").addEventListener("click", () => pfAction(() => {
  const name = cleanName($("#pf-name").value), existed = name in profiles;
  profiles[name] = extractProfile(projectWithParams());
  persistProfiles(); $("#pf-list").value = name;
  if ($("#pf-info").textContent !== t("js.perfil_no_guardado")) pfInfo(t(existed ? "js.perfil_actualizado" : "js.perfil_guardado", { name, n: Object.keys(profiles[name]).length }));
}));
$("#pf-apply").addEventListener("click", () => pfAction(() => {
  const name = $("#pf-list").value;
  projText = applyProfile(projText, profiles[name]);
  edits.params.clear(); edits.joints.clear(); rebaseline(); renderParams(); renderJoints();      // el perfil reemplaza los parámetros: lo cambiado a mano antes ya no aplica
  pfInfo(t("js.perfil_aplicado", { name, altura: profiles[name].ref_height ? t("js.perfil_altura_ref", { mm: profiles[name].ref_height }) : "" }));
}));
$("#pf-del").addEventListener("click", () => pfAction(() => {
  const name = $("#pf-list").value;
  delete profiles[name]; persistProfiles(); pfInfo(t("js.perfil_eliminado", { name }));
}));
$("#pf-export").addEventListener("click", () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([exportProfiles(profiles)], { type: "application/json" }));
  a.download = "perfiles-de-linea.json"; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
$("#pf-import").addEventListener("change", async (ev) => {
  const f = ev.target.files[0]; ev.target.value = "";
  if (!f) return;
  try {
    const r = importProfiles(await f.text(), profiles);
    profiles = r.profiles; persistProfiles();
    if ($("#pf-info").textContent !== t("js.perfil_no_guardado")) pfInfo(t("js.perfiles_importados", { added: r.added, replaced: r.replaced, omitidos: r.skipped ? t("js.perfiles_omitidos", { n: r.skipped }) : "" }));
  } catch (e) { pfInfo(e.message); }
});

// --- Armazón de la ventana (como el escritorio): riel de pasos con su estado, menú «Abrir», «Exportar», aviso de figura desactualizada ---
const STEPS = ["figura", "planos", "miembros", "parametros", "recortes", "generar", "catalogo", "probetas", "perfiles"];
const STATE_ICON = { pend: "○", ok: "✓", aviso: "⚠", viejo: "⟳", listo: "▶" };
let step = "figura";
function goStep(name) {
  if (!STEPS.includes(name)) return;
  step = name;
  for (const p of document.querySelectorAll(".panel")) p.hidden = p.dataset.panel !== name;
  renderRail();
  try { location.hash = name === "figura" ? "" : name; } catch { /* sin historial (p. ej. about:blank) */ }
}
// Estado de cada paso, con los mismos íconos del escritorio: ○ pendiente · ✓ listo · ⚠ falta algo · ⟳ desactualizado · ▶ listo para generar.
let builtKey = null;     // huella de lo que se pidió en la última generación con «Generar» (para el aviso de «desactualizada»)
// Opciones de exportación de «Generar» (como en el escritorio): apoyar en la cama; con eso, imprimir sin soportes; con eso, rellenar los muslos.
function exportOpts() {
  const orient = $("#opt-orient").checked, flat = orient && $("#opt-flat").checked;
  return { orient, flat, fill_hip: flat && $("#opt-fill").checked };
}
function fingerprint() {
  const e = edits;
  return JSON.stringify([projText, stlBytes?.length ?? null, e.symPts, e.crown_z, e.front, [...e.limbs], [...e.cuts], e.headPts, e.waistPts, [...e.polys], e.trims, [...e.params], [...e.joints], [...e.jointPts], [...e.crosses], [...e.pins], e.refHeight, e.autoTol, exportOpts(), [...refFiles.keys()]]);
}
const isStale = () => builtKey !== null && !running && fingerprint() !== builtKey;
function stepStates() {
  const p = parsedProject(), loaded = !!stlBytes;
  const st = {};
  st.figura = loaded && projText ? "ok" : loaded || projText ? "aviso" : "pend";
  st.planos = !loaded ? "pend" : edits.symPts || p?.symmetry ? "ok" : "pend";
  st.miembros = !loaded ? "pend" : limbNames().length ? "ok" : "aviso";
  st.parametros = (paramFields && modifiedKeys(p?.params, edits.params, paramFields).length) || Object.keys(jointsOf(p?.params, edits.joints)).length ? "ok" : "pend";
  st.recortes = edits.trims.length || (p?.trims ?? []).length ? "ok" : "pend";
  const falta = !stlBytes || !projText || refsProblem(p, new Set(refFiles.keys()));
  st.generar = running ? "pend" : isStale() ? "viejo" : builtKey !== null ? "ok" : !falta ? "listo" : loaded && projText ? "aviso" : "pend";
  st.catalogo = cat?.recetas.length ? "listo" : "pend";
  st.probetas = "pend"; st.perfiles = Object.keys(profiles).length ? "ok" : "pend";
  return st;
}
function renderRail() {
  const st = stepStates();
  const nx = nextPending(st, step), btn = $("#next-pending");
  const off = String(nx === null);
  if (btn.getAttribute("aria-disabled") !== off) btn.setAttribute("aria-disabled", off);
  btn.dataset.destino = nx ?? "";
  for (const b of document.querySelectorAll(".paso")) {
    const s = st[b.dataset.step] ?? "pend";
    b.dataset.estado = s; b.querySelector(".st").textContent = STATE_ICON[s];
    b.toggleAttribute("aria-current", b.dataset.step === step); if (b.dataset.step === step) b.setAttribute("aria-current", "step");
    b.title = { pend: t("js.estado_pend"), ok: t("js.estado_ok"), aviso: t("js.estado_aviso"), viejo: t("js.estado_viejo"), listo: t("js.estado_listo") }[s];
  }
}
function renderShell() {
  renderRail();
  renderHeight(); renderAutoTol(); renderTitle();
  $("#stale").hidden = !isStale();
  const dl = $("#download"), ex = $("#export-top"), ok = !$("#result").hidden && !!dl.href;
  ex.setAttribute("aria-disabled", ok ? "false" : "true");
  if (ok) { ex.href = dl.href; ex.download = dl.download || "figura.zip"; } else ex.removeAttribute("href");
  $("#opt-flat").disabled = !$("#opt-orient").checked;
  $("#opt-fill").disabled = $("#opt-flat").disabled || !$("#opt-flat").checked;
  const ed = editorOpen();
  $("#undo").disabled = running || ed || hist.i <= 0;
  $("#redo").disabled = running || ed || hist.i >= hist.stack.length - 1;
  $("#undo").title = hist.i > 0 ? t("js.deshacer_con", { label: hist.stack[hist.i].label }) : t("barra.deshacer_ctrl_z");
  $("#redo").title = hist.i < hist.stack.length - 1 ? t("js.rehacer_con", { label: hist.stack[hist.i + 1].label }) : t("barra.rehacer_ctrl_mayus_z");
  $("#save-proj").disabled = running || !projText;
  const vacio = !$("#vista").hidden;
  if ($("#vacio").hidden !== vacio) $("#vacio").hidden = vacio;      // solo si cambia: escribir `hidden` (aunque sea igual) dispara el MutationObserver de syncStage
}
for (const b of document.querySelectorAll(".paso[data-step]")) b.addEventListener("click", () => goStep(b.dataset.step));
function goNextPending() { const to = nextPending(stepStates(), step); if (to) goStep(to); else $("#pickinfo").textContent = t("js.nada_pendiente"); }
$("#next-pending").addEventListener("click", goNextPending);
$("#rebuild").addEventListener("click", () => { goStep("generar"); $("#build").click(); });
$("#log-toggle").addEventListener("click", () => {
  const on = $("#log").classList.toggle("abierto");
  $("#log-toggle").setAttribute("aria-expanded", String(on)); renderLogToggle();
});
function renderLogToggle() { $("#log-toggle").textContent = $("#log").classList.contains("abierto") ? t("js.registro_abierto") : t("js.registro_cerrado"); }
// El menú «Abrir»: atajos a los mismos controles del paso «Figura» y al catálogo.
for (const b of document.querySelectorAll("[data-menu]")) b.addEventListener("click", () => {
  $("#menu-abrir").open = false;
  const what = b.dataset.menu;
  if (what === "catalogo") return goStep("catalogo");
  if (what === "proj-new") return confirmDiscard(t("js.proyecto_nuevo_cita")) ? run(newProject) : undefined;
  goStep("figura");
  if (what === "demo") $("#demo").click(); else $("#" + what).click();
});
document.addEventListener("click", (ev) => { if (!ev.target.closest?.("#menu-abrir")) $("#menu-abrir").open = false; });
// Los editores 2D ocupan el lugar del visor 3D (como el escritorio, que dibuja sobre el visor).
function syncStage() {
  const editing = !$("#sil-editor").hidden || !$("#rc-editor").hidden || !$("#pin-editor").hidden;
  $(".stage-col").classList.toggle("editando", editing);
  renderShell();
}
new MutationObserver(syncStage).observe(document.querySelector(".stage-col"), { subtree: true, attributes: true, attributeFilter: ["hidden"] });
// Todo cambio hecho con la interfaz puede dejar la figura desactualizada o cambiar un estado del riel.
for (const t of ["click", "change", "input", "pointerup"]) document.addEventListener(t, () => setTimeout(renderShell, 30), true);

// --- Parámetros (G4): la lista del escritorio (`param_fields.json`, generada con `python -m afm.webparams`) como formulario por grupos ---
let paramFields = null, paramGroups = [], paramGroupsTr = {}, paramSig = null;
// Textos de un parámetro en el idioma de la página: los del escritorio en español (`label`, `help`, `group`) o los de `tr[idioma]`.
const pf = (f) => { const x = getLang() === "es" ? null : f.tr?.[getLang()]; return x ? { ...f, ...x } : f; };
const groupName = (g) => (getLang() === "es" ? g : paramGroupsTr[getLang()]?.[paramGroups.indexOf(g)] ?? g);
const pmInfo = (t) => { $("#pm-info").textContent = t; };
const baseParams = () => parsedProject()?.params;
const paramValue = (f) => edits.params.has(f.key) ? edits.params.get(f.key) : effective(baseParams(), f);
function setParam(f, value) {          // value ya válido (en rango); un valor igual al del proyecto no cuenta como cambio
  if (sameValue(f, value, effective(baseParams(), f))) edits.params.delete(f.key); else edits.params.set(f.key, value);
}
function paramMarks() {          // «modificado» (distinto del valor por defecto) y contadores por grupo, sin reconstruir el formulario
  const list = $("#pm-list"); if (!list || !paramFields) return;
  let total = 0;
  for (const g of list.querySelectorAll(".pm-grupo")) {
    let n = 0;
    for (const row of g.querySelectorAll(".pm-fila")) {
      const f = paramFields.find((x) => x.key === row.dataset.key), v = paramValue(f), mod = isModified(f, v);
      row.classList.toggle("mod", mod); if (mod) n++;
      row.querySelector(".pm-rev").disabled = !mod;
      const inp = row.querySelector("input");
      if (document.activeElement !== inp && !f.bool) inp.value = Number(v).toFixed(f.dec);
      if (f.bool) inp.checked = !!v;
    }
    g.querySelector("summary .pm-n").textContent = n ? tn("js.cambiados", n) : "";
    total += n;
  }
  $("#pm-reset").disabled = running || !total;
  pmInfo(total ? tn("js.params_distintos", total) : t("js.params_todos_default"));
}
function renderParams() {
  const list = $("#pm-list"); if (!list || !paramFields) return;
  const sig = JSON.stringify([baseParams() ?? null, [...edits.params]]);
  if (paramSig === sig && list.children.length) return;
  paramSig = sig;
  if (!list.children.length) {
    for (const g of paramGroups) {
      const fs = paramFields.filter((f) => f.group === g); if (!fs.length) continue;
      const d = document.createElement("details"); d.className = "pm-grupo"; d.dataset.group = g; d.open = g === paramGroups[0];
      const sm = document.createElement("summary"); sm.append(groupName(g)); const n = document.createElement("span"); n.className = "pm-n"; sm.append(n); d.append(sm);
      for (const f of fs) {
        const row = document.createElement("div"); row.className = "pm-fila"; row.dataset.key = f.key;
        const lab = document.createElement("label"); lab.title = pf(f).help; lab.append(pf(f).label + " ");
        const inp = document.createElement("input"); inp.id = "pm-" + f.key.replaceAll(".", "-");
        if (f.bool) inp.type = "checkbox";
        else { inp.type = "number"; inp.min = f.min; inp.max = f.max; inp.step = f.step; inp.inputMode = "decimal"; }
        lab.append(inp);
        const rev = document.createElement("button"); rev.type = "button"; rev.className = "icono pm-rev"; rev.textContent = "↺";
        rev.title = t("js.volver_default", { valor: formatValue(f, f.default) });
        const help = document.createElement("p"); help.className = "hint pm-ayuda"; help.textContent = pf(f).help;
        row.append(lab, rev, help); d.append(row);
        inp.addEventListener("input", () => {
          const raw = f.bool ? null : Number(inp.value.replace(",", ".")), v = f.bool ? inp.checked : clampValue(f, inp.value);
          const ok = f.bool || (inp.value.trim() !== "" && Number.isFinite(raw) && raw >= f.min && raw <= f.max);
          inp.setAttribute("aria-invalid", ok ? "false" : "true");
          if (!ok) return;              // fuera de rango o a medio escribir: no se cambia nada todavía
          setParam(f, v); paramSig = JSON.stringify([baseParams() ?? null, [...edits.params]]); paramMarks(); renderShell();
        });
        inp.addEventListener("change", () => {      // al salir del campo: lo escrito se lleva al rango y al paso
          if (!f.bool) { const v = clampValue(f, inp.value); if (v !== null) setParam(f, v); inp.removeAttribute("aria-invalid"); }
          paramSig = JSON.stringify([baseParams() ?? null, [...edits.params]]); paramMarks(); renderShell();
        });
        rev.addEventListener("click", () => { setParam(f, f.default); paramSig = JSON.stringify([baseParams() ?? null, [...edits.params]]); paramMarks(); renderShell(); });
      }
      list.append(d);
    }
    filterParams();
  }
  paramMarks();
}
function filterParams() {
  const q = $("#pm-q").value; let shown = 0;
  for (const g of $("#pm-list").querySelectorAll(".pm-grupo")) {
    let n = 0;
    for (const row of g.querySelectorAll(".pm-fila")) { const vis = matches(q, pf(paramFields.find((x) => x.key === row.dataset.key))); row.hidden = !vis; if (vis) n++; }
    g.hidden = !n; shown += n;
    if (q.trim() && n) g.open = true;
  }
  if (q.trim()) $("#pm-info").textContent = shown ? tn("js.params_coinciden", shown, { q: q.trim() }) : t("js.params_ninguno", { q: q.trim() });
  else paramMarks();
}
$("#pm-q").addEventListener("input", () => { if (paramFields) filterParams(); });
$("#pm-reset").addEventListener("click", () => {
  if (!paramFields) return;
  for (const f of paramFields) if (isModified(f, paramValue(f))) setParam(f, f.default);
  paramSig = null; renderParams(); renderShell();
});
fetch(new URL("param_fields.json", import.meta.url)).then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then((d) => {
  paramFields = d.fields; paramGroups = d.groups; paramGroupsTr = d.groups_tr ?? {}; paramSig = null; renderParams(); renderShell();
}).catch((e) => { pmInfo(t("js.params_no_lista", { detail: e.message })); });

// --- Tipo de articulación por lugar (PAR-3): lugares, tipos y medidas los lista el motor (`joint_profile`, como el panel del escritorio);
// lo elegido viaja en `params.joints` del proyecto (`edits.joints`: lugar → entrada, null = «el de siempre») ---
let jointInfo = null, jointSig = null, jointLoading = false;
const jointParams = () => { try { const p = JSON.parse(projectWithParams() ?? "null")?.params ?? null; if (p) delete p.joints; return p; } catch { return null; } };
async function loadJoints() {
  if (!$("#pm-joints").open || jointLoading) return;
  const params = jointParams(), sig = JSON.stringify([getLang(), params]);      // los valores por defecto de los campos dependen de los pasadores y la holgura
  if (jointInfo && sig === jointSig) return;
  jointLoading = true;
  if (!jointInfo) $("#pj-resumen").textContent = t("js.joints_cargando");
  try { await init(); jointInfo = await call("joint_profile", { params }); jointSig = sig; }
  catch (e) { jointInfo = null; $("#pj-resumen").textContent = t("js.joints_error", { detail: e.message }); jointLoading = false; return; }
  jointLoading = false; renderJoints();
}
function jointMarks() {          // «modificado» y resumen, sin reconstruir el formulario (no se pierde el foco al escribir)
  if (!jointInfo) return;
  const joints = jointsOf(baseParams(), edits.joints);
  for (const row of $("#pj-list").querySelectorAll(".pm-fila[data-field]")) {
    const f = jointFields.get(row.dataset.slot + "." + row.dataset.field), entry = joints[row.dataset.slot];
    const mod = !!entry && (f.kind === "bool" ? !!jointValue(entry, f) !== !!f.default : Math.abs(jointValue(entry, f) - f.default) > 1e-9);
    row.classList.toggle("mod", mod); row.querySelector(".pm-rev").disabled = !mod;
  }
  const parts = jointInfo.slots.filter((sl) => joints[sl.slot]).map((sl) => `${sl.label}: ${sl.types.find((x) => x.id === joints[sl.slot].type)?.label ?? joints[sl.slot].type}`);
  $("#pj-resumen").textContent = parts.length ? t("js.joints_resumen", { lista: parts.join(" · ") }) : t("js.joints_ninguno");
  $("#pj-n").textContent = edits.joints.size ? tn("js.cambiados", edits.joints.size) : "";
}
const jointFields = new Map();
function renderJoints() {
  const list = $("#pj-list"); if (!list) return;
  $("#pj-n").textContent = edits.joints.size ? tn("js.cambiados", edits.joints.size) : "";
  if (!jointInfo) { list.replaceChildren(); $("#pj-help").textContent = ""; return; }
  $("#pj-help").textContent = jointInfo.help;
  jointFields.clear();
  const cur = (slot) => jointsOf(baseParams(), edits.joints)[slot];
  const change = (slot, entry) => { setJointEdit(edits.joints, baseParams(), slot, entry); renderShell(); };
  const joints = jointsOf(baseParams(), edits.joints);
  list.replaceChildren(...jointInfo.slots.map((sl) => {
    const box = document.createElement("div"); box.className = "pj-lugar"; box.dataset.slot = sl.slot;
    const row = document.createElement("div"); row.className = "pm-fila";
    const lab = document.createElement("label"); lab.append(sl.label + " ");
    const sel = document.createElement("select"); sel.id = "pj-" + sl.slot;
    const entry = joints[sl.slot];
    sel.append(new Option(jointInfo.default_label, ""), ...sl.types.map((x) => new Option(x.label, x.id)));
    if (entry && !sl.types.some((x) => x.id === entry.type)) sel.append(new Option(t("js.joints_no_disponible", { id: entry.type }), entry.type));   // un tipo del proyecto que esta línea no ofrece: se ve, no se pierde
    sel.value = entry?.type ?? "";
    lab.append(sel); row.append(lab); box.append(row);
    sel.addEventListener("change", () => { change(sl.slot, jointEntryOfType(cur(sl.slot), sel.value)); renderJoints(); });
    const type = sl.types.find((x) => x.id === entry?.type);
    for (const f of type?.fields ?? []) {
      jointFields.set(sl.slot + "." + f.name, f);
      const fr = document.createElement("div"); fr.className = "pm-fila pj-campo"; fr.dataset.slot = sl.slot; fr.dataset.field = f.name;
      const fl = document.createElement("label"); fl.append(f.label + " ");
      const inp = document.createElement("input"); inp.id = `pj-${sl.slot}-${f.name}`;
      if (f.kind === "bool") { inp.type = "checkbox"; inp.checked = !!jointValue(entry, f); }
      else { inp.type = "number"; inp.min = f.lo; inp.max = f.hi; inp.step = f.step; inp.inputMode = "decimal"; inp.value = Number(jointValue(entry, f)).toFixed(f.decimals); }
      fl.append(inp);
      const rev = document.createElement("button"); rev.type = "button"; rev.className = "icono pm-rev"; rev.textContent = "↺"; rev.disabled = true;
      rev.title = t("js.volver_default", { valor: f.kind === "bool" ? (f.default ? "sí" : "no") : Number(f.default).toFixed(f.decimals) });
      fr.append(fl, rev); box.append(fr);
      inp.addEventListener("input", () => {
        const raw = f.kind === "bool" ? inp.checked : Number(inp.value.replace(",", "."));
        const ok = f.kind === "bool" || (inp.value.trim() !== "" && Number.isFinite(raw) && raw >= f.lo && raw <= f.hi);
        inp.setAttribute("aria-invalid", ok ? "false" : "true");
        if (!ok) return;              // fuera de rango o a medio escribir: no se cambia nada todavía
        change(sl.slot, jointEntryWithParam(cur(sl.slot), f, coerceJoint(f, f.kind === "bool" ? raw : inp.value))); jointMarks();
      });
      inp.addEventListener("change", () => {      // al salir del campo: lo escrito se lleva al rango y al paso
        if (f.kind !== "bool") { const v = coerceJoint(f, inp.value); if (v !== null) { change(sl.slot, jointEntryWithParam(cur(sl.slot), f, v)); inp.value = Number(v).toFixed(f.decimals); } inp.removeAttribute("aria-invalid"); }
        jointMarks();
      });
      rev.addEventListener("click", () => { change(sl.slot, jointEntryWithParam(cur(sl.slot), f, f.default)); inp.removeAttribute("aria-invalid"); if (f.kind === "bool") inp.checked = !!f.default; else inp.value = Number(f.default).toFixed(f.decimals); jointMarks(); });
    }
    return box;
  }));
  jointMarks();
}
$("#pm-joints").addEventListener("toggle", () => { loadJoints(); });
let jointTimer = null;      // al cambiar un parámetro común (pasador, holgura…) los valores por defecto de los campos pueden cambiar
for (const ev of ["input", "click"]) $("#pm-list").addEventListener(ev, () => { clearTimeout(jointTimer); jointTimer = setTimeout(loadJoints, 400); });

// --- Deshacer / rehacer (G3): historial de lo elegido en el visor (planos, coronilla, frente, siluetas, recortes) ---
const HISTORY_MAX = 100;
const hist = { stack: [], i: -1 };
function snapEdits() { return JSON.stringify({ symPts: edits.symPts, crown_z: edits.crown_z, front: edits.front, limbs: [...edits.limbs], cuts: [...edits.cuts], headPts: edits.headPts,
  waistPts: edits.waistPts, polys: [...edits.polys], trims: edits.trims, params: [...edits.params], joints: [...edits.joints], jointPts: [...edits.jointPts], crosses: [...edits.crosses], pins: [...edits.pins], refHeight: edits.refHeight, autoTol: edits.autoTol }); }
const EDIT_KEYS = ["symPts", "crown_z", "front", "limbs", "cuts", "headPts", "waistPts", "polys", "trims", "params", "joints", "jointPts", "crosses", "pins", "refHeight", "autoTol"];
const editLabel = (k) => ({ symPts: t("js.edit_symPts"), crown_z: t("js.edit_crown_z"), front: t("js.edit_front"), limbs: t("js.edit_limbs"), cuts: t("js.edit_cuts"), headPts: t("js.edit_headPts"),
  waistPts: t("js.edit_waistPts"), polys: t("js.edit_polys"), trims: t("js.edit_trims"), params: t("js.edit_params"), joints: t("js.edit_joints"), jointPts: t("js.edit_jointPts"), crosses: t("js.edit_crosses"), pins: t("js.edit_pins"), refHeight: t("js.edit_refHeight"), autoTol: t("js.edit_autoTol") })[k];
function describeEdit(prev, next) {
  const a = JSON.parse(prev), b = JSON.parse(next), same = (k) => JSON.stringify(a[k]) === JSON.stringify(b[k]);
  const k = EDIT_KEYS.find((x) => !same(x));
  if (k === "limbs") { const names = new Set([...a.limbs, ...b.limbs].map(([n]) => n)); const n = [...names].find((x) => JSON.stringify(a.limbs.find(([m]) => m === x)) !== JSON.stringify(b.limbs.find(([m]) => m === x))); return t("js.edit_limb_n", { n }); }
  if (k === "pins") { const pa = a.pins ?? [], pb = b.pins ?? [], n = [...new Set([...pa, ...pb].map(([m]) => m))].find((x) => JSON.stringify(pa.find(([m]) => m === x)) !== JSON.stringify(pb.find(([m]) => m === x))); return n?.startsWith("#") ? t("js.edit_pin_lugar", { n: pinWho(n) }) : t("js.edit_pin_n", { n }); }
  if (k === "params") {
    const A = new Map(a.params), B = new Map(b.params), keys = [...new Set([...A.keys(), ...B.keys()])].filter((x) => A.get(x) !== B.get(x));
    const f = keys.length === 1 && paramFields?.find((x) => x.key === keys[0]);
    return f ? t("js.edit_param_uno", { label: pf(f).label }) : t("js.edit_params_n", { n: keys.length });
  }
  return (k && editLabel(k)) ?? t("js.edit_cambio");
}
function resetHistory() { hist.stack = [{ s: snapEdits(), label: "inicio" }]; hist.i = 0; }
function rebaseline() { if (hist.stack.length) hist.stack[hist.i].s = snapEdits(); }      // cambios que hizo la propia página (p. ej. descartar una silueta vencida)
function recordEdits() {
  if (running || !hist.stack.length) return;
  const s = snapEdits(), cur = hist.stack[hist.i];
  if (s === cur.s) return;
  hist.stack.splice(hist.i + 1);
  hist.stack.push({ s, label: describeEdit(cur.s, s) });
  if (hist.stack.length > HISTORY_MAX) hist.stack.shift();
  hist.i = hist.stack.length - 1;
  renderShell();
}
const editorOpen = () => !$("#sil-editor").hidden || !$("#rc-editor").hidden || !$("#pin-editor").hidden;      // los editores 2D tienen su propio deshacer
// Dibuja en el visor los planos que hay en `edits` (y borra los de `oldNames`: miembros que ya no están).
// Plano de un miembro «desde la simetría»: el de simetría corrido el «Corte a» (necesita los puntos de la simetría y la escala `k` del marco).
function drawSymLimb(name) {
  const l = edits.limbs.get(name);
  if (!viewer || !l?.sym || !edits.symPts) return;
  try { viewer.showPlane(symLimbPlane(planeFromPoints(...edits.symPts, name), edits.cuts.get(name) ?? DEFAULT_CUT_MM[l.kind], lastFrame?.k ?? null), 0xf5a83f, name); } catch { /* simetría colineal: no se dibuja */ }
}
const JOINT_COLOR = 0xc77dff, jointKey = (limb) => "joint:" + limb;
let drawnJoints = new Set();       // claves de los planos de rodilla/codo que están dibujados
function drawEditPlanes(oldNames = []) {
  if (!viewer) return;
  viewer.cancelPicking(); viewer.clearMarkers();
  for (const k of new Set(["sim", "headPts", "waistPts", ...oldNames, ...edits.limbs.keys(), ...drawnJoints])) viewer.showPlane(null, 0, k);
  drawnJoints = new Set();
  for (const [limb, { pts }] of edits.jointPts) { try { viewer.showPlane(planeFromPoints(...pts, limb), JOINT_COLOR, jointKey(limb)); drawnJoints.add(jointKey(limb)); } catch { /* ya no define un plano */ } }
  const draw = (pts, label, color, key) => { try { viewer.showPlane(planeFromPoints(...pts, label), color, key); } catch { /* puntos que ya no definen un plano: no se dibuja */ } };
  if (edits.symPts) draw(edits.symPts, "simetría", 0x3fa9f5, "sim");
  for (const [name, { pts, sym }] of edits.limbs) { if (sym) drawSymLimb(name); else draw(pts, name, 0xf5a83f, name); }
  if (edits.headPts) draw(edits.headPts, "cuello", 0x6fb7ff, "headPts");
  if (edits.waistPts) draw(edits.waistPts, "cintura", 0x7bd88f, "waistPts");
  renderPlaneList();
}
function applyEdits(d, oldNames) {
  Object.assign(edits, { symPts: d.symPts, crown_z: d.crown_z, front: d.front, headPts: d.headPts, waistPts: d.waistPts, limbs: new Map(d.limbs), cuts: new Map(d.cuts ?? []), polys: new Map(d.polys), trims: d.trims, params: new Map(d.params ?? []), joints: new Map(d.joints ?? []), jointPts: new Map(d.jointPts ?? []), crosses: new Map(d.crosses ?? []), pins: new Map(d.pins ?? []), refHeight: d.refHeight ?? null, autoTol: d.autoTol ?? null });
  drawEditPlanes(oldNames);
  const base = (() => { try { return JSON.parse(projText ?? "{}"); } catch { return {}; } })();
  $("#front").value = edits.front ?? base.front ?? "+Y";
  applyHalf(); fillSilLimbs(); renderTrims(); renderParams(); renderJoints(); renderShell();
}
// Vuelve a empezar (STL nuevo, proyecto abierto o nuevo): borra lo elegido y el historial.
function resetEdits() {
  const old = [...edits.limbs.keys()];
  applyEdits({ symPts: null, crown_z: null, front: null, headPts: null, waistPts: null, limbs: [], cuts: [], polys: [], trims: [], params: [], joints: [], jointPts: [], crosses: [], pins: [], refHeight: null, autoTol: null }, old);
  resetHistory(); savedSnap = snapEdits(); renderShell();
}
function stepHistory(dir) {
  if (running || editorOpen()) return;
  recordEdits();                                       // lo último que se eligió y todavía no se anotó
  const to = hist.i + dir;
  if (to < 0 || to >= hist.stack.length) return;
  const old = [...edits.limbs.keys()];
  hist.i = to;
  applyEdits(JSON.parse(hist.stack[to].s), old);
  $("#pickinfo").textContent = dir < 0 ? t("js.deshecho", { label: hist.stack[to + 1].label }) : t("js.rehecho", { label: hist.stack[to].label });
}
$("#undo").addEventListener("click", () => stepHistory(-1));
$("#redo").addEventListener("click", () => stepHistory(+1));
document.addEventListener("keydown", (ev) => {
  if (!(ev.ctrlKey || ev.metaKey) || ev.altKey) return;
  const k = ev.key.toLowerCase();
  if (k !== "z" && k !== "y") return;
  if (ev.target.closest?.("input:not([type=checkbox]):not([type=range]):not([type=color]), textarea, select, [contenteditable]")) return;   // ahí Ctrl+Z es del campo
  ev.preventDefault();
  stepHistory(k === "y" || ev.shiftKey ? +1 : -1);
});
// «Quitar punto» y «Cancelar»: los usan las teclas y los botones de la barra contextual (VIS-4).
function undoPickPoint() {
  const r = viewer?.undoPick(); if (!r) return;
  $("#pickinfo").textContent = r.quedan ? t("js.punto_quitado_quedan", { quedan: r.quedan, de: r.de }) : tn("js.punto_quitado_marca", r.de);
}
function cancelPickMode() {
  if (!viewer?.isPicking()) return;
  viewer.cancelPicking(); viewer.clearMarkers();
  $("#pickinfo").textContent = t("js.seleccion_cancelada");
}
// Teclas del visor (VIS-5): Retroceso/Supr quita el último punto marcado, Esc cancela la selección; Alt+→ va al siguiente paso pendiente.
document.addEventListener("keydown", (ev) => {
  if (ev.ctrlKey || ev.metaKey) return;
  if (ev.target.closest?.("input:not([type=checkbox]):not([type=range]):not([type=color]), textarea, select, [contenteditable]")) return;
  if (ev.altKey && ev.key === "ArrowRight") { ev.preventDefault(); goNextPending(); return; }
  if (ev.altKey || !viewer?.isPicking()) return;
  if (ev.key === "Backspace" || ev.key === "Delete") { ev.preventDefault(); undoPickPoint(); }
  else if (ev.key === "Escape") { ev.preventDefault(); cancelPickMode(); }
});
setInterval(recordEdits, 250);
resetHistory();

// --- Idioma (HDR-7): selector en la barra; los textos fijos de la página los pone web/i18n.js (data-i18n) y lo que arma este código se rehace al cambiar ---
$("#lang").addEventListener("change", (e) => setLang(e.target.value));
window.addEventListener("afm-lang", () => {
  $("#lang").value = getLang();
  $("#pm-list").replaceChildren(); paramSig = null;       // etiquetas, ayudas y grupos de los parámetros
  jointInfo = null; jointSig = null; renderJoints(); loadJoints();       // los textos de los tipos de articulación vienen del motor, en su idioma
  send("set_lang", { lang: getLang() }).catch(() => {});       // el motor habla el mismo idioma (un worker nuevo lo recibe en `init`)
  renderProjNote(); renderLogToggle(); renderHalf(); renderPlaneList(); fillSilWhich();
  sync();      // lo que escribe el código y se rehace solo: pistas de «Generar», archivos citados, perfiles, parámetros, catálogo, riel, deshacer…
});
initI18n();
// Si los textos llegan después del primer dibujo (conexión lenta o equipo ocupado), lo que el código ya escribió quedaba con la clave: se rehace al estar listos.
whenReady().then(() => { $("#pm-list").replaceChildren(); paramSig = null; renderJoints(); loadJoints(); renderProjNote(); renderLogToggle(); renderHalf(); renderPlaneList(); fillSilWhich(); sync(); });

// --- Cambios sin guardar (HDR-5, VIS-9): título con el nombre del proyecto y «*», aviso al cerrar la pestaña y confirmación antes de descartar ---
// Lo que se puede perder es lo elegido en la página (planos, siluetas, recortes, parámetros, altura): lo que ya estaba en el proyecto abierto no.
function isDirty() { return savedSnap !== null && snapEdits() !== savedSnap; }
function renderTitle() {
  if (!isReady()) return;         // el título (y el idioma) llegan con web/i18n.js; el evento «afm-lang» vuelve a llamar acá
  const name = projName ?? (stlFileName ? stlFileName.replace(/\.stl$/i, "") : null);
  const title = `${isDirty() ? "*" : ""}${name ? name + " — " : ""}${t("app.title")}`;
  if (document.title !== title) document.title = title;
}
function confirmDiscard(what) {
  recordEdits();
  if (!isDirty()) return true;
  return window.confirm(t("js.cambios_sin_guardar", { what }));
}
window.addEventListener("beforeunload", (ev) => { if (isDirty()) { ev.preventDefault(); ev.returnValue = ""; } });

// --- Guardar proyecto (G3): el proyecto abierto más lo elegido en el visor, en el formato del programa de escritorio ---
let projName = null, stlFileName = null;
let projNoteFixed = false;      // false = el párrafo todavía tiene el texto inicial («Sin proyecto…»): ése sí se vuelve a traducir al cambiar de idioma
const projNote = (txt) => { projNoteFixed = true; $("#projinfo").textContent = txt; };
function renderProjNote() { if (!projNoteFixed) $("#projinfo").textContent = t("js.sin_proyecto"); }
$("#save-proj").addEventListener("click", () => run(async () => {
  const merged = JSON.stringify(JSON.parse(await projectWithPicks()), null, 2);
  const name = (stlFileName ? stlFileName.replace(/\.stl$/i, "") : "figura") + ".proyecto";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([merged], { type: "application/json" })), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  savedSnap = snapEdits(); renderShell();
  log(t("js.proyecto_guardado", { name }));
}));
async function newProject() {
  projText = await call("new_project"); projName = null;
  projNote(t("js.proyecto_nuevo_nota"));
  resetEdits(); fillSilLimbs(); sync();
}
goStep(STEPS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "figura");
applyBusy();   // estado inicial de todos los botones (y de los de perfiles, que dependen de sync())

// --- Pose (preview_pose): el slider mueve la cadera de la figura ya generada; las colisiones se miden al soltar ---
let poseViewer = null, poseBusy = false, poseNext = null;
async function requestPose(angle, collisions) {
  if (poseBusy) { poseNext = [angle, collisions]; return; }     // si el motor está ocupado, solo cuenta el último valor
  poseBusy = true;
  try {
    const r = await call("preview_pose", { angle, collisions });
    const bad = Object.keys(r.colisiones);
    poseViewer.showPieces(r.piezas, bad);
    $("#angle-out").textContent = `${r.angulo.toFixed(0)}°`;
    if (collisions) $("#poseinfo").textContent = bad.length ? t("js.pose_choque", { angulo: r.angulo.toFixed(0), lista: bad.map((n) => `${n} (${r.colisiones[n]} mm³)`).join(", ") }) : t("js.pose_sin_choque", { angulo: r.angulo.toFixed(0) });
  } catch (e) { $("#poseinfo").textContent = t("js.pose_no_muestra", { detail: e.message }); }
  finally { poseBusy = false; if (poseNext) { const n = poseNext; poseNext = null; requestPose(...n); } }
}
async function showPose() {
  try {
    if (!poseViewer) {
      const { createViewer } = await import("./viewer.js");
      $("#pose").hidden = false;
      poseViewer = createViewer($("#pose-canvas"));
      $("#angle").addEventListener("input", (e) => requestPose(+e.target.value, false));
      $("#angle").addEventListener("change", (e) => requestPose(+e.target.value, true));
      document.querySelectorAll("[data-pview]").forEach((b) => b.addEventListener("click", () => poseViewer.setView(b.dataset.pview)));
    }
    await requestPose(+$("#angle").value, true);
  } catch (e) { log(t("js.pose_no_abre", { detail: e.message })); }
}

// Qué hizo (o por qué no pudo hacer) la corrección automática de tolerancias de cadera (`auto_fix_text` del escritorio).
function autoFixText(fix) {
  if (!fix) return "";
  const n = (x) => (+x).toFixed(2);
  if (fix.resuelto) {
    const a = fix.antes, b = fix.despues ?? fix.pin;
    return t("js.tol_corregidas", { v0: n(a.shaft_len), v1: n(b.shaft_len), c0: n(a.head_d), c1: n(b.head_d), sep: n(fix.separacion_despues ?? 0) });
  }
  return fix.motivo === "propio" ? t("js.tol_propio")
    : t("js.tol_imposible");
}
function showResult(r, { pose = true } = {}) {
  const url = URL.createObjectURL(new Blob([r.zip], { type: "application/zip" }));
  $("#download").href = url;
  $("#download").textContent = t("js.descargar_zip", { n: r.archivos.length, mb: (r.zip.byteLength / 1048576).toFixed(1) });
  $("#result").hidden = false;
  const v = r.informe.validacion ?? {};
  $("#reph").hidden = $("#report").hidden = false;
  $("#report").textContent = (v.ok ? t("js.validacion_ok") : t("js.validacion_mal")) + autoFixText(r.informe.auto_fix) + JSON.stringify(v, null, 2);
  if (pose) { goStep("generar"); showPose(); }        // la pose se calcula sobre la figura del STL cargado: el armado desde catálogo no la tiene
}

// «Cancelar»: una generación puede durar varios minutos y el motor (Python en WebAssembly) no se puede interrumpir desde adentro;
// se termina el worker (libera también su memoria), se rechaza lo pendiente y se crea uno nuevo. La próxima acción vuelve a
// iniciar el motor (los paquetes quedan en la caché del navegador) y a cargarle el STL y los adjuntos.
function cancelRun() {
  if (!running) return;
  const err = new Error("cancelado"); err.cancelled = true;
  worker.terminate();
  const hanging = [...pending.values()]; pending.clear();
  worker = spawnWorker();
  workerFatal = null; ready = null; stlStale = true;
  for (const r of refFiles.values()) r.sent = false;
  for (const f of catFiles.values()) f.sent = false;
  $("#bar").hidden = true; $("#stage").textContent = ""; $("#workererror").hidden = true;
  for (const p of hanging) p.reject(err);
}
$("#cancel").addEventListener("click", cancelRun);

// Calibración del motor para el log de las generaciones: cuánto tardan hoy una cuenta fija con numpy y un bucle de Python, y cuánta
// memoria WASM lleva el motor. Una generación lenta con la calibración lenta es la máquina (otro programa, ahorro de energía,
// herramientas del navegador abiertas); lenta con la calibración normal es el código. Referencia: Node con Pyodide en un contenedor.
async function logBench(cuando) {
  try {
    const b = await call("bench");
    log(t("js.calibracion", { cuando: t(cuando), np: b.numpy_ms, py: b.python_ms, ref: t("js.bench_ref"), mb: b.heap_mb ?? "?", hilos: navigator.hardwareConcurrency ?? "?" }));
  } catch (e) { if (e.cancelled) throw e; }          // un fallo de la calibración no debe tumbar la generación
}

async function run(fn) {
  if (running) return;                 // defensa: no se superponen acciones (ver `busy`)
  busy(true); $("#result").hidden = true; $("#log").textContent = "";
  try {
    const t0 = performance.now(); await init();
    log(t("js.motor_cargado", { s: ((performance.now() - t0) / 1000).toFixed(1) }));
    runT0 = performance.now();      // las etapas se miden desde aquí; «Listo en» sigue incluyendo la carga de Pyodide
    await fn(); log(t("js.listo_en", { s: ((performance.now() - t0) / 1000).toFixed(1) }));
  }
  catch (e) { log(e.cancelled ? t("js.cancelado") : t("js.error", { detail: e.message })); }
  finally { runT0 = null; busy(false); sync(); }
}

$("#pb-tipo").addEventListener("change", () => { $("#pb-boq-l").hidden = $("#pb-tipo").value !== "clic"; });
$("#pb-gen").addEventListener("click", () => run(async () => {
  const tipo = $("#pb-tipo").value, opts = { tipo };
  if (tipo === "clic") opts.boquilla = Math.min(1.2, Math.max(0.2, +$("#pb-boq").value || 0.4));
  const r = await call("make_test_coupons", { opts });
  if ($("#pb-dl").href.startsWith("blob:")) URL.revokeObjectURL($("#pb-dl").href);
  $("#pb-dl").href = URL.createObjectURL(new Blob([r.zip], { type: "application/zip" }));
  $("#pb-dl").textContent = t("js.descargar_probetas", { n: r.archivos.length, kb: (r.zip.byteLength / 1024).toFixed(0) });
  $("#pb-res").hidden = $("#pb-txt").hidden = false;
  $("#pb-txt").textContent = r.informe.texto;
}));

$("#demo").addEventListener("click", () => run(async () => {
  await logBench("js.antes");
  const r = await call("demo");
  await logBench("js.despues");
  showResult(r);
}));

$("#stl").addEventListener("change", async (ev) => {
  const f = ev.target.files[0]; if (!f) return;
  if (running) { log(t("js.otra_accion_stl")); ev.target.value = ""; return; }
  if (f.size > MAX_STL_BYTES) {    // mismo límite que el motor (webapi.MAX_STL_BYTES): se avisa antes de leer el archivo a memoria
    log(t("js.stl_pesa", { mb: (f.size / 1048576).toFixed(0), max: MAX_STL_BYTES / 1048576 }));
    ev.target.value = ""; return;
  }
  if (!confirmDiscard(t("js.abrir_otro_stl"))) { ev.target.value = ""; return; }
  await openStl(new Uint8Array(await f.arrayBuffer()), f.name);
});
// Lo que sigue a tener los bytes de un STL (elegido en el selector o recuperado de la sesión anterior): visor, motor y proyecto nuevo si no había.
async function openStl(bytes, name) {
  stlBytes = bytes; $("#stlinfo").textContent = ""; stlFileName = name;
  await showInViewer(stlBytes);
  resetEdits();              // los puntos elegidos eran de la figura anterior
  await run(async () => {
    const info = stlInfo = await call("load_stl", { bytes: stlBytes.slice() });   // copia: la original queda disponible en la página
    stlStale = false;          // el motor (nuevo, si hubo «Cancelar») ya tiene este STL
    for (const a of info.avisos ?? []) log(t("js.aviso", { texto: a }));
    // Muchos STL vienen en otras unidades (p. ej. ~1,1 de alto): no son mm, el motor los escala a 100 mm pies→coronilla.
    $("#stlinfo").textContent = describeStl(info);
    $("#decimate").hidden = !info.pesado;     // STL pesado: se ofrece reducirlo antes de generar
    if (!projText) await newProject();        // como en el escritorio: el STL solo alcanza para empezar
  });
}
// --- Autoguardado y recuperar la sesión (HDR-9, solo web): cada 30 s y al ocultar la pestaña se guarda en el navegador lo que se perdería (proyecto,
// lo elegido en el visor y el STL, web/sesion.js). Al volver a abrir la página se ofrece recuperarlo. Sin cambios pendientes no hay nada guardado. ---
const AUTOSAVE_MS = 30000;
let autoKey = null, autoStl = null, autoBusy = false, recovering = false;
async function autosave() {
  if (autoBusy || running || recovering) return;
  recordEdits();
  autoBusy = true;
  try {
    if (!isDirty()) { if (autoKey !== null) { await borrarSesion(); autoKey = null; autoStl = null; } return; }
    const edits_ = snapEdits(), key = JSON.stringify([projText, projName, stlFileName, edits_]);
    if (key === autoKey) return;
    const writeStl = stlBytes && autoStl !== stlBytes ? { name: stlFileName, bytes: stlBytes } : null;
    if (await guardarSesion({ projText, projName, stlFileName, edits: edits_, conStl: !!stlBytes }, writeStl)) { autoKey = key; if (stlBytes) autoStl = stlBytes; }
  } finally { autoBusy = false; }
}
setInterval(autosave, AUTOSAVE_MS);
document.addEventListener("visibilitychange", () => { if (document.hidden) autosave(); });
window.addEventListener("pagehide", autosave);
let recoverable = null;
function showRecover(on) { const el = $("#recover"); if (el.hidden === !on) return; el.hidden = !on; }
// «123 triángulos, 98.0 mm de alto, estanca»: lo que se sabe del STL cargado (o reducido).
function describeStl(info) {
  const h = info.alto_mm, alto = (h < 20 || h > 500) ? t("js.stl_unidades", { h: h.toPrecision(3) }) : t("js.stl_alto", { h: h.toFixed(1) });
  return t("js.stl_resumen", { n: info.triangulos, reducido: info.reducido ? t("js.stl_reducido", { antes: info.triangulos_antes }) : "", alto, estanca: info.estanca ? t("js.estanca") : t("js.no_estanca") });
}
async function offerRecovery() {
  await whenReady();
  const s = await leerSesion();
  if (!s || isDirty() || projText) return;          // si ya se abrió algo (p. ej. Firefox restauró archivos), no se pisa
  recoverable = s;
  $("#recover-txt").textContent = t("js.sesion_anterior", { name: s.projName ?? s.stlFileName ?? t("js.sin_nombre"), cuando: hace(s.t) });
  showRecover(true);
}
$("#recover-no").addEventListener("click", async () => { recoverable = null; showRecover(false); await borrarSesion(); });
$("#recover-yes").addEventListener("click", async () => {
  const s = recoverable; if (!s || running) return;
  recoverable = null; showRecover(false); recovering = true;
  try {
    projText = s.projText; projName = s.projName;
    if (s.stl) await openStl(s.stl.bytes, s.stl.name);
    else { stlFileName = s.stlFileName; resetEdits(); fillSilLimbs(); sync(); }
    applyEdits(JSON.parse(s.edits), [...edits.limbs.keys()]);       // lo elegido vuelve; el punto de partida «limpio» queda como estaba: sigue habiendo cambios sin guardar
    projNote(t("js.sesion_recuperada", { cuando: hace(s.t) }));
    log(t("js.sesion_recuperada_log", { name: s.projName ?? s.stlFileName ?? t("js.sin_nombre") }));
  } finally { recovering = false; }
});
$("#decimate").addEventListener("click", () => run(async () => {
  const { info, stl } = await call("decimate_stl", { target: 10000 });
  for (const a of info.avisos ?? []) log(t("js.aviso", { texto: a }));
  stlInfo = info;
  if (stl) { stlBytes = stl; showInViewer(stlBytes); }
  $("#stlinfo").textContent = describeStl(info);
  $("#decimate").hidden = true;
}));
async function loadProjectFile(f) {
  if (!confirmDiscard(t("js.abrir_otro_proyecto"))) { $("#proj").value = ""; return; }
  projText = await f.text(); projName = f.name;
  try { JSON.parse(projText); projNote(t("js.proyecto_nota", { name: f.name })); } catch { projText = null; projNote(t("js.proyecto_invalido", { name: f.name })); log(t("js.proyecto_json_invalido")); }
  resetEdits(); fillSilLimbs(); sync();      // abrir un proyecto es empezar de él: lo elegido antes en el visor ya no aplica
}
$("#refsel").addEventListener("change", async (ev) => {
  for (const f of ev.target.files) {
    if (f.size > MAX_STL_BYTES) { log(t("js.adjunto_pesa", { name: f.name, mb: (f.size / 1048576).toFixed(0), max: MAX_STL_BYTES / 1048576 })); continue; }
    refFiles.set(baseName(f.name), { bytes: new Uint8Array(await f.arrayBuffer()), sent: false });
  }
  ev.target.value = ""; sync();
});
// Los adjuntos viajan al motor justo antes de generar (así elegirlos no obliga a cargar Pyodide ni bloquea la página).
async function sendRefs() {
  for (const [name, r] of refFiles) if (!r.sent) { await call("add_file", { name, bytes: r.bytes.slice() }); r.sent = true; }
}
$("#proj").addEventListener("change", (ev) => { const f = ev.target.files[0]; if (f) loadProjectFile(f); });
// Al recargar la página (p. ej. tras actualizar la versión) Firefox restaura los NOMBRES de los archivos elegidos en los
// <input type=file> sin disparar `change`: el nombre se ve pero la página no tiene el contenido y «Generar» quedaba
// deshabilitado sin motivo aparente. Se toman esos archivos restaurados (el proyecto es un dato; el STL, una acción normal).
function restoreFiles() {
  const pf = $("#proj").files?.[0];
  if (pf && !projText) loadProjectFile(pf);
  if ($("#stl").files?.[0] && !stlBytes && !running) $("#stl").dispatchEvent(new Event("change"));
}
window.addEventListener("pageshow", restoreFiles);
if (document.readyState === "complete") restoreFiles(); else window.addEventListener("load", restoreFiles);
$("#build").addEventListener("click", () => run(async () => {
  await sendRefs();
  await logBench("js.antes");
  const r = await call("build", { project: await projectWithPicks(), name: "figura", ...exportOpts() });
  await logBench("js.despues");
  for (const a of r.avisos ?? []) log(t("js.aviso", { texto: a }));
  showResult(r);
  builtKey = fingerprint();      // lo que se pidió en esta generación: si después cambia, la figura queda «desactualizada»
}));

// --- Armar desde un catálogo (fase F): la carpeta se lee en la página y viaja al motor justo antes de armar ---
const catInfo = (t) => { $("#cat-info").textContent = t; };
function renderCatRoles() {
  const box = $("#cat-roles"); box.textContent = "";
  const r = cat?.recetas[+$("#cat-recipe").value];
  $("#cat-colors").hidden = !r || !cat.roles.length;
  if (!r) return;
  const base = baseColors(cat.roles, r.receta);
  for (const role of cat.roles) {
    const input = Object.assign(document.createElement("input"), { type: "color", value: base[role.id].toLowerCase() });
    input.dataset.role = role.id; input.dataset.base = base[role.id];
    const label = document.createElement("label"); label.append(`${role.nombre} `, input); box.append(label);
  }
}
$("#cat-recipe").addEventListener("change", renderCatRoles);
$("#cat-reset").addEventListener("click", renderCatRoles);
$("#cat-dir").addEventListener("change", async (ev) => {
  const list = [...ev.target.files]; ev.target.value = "";
  if (!list.length) return;
  if (running) { catInfo(t("js.otra_accion_carpeta")); return; }
  catFiles.clear(); cat = null; $("#cat-opts").hidden = true; sync();
  const relOf = (f) => f.webkitRelativePath || f.name;
  const wanted = list.filter((f) => wantedFile(relOf(f)));
  const big = wanted.filter((f) => f.size > MAX_FILE_BYTES);
  for (const f of big) log(t("js.archivo_grande", { path: relOf(f), mb: (f.size / 1048576).toFixed(0), max: MAX_FILE_BYTES / 1048576 }));
  const keep = wanted.filter((f) => f.size <= MAX_FILE_BYTES);
  const total = keep.reduce((a, f) => a + f.size, 0);
  if (total > MAX_CATALOG_BYTES) { catInfo(t("js.carpeta_pesa", { mb: (total / 1048576).toFixed(0), max: MAX_CATALOG_BYTES / 1048576 })); return; }
  catInfo(t("js.leyendo", { n: keep.length, mb: (total / 1048576).toFixed(1) }));
  const bytes = new Map();
  try { for (const f of keep) bytes.set(relOf(f), new Uint8Array(await f.arrayBuffer())); }
  catch (e) { catInfo(e.message); return; }
  await adoptCatalog(bytes);
});
// Un catálogo ya leído (de una carpeta o de GitHub): ruta relativa → bytes. Lo describe, llena la lista de figuras y deja todo listo para armar.
async function adoptCatalog(bytes, sent = false) {
  catFiles.clear(); cat = null;
  try {
    for (const [p, b] of bytes) catFiles.set(p, { bytes: b, sent });
    const td = new TextDecoder();
    cat = await describeCatalog([...catFiles.keys()], async (p) => td.decode(catFiles.get(p).bytes));
  } catch (e) { catFiles.clear(); cat = null; catInfo(e.message); sync(); return; }
  for (const a of cat.avisos) log(t("js.aviso", { texto: a }));
  $("#cat-recipe").replaceChildren(...cat.recetas.map((r, i) => new Option(`${r.personaje} (${r.archivo})`, String(i))));
  const mb = ([...catFiles.values()].reduce((a, f) => a + f.bytes.length, 0) / 1048576).toFixed(1);
  const lineaAltura = cat.linea.altura_mm ? t("js.linea_altura", { mm: cat.linea.altura_mm }) : "";
  catInfo(cat.recetas.length
    ? t("js.linea_con_figuras", { name: cat.linea.nombre, altura: lineaAltura, figuras: cat.recetas.length, colores: cat.roles.length, archivos: catFiles.size, mb })
    : t("js.linea_sin_figuras", { name: cat.linea.nombre, altura: lineaAltura }));
  $("#cat-opts").hidden = !cat.recetas.length;
  renderCatRoles(); sync();
}
// F3: el catálogo publicado en GitHub (repositorio público): se lista con la API y los archivos se bajan de raw.githubusercontent.com.
$("#cat-gh-load").addEventListener("click", async () => {
  if (running) { catInfo(t("js.otra_accion_reintentar")); return; }
  catFiles.clear(); cat = null; $("#cat-opts").hidden = true; catBusy = true; sync();
  try {
    const spec = parseRepo($("#cat-gh").value);
    catInfo(t("js.consultando", { repo: `${spec.owner}/${spec.repo}` }));
    const listing = await listCatalog(spec);
    for (const f of listing.omitidos) log(t("js.archivo_grande", { path: f.path, mb: (f.size / 1048576).toFixed(0), max: MAX_FILE_BYTES / 1048576 }));
    if (!listing.files.some((f) => f.path === "linea.json" || f.path.endsWith("/linea.json"))) throw new Error(t("js.sin_linea_json", { repo: `${spec.owner}/${spec.repo}`, ref: listing.ref }));
    const mb = listing.files.reduce((a, f) => a + f.size, 0) / 1048576;
    log(t("js.github_lista", { n: listing.files.length, mb: mb.toFixed(1), repo: `${spec.owner}/${spec.repo}`, ref: listing.ref }));
    const bytes = await downloadCatalog(spec, listing, { onProgress: (d, total) => catInfo(t("js.bajando", { d, total })) });
    await adoptCatalog(bytes);
  } catch (e) { catInfo(e.message); log(t("js.error", { detail: e.message })); }
  finally { catBusy = false; sync(); }
});
async function sendCatalog() {
  const todo = [...catFiles].filter(([, f]) => !f.sent);
  for (const b of batches(todo.map(([n, f]) => [n, f.bytes]))) {
    await call("add_catalog", { files: Object.fromEntries(b) });         // el worker recibe una copia: la de la página queda para reenviar tras «Cancelar»
    for (const [n] of b) catFiles.get(n).sent = true;
  }
}
$("#cat-build").addEventListener("click", () => run(async () => {
  const rec = cat.recetas[+$("#cat-recipe").value];
  const chosen = Object.fromEntries([...document.querySelectorAll("#cat-roles input")].map((i) => [i.dataset.role, i.value]));
  const color_overrides = colorChanges(baseColors(cat.roles, rec.receta), chosen);
  const bambu = bambuOptions($("#cat-bambu").checked, $("#cat-bambu-n").value, $("#cat-bambu-pct").value);
  await sendCatalog();
  await logBench("js.antes");
  const r = await call("armar", { receta: rec.receta, name: rec.personaje, color_overrides, bambu, ...exportOpts() });
  await logBench("js.despues");
  for (const a of r.avisos ?? []) log(t("js.aviso", { texto: a }));
  showResult(r, { pose: false });
}));

// --- Catalogar la figura cortada (CAT-2/CAT-3): crear la línea, elegir los lugares y guardar las piezas con el código del escritorio ---
let cnOpts = null;
function cnProblem() { return catalogProblem({ hasStl: !!stlBytes, hasProject: !!projText, hasCatalog: !!cat, running }); }
function renderCatalogar() {
  const problem = cnProblem();
  $("#cn-open").disabled = !!problem;
  $("#cn-hint").textContent = problem ? `(${problem})` : "";
  $("#cn-create").disabled = running || !!cat;
  $("#cn-go").disabled = running;
  $("#cn-zip").disabled = running;
}
// Los archivos que el motor creó (línea nueva, piezas) se traen a la página: así sobreviven a «Cancelar» y se pueden bajar.
async function pullCatalogChanges() {
  for (const rel of await call("catalog_changed")) catFiles.set(rel, { bytes: new Uint8Array(await call("catalog_read", { rel })), sent: true });
}
$("#cn-create").addEventListener("click", () => run(async () => {
  const nombre = $("#cn-name").value.trim(), alto = +$("#cn-h").value;
  if (!nombre) throw new Error(t("js.linea_nombre"));
  if (!(alto > 0)) throw new Error(t("js.linea_altura_mayor"));
  if (cat) throw new Error(t("js.ya_hay_catalogo"));
  await call("new_catalog", { nombre, altura_mm: alto });
  await pullCatalogChanges();
  await adoptCatalog(new Map([...catFiles].map(([p, f]) => [p, f.bytes])), true);
  $("#cn-result").hidden = true;
}));
$("#cn-open").addEventListener("click", () => run(async () => {
  await sendCatalog(); await sendRefs();
  log(t("js.revisando_piezas"));
  const opts = cnOpts = await call("catalog_add_options", { project: await projectWithPicks(), name: figureName(stlFileName) });
  $("#cn-prefix").textContent = t("js.cn_prefijo", { prefijo: opts.prefijo });
  const box = $("#cn-places"); box.textContent = "";
  const on = new Set(defaultPlaces(opts));
  for (const r of opts.lugares.filter((x) => LUGARES.includes(x.lugar))) {
    const input = Object.assign(document.createElement("input"), { type: "checkbox", checked: on.has(r.lugar), disabled: !r.disponible });
    input.dataset.lugar = r.lugar; input.addEventListener("change", syncNewVersion);
    const label = document.createElement("label"); label.append(input, " " + placeLabel(r)); box.append(label, document.createElement("br"));
  }
  $("#cn-note").textContent = (opts.cabeza_reemplazo ? t("js.cn_cabeza_reemplazo", { name: opts.cabeza_reemplazo }) : "")
    + t("js.cn_solo_cabeza");
  $("#cn-opts").hidden = false; $("#cn-result").hidden = true; syncNewVersion();
}));
const cnSelected = () => [...document.querySelectorAll("#cn-places input:checked")].map((i) => i.dataset.lugar);
function syncNewVersion() { if (cnOpts && needsNewVersion(cnOpts, cnSelected())) $("#cn-newv").checked = true; }
$("#cn-go").addEventListener("click", () => run(async () => {
  const places = cnSelected();
  if (!places.length) throw new Error(t("js.cn_marca_una"));
  await sendCatalog(); await sendRefs();
  const res = await call("catalog_add", { project: await projectWithPicks(), name: figureName(stlFileName), places, new_version: $("#cn-newv").checked });
  await pullCatalogChanges();
  const s = summarize(res);
  for (const a of s.avisos) log(t("js.aviso", { texto: a }));
  const ul = $("#cn-list"); ul.textContent = "";
  for (const p of s.piezas) ul.append(Object.assign(document.createElement("li"), { textContent: p }));
  $("#cn-done").textContent = t("js.cn_hecho", { n: s.piezas.length, linea: res.catalogo.linea.nombre, total: res.catalogo.piezas.length });
  $("#cn-opts").hidden = true; $("#cn-result").hidden = false;
}));
$("#cn-zip").addEventListener("click", () => run(async () => {
  await sendCatalog();
  const { zip, nombre } = await call("catalog_zip");
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([zip], { type: "application/zip" })), download: `${nombre}.zip` });
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}));

// Lo elegido en el visor está en coordenadas del STL crudo; los planos del proyecto, en el marco de la figura
// normalizada (escala, pies en z=0, centrada). El motor da la transformación (frame) y el miembro por defecto (new_limb).
async function projectWithPicks() {
  let text = await projectWithPicksCore();
  if (edits.params.size && paramFields) text = JSON.stringify(withParams(JSON.parse(text), edits.params, paramFields), null, 2);
  if (edits.joints.size) text = JSON.stringify(withJoints(JSON.parse(text), edits.joints), null, 2);
  if (edits.autoTol != null) {         // «Corregir tolerancias automáticamente»: viaja (y se guarda) en `params.auto_fix_tolerances`, como en el escritorio
    const d = JSON.parse(text);
    d.params = { ...(d.params ?? {}) };
    if (edits.autoTol) d.params.auto_fix_tolerances = true; else delete d.params.auto_fix_tolerances;
    text = JSON.stringify(d, null, 2);
  }
  return text;
}
async function projectWithPicksCore() {
  let base = JSON.parse(projText);
  // «Altura de la figura»: la geometría del proyecto (planos, siluetas, recortes) se reescala como en el escritorio; lo elegido en el visor
  // viaja crudo y se convierte con la altura nueva más abajo.
  const h0 = base.params?.ref_height ?? 100, rescaled = edits.refHeight != null && Math.abs(edits.refHeight - h0) > 1e-9;
  if (rescaled) base = JSON.parse(await call("scale_project", { project: projText, ref_height: edits.refHeight }));
  const picked = edits.symPts || edits.limbs.size || edits.cuts.size || edits.jointPts.size || edits.crosses.size || edits.pins.size || edits.headPts || edits.waistPts || edits.polys.size || edits.trims.length;
  if (!picked && edits.crown_z == null && !edits.front) return rescaled ? JSON.stringify(base, null, 2) : projText;
  if (stlInfo && stlInfo.z_arriba === false) throw new Error(t("js.stl_sin_z"));
  const crown = edits.crown_z ?? base.crown_z ?? null;
  const fr = lastFrame = await call("frame", { crown_z: crown, ref_height: base.params?.ref_height ?? 100 });
  const front = edits.front ?? base.front ?? "+Y", out = { crown_z: crown };
  if (edits.front) out.front = edits.front;
  if (edits.symPts) out.symmetry = planeFromPoints(...toFigure(edits.symPts, fr, front), "simetría");
  const limbs = (base.limbs ?? []).filter((l) => !edits.limbs.has(l.name));
  for (const [name, { kind, pts, sym }] of edits.limbs) limbs.push(sym ? await call("new_limb_sym", { name, kind, offset: edits.cuts.get(name) ?? null }) : await call("new_limb", { name, kind, points: toFigure(pts, fr, front) }));
  const merged = JSON.parse(mergeProject(base, out));
  if (edits.limbs.size) merged.limbs = limbs;
  // Rodilla / codo elegidos en el visor (PLA-8): el motor arma la articulación de cada miembro con el plano de 3 puntos; reemplaza la que tuviera el miembro.
  for (const [limb, { pts }] of edits.jointPts) {
    if (!merged.limbs?.some((l) => l.name === limb)) { edits.jointPts.delete(limb); log(t("js.joint_descartada", { limb })); continue; }      // el miembro ya no existe
    merged.joints = (merged.joints ?? []).filter((j) => j.limb !== limb);
    const j = await call("new_joint", { project: JSON.stringify(merged), limb, points: toFigure(pts, fr, front) });
    merged.joints.push(j);
  }
  // «Corte a (mm)» de los miembros que se cortan a una distancia del plano de simetría: se pisa el del proyecto y el pasador vuelve a la posición automática (la cara de contacto se movió).
  for (const [name, mm] of edits.cuts) { const l = merged.limbs?.find((x) => x.name === name); if (l) { l.cut_offset = mm; l.pin_center = null; } }
  // Siluetas corregidas en el editor 2D (en el marco de la figura): solo valen mientras no cambien la coronilla, el frente,
  // la simetría ni la altura de referencia, que mueven ese marco; si cambiaron, se descartan con un aviso.
  for (const [name, { key, polygon }] of [...edits.polys]) {
    if (key !== frameKey(base)) { edits.polys.delete(name); log(t("js.silueta_descartada", { name })); continue; }
    const l = merged.limbs.find((x) => x.name === name);
    if (l) { l.polygon = polygon; l.auto = false; }
  }
  // 2.ª y 3.ª silueta (MIE-7): las arma el motor con las mismas funciones del escritorio (`set_limb_cross` / `set_limb_cross2`) sobre el plano en que se dibujaron.
  for (const [k, c] of [...edits.crosses]) {
    if (c.key !== frameKey(base)) { edits.crosses.delete(k); log(t("js.silueta_descartada", { name: silLabel(c.name, c.which) })); continue; }
    const i = (merged.limbs ?? []).findIndex((x) => x.name === c.name);
    if (i < 0) { edits.crosses.delete(k); continue; }
    merged.limbs[i] = await call("apply_limb_cut", { project: JSON.stringify(merged), name: c.name, which: c.which, polygon: c.polygon, plane: c.plane });
  }
  // Pasador elegido sobre la cara de contacto (MIE-9): el punto 3D ya viene en el marco del proyecto (el del plano de la cara); null = el automático.
  for (const [name, { key, point }] of [...edits.pins]) {
    if (name.startsWith("#")) continue;                                 // cuello y cintura: más abajo, cuando ya está el plano nuevo
    if (key !== frameKey(base)) { edits.pins.delete(name); log(t("js.pin_descartado", { name })); continue; }
    const l = merged.limbs?.find((x) => x.name === name);
    if (l) l.pin_center = point; else edits.pins.delete(name);
  }
  // Recortes manuales (también en el marco de la figura): se suman a los que ya trae el proyecto y caducan igual.
  for (const tm of [...edits.trims]) {
    if (tm.key !== frameKey(base)) { edits.trims.splice(edits.trims.indexOf(tm), 1); log(t("js.recorte_descartado_marco", { label: tm.label })); }
  }
  if (edits.trims.length) merged.trims = [...(merged.trims ?? []), ...edits.trims.map(({ trim }) => trim)];
  renderTrims();
  fillSilLimbs();          // quita la marca «(corregida)» de las siluetas descartadas
  // Cuello y cintura: se conserva lo que ya tenía el proyecto (pasador, cabeza de reemplazo…) y solo cambia el plano.
  if (edits.headPts) { const h = await call("new_head", { points: toFigure(edits.headPts, fr, front) }); merged.head = { ...(base.head ?? h), plane: h.plane, pin_center: null }; }
  if (edits.waistPts) { const w = await call("new_waist", { points: toFigure(edits.waistPts, fr, front) }); merged.waist = { ...(base.waist ?? w), plane: w.plane, pin_center: null }; }
  for (const [name, { key, point, sig }] of [...edits.pins]) {          // pasador del cuello / de la cintura (MIE-9, PLA-11): caduca si cambió el plano o el marco
    if (!name.startsWith("#")) continue;
    const spec = name === "#cuello" ? merged.head : merged.waist;
    if (key !== frameKey(base) || !spec || sig !== JSON.stringify(spec.plane)) { edits.pins.delete(name); log(t("js.pin_descartado", { name: pinWho(name) })); continue; }
    spec.pin_center = point;
  }
  return JSON.stringify(merged);
}

// --- Visor (M2): se carga solo al abrir un STL, para que un fallo de three.js no impida la demo ---
let stlInfo = null;
let viewer = null, modeBar = null, lastFrame = null, rawZMax = null;   // lastFrame = {k, offset} del último `frame` pedido al motor; rawZMax = cota más alta del STL crudo
async function showInViewer(bytes) {
  try {
    if (!viewer) {
      const { createViewer } = await import("./viewer.js");
      $("#vista").hidden = false;
      viewer = createViewer($("#canvas"), {
        onPick: (p, i, n) => { $("#pickinfo").textContent = t("js.punto_n", { i, n, xyz: p.map((x) => x.toFixed(2)).join(", ") }); },
        onPickChange: (st) => modeBar?.render(st),
      });
      // Barra contextual sobre el visor (VIS-4): qué se está marcando, «Quitar punto», «Cancelar» y la ayuda del modo.
      const { createModeBar } = await import("./modebar.js");
      modeBar = createModeBar($(".viewer-wrap"), { onUndo: undoPickPoint, onCancel: cancelPickMode });
      // Cubo de vista y «Encuadrar» sobre el visor, como el escritorio.
      const { createViewCube } = await import("./viewcube.js");
      const cube = createViewCube($(".viewer-wrap"), { onView: (v) => viewer.setView(v), onFit: () => viewer.fit() });
      viewer.onCamera(() => cube.update(viewer.cameraBasis()));
    }
    $("#siluetas").hidden = false; fillSilLimbs();
    const info = viewer.loadStl(bytes); rawZMax = info.max[2]; lastFrame = null;
    $("#pickinfo").textContent = t("js.visor_triangulos", { n: info.triangles });
  } catch (e) { log(t("js.visor_no_abre", { detail: e.message })); }
}
document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => viewer?.setView(b.dataset.view)));
$("#pick-sym").addEventListener("click", () => {
  if (!viewer) return;
  $("#pickinfo").textContent = t("js.sim_3clics");
  viewer.startPicking(3, (pts) => {
    try { viewer.showPlane(planeFromPoints(...pts, "simetría"), 0x3fa9f5, "sim"); edits.symPts = pts; applyHalf(); renderPlaneList(); $("#pickinfo").textContent = t("js.sim_definido"); }
    catch (e) { $("#pickinfo").textContent = e.message; }
  }, "sym");
});
// «Simetría automática (x = 0)» (PLA-1): el plano x = 0 del marco de la figura, que el motor ya deja centrada; sin 3 clics a mano.
$("#sym-auto").addEventListener("click", () => {
  if (!viewer || !stlBytes || !projText) { $("#pickinfo").textContent = t("js.sim_cargar"); return; }
  run(async () => {
    const base = parsedProject() ?? {}, h = edits.refHeight ?? base.params?.ref_height ?? 100, front = edits.front ?? base.front ?? "+Y";
    const fr = lastFrame = await call("frame", { crown_z: edits.crown_z ?? base.crown_z ?? null, ref_height: h });
    edits.symPts = autoSymmetryPoints(fr, h, front);
    viewer.showPlane(planeFromPoints(...edits.symPts, "simetría"), 0x3fa9f5, "sim"); applyHalf(); renderPlaneList();
    $("#pickinfo").textContent = t("js.sim_auto");
  });
});
$("#pick-crown").addEventListener("click", () => {
  if (!viewer) return;
  $("#pickinfo").textContent = t("js.coronilla_clic");
  viewer.startPicking(1, ([p]) => { edits.crown_z = p[2]; $("#pickinfo").textContent = t("js.coronilla_z", { z: p[2].toFixed(2) }); }, "crown");
});
for (const [id, kind, name] of [["pick-arm", "arm", "brazo"], ["pick-leg", "leg", "pierna"]]) {
  $("#" + id).addEventListener("click", () => {
    if (!viewer) return;
    $("#pickinfo").textContent = kind === "arm" ? t("js.brazo_3clics") : t("js.pierna_3clics");
    viewer.startPicking(3, (pts) => {
      try { viewer.showPlane(planeFromPoints(...pts, name), 0xf5a83f, name); edits.limbs.set(name, { kind, pts }); dropSils(name); fillSilLimbs(); renderPlaneList(); $("#pickinfo").textContent = t("js.plano_miembro_definido", { name }); }
      catch (e) { $("#pickinfo").textContent = e.message; }
    }, kind);
  });
}
// Rodilla y codo (PLA-8, «Plano de la rodilla / del codo» del escritorio): 3 clics sobre el miembro a la altura de la articulación. Se toma el primer miembro de ese
// tipo que todavía no tiene articulación (la del proyecto o una elegida acá); si todos tienen, se vuelve a marcar la última elegida acá.
const projectLimbs = () => { const m = new Map((parsedProject()?.limbs ?? []).map((l) => [l.name, l.kind])); for (const [n, l] of edits.limbs) m.set(n, l.kind); return m; };
const hasJoint = (limb) => edits.jointPts.has(limb) || (parsedProject()?.joints ?? []).some((j) => j.limb === limb);
function jointTarget(limbKind) {
  const names = [...projectLimbs()].filter(([, k]) => k === limbKind).map(([n]) => n);
  return names.find((n) => !hasJoint(n)) ?? names.findLast?.((n) => edits.jointPts.has(n)) ?? null;
}
for (const [id, kind, limbKind] of [["pick-knee", "knee", "leg"], ["pick-elbow", "elbow", "arm"]]) {
  $(`#${id}`).addEventListener("click", () => {
    if (!viewer) return;
    const limb = jointTarget(limbKind);
    if (!limb) { $("#pickinfo").textContent = t("js.joint_sin_miembro", { que: t(kind === "knee" ? "js.joint_una_pierna" : "js.joint_un_brazo") }); return; }
    $("#pickinfo").textContent = t(kind === "knee" ? "js.rodilla_3clics" : "js.codo_3clics", { limb });
    viewer.startPicking(3, (pts) => {
      try {
        const key = jointKey(limb);
        viewer.showPlane(planeFromPoints(...pts, limb), JOINT_COLOR, key); drawnJoints.add(key);
        edits.jointPts.set(limb, { kind, pts }); renderPlaneList(); renderShell();
        $("#pickinfo").textContent = t(kind === "knee" ? "js.joint_definida_rodilla" : "js.joint_definida_codo", { limb });
      } catch (e) { $("#pickinfo").textContent = e.message; }
    }, kind);
  });
}
for (const [id, key, label, hintKey, doneKey, color] of [
  ["pick-head", "headPts", "cuello", "js.cuello_3clics", "js.cuello_definido", 0x6fb7ff],
  ["pick-waist", "waistPts", "cintura", "js.cintura_3clics", "js.cintura_definido", 0x7bd88f]]) {
  $("#" + id).addEventListener("click", () => {
    if (!viewer) return;
    $("#pickinfo").textContent = t(hintKey);
    viewer.startPicking(3, (pts) => {
      try { viewer.showPlane(planeFromPoints(...pts, label), color, key); edits[key] = pts; jointPinGone(key); renderPlaneList(); $("#pickinfo").textContent = t(doneKey); }
      catch (e) { $("#pickinfo").textContent = e.message; }
    }, key === "headPts" ? "head" : "waist");
  });
}

// «Plano de brazo / pierna desde la simetría» (PLA-4): el plano se toma del de simetría y el corte queda a un desplazamiento (7 mm la pierna, 12 mm el brazo)
// que se afina con «Corte a»; la silueta se dibuja después, como con 3 clics. El motor lo arma al generar (`new_limb_sym`).
const hasSymmetry = () => !!(edits.symPts || parsedProject()?.symmetry);
for (const [id, kind, name] of [["pick-arm-sym", "arm", "brazo"], ["pick-leg-sym", "leg", "pierna"]]) {
  $("#" + id).addEventListener("click", () => {
    if (!viewer) return;
    if (!hasSymmetry()) { $("#pickinfo").textContent = t("js.primero_simetria"); return; }
    viewer.cancelPicking(); viewer.clearMarkers();
    edits.limbs.set(name, { kind, sym: true }); edits.cuts.delete(name); dropSils(name);
    drawSymLimb(name); fillSilLimbs(); renderPlaneList();
    $("#pickinfo").textContent = t("js.plano_desde_simetria", { name, mm: DEFAULT_CUT_MM[kind] });
  });
}
// «Corte a (mm del plano de simetría)» (PLA-12): para los miembros cuyo plano es el de simetría, los de la página y los que ya trae el proyecto.
function cutLimbs() {
  const out = new Map();
  for (const l of parsedProject()?.limbs ?? []) if (l.plane && planeOnSymmetry(l.plane) && !(edits.limbs.has(l.name) && !edits.limbs.get(l.name).sym)) out.set(l.name, cutOffsetOf(l));
  for (const [name, l] of edits.limbs) { if (l.sym) out.set(name, DEFAULT_CUT_MM[l.kind]); else out.delete(name); }
  for (const [name] of out) if (edits.cuts.has(name)) out.set(name, edits.cuts.get(name));
  return out;
}
function renderCutBox() {
  const sel = $("#cut-limb"), keep = sel.value, m = cutLimbs();
  $("#cut-box").hidden = !m.size;
  sel.replaceChildren(...[...m.keys()].map((n) => new Option(n, n)));
  sel.value = m.has(keep) ? keep : ([...m.keys()][0] ?? "");
  const num = $("#cut-mm");
  if (document.activeElement !== num) num.value = m.has(sel.value) ? String(+m.get(sel.value).toFixed(2)) : "";
}
$("#cut-limb").addEventListener("change", () => { $("#cut-mm").value = ""; renderCutBox(); });
$("#cut-set").addEventListener("click", () => {
  const name = $("#cut-limb").value, mm = Number($("#cut-mm").value.replace(",", "."));
  if (!name) return;
  if (!Number.isFinite(mm) || mm < CUT_RANGE_MM[0] || mm > CUT_RANGE_MM[1]) { $("#pickinfo").textContent = t("js.corte_rango", { lo: CUT_RANGE_MM[0], hi: CUT_RANGE_MM[1] }); return; }
  edits.cuts.set(name, mm); edits.pins.delete(name);          // la cara de contacto se movió: el pasador vuelve al automático
  const redraw = async () => { if (viewer && edits.limbs.get(name)?.sym) { if (!lastFrame && stlBytes) { try { await getFrame(); } catch { /* sin escala: se dibuja sobre el plano de simetría */ } } drawSymLimb(name); } };
  redraw().finally(() => { renderCutBox(); renderShell(); });
  $("#pickinfo").textContent = t("js.corte_a", { name, mm: +mm.toFixed(2) });
});
async function getFrame() {
  const base = parsedProject() ?? {};
  return (lastFrame = await call("frame", { crown_z: edits.crown_z ?? base.crown_z ?? null, ref_height: edits.refHeight ?? base.params?.ref_height ?? 100 }));
}

// Cuello y cintura paralelos al piso (PLA-7): una altura en mm o un clic sobre la figura; el plano horizontal sale del marco que calcula el motor.
const FLOOR = { head: { key: "headPts", id: "fl-head", label: "cuello", color: 0x6fb7ff, mode: "floor_head" }, waist: { key: "waistPts", id: "fl-waist", label: "cintura", color: 0x7bd88f, mode: "floor_waist" } };
const floorHeight = () => edits.refHeight ?? baseHeight();
async function setFloorPlane(place, mm) {
  const f = FLOOR[place], fr = await getFrame(), range = floorRange(fr, rawZMax), name = t(place === "head" ? "js.lista_cuello" : "js.lista_cintura");
  if (!(mm >= range[0] && mm <= range[1])) { $("#pickinfo").textContent = t("js.suelo_rango", { lo: range[0].toFixed(1), hi: range[1].toFixed(1) }); return false; }
  const pts = floorPlanePoints(fr, mm, edits.front ?? parsedProject()?.front ?? "+Y");
  edits[f.key] = pts; jointPinGone(f.key); viewer.showPlane(planeFromPoints(...pts, f.label), f.color, f.key); renderPlaneList();
  $("#pickinfo").textContent = t("js.suelo_definido", { name, mm: +mm.toFixed(2) });
  return true;
}
function floorReady() {
  if (viewer && stlBytes && projText) return true;
  $("#pickinfo").textContent = t("js.sim_cargar"); return false;
}
for (const place of Object.keys(FLOOR)) {
  const f = FLOOR[place];
  $("#" + f.id + "-set").addEventListener("click", () => {
    if (!floorReady()) return;
    run(async () => {
      const raw = $("#" + f.id).value.trim().replace(",", ".");
      const range = floorRange(await getFrame(), rawZMax);
      await setFloorPlane(place, raw === "" ? floorDefault(place, floorHeight(), range) : Number(raw));
    });
  });
  $("#" + f.id + "-pick").addEventListener("click", () => {
    if (!floorReady()) return;
    run(async () => {
      const fr = await getFrame();
      viewer.startPicking(1, ([p]) => { run(() => setFloorPlane(place, floorHeightOf(fr, p[2]))); }, f.mode);
    });
  });
}
function renderFloorInputs() {
  if (!viewer || rawZMax == null) return;
  for (const place of Object.keys(FLOOR)) $("#" + FLOOR[place].id).placeholder = String(+(floorDefault(place, floorHeight(), [0.5, 1e9])).toFixed(1));
}

// --- Lista de planos elegidos (PLA-22, VIS-10): un ojo para verlo u ocultarlo, un tachito para quitarlo y «Mostrar todos los planos» ---
// Solo aparecen los planos que se eligieron en esta página (`edits`); los que ya traía el proyecto están en el marco de la figura y el visor no los dibuja.
// Un plano nuevo (o quitado) del cuello o de la cintura deja sin efecto el pasador que se había elegido sobre el anterior.
function jointPinGone(key) { edits.pins.delete(key === "headPts" ? "#cuello" : "#cintura"); fillSilLimbs(); }
function planeEntries() {
  const list = [];
  if (edits.symPts) list.push({ key: "sim", label: t("js.lista_simetria"), color: "#3fa9f5", remove() { edits.symPts = null; applyHalf(); } });
  for (const name of edits.limbs.keys()) list.push({ key: name, label: name, color: "#f5a83f", remove() { edits.limbs.delete(name); edits.cuts.delete(name); dropSils(name); fillSilLimbs(); } });
  if (edits.headPts) list.push({ key: "headPts", label: t("js.lista_cuello"), color: "#6fb7ff", remove() { edits.headPts = null; jointPinGone("headPts"); } });
  if (edits.waistPts) list.push({ key: "waistPts", label: t("js.lista_cintura"), color: "#7bd88f", remove() { edits.waistPts = null; jointPinGone("waistPts"); } });
  for (const [limb, { kind }] of edits.jointPts) list.push({ key: jointKey(limb), label: t(kind === "knee" ? "js.lista_rodilla" : "js.lista_codo", { limb }), color: "#c77dff", remove() { edits.jointPts.delete(limb); drawnJoints.delete(jointKey(limb)); } });
  return list;
}
function renderPlaneList() {
  const ul = $("#pl-list"), items = viewer ? planeEntries() : [];
  $("#pl-empty").hidden = items.length > 0; $("#pl-all-wrap").hidden = !items.length;
  ul.replaceChildren(...items.map((e) => {
    const li = document.createElement("li"), lab = document.createElement("label"), eye = document.createElement("input"), sw = document.createElement("span"), name = document.createElement("span"), del = document.createElement("button");
    eye.type = "checkbox"; eye.className = "pl-eye"; eye.checked = viewer.isPlaneVisible(e.key); eye.setAttribute("aria-label", t("js.plano_ver", { name: e.label }));
    eye.addEventListener("change", () => { viewer.setPlaneVisible(e.key, eye.checked); renderPlaneList(); });
    sw.className = "pl-sw"; sw.style.background = e.color; name.textContent = e.label;
    lab.append(eye, sw, name);
    del.type = "button"; del.className = "pl-del"; del.textContent = "🗑"; del.title = t("js.plano_quitar", { name: e.label }); del.setAttribute("aria-label", del.title);
    del.addEventListener("click", () => {
      if (running || editorOpen()) { $("#pickinfo").textContent = t("js.plano_no_quitar"); return; }
      viewer.cancelPicking(); viewer.clearMarkers(); e.remove(); viewer.showPlane(null, 0, e.key); renderPlaneList(); renderShell();
      $("#pickinfo").textContent = t("js.plano_quitado", { name: e.label });
    });
    li.append(lab, del);
    return li;
  }));
  $("#pl-all").checked = items.every((e) => viewer.isPlaneVisible(e.key));
  renderCutBox(); renderFloorInputs();
}
$("#pl-all").addEventListener("change", (e) => { if (!viewer) return; for (const it of planeEntries()) viewer.setPlaneVisible(it.key, e.target.checked); renderPlaneList(); });

// --- Editor de siluetas 2D (M3): el polígono de cada miembro se ve y se corrige sobre la figura proyectada en su plano ---
const frameKey = (base) => JSON.stringify([edits.crown_z ?? base.crown_z ?? null, edits.front ?? base.front ?? null, edits.symPts ?? base.symmetry ?? null, edits.refHeight ?? base.params?.ref_height ?? 100]);
let silEditor = null, silCur = null;       // silCur = { name, plane, key }: miembro abierto en el editor
const silInfo = (t) => { $("#sil-info").textContent = t; };
function limbNames() {
  const names = new Set(edits.limbs.keys());
  try { for (const l of JSON.parse(projText ?? "{}").limbs ?? []) names.add(l.name); } catch { /* proyecto inválido: se avisa al generar */ }
  return [...names];
}
// Siluetas del miembro (MIE-7): 1 = principal (el plano del miembro), 2 = la de frente, 3 = la de arriba; un color por cada una, como el escritorio.
const SIL_COLORS = { 1: "#ffcc33", 2: "#33d9ff", 3: "#9966ff" };
const silLabel = (name, which) => (which === 1 ? name : `${name}, ${t("js.sil_n_corta", { n: which })}`);
const crossKey = (name, which) => `${name}#${which}`;
function dropSils(name) { edits.pins.delete(name); edits.polys.delete(name); for (const [k, c] of [...edits.crosses]) if (c.name === name) edits.crosses.delete(k); }
function fillSilWhich() {
  const sel = $("#sil-which"), keep = sel.value || "1", name = $("#sil-limb").value;
  sel.replaceChildren(...[1, 2, 3].map((w) => new Option([t("js.sil_opcion_1"), t("js.sil_opcion_2"), t("js.sil_opcion_3")][w - 1] + ((w === 1 ? edits.polys.has(name) : edits.crosses.has(crossKey(name, w))) ? t("js.corregida") : ""), String(w))));
  sel.value = keep;
}
function fillSilLimbs() {
  fillTrimSelects(); renderCutBox();
  const sel = $("#sil-limb"), keep = sel.value, names = limbNames();
  sel.replaceChildren(...names.map((n) => new Option(n + (edits.polys.has(n) ? t("js.corregida") : ""), n)));
  sel.value = names.includes(keep) ? keep : (names[0] ?? "");
  fillSilWhich(); fillPinLimbs();
}
$("#sil-limb").addEventListener("change", fillSilWhich);
$("#sil-open").addEventListener("click", () => {
  if (!stlBytes || !projText) { silInfo(t("js.sil_cargar")); return; }
  const name = $("#sil-limb").value, which = Number($("#sil-which").value) || 1, shown = silLabel(name, which);
  if (!name) { silInfo(t("js.sil_sin_miembros")); return; }
  run(async () => {
    const project = await projectWithPicks();
    const d = await call("limb_editor", { project, name, propose: true, which });
    const { createPolygonEditor } = await import("./polygon-editor.js");
    silEditor ??= createPolygonEditor($("#sil-canvas"), { onChange: (poly) => { const bad = poly.length >= 3 ? silEditor.validate() : null; silInfo(bad ?? t("js.vertices", { n: poly.length })); } });
    silCur = { name, which, shown, plane: { origin: d.origin, u: d.u, v: d.v }, planeDef: { origin: d.origin, normal: d.normal, name: d.plane_name }, key: frameKey(JSON.parse(projText)), proposal: d.propuesta, bg: d.silueta };
    const edited = which === 1 ? edits.polys.has(name) : edits.crosses.has(crossKey(name, which));
    silEditor.setColor(SIL_COLORS[which]);
    silEditor.load({ silueta: d.silueta, polygon: d.polygon.length ? d.polygon : (d.propuesta ?? []) });
    $("#sil-editor").hidden = false;
    silInfo(d.aviso ? t("js.sil_no_propone", { name: shown, detail: d.aviso }) : edited ? t("js.sil_corregida", { name: shown }) : d.polygon.length ? t("js.sil_del_proyecto", { name: shown }) : t("js.sil_propuesta", { name: shown }));
  });
});
$("#sil-propose").addEventListener("click", () => {
  if (!silCur) return;
  if (silCur.proposal) { silEditor.setPolygon(silCur.proposal); silInfo(t("js.sil_restaurada")); }
  else silInfo(t("js.sil_sin_propuesta"));
});
$("#sil-outline").addEventListener("click", async () => {
  if (!silCur) return;
  const { outlineBase } = await import("./polygon-editor.js");
  const ring = outlineBase(silCur.bg);
  if (!ring) { silInfo(t("js.sil_sin_contorno")); return; }
  silEditor.setPolygon(ring); silInfo(t("js.sil_contorno"));
});
$("#sil-clear").addEventListener("click", () => silEditor?.clear());
$("#sil-undo").addEventListener("click", () => silEditor?.undo());
$("#sil-fit").addEventListener("click", () => silEditor?.fit());
$("#sil-save").addEventListener("click", async () => {
  if (!silCur) return;
  const bad = silEditor.validate();
  if (bad) { silInfo(bad); return; }
  const { uvToWorld } = await import("./polygon-editor.js");
  const polygon = uvToWorld(silCur.plane, silEditor.getPolygon());
  if (silCur.which === 1) edits.polys.set(silCur.name, { key: silCur.key, polygon });
  else edits.crosses.set(crossKey(silCur.name, silCur.which), { name: silCur.name, which: silCur.which, key: silCur.key, polygon, plane: silCur.planeDef });
  $("#sil-editor").hidden = true; $("#sil-limb").value = silCur.name; fillSilLimbs(); $("#sil-which").value = String(silCur.which);
  silInfo(t("js.sil_guardada", { name: silCur.shown, n: polygon.length }));
  silCur = null;
});
$("#sil-discard").addEventListener("click", () => { $("#sil-editor").hidden = true; silCur = null; silInfo(t("js.cambios_descartados")); });
// --- Pasador del hombro / la cadera (MIE-9): se coloca sobre la cara de contacto del miembro, vista de frente ---
let pinEditor = null, pinCur = null, pinSeq = 0;
const pinInfo = (s) => { $("#pin-info").textContent = s; };
const pinLabel = (n) => (n === "#cuello" ? t("js.pin_lugar_cuello") : n === "#cintura" ? t("js.pin_lugar_cintura") : n);
const pinWho = (n) => (n.startsWith("#") ? pinLabel(n).toLowerCase() : n);                 // en las frases: «Pasador de cuello (cabeza)…»
function fillPinLimbs() {
  const sel = $("#pin-limb"), keep = sel.value, proj = projText ? JSON.parse(projText) : {};
  const names = [...limbNames(), ...(edits.headPts || proj.head ? ["#cuello"] : []), ...(edits.waistPts || proj.waist ? ["#cintura"] : [])];     // «#»: el pasador del cuello o de la cintura (una recta)
  sel.replaceChildren(...names.map((n) => new Option(pinLabel(n) + (edits.pins.has(n) ? t("js.pin_marca") : ""), n)));
  sel.value = names.includes(keep) ? keep : (names[0] ?? "");
}
// En el cuello y la cintura la posición se dice como en el escritorio: «N mm adelante / atrás de la automática».
function pinPosLine() {
  const { d, center } = pinCur;
  if (!d.line) return null;
  const off = offsetOnLine(d.line, center, d.default);
  return Math.abs(off) < 0.05 ? t("js.pin_pos_igual") : t("js.pin_pos_off", { off: Math.abs(off).toFixed(1), v: off > 0 ? t("js.pin_adelante") : t("js.pin_atras") });
}
// Frase de estado de la posición actual (las mismas del escritorio: `Controller._pin_status`).
function pinStatus() {
  const { d, center, shaft } = pinCur, f = pinFit(d.face, center, shaft, d.min_wall), n = (x) => +x.toFixed(1), pos = pinCur.auto ? t("js.pin_pos_auto") : pinPosLine() ?? t("js.pin_pos_elegida");
  if (!f.inside) return t("js.pin_fuera", { pos, shaft: +shaft.toFixed(2), widest: n(d.widest.d) });
  if (f.margin < 0) return t("js.pin_sobresale", { pos, shaft: +shaft.toFixed(2), v: n(-f.margin), here: n(f.maxShaft) });
  if (f.margin < d.min_wall) return t("js.pin_justo", { pos, m: n(f.margin), min: +d.min_wall.toFixed(2) });
  return t("js.pin_entra", { pos, m: n(f.margin) });
}
async function pinRefresh(prefix = "", suffix = "") {            // estado y, si no entra, la oferta de achicarlo (el motor calcula `propose_smaller_pin` solo con la cara)
  if (!pinCur) return;
  pinSimOld();
  const seq = ++pinSeq, { d, center, shaft, head } = pinCur;
  let text = prefix + pinStatus() + suffix;
  const f0 = pinFit(d.face, center, shaft, d.min_wall);
  const btn = $("#pin-shrink"); btn.hidden = true; pinCur.proposal = null;
  if (!d.line && pinFit(d.face, center, shaft, d.min_wall).level === "no") {         // «achicar» busca un círculo en toda la cara: no vale para una recta
    try {
      const r = await call("pin_fix", { face: d.face, uv: center, shaft_d: shaft, head_d: head, min_wall: d.min_wall, lo_shaft: d.lo_shaft, lo_head: d.lo_head });
      if (seq !== pinSeq || !pinCur) return;
      if (r.proposal) {
        pinCur.proposal = r.proposal;
        btn.textContent = Math.abs(r.proposal.shaft_d - shaft) < 1e-9 ? t("js.pin_mover", { mm: +r.proposal.moved_mm.toFixed(1) }) : t("js.pin_achicar", { shaft: r.proposal.shaft_d, head: r.proposal.head_d });
        btn.hidden = false;
      } else if (r.reason === "bajo_minimo") text += " " + t("js.pin_bajo_minimo", { lo: d.lo_shaft });
    } catch { /* es solo una ayuda: nunca debe romper el clic */ }
  }
  if (seq === pinSeq && pinCur?.d.aim && f0.inside) {            // la mira del catálogo (`Controller._aim_note`): cuántas piezas lo aceptan en este punto
    try {
      const r = await pinAim("read", center);
      if (seq === pinSeq && pinCur && r.lectura?.contador) text += " " + t("js.pin_catalogo", { c: r.lectura.contador });
    } catch (e) { text += " " + t("js.pin_mira_falla", { detail: e.message }); }
  }
  if (seq === pinSeq) pinInfo(text);
}
// Llama a la mira del motor; si el pasador se achicó sin guardar, mide con ese (el catálogo se compara con sus medidas).
function pinAim(op, uv = null) {
  const sized = pinCur.shaft !== pinCur.d.pin.shaft_d || pinCur.head !== pinCur.d.pin.head_d;
  return call("pin_aim", { op, uv, shaft_d: sized ? pinCur.shaft : null, head_d: sized ? pinCur.head : null, pre: pinCur.d.keys.shaft_d.split(".")[0] });
}
async function pinSnap() {
  if (!pinCur) return;
  if (!pinCur.d.aim) { pinInfo(t("js.pin_iman_sin_catalogo")); return; }
  let r;
  try { r = await pinAim("snap", pinCur.center); } catch (e) { pinInfo(t("js.pin_mira_falla", { detail: e.message })); return; }
  if (!pinCur) return;
  if (!r.lectura) { pinInfo(t("js.pin_iman_nada")); return; }
  pinCur.center = r.lectura.uv; pinCur.auto = false; pinEditor.setCenter(pinCur.center);
  pinRefresh(t("js.pin_iman"));
}
async function pinHeat() {
  if (!pinCur) return;
  if (!pinCur.d.aim) { pinInfo(t("js.pin_calor_sin_catalogo")); return; }
  pinCur.heatOn = !pinCur.heatOn; $("#pin-heat").setAttribute("aria-pressed", String(pinCur.heatOn));
  if (!pinCur.heatOn) { pinEditor.setHeat(null); pinInfo(t("js.pin_calor_oculto")); return; }
  try {
    pinCur.heat ??= await pinAim("heat");                      // se barre una vez (la cara entera) y queda guardado hasta cambiar el pasador
  } catch (e) { pinCur.heatOn = false; $("#pin-heat").setAttribute("aria-pressed", "false"); pinInfo(t("js.pin_mira_falla", { detail: e.message })); return; }
  if (!pinCur?.heatOn) return;
  pinEditor.setHeat(pinCur.heat);
  pinInfo(Object.values(pinCur.heat.puntos).some((v) => v.length) ? t("js.pin_calor_visible") : t("js.pin_calor_vacio"));
}
$("#pin-snap").addEventListener("click", pinSnap);
$("#pin-heat").addEventListener("click", pinHeat);
function pinMoved(uv) {
  if (!pinCur) return;
  const { d, shaft } = pinCur;
  if (!touchesFace(pinFit(d.face, uv, shaft, d.min_wall), shaft)) { pinEditor.setCenter(pinCur.center); pinInfo(t("js.pin_no_toca")); return; }      // el vástago ni roza la cara
  pinCur.center = uv; pinCur.auto = false; pinRefresh();
}
function pinSimOld() { if (simData && !$("#pin-sim-panel").hidden) { simStale = true; $("#pin-sim-info").textContent = t("js.sim_vieja"); } }
$("#pin-open").addEventListener("click", () => {
  if (!stlBytes || !projText) { silInfo(t("js.sil_cargar")); pinInfo(t("js.sil_cargar")); return; }
  const name = $("#pin-limb").value;
  if (!name) { pinInfo(t("js.sil_sin_miembros")); return; }
  run(async () => {
    if (cat) await sendCatalog();                       // la mira del catálogo (imán y mapa de calor) mide contra el catálogo abierto, que el motor recibe una sola vez
    const project = await projectWithPicks();
    const joint = name.startsWith("#"), figure = figureName(stlFileName);
    const d = joint ? await call("joint_pin_editor", { project, lugar: name.slice(1), figure }) : await call("pin_editor", { project, name, figure });
    const spec = joint ? JSON.parse(project)[name === "#cuello" ? "head" : "waist"] : null;
    const { createPinEditor } = await import("./pin-editor.js");
    pinEditor ??= createPinEditor($("#pin-canvas"), { onMove: pinMoved, onSnap: pinSnap, onHeat: pinHeat });
    pinEditor.setHeat(null);
    pinCur = { name, d, sig: spec ? JSON.stringify(spec.plane) : null, key: frameKey(JSON.parse(projText)), center: d.center, auto: d.auto, shaft: d.pin.shaft_d, head: d.pin.head_d, proposal: null, heat: null, heatOn: false };
    $("#pin-heat").setAttribute("aria-pressed", "false");
    $("#pin-sim").hidden = joint; $("#pin-sim-panel").hidden = true; simData = null; simStale = false;       // la simulación es del giro del hombro o la cadera: el cuello y la cintura no giran
    pinEditor.load(d);
    $("#pin-editor").hidden = false; $("#pin-canvas").focus();
    pinRefresh(t("js.pin_abierto", { name: pinWho(name), area: +d.area.toFixed(1) }) + " ", d.reach != null && d.reach < 0 ? " " + t("js.pin_cruza", { v: +(-d.reach).toFixed(1) }) : "");
  });
});
// --- Simular el giro (MIE-10): el torso o la pelvis tallados por el barrido y el miembro girando alrededor del pasador, al costado ---
let simViewer = null, simData = null, simBusy = false, simNext = null;
const simText = (r) => {
  const leg = r.tipo === "leg", f = +r.flex.toFixed(0), mm3 = Math.round(r.colision_mm3);
  const head = { mec: r.mecanismo, mm3: +r.tallado_mm3.toFixed(0), pct: +r.tallado_pct.toFixed(0), lo: +r.rango[0].toFixed(0), hi: +r.rango[1].toFixed(0) };
  return (leg ? t("js.sim_leg", head) : t("js.sim_arm", head))
    + (r.margen != null ? t("js.sim_margen", { m: r.margen.toFixed(1) }) : "")
    + (r.colision_mm3 < 1 ? (leg ? t("js.sim_libre_leg", { f }) : t("js.sim_libre_arm", { f })) : (leg ? t("js.sim_choca_leg", { f, mm3 }) : t("js.sim_choca_arm", { f, mm3 })))
    + r.avisos.map((w) => "\n · " + w).join("");
};
function simShow(r) {
  const piece = r.tipo === "leg" ? "pierna" : "brazo";
  simData = { ...r, piezas: { ...simData?.piezas, ...r.piezas } };
  simViewer.showPieces(simData.piezas, r.colision_mm3 >= 1 ? [piece] : []);
  $("#pin-sim-out").textContent = `${r.flex.toFixed(0)}°`;
  $("#pin-sim-info").textContent = simText(r);
}
async function pinSimFlex(flex) {
  if (simBusy) { simNext = flex; return; }          // si el motor está ocupado, solo cuenta el último valor
  simBusy = true;
  try { simShow(await call("pivot_flex", { flex })); }
  catch (e) { $("#pin-sim-info").textContent = t("js.sim_error", { detail: e.message }); }
  finally { simBusy = false; if (simNext != null) { const n = simNext; simNext = null; pinSimFlex(n); } }
}
$("#pin-sim").addEventListener("click", () => {
  if (!pinCur || pinCur.name.startsWith("#")) return;
  const { name, d } = pinCur, k = pinCur.center, auto = pinCur.auto;
  run(async () => {
    $("#pin-sim-panel").hidden = false;
    const proj = JSON.parse(await projectWithPicks());
    const l = proj.limbs.find((x) => x.name === name);
    $("#pin-sim-info").textContent = t("js.sim_simulando", { lugar: l?.kind === "leg" ? t("js.sim_lugar_leg") : t("js.sim_lugar_arm") });
    if (l) l.pin_center = auto ? null : uvToPoint(d, k);                 // el pasador que se está colocando, guardado o no
    try {
      const r = await call("pivot_preview", { project: JSON.stringify(proj), name, figure: figureName(stlFileName) });
      const { createViewer } = await import("./viewer.js");
      simViewer ??= createViewer($("#pin-sim-canvas"));
      simData = null; simViewer.resetFit();
      simShow(r);
      const rng = $("#pin-sim-flex");
      rng.min = Math.min(...r.rango); rng.max = Math.max(...r.rango); rng.value = r.flex; rng.disabled = r.rango[0] === r.rango[1];
      simStale = false;
    } catch (e) { $("#pin-sim-info").textContent = t("js.sim_error", { detail: e.message }); }
  });
});
let simStale = false;
$("#pin-sim-flex").addEventListener("input", (e) => { if (simData && !simStale) pinSimFlex(+e.target.value); });
$("#pin-widest").addEventListener("click", () => {
  if (!pinCur) return;
  pinEditor.setCenter(pinCur.d.widest.uv); pinCur.center = pinCur.d.widest.uv; pinCur.auto = false;
  pinRefresh(t("js.pin_ancho", { d: +pinCur.d.widest.d.toFixed(1) }) + " ");
});
$("#pin-reset").addEventListener("click", () => {
  if (!pinCur) return;
  pinEditor.setCenter(pinCur.d.default); pinCur.center = pinCur.d.default; pinCur.auto = true;
  pinRefresh(t("js.pin_auto_hecho") + " ");
});
$("#pin-shrink").addEventListener("click", () => {
  const pr = pinCur?.proposal; if (!pr) return;
  const same = Math.abs(pr.shaft_d - pinCur.shaft) < 1e-9;
  pinCur.shaft = pr.shaft_d; pinCur.head = pr.head_d; pinCur.center = pr.uv; pinCur.auto = false;
  pinEditor.setPin({ shaft_d: pr.shaft_d, head_d: pr.head_d }); pinEditor.setCenter(pr.uv);
  if (!same) { pinCur.heat = null; if (pinCur.heatOn) { pinCur.heatOn = false; pinHeat(); } }          // el mapa se midió con el pasador anterior
  pinRefresh(same ? "" : t("js.pin_achicado", { shaft: pr.shaft_d, head: pr.head_d, room: +pr.room.toFixed(1) }) + " ");
});
$("#pin-fit").addEventListener("click", () => pinEditor?.fit());
$("#pin-save").addEventListener("click", () => {
  if (!pinCur) return;
  const { name, d, key, sig } = pinCur;
  if (pinCur.shaft !== d.pin.shaft_d || pinCur.head !== d.pin.head_d) {         // «achicar» cambia los parámetros del pasador (hombro o cadera), no solo este miembro
    for (const [k, v] of [[d.keys.shaft_d, pinCur.shaft], [d.keys.head_d, pinCur.head]]) { const f = paramFields?.find((x) => x.key === k); if (f) setParam(f, v); }
    paramSig = null; renderParams();
  }
  if (pinCur.auto && d.auto) edits.pins.delete(name);
  else {
    const pt = pinCur.auto ? null : uvToPoint(d, pinCur.center);
    if (pt && sig) pt[0] = 0;                                              // el pasador del cuello y de la cintura va siempre en x = 0
    edits.pins.set(name, { key, point: pt, ...(sig ? { sig } : {}) });
  }
  $("#pin-editor").hidden = true; fillPinLimbs(); $("#pin-limb").value = name;
  pinInfo(t(pinCur.auto ? "js.pin_guardado_auto" : "js.pin_guardado", { name: pinWho(name) })); pinCur = null; renderShell();
});
$("#pin-discard").addEventListener("click", () => { $("#pin-editor").hidden = true; pinCur = null; pinInfo(t("js.cambios_descartados")); });
// --- Recortes manuales (§8.8): polígono sobre un plano → extruir → restar/unir ---
let trimEditor = null, trimCur = null;
const trimInfo = (t) => { $("#rc-info").textContent = t; };
const opLabel = (op) => (op === "union" ? t("js.op_unir") : t("js.op_restar"));
function fillTrimSelects() {
  const names = limbNames(), tg = $("#rc-target"), p = $("#rc-plane"), kt = tg.value, kp = p.value;
  tg.replaceChildren(new Option("torso", "torso"), ...names.map((n) => new Option(n, n)));
  p.replaceChildren(new Option(t("js.plano_simetria"), "simetria"), ...names.map((n) => new Option(t("js.plano_de", { name: n }), n)));
  if ([...tg.options].some((o) => o.value === kt)) tg.value = kt;
  if ([...p.options].some((o) => o.value === kp)) p.value = kp;
}
function renderTrims() {
  let n = 0; try { n = (JSON.parse(projText ?? "{}").trims ?? []).length; } catch { /* inválido */ }
  const li = edits.trims.map((tm, i) => { const el = document.createElement("li"), b = document.createElement("button"); b.textContent = t("js.quitar"); b.type = "button"; b.disabled = running;
    b.addEventListener("click", () => { edits.trims.splice(i, 1); renderTrims(); }); el.append(tm.label + " ", b); return el; });
  $("#rc-list").replaceChildren(...li);
  if (n && !trimCur) trimInfo(t("js.recortes_del_proyecto", { n }));
}
$("#rc-open").addEventListener("click", () => {
  if (!stlBytes || !projText) { trimInfo(t("js.rc_cargar")); return; }
  const plane = $("#rc-plane").value;
  run(async () => {
    const project = await projectWithPicks();
    const d = await call("trim_editor", { project, plane });
    const { createPolygonEditor } = await import("./polygon-editor.js");
    trimEditor ??= createPolygonEditor($("#rc-canvas"), { onChange: (poly) => { const bad = poly.length >= 3 ? trimEditor.validate() : null; trimInfo(bad ?? t("js.vertices", { n: poly.length })); } });
    trimCur = { plane: { origin: d.origin, u: d.u, v: d.v, normal: d.normal, name: d.name }, key: frameKey(JSON.parse(projText)), target: $("#rc-target").value, planeName: plane };
    trimEditor.load({ silueta: d.silueta, polygon: [] });
    $("#rc-editor").hidden = false;
    trimInfo(t("js.rc_dibuja"));
  });
});
$("#rc-clear").addEventListener("click", () => trimEditor?.clear());
$("#rc-undo").addEventListener("click", () => trimEditor?.undo());
$("#rc-fit").addEventListener("click", () => trimEditor?.fit());
$("#rc-discard").addEventListener("click", () => { $("#rc-editor").hidden = true; trimCur = null; trimInfo(t("js.rc_descartado")); });
$("#rc-add").addEventListener("click", async () => {
  if (!trimCur) return;
  const bad = trimEditor.validate();
  if (bad) { trimInfo(bad); return; }
  const dist = +$("#rc-dist").value;
  if (!(dist >= 0.5 && dist <= 200)) { trimInfo(t("js.rc_espesor")); return; }
  const { uvToWorld } = await import("./polygon-editor.js");
  const poly = trimEditor.getPolygon(), op = $("#rc-op").value, pl = trimCur.plane;
  const label = t("js.rc_etiqueta", { target: trimCur.target, op: opLabel(op), plano: trimCur.planeName === "simetria" ? t("js.plano_simetria") : t("js.plano_de", { name: trimCur.planeName }), n: poly.length, mm: dist });
  edits.trims.push({ key: trimCur.key, label, trim: { target: trimCur.target, plane: { name: pl.name, origin: pl.origin, normal: pl.normal },
    polygon: uvToWorld(pl, poly), distance: dist, symmetric: $("#rc-sym").checked, op, shape: "polygon", note: "dibujado en la página" } });
  $("#rc-editor").hidden = true; trimCur = null; renderTrims();
  trimInfo(t("js.rc_agregado", { n: edits.trims.length }));
});
// Atenuar la mitad opuesta al plano de simetría: no → «+» → «−» → no. Solo es la vista; el motor espeja solo.
let half = null;
function applyHalf() {
  if (!viewer) return;
  if (half && !edits.symPts) { half = null; $("#pickinfo").textContent = t("js.primero_simetria"); }
  viewer.setHalf(edits.symPts ? planeFromPoints(...edits.symPts, "simetría") : null, half);
  renderHalf();
}
function renderHalf() { $("#half").textContent = t("js.atenuar", { lado: half === "+" ? t("js.lado_mas") : half === "-" ? t("js.lado_menos") : t("js.lado_no") }); }
$("#half").addEventListener("click", () => { half = half === null ? "+" : half === "+" ? "-" : null; applyHalf(); });
$("#front").addEventListener("change", (e) => { edits.front = e.target.value; });

// --- Altura de la figura (FIG-3): pies–coronilla en mm, como «Altura de la figura» del escritorio. Es una edición más (se deshace); el motor
// reescala la geometría del proyecto al generar o guardar (`scale_project`) y los puntos del visor se convierten con la altura nueva. ---
const HEIGHT_RANGE = [20, 400];
function baseHeight() { try { return JSON.parse(projText ?? "{}").params?.ref_height ?? 100; } catch { return 100; } }
function renderHeight() {
  const inp = $("#fig-h"), shown = edits.refHeight ?? baseHeight();
  if (document.activeElement !== inp && inp.value !== String(shown)) inp.value = shown;
  $("#fig-h-apply").disabled = running || !projText;
  inp.disabled = !projText;
}
function applyHeight() {
  const mm = +$("#fig-h").value, info = (t) => { $("#fig-h-info").textContent = t; };
  if (!projText) { info(t("js.altura_cargar")); return; }
  if (!Number.isFinite(mm) || mm < HEIGHT_RANGE[0] || mm > HEIGHT_RANGE[1]) { info(t("js.altura_rango", { min: HEIGHT_RANGE[0], max: HEIGHT_RANGE[1] })); $("#fig-h").value = edits.refHeight ?? baseHeight(); return; }
  edits.refHeight = Math.abs(mm - baseHeight()) < 1e-9 ? null : mm;
  info(t("js.altura_figura", { mm }) + (edits.polys.size || edits.crosses.size || edits.trims.length ? t("js.altura_marco") : ""));
  renderShell();
}
// --- «Corregir tolerancias automáticamente» (GEN-3): casilla de «Generar»; el motor acorta el vástago (o achica la cabeza) del pasador de cadera si las dos cabezas no dejan la holgura ---
function baseAutoTol() { try { return !!JSON.parse(projText ?? "{}").params?.auto_fix_tolerances; } catch { return false; } }
function renderAutoTol() {
  const c = $("#opt-autotol"), v = edits.autoTol ?? baseAutoTol();
  if (c.checked !== v) c.checked = v;
  c.disabled = !projText || running;
}
$("#opt-autotol").addEventListener("change", (e) => { edits.autoTol = e.target.checked === baseAutoTol() ? null : e.target.checked; renderShell(); });
$("#fig-h-apply").addEventListener("click", applyHeight);
$("#fig-h").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); applyHeight(); } });
sync();

offerRecovery();

// --- Versión: ¿es la última publicada o una vieja en la caché? (web/version.js) ---
// build-info.js / version.json los genera scripts/build_web.sh; en desarrollo local pueden no existir.
(async () => {
  const build = await import("./build-info.js").then((m) => m.BUILD, () => null);
  const ui = initVersionUI({
    el: { label: $("#version-label"), button: $("#check-update"), status: $("#update-status") },
    build, versionUrl: new URL("./version.json", import.meta.url).href, base: import.meta.url,
    beforeReload: () => !running || confirm(t("js.recargar_en_curso")),
  });
  ui.check({ silent: true });
})();
