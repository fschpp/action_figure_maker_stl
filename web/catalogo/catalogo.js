// Interfaz de la galería (D27). Todo texto del índice entra con textContent: el índice puede ser de un tercero (D33),
// así que nunca se arma HTML con sus datos. La lógica está en galeria.js (probada con Node).
import { DEFAULT_INDEX } from "./config.js";
import { IndexError, ORIGENES, TIPOS, badges, categoryFacet, downloadsText, facets, fmtSize, fromHash, hostAllowed, indexHost, installCommand, parseIndex, safeUrl, sameOrigin, search } from "./galeria.js";

const MAX_INDEX_BYTES = 8 * 1024 * 1024;       // un índice de miles de paquetes pesa unos pocos MB
const MAX_DESC_BYTES = 64 * 1024;

export function chooseIndexUrl(searchParams, base) {
  const given = searchParams.get("indice");
  if (given) { const u = safeUrl(given, base); return u ? u.href : null; }
  return DEFAULT_INDEX ? safeUrl(DEFAULT_INDEX, base)?.href ?? null : null;
}

async function getText(fetchFn, url, limit) {
  const r = await fetchFn(url, { cache: "no-cache", credentials: "omit", referrerPolicy: "no-referrer" });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const t = await r.text();
  if (t.length > limit) throw new Error("la respuesta es demasiado grande");
  return t;
}

export async function mount(root, { fetchFn = fetch.bind(globalThis), searchParams, base, location }) {
  const doc = root.ownerDocument;
  const $ = (id) => root.querySelector("#" + id);
  const el = (tag, cls, text) => { const n = doc.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const estado = $("estado");
  const say = (text, error = false) => { estado.hidden = !text; estado.textContent = text || ""; estado.classList.toggle("aviso-error", error); };

  const indexUrl = chooseIndexUrl(searchParams, base);
  if (!indexUrl) { say(searchParams.get("indice") ? "La dirección del índice no es válida (tiene que ser https)." : "Todavía no hay un índice configurado para esta página. Podés probar con otro usando ?indice=https://…/data/index.json.", true); $("filtros").hidden = true; return null; }

  let idx;
  try { idx = parseIndex(JSON.parse(await getText(fetchFn, indexUrl, MAX_INDEX_BYTES)), indexUrl); }
  catch (err) { say(err instanceof IndexError ? err.message : `No se pudo leer el índice (${err.message}). Probá más tarde.`, true); $("filtros").hidden = true; return null; }
  if (idx.avisos.length) say(idx.avisos.join(" · "));

  // Filtros
  const fill = (id, values, label = (v) => v) => values.forEach((v) => { const o = el("option", "", label(v)); o.value = v; $(id).append(o); });
  const f = facets(idx.entries);
  fill("f-tipo", f.tipos, (v) => TIPOS[v] ?? v); fill("f-categoria", categoryFacet(idx.entries)); fill("f-linea", f.lineas); fill("f-licencia", f.licencias);
  const filters = () => ({ texto: $("f-texto").value, tipo: $("f-tipo").value, categoria: $("f-categoria").value, linea: $("f-linea").value, licencia: $("f-licencia").value, orden: $("f-orden").value });

  let selected = fromHash(idx.entries, location.hash);
  const meta = (e) => [e.autor, e.licencia, e.linea ? e.linea.nombre : "", e.latest ? "v" + e.latest.version : ""].filter(Boolean).join(" · ");

  function renderList() {
    const rows = search(idx.entries, filters());
    const ul = $("lista"); ul.replaceChildren();
    $("cuenta").textContent = rows.length === 1 ? "1 paquete" : `${rows.length} paquetes`;
    if (!rows.length) ul.append(el("li", "vacio", "Ningún paquete coincide con los filtros."));
    for (const e of rows) {
      const li = el("li"), b = el("button", "tarjeta"); b.type = "button";
      if (selected && selected.folder === e.folder) b.setAttribute("aria-current", "true");
      let thumb;
      if (e.portada) { thumb = el("img", "miniatura"); thumb.src = e.portada; thumb.alt = ""; thumb.loading = "lazy"; thumb.referrerPolicy = "no-referrer"; }
      else thumb = el("div", "miniatura");
      const tags = el("div", "etiquetas");
      for (const t of badges(e)) tags.append(el("span", "etiqueta " + t.clave, t.texto));
      b.append(thumb, el("span", "tit", e.nombre), el("span", "sub", `${TIPOS[e.tipo] ?? e.tipo} · ${meta(e)}`), tags);
      b.addEventListener("click", () => select(e));
      li.append(b); ul.append(li);
    }
  }

  function row(dl, k, v) { if (v) { dl.append(el("dt", "", k), el("dd", "", v)); } }

  async function renderDetail() {
    const box = $("detalle");
    if (!selected) { box.hidden = true; return; }
    const e = selected, mine = e;
    box.hidden = false; box.replaceChildren();
    box.append(el("h2", "", e.nombre), el("p", "meta", `${TIPOS[e.tipo] ?? e.tipo} · ${meta(e)}`));
    const tags = el("div", "etiquetas"); for (const t of badges(e)) tags.append(el("span", "etiqueta " + t.clave, t.texto)); box.append(tags);
    if (e.portada) { const img = el("img", "portada"); img.src = e.portada; img.alt = `Portada de ${e.nombre}`; img.referrerPolicy = "no-referrer"; box.append(img); }
    if (e.descripcion) box.append(el("p", "", e.descripcion));
    const dl = el("dl");
    row(dl, "Autor", e.autor); row(dl, "Licencia", e.licencia); row(dl, "Origen", ORIGENES[e.origen] ?? e.origen);
    row(dl, "Línea", e.linea ? `${e.linea.nombre}${e.linea.altura_mm ? ` (${e.linea.altura_mm} mm)` : ""}` : "");
    row(dl, "Categorías", e.categorias.join(", ")); row(dl, "Etiquetas", e.etiquetas.join(", "));
    row(dl, "Descargas", downloadsText(e)); row(dl, "Motor", e.motor); row(dl, "Requiere", e.requiere.join(", ")); row(dl, "Incompatible con", e.conflicts.join(", "));
    if (e.latest) { row(dl, "Última versión", `${e.latest.version}${e.latest.publicado ? ` · ${e.latest.publicado.slice(0, 10)}` : ""}`); row(dl, "Tamaño", fmtSize(e.latest.tamano)); row(dl, "SHA-256", e.latest.sha256); }
    box.append(dl);

    const acc = el("div", "acciones");
    if (e.latest && e.latest.bloqueo) box.append(el("p", "aviso aviso-error", `Esta versión no se puede instalar: ${e.latest.bloqueo}.`));
    else if (e.latest && e.latest.url) { const a = el("a", "boton", `Descargar .zip (${fmtSize(e.latest.tamano)})`); a.href = e.latest.url; a.rel = "noopener noreferrer"; acc.append(a); }
    const gh = e.github ? safeUrl(`https://github.com/${e.github}`) : null;
    if (gh) { const a = el("a", "boton", "Ver en GitHub"); a.href = gh.href; a.rel = "noopener noreferrer"; acc.append(a); }
    if (acc.childElementCount) box.append(acc);

    box.append(el("h3", "", "Instalar en la app"));
    box.append(el("p", "hint", "La app de escritorio baja el paquete, comprueba su SHA-256 contra el del índice y te muestra qué agrega antes de escribir nada. En una terminal:"));
    const cmd = el("code", "cmd", installCommand(e, indexUrl)); box.append(cmd);
    const copy = el("button", "", "Copiar comando"); copy.type = "button";
    copy.addEventListener("click", async () => { try { await root.ownerDocument.defaultView.navigator.clipboard.writeText(cmd.textContent); copy.textContent = "Copiado"; } catch { copy.textContent = "Seleccioná el texto y copialo"; } });
    box.append(copy);
    box.append(el("p", "hint", "Listado no verificado: el índice no revisa a mano el contenido de cada paquete."));

    // Descripción larga: solo del propio índice, como texto plano.
    if (e.descripcionUrl && sameOrigin(e.descripcionUrl, indexUrl) && hostAllowed(e.descripcionUrl, indexUrl)) {
      const det = el("details"); det.append(el("summary", "", "Descripción completa"));
      const pre = el("pre", "descripcion", "Cargando…"); det.append(pre); box.append(det);
      det.addEventListener("toggle", async () => {
        if (!det.open || pre.dataset.listo) return;
        try { const t = await getText(fetchFn, e.descripcionUrl, MAX_DESC_BYTES); if (selected === mine) { pre.textContent = t; pre.dataset.listo = "1"; } }
        catch { pre.textContent = "No se pudo cargar la descripción."; }
      });
    }
  }

  function select(e) {
    selected = e;
    if (location.hash !== "#" + e.folder) location.hash = e.folder;
    renderList(); renderDetail();
  }

  for (const id of ["f-texto", "f-tipo", "f-categoria", "f-linea", "f-licencia", "f-orden"]) $(id).addEventListener(id === "f-texto" ? "input" : "change", renderList);
  const win = doc.defaultView;
  win.addEventListener("hashchange", () => { selected = fromHash(idx.entries, location.hash); renderList(); renderDetail(); });
  $("pie").textContent = `Índice: ${indexHost(indexUrl)}${idx.generado ? ` · generado ${idx.generado}` : ""}`;
  renderList(); renderDetail();
  return idx;
}

if (typeof document !== "undefined" && document.getElementById("lista")) {
  mount(document.body, { searchParams: new URLSearchParams(location.search), base: location.href, location });
}
