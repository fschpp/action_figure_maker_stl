// Barra contextual sobre el visor (VIS-4, `mode_bar.py` del escritorio): mientras se marcan puntos dice qué se está marcando y cuántos
// faltan, y ofrece «Quitar punto», «Cancelar» y «Más ▾» con la ayuda del modo. Aparece sola cuando empieza una selección y se va cuando
// termina o se cancela. En la web los puntos se aceptan solos al completar el último, por eso no hay «Aceptar».
import { t } from "./i18n.js";

// Cada modo de selección del visor: título y ayuda (claves de i18n). `mode` es lo que se le pasa a `viewer.startPicking`.
export const MODES = {
  sym: { title: "js.modo_sym", help: "js.ayuda_sym" },
  crown: { title: "js.modo_crown", help: "js.ayuda_crown" },
  arm: { title: "js.modo_arm", help: "js.ayuda_arm" },
  leg: { title: "js.modo_leg", help: "js.ayuda_leg" },
  head: { title: "js.modo_head", help: "js.ayuda_head" },
  waist: { title: "js.modo_waist", help: "js.ayuda_waist" },
  knee: { title: "js.modo_knee", help: "js.ayuda_knee" },
  elbow: { title: "js.modo_elbow", help: "js.ayuda_elbow" },
  floor_head: { title: "js.modo_floor_head", help: "js.ayuda_floor" },
  floor_waist: { title: "js.modo_floor_waist", help: "js.ayuda_floor" },
};

// Lo que muestra la barra para un estado de selección {mode, n, count} (o null: no hay barra). Puro: se prueba con Node.
export function describeMode(state) {
  if (!state) return null;
  const m = MODES[state.mode];
  return {
    title: m ? t(m.title) : t("js.modo_generico"),
    progress: state.n > 1 ? t("js.modo_progreso", { i: Math.min(state.count + 1, state.n), n: state.n }) : t("js.modo_un_clic"),
    help: t(m ? m.help : "js.ayuda_generica"),
    canUndo: state.count > 0,
  };
}

export function createModeBar(parent, { onUndo, onCancel }) {
  const bar = document.createElement("div");
  bar.id = "modebar"; bar.className = "modebar"; bar.hidden = true;
  bar.setAttribute("role", "status");
  bar.innerHTML = `<div class="mb-row"><strong class="mb-title"></strong><span class="mb-prog"></span>
    <button type="button" class="mb-undo"></button><button type="button" class="mb-cancel"></button><button type="button" class="mb-more" aria-expanded="false"></button></div>
    <p class="mb-help" hidden></p>`;
  parent.append(bar);
  const $ = (s) => bar.querySelector(s);
  let state = null, open = false;
  const setOpen = (v) => { open = v; $(".mb-help").hidden = !v; $(".mb-more").setAttribute("aria-expanded", String(v)); $(".mb-more").textContent = t(v ? "js.modo_menos" : "js.modo_mas"); };
  $(".mb-undo").addEventListener("click", () => onUndo());
  $(".mb-cancel").addEventListener("click", () => onCancel());
  $(".mb-more").addEventListener("click", () => setOpen(!open));
  function render(next = state) {
    state = next;
    const d = describeMode(state);
    bar.hidden = !d;
    if (!d) { setOpen(false); return; }
    $(".mb-title").textContent = d.title; $(".mb-prog").textContent = d.progress; $(".mb-help").textContent = d.help;
    $(".mb-undo").textContent = t("js.modo_quitar"); $(".mb-undo").disabled = !d.canUndo;
    $(".mb-cancel").textContent = t("js.modo_cancelar");
    setOpen(open);
  }
  window.addEventListener("afm-lang", () => render());
  return { render, el: bar };
}
