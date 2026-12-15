// «Siguiente pendiente» (VIS-2): el primer paso del flujo que pide atención, empezando después del actual y dando la vuelta.
// Mismas reglas que `afm.gui.step_state.next_pending`: el flujo es figura → planos → miembros → parámetros → recortes → generar;
// parámetros y recortes son «info» en el escritorio (valores por defecto o ninguno no es algo pendiente) y el resto de los pasos
// (catálogo, probetas, perfiles) es opcional: no se saltan a ellos.
export const FLOW = ["figura", "planos", "miembros", "parametros", "recortes", "generar"];
const SOLO_INFO = new Set(["parametros", "recortes"]);
const ATENCION = new Set(["pend", "aviso", "viejo", "listo"]);     // en el escritorio: todo, warn, stale, ready

export function nextPending(states, current = null) {
  const keys = FLOW.filter((k) => !SOLO_INFO.has(k) && ATENCION.has(states[k]));
  if (!keys.length) return null;
  const i = FLOW.indexOf(current);
  if (i >= 0) {
    const after = keys.filter((k) => FLOW.indexOf(k) > i);
    if (after.length) return after[0];
  }
  return keys[0];
}
