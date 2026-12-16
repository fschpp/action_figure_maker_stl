import { planeFromPoints, mergeProject, toFigure, autoSymmetryPoints } from "./planes.js";
import { referencedFiles, refsProblem, baseName } from "./refs.js";
import { initVersionUI } from "./version.js";
import { downloadCatalog, listCatalog, parseRepo } from "./github.js";
import { nextPending } from "./steps.js";
import { initI18n, setLang, getLang, isReady, t } from "./i18n.js";
import { guardarSesion, leerSesion, borrarSesion, hace } from "./sesion.js";
import { LUGARES, catalogProblem, defaultPlaces, figureName, needsNewVersion, placeLabel, summarize } from "./catalogar.js";
import { wantedFile, describeCatalog, baseColors, colorChanges, bambuOptions, batches, MAX_CATALOG_BYTES, MAX_FILE_BYTES } from "./armar.js";
import { clampValue, effective, formatValue, isModified, matches, modifiedKeys, sameValue, withParams } from "./params.js";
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
const edits = { symPts: null, crown_z: null, front: null, limbs: new Map(), headPts: null, waistPts: null, polys: new Map(), trims: [], params: new Map(), refHeight: null, autoTol: null };   // lo elegido en el visor (puntos crudos) y los parámetros cambiados (clave → valor)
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
  workerFatal ??= `El motor dejó de responder: ${detail}. Recargá la página; si se repite, pegá este mensaje en el reporte.`;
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
  w.onerror = (e) => { e.preventDefault?.(); if (w === worker) failWorker(e.message || "no se pudo cargar el worker"); };
  w.onmessageerror = () => { if (w === worker) failWorker("el worker mandó un mensaje que la página no pudo leer"); };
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
const NEEDS_STL = new Set(["build", "catalog_add", "catalog_add_options", "decimate_stl", "preview_pose", "frame", "new_limb", "new_head", "new_waist", "limb_editor", "trim_editor"]);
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
const init = () => (ready ??= send("init").catch((e) => { ready = null; throw e; }));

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
  return edits.params.size && paramFields && projText ? JSON.stringify(withParams(JSON.parse(projText), edits.params, paramFields)) : projText;
}
function parsedProject() { try { return projText ? JSON.parse(projText) : null; } catch { return null; } }
// Lista lo que el proyecto cita por ruta y si ya está adjunto (se calcula en la página: no hace falta cargar el motor).
function renderRefs() {
  const p = parsedProject(), { archivos, bloqueos, avisos } = referencedFiles(p);
  $("#refs").hidden = !archivos.length && !bloqueos.length && !avisos.length;
  const ul = $("#reflist"); ul.textContent = "";
  const add = (t) => { const li = document.createElement("li"); li.textContent = t; ul.append(li); };
  for (const a of archivos) add(`${refFiles.has(a.archivo) ? "✓" : a.opcional ? "·" : "✗"} ${a.archivo} (${a.campo}${a.opcional ? ", opcional" : ""})`);
  for (const b of bloqueos) add("✗ " + b);
  for (const a of avisos) add("Aviso: " + a);
}
function sync() {
  const falta = !stlBytes ? "falta cargar el STL" : !projText ? "falta cargar el proyecto" : refsProblem(parsedProject(), new Set(refFiles.keys())) || (running ? "hay una acción en curso" : "");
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
  if (store && !storeProfiles(store, profiles)) pfInfo("Este navegador no dejó guardar el perfil: queda solo hasta cerrar la página. Exportalo para conservarlo.");
}
function pfAction(fn) { try { fn(); } catch (e) { pfInfo(e.message); } }
$("#pf-save").addEventListener("click", () => pfAction(() => {
  const name = cleanName($("#pf-name").value), existed = name in profiles;
  profiles[name] = extractProfile(projectWithParams());
  persistProfiles(); $("#pf-list").value = name;
  if (!$("#pf-info").textContent.startsWith("Este navegador")) pfInfo(`Perfil «${name}» ${existed ? "actualizado" : "guardado"} (${Object.keys(profiles[name]).length} parámetros).`);
}));
$("#pf-apply").addEventListener("click", () => pfAction(() => {
  const name = $("#pf-list").value;
  projText = applyProfile(projText, profiles[name]);
  edits.params.clear(); rebaseline(); renderParams();      // el perfil reemplaza los parámetros: lo cambiado a mano antes ya no aplica
  pfInfo(`Perfil «${name}» aplicado al proyecto cargado: «Generar» usa sus parámetros${profiles[name].ref_height ? ` (altura de referencia ${profiles[name].ref_height} mm)` : ""}. El archivo del proyecto no se modifica.`);
}));
$("#pf-del").addEventListener("click", () => pfAction(() => {
  const name = $("#pf-list").value;
  delete profiles[name]; persistProfiles(); pfInfo(`Perfil «${name}» eliminado.`);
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
    if (!$("#pf-info").textContent.startsWith("Este navegador")) pfInfo(`Importados: ${r.added} nuevos, ${r.replaced} reemplazados${r.skipped ? `, ${r.skipped} omitidos por estar vacíos o mal formados` : ""}.`);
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
  return JSON.stringify([projText, stlBytes?.length ?? null, e.symPts, e.crown_z, e.front, [...e.limbs], e.headPts, e.waistPts, [...e.polys], e.trims, [...e.params], e.refHeight, e.autoTol, exportOpts(), [...refFiles.keys()]]);
}
const isStale = () => builtKey !== null && !running && fingerprint() !== builtKey;
function stepStates() {
  const p = parsedProject(), loaded = !!stlBytes;
  const st = {};
  st.figura = loaded && projText ? "ok" : loaded || projText ? "aviso" : "pend";
  st.planos = !loaded ? "pend" : edits.symPts || p?.symmetry ? "ok" : "pend";
  st.miembros = !loaded ? "pend" : limbNames().length ? "ok" : "aviso";
  st.parametros = paramFields && modifiedKeys(p?.params, edits.params, paramFields).length ? "ok" : "pend";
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
    b.title = { pend: "pendiente", ok: "listo", aviso: "falta algo", viejo: "desactualizado: volvé a generar", listo: "listo para generar" }[s];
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
  $("#undo").title = hist.i > 0 ? `Deshacer: ${hist.stack[hist.i].label} (Ctrl+Z)` : "Deshacer (Ctrl+Z)";
  $("#redo").title = hist.i < hist.stack.length - 1 ? `Rehacer: ${hist.stack[hist.i + 1].label} (Ctrl+Mayús+Z)` : "Rehacer (Ctrl+Mayús+Z)";
  $("#save-proj").disabled = running || !projText;
  const vacio = !$("#vista").hidden;
  if ($("#vacio").hidden !== vacio) $("#vacio").hidden = vacio;      // solo si cambia: escribir `hidden` (aunque sea igual) dispara el MutationObserver de syncStage
}
for (const b of document.querySelectorAll(".paso[data-step]")) b.addEventListener("click", () => goStep(b.dataset.step));
function goNextPending() { const to = nextPending(stepStates(), step); if (to) goStep(to); else $("#pickinfo").textContent = "No queda nada pendiente en el flujo."; }
$("#next-pending").addEventListener("click", goNextPending);
$("#rebuild").addEventListener("click", () => { goStep("generar"); $("#build").click(); });
$("#log-toggle").addEventListener("click", () => {
  const on = $("#log").classList.toggle("abierto");
  $("#log-toggle").setAttribute("aria-expanded", String(on)); $("#log-toggle").textContent = on ? "Registro ▾" : "Registro ▴";
});
// El menú «Abrir»: atajos a los mismos controles del paso «Figura» y al catálogo.
for (const b of document.querySelectorAll("[data-menu]")) b.addEventListener("click", () => {
  $("#menu-abrir").open = false;
  const what = b.dataset.menu;
  if (what === "catalogo") return goStep("catalogo");
  if (what === "proj-new") return confirmDiscard("«Proyecto nuevo»") ? run(newProject) : undefined;
  goStep("figura");
  if (what === "demo") $("#demo").click(); else $("#" + what).click();
});
document.addEventListener("click", (ev) => { if (!ev.target.closest?.("#menu-abrir")) $("#menu-abrir").open = false; });
// Los editores 2D ocupan el lugar del visor 3D (como el escritorio, que dibuja sobre el visor).
function syncStage() {
  const editing = !$("#sil-editor").hidden || !$("#rc-editor").hidden;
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
    g.querySelector("summary .pm-n").textContent = n ? ` · ${n} cambiado${n > 1 ? "s" : ""}` : "";
    total += n;
  }
  $("#pm-reset").disabled = running || !total;
  pmInfo(total ? `${total} parámetro${total > 1 ? "s" : ""} distinto${total > 1 ? "s" : ""} del valor por defecto. Cualquier cambio deja la figura generada desactualizada: hay que «Generar» de nuevo.` : "Todos los parámetros tienen su valor por defecto.");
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
        rev.title = `Volver al valor por defecto (${formatValue(f, f.default)})`;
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
  if (q.trim()) $("#pm-info").textContent = shown ? `${shown} parámetro${shown > 1 ? "s" : ""} coinciden con «${q.trim()}».` : `Ningún parámetro coincide con «${q.trim()}».`;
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
}).catch((e) => { pmInfo("No se pudo leer la lista de parámetros (" + e.message + "). Recargá la página."); });

// --- Deshacer / rehacer (G3): historial de lo elegido en el visor (planos, coronilla, frente, siluetas, recortes) ---
const HISTORY_MAX = 100;
const hist = { stack: [], i: -1 };
function snapEdits() { return JSON.stringify({ symPts: edits.symPts, crown_z: edits.crown_z, front: edits.front, limbs: [...edits.limbs], headPts: edits.headPts,
  waistPts: edits.waistPts, polys: [...edits.polys], trims: edits.trims, params: [...edits.params], refHeight: edits.refHeight, autoTol: edits.autoTol }); }
const EDIT_LABELS = { symPts: "plano de simetría", crown_z: "coronilla", front: "frente", limbs: "plano de un miembro", headPts: "plano del cuello",
  waistPts: "plano de la cintura", polys: "silueta", trims: "recorte", params: "parámetro", refHeight: "altura de la figura", autoTol: "corregir tolerancias" };
function describeEdit(prev, next) {
  const a = JSON.parse(prev), b = JSON.parse(next), same = (k) => JSON.stringify(a[k]) === JSON.stringify(b[k]);
  const k = Object.keys(EDIT_LABELS).find((x) => !same(x));
  if (k === "limbs") { const names = new Set([...a.limbs, ...b.limbs].map(([n]) => n)); const n = [...names].find((x) => JSON.stringify(a.limbs.find(([m]) => m === x)) !== JSON.stringify(b.limbs.find(([m]) => m === x))); return `plano del ${n}`; }
  if (k === "params") {
    const A = new Map(a.params), B = new Map(b.params), keys = [...new Set([...A.keys(), ...B.keys()])].filter((x) => A.get(x) !== B.get(x));
    const f = keys.length === 1 && paramFields?.find((x) => x.key === keys[0]);
    return f ? `parámetro «${pf(f).label}»` : `${keys.length} parámetros`;
  }
  return EDIT_LABELS[k] ?? "cambio";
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
const editorOpen = () => !$("#sil-editor").hidden || !$("#rc-editor").hidden;      // los editores 2D tienen su propio deshacer
// Dibuja en el visor los planos que hay en `edits` (y borra los de `oldNames`: miembros que ya no están).
function drawEditPlanes(oldNames = []) {
  if (!viewer) return;
  viewer.cancelPicking(); viewer.clearMarkers();
  for (const k of new Set(["sim", "headPts", "waistPts", ...oldNames, ...edits.limbs.keys()])) viewer.showPlane(null, 0, k);
  const draw = (pts, label, color, key) => { try { viewer.showPlane(planeFromPoints(...pts, label), color, key); } catch { /* puntos que ya no definen un plano: no se dibuja */ } };
  if (edits.symPts) draw(edits.symPts, "simetría", 0x3fa9f5, "sim");
  for (const [name, { pts }] of edits.limbs) draw(pts, name, 0xf5a83f, name);
  if (edits.headPts) draw(edits.headPts, "cuello", 0x6fb7ff, "headPts");
  if (edits.waistPts) draw(edits.waistPts, "cintura", 0x7bd88f, "waistPts");
}
function applyEdits(d, oldNames) {
  Object.assign(edits, { symPts: d.symPts, crown_z: d.crown_z, front: d.front, headPts: d.headPts, waistPts: d.waistPts, limbs: new Map(d.limbs), polys: new Map(d.polys), trims: d.trims, params: new Map(d.params ?? []), refHeight: d.refHeight ?? null, autoTol: d.autoTol ?? null });
  drawEditPlanes(oldNames);
  const base = (() => { try { return JSON.parse(projText ?? "{}"); } catch { return {}; } })();
  $("#front").value = edits.front ?? base.front ?? "+Y";
  applyHalf(); fillSilLimbs(); renderTrims(); renderParams(); renderShell();
}
// Vuelve a empezar (STL nuevo, proyecto abierto o nuevo): borra lo elegido y el historial.
function resetEdits() {
  const old = [...edits.limbs.keys()];
  applyEdits({ symPts: null, crown_z: null, front: null, headPts: null, waistPts: null, limbs: [], polys: [], trims: [], params: [], refHeight: null, autoTol: null }, old);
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
  $("#pickinfo").textContent = dir < 0 ? `Deshecho: ${hist.stack[to + 1].label}.` : `Rehecho: ${hist.stack[to].label}.`;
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
// Teclas del visor (VIS-5): Retroceso/Supr quita el último punto marcado, Esc cancela la selección; Alt+→ va al siguiente paso pendiente.
document.addEventListener("keydown", (ev) => {
  if (ev.ctrlKey || ev.metaKey) return;
  if (ev.target.closest?.("input:not([type=checkbox]):not([type=range]):not([type=color]), textarea, select, [contenteditable]")) return;
  if (ev.altKey && ev.key === "ArrowRight") { ev.preventDefault(); goNextPending(); return; }
  if (ev.altKey || !viewer?.isPicking()) return;
  if (ev.key === "Backspace" || ev.key === "Delete") {
    ev.preventDefault();
    const r = viewer.undoPick();
    $("#pickinfo").textContent = r.quedan ? `Punto quitado: quedan ${r.quedan} de ${r.de}.` : `Punto quitado: marcá ${r.de} punto${r.de === 1 ? "" : "s"} sobre la figura.`;
  } else if (ev.key === "Escape") {
    ev.preventDefault();
    viewer.cancelPicking(); viewer.clearMarkers();
    $("#pickinfo").textContent = "Selección cancelada.";
  }
});
setInterval(recordEdits, 250);
resetHistory();

// --- Idioma (HDR-7): selector en la barra; los textos fijos de la página los pone web/i18n.js (data-i18n) y lo que arma este código se rehace al cambiar ---
$("#lang").addEventListener("change", (e) => setLang(e.target.value));
window.addEventListener("afm-lang", () => {
  $("#lang").value = getLang();
  $("#pm-list").replaceChildren(); paramSig = null; renderParams();       // etiquetas, ayudas y grupos de los parámetros
  renderShell();
});
initI18n();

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
  return window.confirm(`Hay cambios sin guardar (lo que elegiste en el visor y los parámetros). ${what} los descarta.\n\n¿Seguir sin guardar?`);
}
window.addEventListener("beforeunload", (ev) => { if (isDirty()) { ev.preventDefault(); ev.returnValue = ""; } });

// --- Guardar proyecto (G3): el proyecto abierto más lo elegido en el visor, en el formato del programa de escritorio ---
let projName = null, stlFileName = null;
const projNote = (t) => { $("#projinfo").textContent = t; };
$("#save-proj").addEventListener("click", () => run(async () => {
  const merged = JSON.stringify(JSON.parse(await projectWithPicks()), null, 2);
  const name = (stlFileName ? stlFileName.replace(/\.stl$/i, "") : "figura") + ".proyecto";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([merged], { type: "application/json" })), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  savedSnap = snapEdits(); renderShell();
  log(`Proyecto guardado como «${name}» (el mismo formato del programa de escritorio: se abre allá o acá).`);
}));
async function newProject() {
  projText = await call("new_project"); projName = null;
  projNote("Proyecto nuevo con los valores por defecto: los planos que marques en el visor se suman al generar o al guardar.");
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
    if (collisions) $("#poseinfo").textContent = bad.length ? `Choque con el torso a ${r.angulo.toFixed(0)}°: ${bad.map((n) => `${n} (${r.colisiones[n]} mm³)`).join(", ")}` : `Sin choques a ${r.angulo.toFixed(0)}°.`;
  } catch (e) { $("#poseinfo").textContent = "No se pudo mostrar la pose: " + e.message; }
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
  } catch (e) { log("No se pudo abrir la vista de la pose: " + e.message); }
}

// Qué hizo (o por qué no pudo hacer) la corrección automática de tolerancias de cadera (`auto_fix_text` del escritorio).
function autoFixText(fix) {
  if (!fix) return "";
  const n = (x) => (+x).toFixed(2);
  if (fix.resuelto) {
    const a = fix.antes, b = fix.despues ?? fix.pin;
    return `Tolerancias corregidas en los pasadores de cadera: vástago ${n(a.shaft_len)} → ${n(b.shaft_len)} mm, cabeza ${n(a.head_d)} → ${n(b.head_d)} mm (separación entre cabezas ${n(fix.separacion_despues ?? 0)} mm).\n`;
  }
  return fix.motivo === "propio" ? "No se corrigieron las tolerancias de cadera: la pierna tiene medidas propias de pasador en el perfil de línea; cambialas ahí.\n"
    : "No se pudieron corregir las tolerancias de cadera sin bajar la pared mínima detrás de la cabeza o la relación cabeza/vástago: se dejaron las medidas como estaban.\n";
}
function showResult(r, { pose = true } = {}) {
  const url = URL.createObjectURL(new Blob([r.zip], { type: "application/zip" }));
  $("#download").href = url;
  $("#download").textContent = `Descargar ZIP (${r.archivos.length} archivos, ${(r.zip.byteLength / 1048576).toFixed(1)} MB)`;
  $("#result").hidden = false;
  const v = r.informe.validacion ?? {};
  $("#reph").hidden = $("#report").hidden = false;
  $("#report").textContent = (v.ok ? "✓ validación correcta\n" : "✗ la validación encontró problemas\n") + autoFixText(r.informe.auto_fix) + JSON.stringify(v, null, 2);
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
const BENCH_REF = "referencia en Node: numpy ≈ 40 ms, Python ≈ 18 ms";
async function logBench(cuando) {
  try {
    const b = await call("bench");
    log(`Calibración ${cuando}: numpy ${b.numpy_ms} ms, Python ${b.python_ms} ms (${BENCH_REF}); memoria WASM ${b.heap_mb ?? "?"} MB; ${navigator.hardwareConcurrency ?? "?"} hilos`);
  } catch (e) { if (e.cancelled) throw e; }          // un fallo de la calibración no debe tumbar la generación
}

async function run(fn) {
  if (running) return;                 // defensa: no se superponen acciones (ver `busy`)
  busy(true); $("#result").hidden = true; $("#log").textContent = "";
  try {
    const t0 = performance.now(); await init();
    log(`Motor cargado en ${((performance.now() - t0) / 1000).toFixed(1)} s (Pyodide, paquetes y wheels; se paga una vez por pestaña)`);
    runT0 = performance.now();      // las etapas se miden desde aquí; «Listo en» sigue incluyendo la carga de Pyodide
    await fn(); log(`Listo en ${((performance.now() - t0) / 1000).toFixed(1)} s`);
  }
  catch (e) { log(e.cancelled ? "Cancelado. La próxima acción vuelve a iniciar el motor." : "Error: " + e.message); }
  finally { runT0 = null; busy(false); sync(); }
}

$("#pb-tipo").addEventListener("change", () => { $("#pb-boq-l").hidden = $("#pb-tipo").value !== "clic"; });
$("#pb-gen").addEventListener("click", () => run(async () => {
  const tipo = $("#pb-tipo").value, opts = { tipo };
  if (tipo === "clic") opts.boquilla = Math.min(1.2, Math.max(0.2, +$("#pb-boq").value || 0.4));
  const r = await call("make_test_coupons", { opts });
  if ($("#pb-dl").href.startsWith("blob:")) URL.revokeObjectURL($("#pb-dl").href);
  $("#pb-dl").href = URL.createObjectURL(new Blob([r.zip], { type: "application/zip" }));
  $("#pb-dl").textContent = `Descargar probetas (${r.archivos.length} archivos, ${(r.zip.byteLength / 1024).toFixed(0)} KB)`;
  $("#pb-res").hidden = $("#pb-txt").hidden = false;
  $("#pb-txt").textContent = r.informe.texto;
}));

$("#demo").addEventListener("click", () => run(async () => {
  await logBench("antes");
  const r = await call("demo");
  await logBench("después");
  showResult(r);
}));

$("#stl").addEventListener("change", async (ev) => {
  const f = ev.target.files[0]; if (!f) return;
  if (running) { log("Hay otra acción en curso: esperá a que termine y volvé a elegir el STL."); ev.target.value = ""; return; }
  if (f.size > MAX_STL_BYTES) {    // mismo límite que el motor (webapi.MAX_STL_BYTES): se avisa antes de leer el archivo a memoria
    log(`Error: el STL pesa ${(f.size / 1048576).toFixed(0)} MB (el máximo en el navegador es ${MAX_STL_BYTES / 1048576} MB): reducilo a ~10 000 triángulos con MeshLab, Blender o similar antes de cargarlo.`);
    ev.target.value = ""; return;
  }
  if (!confirmDiscard("Abrir otro STL")) { ev.target.value = ""; return; }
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
    for (const a of info.avisos ?? []) log("Aviso: " + a);
    // Muchos STL vienen en otras unidades (p. ej. ~1,1 de alto): no son mm, el motor los escala a 100 mm pies→coronilla.
    const h = info.alto_mm, alto = (h < 20 || h > 500) ? `${h.toPrecision(3)} unidades de alto (se escala a 100 mm)` : `${h.toFixed(1)} mm de alto`;
    $("#stlinfo").textContent = `${info.triangulos} triángulos, ${alto}, ${info.estanca ? "estanca" : "NO estanca"}`;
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
async function offerRecovery() {
  const s = await leerSesion();
  if (!s || isDirty() || projText) return;          // si ya se abrió algo (p. ej. Firefox restauró archivos), no se pisa
  recoverable = s;
  $("#recover-txt").textContent = `Hay una sesión anterior con cambios sin guardar («${s.projName ?? s.stlFileName ?? "sin nombre"}», ${hace(s.t)}). Si empezás otra cosa se reemplaza.`;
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
    $("#projinfo").textContent = `Sesión recuperada (${hace(s.t)}).`;
    log(`Sesión anterior recuperada: ${s.projName ?? s.stlFileName ?? "sin nombre"}. Los archivos que cita el proyecto (cabeza, mano, pie) hay que adjuntarlos de nuevo.`);
  } finally { recovering = false; }
});
$("#decimate").addEventListener("click", () => run(async () => {
  const { info, stl } = await call("decimate_stl", { target: 10000 });
  for (const a of info.avisos ?? []) log("Aviso: " + a);
  stlInfo = info;
  if (stl) { stlBytes = stl; showInViewer(stlBytes); }
  const h = info.alto_mm, alto = (h < 20 || h > 500) ? `${h.toPrecision(3)} unidades de alto (se escala a 100 mm)` : `${h.toFixed(1)} mm de alto`;
  $("#stlinfo").textContent = `${info.triangulos} triángulos${info.reducido ? ` (reducido de ${info.triangulos_antes})` : ""}, ${alto}, ${info.estanca ? "estanca" : "NO estanca"}`;
  $("#decimate").hidden = true;
}));
async function loadProjectFile(f) {
  if (!confirmDiscard("Abrir otro proyecto")) { $("#proj").value = ""; return; }
  projText = await f.text(); projName = f.name;
  try { JSON.parse(projText); projNote(`Proyecto: ${f.name}.`); } catch { projText = null; projNote(`«${f.name}» no es un proyecto válido.`); log("El proyecto no es un JSON válido."); }
  resetEdits(); fillSilLimbs(); sync();      // abrir un proyecto es empezar de él: lo elegido antes en el visor ya no aplica
}
$("#refsel").addEventListener("change", async (ev) => {
  for (const f of ev.target.files) {
    if (f.size > MAX_STL_BYTES) { log(`Error: «${f.name}» pesa ${(f.size / 1048576).toFixed(0)} MB (el máximo en el navegador es ${MAX_STL_BYTES / 1048576} MB).`); continue; }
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
  await logBench("antes");
  const r = await call("build", { project: await projectWithPicks(), name: "figura", ...exportOpts() });
  await logBench("después");
  for (const a of r.avisos ?? []) log("Aviso: " + a);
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
  if (running) { catInfo("Hay otra acción en curso: esperá a que termine y volvé a elegir la carpeta."); return; }
  catFiles.clear(); cat = null; $("#cat-opts").hidden = true; sync();
  const relOf = (f) => f.webkitRelativePath || f.name;
  const wanted = list.filter((f) => wantedFile(relOf(f)));
  const big = wanted.filter((f) => f.size > MAX_FILE_BYTES);
  for (const f of big) log(`Aviso: «${relOf(f)}» pesa ${(f.size / 1048576).toFixed(0)} MB (el máximo por archivo es ${MAX_FILE_BYTES / 1048576} MB) y no se usa.`);
  const keep = wanted.filter((f) => f.size <= MAX_FILE_BYTES);
  const total = keep.reduce((a, f) => a + f.size, 0);
  if (total > MAX_CATALOG_BYTES) { catInfo(`La carpeta pesa ${(total / 1048576).toFixed(0)} MB de piezas (el máximo es ${MAX_CATALOG_BYTES / 1048576} MB): elegí la carpeta de una sola línea.`); return; }
  catInfo(`Leyendo ${keep.length} archivos (${(total / 1048576).toFixed(1)} MB)…`);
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
  for (const a of cat.avisos) log("Aviso: " + a);
  $("#cat-recipe").replaceChildren(...cat.recetas.map((r, i) => new Option(`${r.personaje} (${r.archivo})`, String(i))));
  const mb = ([...catFiles.values()].reduce((a, f) => a + f.bytes.length, 0) / 1048576).toFixed(1);
  catInfo(cat.recetas.length
    ? `Línea «${cat.linea.nombre}»${cat.linea.altura_mm ? ` de ${cat.linea.altura_mm} mm` : ""}: ${cat.recetas.length} figuras, ${cat.roles.length} colores de paleta, ${catFiles.size} archivos (${mb} MB).`
    : `Línea «${cat.linea.nombre}»${cat.linea.altura_mm ? ` de ${cat.linea.altura_mm} mm` : ""}: todavía no trae figuras (recetas) para armar; busqué en figuras/ y recetas/. Se puede catalogar la figura abierta en esta línea.`);
  $("#cat-opts").hidden = !cat.recetas.length;
  renderCatRoles(); sync();
}
// F3: el catálogo publicado en GitHub (repositorio público): se lista con la API y los archivos se bajan de raw.githubusercontent.com.
$("#cat-gh-load").addEventListener("click", async () => {
  if (running) { catInfo("Hay otra acción en curso: esperá a que termine y volvé a intentarlo."); return; }
  catFiles.clear(); cat = null; $("#cat-opts").hidden = true; catBusy = true; sync();
  try {
    const spec = parseRepo($("#cat-gh").value);
    catInfo(`Consultando ${spec.owner}/${spec.repo} en GitHub…`);
    const listing = await listCatalog(spec);
    for (const f of listing.omitidos) log(`Aviso: «${f.path}» pesa ${(f.size / 1048576).toFixed(0)} MB (el máximo por archivo es ${MAX_FILE_BYTES / 1048576} MB) y no se usa.`);
    if (!listing.files.some((f) => f.path === "linea.json" || f.path.endsWith("/linea.json"))) throw new Error(`${spec.owner}/${spec.repo} (rama ${listing.ref}) no tiene un linea.json: no parece un catálogo`);
    const mb = listing.files.reduce((a, f) => a + f.size, 0) / 1048576;
    log(`GitHub: ${listing.files.length} archivos (${mb.toFixed(1)} MB) de ${spec.owner}/${spec.repo}, rama ${listing.ref}.`);
    const bytes = await downloadCatalog(spec, listing, { onProgress: (d, t) => catInfo(`Bajando de GitHub: ${d} de ${t} archivos…`) });
    await adoptCatalog(bytes);
  } catch (e) { catInfo(e.message); log("Error: " + e.message); }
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
  await logBench("antes");
  const r = await call("armar", { receta: rec.receta, name: rec.personaje, color_overrides, bambu, ...exportOpts() });
  await logBench("después");
  for (const a of r.avisos ?? []) log("Aviso: " + a);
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
  if (!nombre) throw new Error("Escribí el nombre de la línea nueva.");
  if (!(alto > 0)) throw new Error("La altura de la línea tiene que ser mayor que 0.");
  if (cat) throw new Error("Ya hay un catálogo abierto.");
  await call("new_catalog", { nombre, altura_mm: alto });
  await pullCatalogChanges();
  await adoptCatalog(new Map([...catFiles].map(([p, f]) => [p, f.bytes])), true);
  $("#cn-result").hidden = true;
}));
$("#cn-open").addEventListener("click", () => run(async () => {
  await sendCatalog(); await sendRefs();
  log("Revisando qué piezas salen de la figura…");
  const opts = cnOpts = await call("catalog_add_options", { project: await projectWithPicks(), name: figureName(stlFileName) });
  $("#cn-prefix").textContent = `Piezas que se guardan en el catálogo (ids «tipo-${opts.prefijo}-01»)`;
  const box = $("#cn-places"); box.textContent = "";
  const on = new Set(defaultPlaces(opts));
  for (const r of opts.lugares.filter((x) => LUGARES.includes(x.lugar))) {
    const input = Object.assign(document.createElement("input"), { type: "checkbox", checked: on.has(r.lugar), disabled: !r.disponible });
    input.dataset.lugar = r.lugar; input.addEventListener("change", syncNewVersion);
    const label = document.createElement("label"); label.append(input, " " + placeLabel(r)); box.append(label, document.createElement("br"));
  }
  $("#cn-note").textContent = (opts.cabeza_reemplazo ? `La cabeza que se guarda es la de reemplazo (${opts.cabeza_reemplazo}). ` : "")
    + "Para subir solo una cabeza nueva, dejá marcada solo la cabeza: no hace falta que el resto de la figura esté terminado.";
  $("#cn-opts").hidden = false; $("#cn-result").hidden = true; syncNewVersion();
}));
const cnSelected = () => [...document.querySelectorAll("#cn-places input:checked")].map((i) => i.dataset.lugar);
function syncNewVersion() { if (cnOpts && needsNewVersion(cnOpts, cnSelected())) $("#cn-newv").checked = true; }
$("#cn-go").addEventListener("click", () => run(async () => {
  const places = cnSelected();
  if (!places.length) throw new Error("Marcá al menos una pieza para catalogar.");
  await sendCatalog(); await sendRefs();
  const res = await call("catalog_add", { project: await projectWithPicks(), name: figureName(stlFileName), places, new_version: $("#cn-newv").checked });
  await pullCatalogChanges();
  const s = summarize(res);
  for (const a of s.avisos) log("Aviso: " + a);
  const ul = $("#cn-list"); ul.textContent = "";
  for (const p of s.piezas) ul.append(Object.assign(document.createElement("li"), { textContent: p }));
  $("#cn-done").textContent = `Catalogadas ${s.piezas.length} piezas en la línea «${res.catalogo.linea.nombre}» (ahora tiene ${res.catalogo.piezas.length}). Bajá el catálogo para llevarlo a tu carpeta.`;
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
  const picked = edits.symPts || edits.limbs.size || edits.headPts || edits.waistPts || edits.polys.size || edits.trims.length;
  if (!picked && edits.crown_z == null && !edits.front) return rescaled ? JSON.stringify(base, null, 2) : projText;
  if (stlInfo && stlInfo.z_arriba === false) throw new Error("El STL no tiene Z arriba: los puntos del visor no se pueden usar.");
  const crown = edits.crown_z ?? base.crown_z ?? null;
  const fr = await call("frame", { crown_z: crown, ref_height: base.params?.ref_height ?? 100 });
  const front = edits.front ?? base.front ?? "+Y", out = { crown_z: crown };
  if (edits.front) out.front = edits.front;
  if (edits.symPts) out.symmetry = planeFromPoints(...toFigure(edits.symPts, fr, front), "simetría");
  const limbs = (base.limbs ?? []).filter((l) => !edits.limbs.has(l.name));
  for (const [name, { kind, pts }] of edits.limbs) limbs.push(await call("new_limb", { name, kind, points: toFigure(pts, fr, front) }));
  const merged = JSON.parse(mergeProject(base, out));
  if (edits.limbs.size) merged.limbs = limbs;
  // Siluetas corregidas en el editor 2D (en el marco de la figura): solo valen mientras no cambien la coronilla, el frente,
  // la simetría ni la altura de referencia, que mueven ese marco; si cambiaron, se descartan con un aviso.
  for (const [name, { key, polygon }] of [...edits.polys]) {
    if (key !== frameKey(base)) { edits.polys.delete(name); log(`Aviso: la silueta de «${name}» se descartó porque cambió el marco de la figura (coronilla, frente, simetría o altura); se vuelve a proponer.`); continue; }
    const l = merged.limbs.find((x) => x.name === name);
    if (l) { l.polygon = polygon; l.auto = false; }
  }
  // Recortes manuales (también en el marco de la figura): se suman a los que ya trae el proyecto y caducan igual.
  for (const t of [...edits.trims]) {
    if (t.key !== frameKey(base)) { edits.trims.splice(edits.trims.indexOf(t), 1); log(`Aviso: el recorte «${t.label}» se descartó porque cambió el marco de la figura (coronilla, frente, simetría o altura); hay que dibujarlo de nuevo.`); }
  }
  if (edits.trims.length) merged.trims = [...(merged.trims ?? []), ...edits.trims.map(({ trim }) => trim)];
  renderTrims();
  fillSilLimbs();          // quita la marca «(corregida)» de las siluetas descartadas
  // Cuello y cintura: se conserva lo que ya tenía el proyecto (pasador, cabeza de reemplazo…) y solo cambia el plano.
  if (edits.headPts) { const h = await call("new_head", { points: toFigure(edits.headPts, fr, front) }); merged.head = { ...(base.head ?? h), plane: h.plane, pin_center: null }; }
  if (edits.waistPts) { const w = await call("new_waist", { points: toFigure(edits.waistPts, fr, front) }); merged.waist = { ...(base.waist ?? w), plane: w.plane, pin_center: null }; }
  return JSON.stringify(merged);
}

// --- Visor (M2): se carga solo al abrir un STL, para que un fallo de three.js no impida la demo ---
let stlInfo = null;
let viewer = null;
async function showInViewer(bytes) {
  try {
    if (!viewer) {
      const { createViewer } = await import("./viewer.js");
      $("#vista").hidden = false;
      viewer = createViewer($("#canvas"), { onPick: (p, i, n) => { $("#pickinfo").textContent = `Punto ${i} de ${n}: (${p.map((x) => x.toFixed(2)).join(", ")})`; } });
      // Cubo de vista y «Encuadrar» sobre el visor, como el escritorio.
      const { createViewCube } = await import("./viewcube.js");
      const cube = createViewCube($(".viewer-wrap"), { onView: (v) => viewer.setView(v), onFit: () => viewer.fit() });
      viewer.onCamera(() => cube.update(viewer.cameraBasis()));
    }
    $("#siluetas").hidden = false; fillSilLimbs();
    const info = viewer.loadStl(bytes);
    $("#pickinfo").textContent = `Visor: ${info.triangles} triángulos.`;
  } catch (e) { log("No se pudo abrir el visor 3D: " + e.message); }
}
document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => viewer?.setView(b.dataset.view)));
$("#pick-sym").addEventListener("click", () => {
  if (!viewer) return;
  $("#pickinfo").textContent = "Hacé clic en 3 puntos de la línea central (2 en la espalda y 1 en el pecho).";
  viewer.startPicking(3, (pts) => {
    try { viewer.showPlane(planeFromPoints(...pts, "simetría"), 0x3fa9f5, "sim"); edits.symPts = pts; applyHalf(); $("#pickinfo").textContent = "Plano de simetría definido."; }
    catch (e) { $("#pickinfo").textContent = e.message; }
  });
});
// «Simetría automática (x = 0)» (PLA-1): el plano x = 0 del marco de la figura, que el motor ya deja centrada; sin 3 clics a mano.
$("#sym-auto").addEventListener("click", () => {
  if (!viewer || !stlBytes || !projText) { $("#pickinfo").textContent = "Cargá un STL (y un proyecto) para definir la simetría."; return; }
  run(async () => {
    const base = parsedProject() ?? {}, h = edits.refHeight ?? base.params?.ref_height ?? 100, front = edits.front ?? base.front ?? "+Y";
    const fr = await call("frame", { crown_z: edits.crown_z ?? base.crown_z ?? null, ref_height: h });
    edits.symPts = autoSymmetryPoints(fr, h, front);
    viewer.showPlane(planeFromPoints(...edits.symPts, "simetría"), 0x3fa9f5, "sim"); applyHalf();
    $("#pickinfo").textContent = "Plano de simetría automático (x = 0 de la figura centrada). Si la figura no está de frente al eje Y, marcalo con 3 clics.";
  });
});
$("#pick-crown").addEventListener("click", () => {
  if (!viewer) return;
  $("#pickinfo").textContent = "Hacé clic en la coronilla (sin sombrero ni orejas).";
  viewer.startPicking(1, ([p]) => { edits.crown_z = p[2]; $("#pickinfo").textContent = `Coronilla en Z = ${p[2].toFixed(2)}.`; });
});
for (const [id, kind, name] of [["pick-arm", "arm", "brazo"], ["pick-leg", "leg", "pierna"]]) {
  $("#" + id).addEventListener("click", () => {
    if (!viewer) return;
    $("#pickinfo").textContent = kind === "arm" ? "3 clics no alineados sobre la cara chata del hombro (donde se une el brazo)."
      : "3 clics no alineados sobre un plano que atraviese la pierna y la cadera (p. ej. el plano medio frente/espalda).";
    viewer.startPicking(3, (pts) => {
      try { viewer.showPlane(planeFromPoints(...pts, name), 0xf5a83f, name); edits.limbs.set(name, { kind, pts }); edits.polys.delete(name); fillSilLimbs(); $("#pickinfo").textContent = `Plano del ${name} definido (la silueta la propone el motor al generar).`; }
      catch (e) { $("#pickinfo").textContent = e.message; }
    });
  });
}
for (const [id, key, label, hint, color] of [
  ["pick-head", "headPts", "cuello", "3 clics: 2 en la nuca y 1 bajo el mentón.", 0x6fb7ff],
  ["pick-waist", "waistPts", "cintura", "3 clics a una misma altura alrededor de la cintura (2 a los costados y 1 adelante o atrás).", 0x7bd88f]]) {
  $("#" + id).addEventListener("click", () => {
    if (!viewer) return;
    $("#pickinfo").textContent = hint;
    viewer.startPicking(3, (pts) => {
      try { viewer.showPlane(planeFromPoints(...pts, label), color, key); edits[key] = pts; $("#pickinfo").textContent = `Plano del ${label} definido (se valida al generar).`; }
      catch (e) { $("#pickinfo").textContent = e.message; }
    });
  });
}

// --- Editor de siluetas 2D (M3): el polígono de cada miembro se ve y se corrige sobre la figura proyectada en su plano ---
const frameKey = (base) => JSON.stringify([edits.crown_z ?? base.crown_z ?? null, edits.front ?? base.front ?? null, edits.symPts ?? base.symmetry ?? null, edits.refHeight ?? base.params?.ref_height ?? 100]);
let silEditor = null, silCur = null;       // silCur = { name, plane, key }: miembro abierto en el editor
const silInfo = (t) => { $("#sil-info").textContent = t; };
function limbNames() {
  const names = new Set(edits.limbs.keys());
  try { for (const l of JSON.parse(projText ?? "{}").limbs ?? []) names.add(l.name); } catch { /* proyecto inválido: se avisa al generar */ }
  return [...names];
}
function fillSilLimbs() {
  fillTrimSelects();
  const sel = $("#sil-limb"), keep = sel.value, names = limbNames();
  sel.replaceChildren(...names.map((n) => new Option(n + (edits.polys.has(n) ? " (corregida)" : ""), n)));
  sel.value = names.includes(keep) ? keep : (names[0] ?? "");
}
$("#sil-open").addEventListener("click", () => {
  if (!stlBytes || !projText) { silInfo("Cargá el STL y un proyecto: el editor parte de los miembros del proyecto (o de los planos que marques en el visor)."); return; }
  const name = $("#sil-limb").value;
  if (!name) { silInfo("El proyecto no tiene miembros: marcá el plano de un brazo o de una pierna en el visor."); return; }
  run(async () => {
    const project = await projectWithPicks();
    const d = await call("limb_editor", { project, name, propose: true });
    const { createPolygonEditor } = await import("./polygon-editor.js");
    silEditor ??= createPolygonEditor($("#sil-canvas"), { onChange: (poly) => { const bad = poly.length >= 3 ? silEditor.validate() : null; silInfo(bad ?? `${poly.length} vértices.`); } });
    silCur = { name, plane: { origin: d.origin, u: d.u, v: d.v }, key: frameKey(JSON.parse(projText)), proposal: d.propuesta };
    const edited = edits.polys.has(name);
    silEditor.load({ silueta: d.silueta, polygon: d.polygon.length ? d.polygon : (d.propuesta ?? []) });
    $("#sil-editor").hidden = false;
    silInfo(d.aviso ? `No se pudo proponer la silueta de «${name}»: ${d.aviso}` : edited ? `Silueta de «${name}» (corregida por vos).` : d.polygon.length ? `Silueta de «${name}» del proyecto.` : `Silueta propuesta para «${name}»: corregila si no la envuelve del todo.`);
  });
});
$("#sil-propose").addEventListener("click", () => {
  if (!silCur) return;
  if (silCur.proposal) { silEditor.setPolygon(silCur.proposal); silInfo("Propuesta restaurada."); }
  else silInfo("El motor no pudo proponer una silueta para este miembro: dibujala a mano.");
});
$("#sil-clear").addEventListener("click", () => silEditor?.clear());
$("#sil-undo").addEventListener("click", () => silEditor?.undo());
$("#sil-fit").addEventListener("click", () => silEditor?.fit());
$("#sil-save").addEventListener("click", async () => {
  if (!silCur) return;
  const bad = silEditor.validate();
  if (bad) { silInfo(bad); return; }
  const { uvToWorld } = await import("./polygon-editor.js");
  edits.polys.set(silCur.name, { key: silCur.key, polygon: uvToWorld(silCur.plane, silEditor.getPolygon()) });
  $("#sil-editor").hidden = true; $("#sil-limb").value = silCur.name; fillSilLimbs();
  silInfo(`Silueta de «${silCur.name}» guardada (${edits.polys.get(silCur.name).polygon.length} vértices): «Generar» la usa. Para volver a la propuesta automática, abrí el editor y tocá «Proponer silueta».`);
  silCur = null;
});
$("#sil-discard").addEventListener("click", () => { $("#sil-editor").hidden = true; silCur = null; silInfo("Cambios descartados."); });
// --- Recortes manuales (§8.8): polígono sobre un plano → extruir → restar/unir ---
let trimEditor = null, trimCur = null;
const trimInfo = (t) => { $("#rc-info").textContent = t; };
const OPS = { subtract: "restar", union: "unir" };
function fillTrimSelects() {
  const names = limbNames(), t = $("#rc-target"), p = $("#rc-plane"), kt = t.value, kp = p.value;
  t.replaceChildren(new Option("torso", "torso"), ...names.map((n) => new Option(n, n)));
  p.replaceChildren(new Option("plano de simetría", "simetria"), ...names.map((n) => new Option("plano de «" + n + "»", n)));
  if ([...t.options].some((o) => o.value === kt)) t.value = kt;
  if ([...p.options].some((o) => o.value === kp)) p.value = kp;
}
function renderTrims() {
  let n = 0; try { n = (JSON.parse(projText ?? "{}").trims ?? []).length; } catch { /* inválido */ }
  const li = edits.trims.map((t, i) => { const el = document.createElement("li"), b = document.createElement("button"); b.textContent = "Quitar"; b.type = "button"; b.disabled = running;
    b.addEventListener("click", () => { edits.trims.splice(i, 1); renderTrims(); }); el.append(t.label + " ", b); return el; });
  $("#rc-list").replaceChildren(...li);
  if (n && !trimCur) trimInfo(`El proyecto ya trae ${n} recorte(s); los de esta lista se suman.`);
}
$("#rc-open").addEventListener("click", () => {
  if (!stlBytes || !projText) { trimInfo("Cargá el STL y un proyecto para dibujar un recorte."); return; }
  const plane = $("#rc-plane").value;
  run(async () => {
    const project = await projectWithPicks();
    const d = await call("trim_editor", { project, plane });
    const { createPolygonEditor } = await import("./polygon-editor.js");
    trimEditor ??= createPolygonEditor($("#rc-canvas"), { onChange: (poly) => { const bad = poly.length >= 3 ? trimEditor.validate() : null; trimInfo(bad ?? `${poly.length} vértices.`); } });
    trimCur = { plane: { origin: d.origin, u: d.u, v: d.v, normal: d.normal, name: d.name }, key: frameKey(JSON.parse(projText)), target: $("#rc-target").value, planeName: plane };
    trimEditor.load({ silueta: d.silueta, polygon: [] });
    $("#rc-editor").hidden = false;
    trimInfo("Dibujá el polígono (mínimo 3 vértices) y tocá «Agregar recorte».");
  });
});
$("#rc-clear").addEventListener("click", () => trimEditor?.clear());
$("#rc-undo").addEventListener("click", () => trimEditor?.undo());
$("#rc-fit").addEventListener("click", () => trimEditor?.fit());
$("#rc-discard").addEventListener("click", () => { $("#rc-editor").hidden = true; trimCur = null; trimInfo("Recorte descartado."); });
$("#rc-add").addEventListener("click", async () => {
  if (!trimCur) return;
  const bad = trimEditor.validate();
  if (bad) { trimInfo(bad); return; }
  const dist = +$("#rc-dist").value;
  if (!(dist >= 0.5 && dist <= 200)) { trimInfo("El espesor tiene que estar entre 0,5 y 200 mm."); return; }
  const { uvToWorld } = await import("./polygon-editor.js");
  const poly = trimEditor.getPolygon(), op = $("#rc-op").value, pl = trimCur.plane;
  const label = `${trimCur.target} · ${OPS[op]} · ${trimCur.planeName === "simetria" ? "plano de simetría" : "plano de " + trimCur.planeName} · ${poly.length} vértices · ${dist} mm`;
  edits.trims.push({ key: trimCur.key, label, trim: { target: trimCur.target, plane: { name: pl.name, origin: pl.origin, normal: pl.normal },
    polygon: uvToWorld(pl, poly), distance: dist, symmetric: $("#rc-sym").checked, op, shape: "polygon", note: "dibujado en la página" } });
  $("#rc-editor").hidden = true; trimCur = null; renderTrims();
  trimInfo(`Recorte agregado (${edits.trims.length}): «Generar» lo aplica. Vale mientras no cambien la coronilla, el frente, la simetría o la altura de referencia.`);
});
// Atenuar la mitad opuesta al plano de simetría: no → «+» → «−» → no. Solo es la vista; el motor espeja solo.
let half = null;
function applyHalf() {
  if (!viewer) return;
  if (half && !edits.symPts) { half = null; $("#pickinfo").textContent = "Primero definí el plano de simetría."; }
  viewer.setHalf(edits.symPts ? planeFromPoints(...edits.symPts, "simetría") : null, half);
  $("#half").textContent = "Atenuar una mitad: " + (half === "+" ? "lado +" : half === "-" ? "lado −" : "no");
}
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
  if (!projText) { info("Cargá un proyecto (o un STL: se crea uno nuevo) antes de cambiar la altura."); return; }
  if (!Number.isFinite(mm) || mm < HEIGHT_RANGE[0] || mm > HEIGHT_RANGE[1]) { info(`La altura tiene que estar entre ${HEIGHT_RANGE[0]} y ${HEIGHT_RANGE[1]} mm.`); $("#fig-h").value = edits.refHeight ?? baseHeight(); return; }
  edits.refHeight = Math.abs(mm - baseHeight()) < 1e-9 ? null : mm;
  info(`Altura de la figura: ${mm} mm.` + (edits.polys.size || edits.trims.length ? " Las siluetas y los recortes que dibujaste antes se vuelven a proponer o se descartan (cambió el marco)." : ""));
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
    beforeReload: () => !running || confirm("Hay una acción en curso y recargar la página la corta. ¿Actualizar igual?"),
  });
  ui.check({ silent: true });
})();
