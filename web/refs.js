// Archivos que un proyecto de escritorio cita por ruta (cabeza de reemplazo, mano, pie) y cosas que la web no soporta.
// Espejo de `afm.webapi._referenced_files` / `_unsupported`: el motor es quien decide al generar; esto solo permite listar
// lo que falta SIN cargar Pyodide. Una prueba (web/tests/engine_node.mjs) compara ambos con el mismo proyecto.

import { t } from "./i18n.js";
const FIELDS = [["head", "replacement_path", "js.ref_cabeza"], ["hand", "path", "js.ref_mano"], ["foot", "path", "js.ref_pie"]];

export const baseName = (p) => String(p).replace(/\\/g, "/").split("/").pop();

// → { archivos: [{campo, archivo, opcional}], bloqueos: [texto], avisos: [texto] }
export function referencedFiles(project) {
  const archivos = [];
  for (const [obj, key, descKey] of FIELDS) {
    const desc = t(descKey);
    const ruta = project?.[obj]?.[key];
    if (!ruta) continue;
    const nombre = baseName(ruta);
    archivos.push({ campo: desc, archivo: nombre, opcional: false });
    if (obj !== "head") archivos.push({ campo: t("js.ref_medidas", { campo: desc }), archivo: nombre.replace(/\.[^.]*$/, "") + ".mano.json", opcional: true });
  }
  const bloqueos = [], avisos = [];
  if (project?.parts && Object.keys(project.parts).length) bloqueos.push(t("js.ref_parts"));
  if (project?.accesorios?.length) bloqueos.push(t("js.ref_accesorios"));
  if (project?.color) avisos.push(t("js.ref_color"));
  if (project?.head?.replacement_color_path) avisos.push(t("js.ref_cabeza_fbx"));
  return { archivos, bloqueos, avisos };
}

// Lo que impide generar y el motivo, dado el proyecto y los nombres ya adjuntos ("" si se puede).
export function refsProblem(project, attached) {
  const { archivos, bloqueos } = referencedFiles(project);
  if (bloqueos.length) return t("js.ref_no_soporta", { lista: bloqueos.join("; ") });
  const faltan = archivos.filter((a) => !a.opcional && !attached.has(a.archivo)).map((a) => `«${a.archivo}»`);
  return faltan.length ? t("js.ref_falta_adjuntar", { lista: faltan.join(", ") }) : "";
}
