// Archivos que un proyecto de escritorio cita por ruta (cabeza de reemplazo, mano, pie) y cosas que la web no soporta.
// Espejo de `afm.webapi._referenced_files` / `_unsupported`: el motor es quien decide al generar; esto solo permite listar
// lo que falta SIN cargar Pyodide. Una prueba (web/tests/engine_node.mjs) compara ambos con el mismo proyecto.

const FIELDS = [["head", "replacement_path", "cabeza de reemplazo"], ["hand", "path", "mano estándar"], ["foot", "path", "pie estándar"]];

export const baseName = (p) => String(p).replace(/\\/g, "/").split("/").pop();

// → { archivos: [{campo, archivo, opcional}], bloqueos: [texto], avisos: [texto] }
export function referencedFiles(project) {
  const archivos = [];
  for (const [obj, key, desc] of FIELDS) {
    const ruta = project?.[obj]?.[key];
    if (!ruta) continue;
    const nombre = baseName(ruta);
    archivos.push({ campo: desc, archivo: nombre, opcional: false });
    if (obj !== "head") archivos.push({ campo: desc + " (medidas)", archivo: nombre.replace(/\.[^.]*$/, "") + ".mano.json", opcional: true });
  }
  const bloqueos = [], avisos = [];
  if (project?.parts && Object.keys(project.parts).length) bloqueos.push("piezas de catálogo (parts): la web no tiene el catálogo; sin ellas la figura sería otra");
  if (project?.accesorios?.length) bloqueos.push("accesorios del catálogo: la web no tiene el catálogo");
  if (project?.color) avisos.push("el proyecto tiene color (FBX o roles): la web genera solo la geometría, sin color");
  if (project?.head?.replacement_color_path) avisos.push("la cabeza de reemplazo trae su FBX de color: la web no lo usa");
  return { archivos, bloqueos, avisos };
}

// Lo que impide generar y el motivo, dado el proyecto y los nombres ya adjuntos ("" si se puede).
export function refsProblem(project, attached) {
  const { archivos, bloqueos } = referencedFiles(project);
  if (bloqueos.length) return "el proyecto usa algo que la web no soporta: " + bloqueos.join("; ");
  const faltan = archivos.filter((a) => !a.opcional && !attached.has(a.archivo)).map((a) => `«${a.archivo}»`);
  return faltan.length ? "falta adjuntar " + faltan.join(", ") : "";
}
