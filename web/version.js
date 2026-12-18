// ¿Estoy usando la última versión publicada o una vieja guardada en la caché del navegador?
//
// - build-info.js (generado por scripts/build_web.sh) dice qué versión se cargó en ESTA pestaña.
// - version.json (generado en el mismo build) dice qué versión está publicada AHORA; se pide salteando la caché.
// Si difieren, «Actualizar ahora» vuelve a bajar los archivos salteando la caché y recarga la página.

import { t, getLang } from "./i18n.js";

export const shortId = (commit) => (commit && commit !== "dev" ? String(commit).slice(0, 7) : "dev");

const LOCALES = { es: "es-AR", en: "en-GB", pt: "pt-BR" };
export function formatBuild(b) {
  if (!b || !b.commit) return t("js.ver_dev");
  const d = b.built_at ? new Date(b.built_at) : null;
  const when = d && !Number.isNaN(d.getTime()) ? d.toLocaleString(LOCALES[getLang()] ?? "es-AR", { dateStyle: "short", timeStyle: "short" }) : t("js.ver_fecha_desconocida");
  return t("js.ver_publicada", { id: shortId(b.commit), when });
}

// "unknown" (no hay con qué comparar) | "current" | "outdated" | "ahead" (la copia local es más nueva que la publicada)
export function compareBuilds(local, remote) {
  if (!local || !remote || !local.commit || !remote.commit || local.commit === "dev") return "unknown";
  if (local.commit === remote.commit) return "current";
  const l = Date.parse(local.built_at), r = Date.parse(remote.built_at);
  return Number.isFinite(l) && Number.isFinite(r) && l > r ? "ahead" : "outdated";
}

// Pide version.json salteando la caché del navegador (no-store) y la de la CDN (parámetro único).
export async function fetchRemote(url, { fetchFn = fetch, now = Date.now } = {}) {
  const r = await fetchFn(`${url}?t=${now()}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const v = await r.json();
  if (!v || typeof v.commit !== "string") throw new Error(t("js.ver_json_invalido"));
  return v;
}

// Vuelve a bajar cada archivo salteando la caché HTTP (cache: "reload" también la deja actualizada).
export async function refreshFiles(files, { fetchFn = fetch, base } = {}) {
  const res = await Promise.allSettled(files.map(async (f) => {
    const r = await fetchFn(new URL(f, base).href, { cache: "reload" });
    if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`);
    await r.arrayBuffer();     // consumir el cuerpo para que la entrada quede completa en la caché
  }));
  return { failed: res.map((x, i) => (x.status === "rejected" ? files[i] : null)).filter(Boolean) };
}

// Conecta el label y el botón. `el` = {label, button, status} (cualquier objeto con textContent / addEventListener).
export function initVersionUI({ el, build, versionUrl, base, fetchFn = fetch, reload = () => location.reload(), beforeReload = () => true }) {
  let remote = null, state = "unknown";
  // Lo que se ve se guarda como función: si cambia el idioma (evento «afm-lang») se vuelve a escribir.
  let shown = { status: () => "", btn: () => t("estado.buscar_actualizacion") };
  const redraw = () => { el.label.textContent = t("js.ver_label", { build: formatBuild(build) }); el.status.textContent = shown.status(); el.button.textContent = shown.btn(); };
  const render = (status, btn = () => t("estado.buscar_actualizacion")) => { shown = { status, btn }; redraw(); };
  redraw();
  globalThis.addEventListener?.("afm-lang", redraw);

  async function check({ silent = false } = {}) {
    render(() => t("js.ver_comprobando"));
    try {
      remote = await fetchRemote(versionUrl, { fetchFn });
    } catch (e) {
      state = "error";
      render(silent ? () => "" : () => t("js.ver_error", { detail: e.message }));
      return state;
    }
    state = compareBuilds(build, remote);
    if (state === "current") render(() => t("js.ver_actual"));
    else if (state === "outdated") render(() => t("js.ver_vieja", { build: formatBuild(remote) }), () => t("js.ver_actualizar"));
    else if (state === "ahead") render(() => t("js.ver_adelantada"));
    else render(() => t("js.ver_desconocida"));
    return state;
  }

  async function update() {
    render(() => t("js.ver_descargando"), () => t("js.ver_actualizar"));
    const { failed } = await refreshFiles(["./", ...(remote?.files ?? [])], { fetchFn, base });
    if (failed.length) render(() => t("js.ver_fallaron", { lista: failed.join(", ") }), () => t("js.ver_actualizar"));
    // Recargar corta lo que esté corriendo (una generación puede llevar muchos minutos): la página puede pedir confirmación.
    // Si se cancela, la versión nueva ya quedó en la caché y se aplica en la próxima recarga; el botón sigue disponible.
    if (!beforeReload()) { render(() => t("js.ver_descargada"), () => t("js.ver_actualizar")); return; }
    reload();
  }

  el.button.addEventListener("click", () => (state === "outdated" ? update() : check()));
  return { check, update, get state() { return state; } };
}
