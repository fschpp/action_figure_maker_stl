// Autoguardado de la sesión (HDR-9): en el navegador perder la pestaña es más probable que en el escritorio (se recarga, se descarta por memoria,
// se cierra sin querer). Se guarda en IndexedDB lo que se perdería —el proyecto abierto, lo elegido en el visor y el STL— y al volver a abrir la
// página se ofrece recuperarlo. Todo queda en el navegador de quien lo usa; nada sale de su equipo.
// Cualquier falla de IndexedDB (ventana privada, datos bloqueados) se ignora: la página funciona igual, solo sin autoguardado.
import { t, tn } from "./i18n.js";
const DB = "afm-sesion", STORE = "s";

function open() {
  return new Promise((res, rej) => {
    if (typeof indexedDB === "undefined") return rej(new Error("sin IndexedDB"));
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
    r.onblocked = () => rej(new Error(t("js.idb_bloqueada")));
  });
}
async function op(mode, fn) {
  const db = await open();
  try {
    return await new Promise((res, rej) => {
      const tx = db.transaction(STORE, mode);
      const out = fn(tx.objectStore(STORE));
      tx.oncomplete = () => res(out?.result);
      tx.onerror = tx.onabort = () => rej(tx.error);
    });
  } finally { db.close(); }
}
const put = (k, v) => op("readwrite", (s) => s.put(v, k));
const get = (k) => op("readonly", (s) => s.get(k));
const del = (k) => op("readwrite", (s) => s.delete(k));

// `sesion`: { projText, projName, stlFileName, edits, conStl } (texto; `conStl`: la sesión tiene un STL guardado); `stl`: { name, bytes } si hay que (re)escribirlo
// o null si ya está guardado el mismo: se escribe aparte y solo cuando cambia (puede pesar decenas de MB).
export async function guardarSesion(sesion, stl = null) {
  try {
    if (stl) await put("stl", stl);
    await put("sesion", { ...sesion, t: Date.now() });
    return true;
  } catch { return false; }
}
export async function leerSesion() {
  try {
    const s = await get("sesion");
    if (!s) return null;
    return { ...s, stl: s.conStl ? (await get("stl")) ?? null : null };
  } catch { return null; }
}
export async function borrarSesion() {
  try { await del("sesion"); await del("stl"); return true; } catch { return false; }
}

// «hace 3 minutos» para el aviso de recuperar.
export function hace(desde, ahora = Date.now()) {
  const s = Math.max(0, Math.round((ahora - desde) / 1000));
  if (s < 90) return t("js.hace_momento");
  const m = Math.round(s / 60);
  if (m < 60) return t("js.hace_minutos", { n: m });
  const h = Math.round(m / 60);
  if (h < 36) return tn("js.hace_horas", h);
  const d = Math.round(h / 24);
  return t("js.hace_dias", { n: d });
}
