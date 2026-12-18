// «Bajar el catálogo de GitHub» (fase F3): lista los archivos de un repositorio público con la API de GitHub y baja solo los que
// el motor usa desde raw.githubusercontent.com. Las dos direcciones aceptan pedidos desde el navegador (CORS); los zips de los
// Releases no, por eso no se bajan zips. Lógica pura con `fetch` inyectable, para probarla con Node sin red.
import { t as tr } from "./i18n.js";
import { MAX_CATALOG_BYTES, MAX_FILE_BYTES, wantedFile } from "./armar.js";

export const API = "https://api.github.com";
export const RAW = "https://raw.githubusercontent.com";
const NAME = /^(?!\.+$)[A-Za-z0-9_.-]{1,100}$/;           // sin «.» ni «..» (no puede salirse de la ruta)
const REF = /^[A-Za-z0-9_.\/-]{1,100}$/;

// «dueño/repo», «dueño/repo@rama», «https://github.com/dueño/repo[.git]» o «…/tree/rama» → { owner, repo, ref } (ref null = rama por defecto).
export function parseRepo(text) {
  let t = String(text ?? "").trim(), ref = null;
  const url = /^https:\/\/github\.com\/([^/]+)\/([^/]+?)(?:\.git)?(?:\/tree\/([^?#]+))?\/?(?:[?#].*)?$/i.exec(t);
  if (url) { t = `${url[1]}/${url[2]}`; ref = url[3] ?? null; }
  else if (/^https?:\/\//i.test(t)) throw new Error(tr("js.gh_solo_github"));
  const at = t.indexOf("@");
  if (at >= 0) { ref = t.slice(at + 1) || null; t = t.slice(0, at); }
  const m = /^([^/]+)\/([^/]+?)(?:\.git)?$/.exec(t);
  if (!m || !NAME.test(m[1]) || !NAME.test(m[2])) throw new Error(tr("js.gh_formato"));
  if (ref !== null && (!REF.test(ref) || ref.split("/").includes("..") || ref.startsWith("/") || ref.endsWith("/"))) throw new Error(tr("js.gh_rama_mala", { ref }));
  return { owner: m[1], repo: m[2], ref };
}

const enc = (p) => p.split("/").map(encodeURIComponent).join("/");
export const rawUrl = ({ owner, repo }, ref, path) => `${RAW}/${owner}/${repo}/${enc(ref)}/${enc(path)}`;

async function getJson(fetchFn, url, what) {
  let r;
  try { r = await fetchFn(url, { headers: { accept: "application/vnd.github+json" }, credentials: "omit", referrerPolicy: "no-referrer" }); }
  catch { throw new Error(tr("js.gh_sin_conexion", { what })); }
  if (r.ok) return r.json();
  if (r.status === 404) throw new Error(tr("js.gh_no_encontro", { what }));
  if (r.status === 403 || r.status === 429) {
    const rest = r.headers?.get?.("x-ratelimit-remaining");
    const msg = await r.json().then((b) => String(b?.message ?? ""), () => "");          // si el navegador no deja leer el encabezado, el texto de GitHub lo dice
    throw new Error(rest === "0" || r.status === 429 || /rate limit/i.test(msg)
      ? tr("js.gh_limite")
      : tr("js.gh_rechazo", { what }));
  }
  throw new Error(tr("js.gh_http", { status: r.status, what }));
}

// → { ref, files: [{path, size}] (solo lo que usa el motor y entra en el navegador), omitidos: [{path, size}] (demasiado grandes) }
export async function listCatalog(spec, fetchFn = fetch.bind(globalThis)) {
  let ref = spec.ref;
  if (!ref) ref = (await getJson(fetchFn, `${API}/repos/${spec.owner}/${spec.repo}`, tr("js.gh_what_repo", { repo: `${spec.owner}/${spec.repo}` }))).default_branch;
  if (typeof ref !== "string" || !REF.test(ref)) throw new Error(tr("js.gh_sin_rama"));
  const tree = await getJson(fetchFn, `${API}/repos/${spec.owner}/${spec.repo}/git/trees/${encodeURIComponent(ref)}?recursive=1`, tr("js.gh_what_rama", { ref, repo: `${spec.owner}/${spec.repo}` }));
  if (tree.truncated) throw new Error(tr("js.gh_truncado"));
  const files = [], omitidos = [];
  for (const n of Array.isArray(tree.tree) ? tree.tree : []) {
    if (n?.type !== "blob" || typeof n.path !== "string" || !wantedFile(n.path)) continue;
    const size = Number.isInteger(n.size) ? n.size : 0;
    (size > MAX_FILE_BYTES ? omitidos : files).push({ path: n.path, size });
  }
  const total = files.reduce((a, f) => a + f.size, 0);
  if (total > MAX_CATALOG_BYTES) throw new Error(tr("js.gh_pesa", { mb: (total / 1048576).toFixed(0), max: MAX_CATALOG_BYTES / 1048576 }));
  return { ref, files, omitidos };
}

const LFS = "version https://git-lfs.github.com/spec";
const isLfsPointer = (b) => b.length < 400 && new TextDecoder().decode(b.subarray(0, LFS.length)) === LFS;

// Baja los archivos de `listCatalog` de a `concurrency`. → Map ruta → Uint8Array. `onProgress(hechos, total)` después de cada archivo.
export async function downloadCatalog(spec, listing, { fetchFn = fetch.bind(globalThis), concurrency = 6, onProgress = () => {} } = {}) {
  const out = new Map(), queue = [...listing.files];
  let done = 0, failure = null;
  const worker = async () => {
    while (!failure) {
      const f = queue.shift(); if (!f) return;
      try {
        let r;
        try { r = await fetchFn(rawUrl(spec, listing.ref, f.path), { credentials: "omit", referrerPolicy: "no-referrer" }); }
        catch { throw new Error(tr("js.gh_no_baja_red", { path: f.path })); }
        if (!r.ok) throw new Error(tr("js.gh_no_baja_http", { path: f.path, status: r.status }));
        const b = new Uint8Array(await r.arrayBuffer());
        if (isLfsPointer(b)) throw new Error(tr("js.gh_lfs", { path: f.path }));
        if (f.size && b.length !== f.size) throw new Error(tr("js.gh_incompleto", { path: f.path, got: b.length, size: f.size }));
        out.set(f.path, b); onProgress(++done, listing.files.length);
      } catch (e) { failure ??= e; }
    }
  };
  await Promise.all(Array.from({ length: Math.min(concurrency, queue.length) }, worker));
  if (failure) throw failure;
  return out;
}
