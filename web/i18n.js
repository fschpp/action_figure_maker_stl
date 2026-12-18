// Idioma de la página (HDR-7): español (origen), inglés y portugués, como el programa de escritorio.
// Los textos viven en web/i18n/<idioma>.json (claves planas; `%{variable}` para variables, igual que afm.i18n) y el HTML lleva el texto
// en español dentro, marcado con data-i18n / data-i18n-title / data-i18n-placeholder / data-i18n-aria-label (data-i18n-html: el texto trae
// marcas como <code> o <a>). Si a un idioma le falta una clave se muestra el español. `tests/i18n_node.mjs` comprueba que los tres
// archivos tengan las mismas claves y variables y que el español coincida con el HTML.
export const LANGS = { es: "Español", en: "English", pt: "Português" };
const SOURCE = "es", STORAGE_KEY = "afm-lang";
const dicts = {};
let lang = SOURCE;
let settle = () => {};
const readyP = new Promise((r) => { settle = r; });
// Se cumple cuando los textos ya se bajaron (o cuando falló bajarlos: entonces `t()` devuelve la clave, pero nadie queda esperando).
export const whenReady = () => readyP;
export const isReady = () => !!dicts[SOURCE];     // los textos ya se bajaron (antes `t()` devuelve la clave)
// Para las pruebas en Node (no hay página ni fetch): se dan los textos ya leídos, p. ej. useDicts({ es: {...}, en: {...} }, "en").
export function useDicts(d, code = SOURCE) { for (const [k, v] of Object.entries(d)) dicts[k] = v; lang = code; settle(); }

export const getLang = () => lang;
export function normalize(code) {
  const base = String(code ?? "").replace("_", "-").split("-")[0].toLowerCase();
  return base in LANGS ? base : null;
}
// ?lang=xx de la dirección > lo que se eligió antes en este navegador > idioma del navegador > español.
export function detectLang({ search = "", stored = null, navigatorLanguages = [] } = {}) {
  const q = normalize(new URLSearchParams(search).get("lang"));
  if (q) return q;
  const s = normalize(stored);
  if (s) return s;
  for (const l of navigatorLanguages) { const n = normalize(l); if (n) return n; }
  return SOURCE;
}
export function interpolate(text, vars = {}) {
  return String(text).replace(/%\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)).replace(/%%/g, "%");
}
export function translate(dict, key, vars) {
  const v = dict?.[lang]?.[key] ?? dict?.[SOURCE]?.[key];
  return interpolate(v ?? key, vars);
}
export const t = (key, vars) => translate(dicts, key, vars);
// Plural: `key.uno` si n es 1 y `key.otros` si no; `%{n}` ya viene puesto.
export const tn = (key, n, vars) => t(`${key}.${n === 1 ? "uno" : "otros"}`, { n, ...vars });

async function load(code) {
  if (dicts[code]) return;
  const r = await fetch(new URL(`./i18n/${code}.json`, import.meta.url));
  if (!r.ok) throw new Error(`i18n/${code}.json: HTTP ${r.status}`);
  dicts[code] = await r.json();
}

// Pone los textos en el idioma actual (todo el documento o un trozo que se acaba de crear).
export function applyI18n(root = document) {
  for (const el of root.querySelectorAll("[data-i18n]")) {
    const v = t(el.dataset.i18n);
    if (el.hasAttribute("data-i18n-html")) { if (el.innerHTML !== v) el.innerHTML = v; } else if (el.textContent !== v) el.textContent = v;
  }
  for (const attr of ["title", "placeholder", "aria-label"]) {
    for (const el of root.querySelectorAll(`[data-i18n-${attr}]`)) el.setAttribute(attr, t(el.getAttribute(`data-i18n-${attr}`)));
  }
}

// Solo los textos (sin document): lo usa el worker del motor, que no tiene página.
export async function loadLang(code) {
  const next = normalize(code) ?? SOURCE;
  await load(SOURCE);
  if (next !== SOURCE) await load(next);
  lang = next;
  return lang;
}

export async function setLang(code, { remember = true } = {}) {
  await loadLang(code);
  document.documentElement.lang = lang;
  if (remember) { try { localStorage.setItem(STORAGE_KEY, lang); } catch { /* sin almacenamiento: vale solo en esta sesión */ } }
  applyI18n();
  document.title = t("app.title");
  window.dispatchEvent(new CustomEvent("afm-lang", { detail: lang }));
  return lang;
}

export async function initI18n() {
  let stored = null;
  try { stored = localStorage.getItem(STORAGE_KEY); } catch { /* ídem */ }
  const code = detectLang({ search: location.search, stored, navigatorLanguages: navigator.languages ?? [navigator.language] });
  // En español el HTML ya está en español: solo hace falta el JSON para t() desde el código (se baja igual, es chico).
  try { await setLang(code, { remember: false }); } catch (e) { console.warn("idioma:", e.message); }
  settle();
  return lang;
}
