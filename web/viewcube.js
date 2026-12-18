// Cubo de vista (G2): un cubo CSS 3D en la esquina del visor que gira junto con la cámara; un clic en una cara lleva la cámara a esa vista
// (como el cubo del escritorio). La matemática es pura (`faceTransforms`) para probarla con Node; `createViewCube` solo arma el DOM.

import { t } from "./i18n.js";

// Cada cara: normal hacia afuera (n), «abajo» en pantalla (d) y «derecha» (r), en el mundo (Z arriba, el frente mira a −Y), de modo que
// vista desde afuera se lee derecha. Siempre n = d × r.
export const FACES = [
  { name: "front", label: "js.cara_front", r: [1, 0, 0], d: [0, 0, -1], n: [0, -1, 0] },
  { name: "back", label: "js.cara_back", r: [-1, 0, 0], d: [0, 0, -1], n: [0, 1, 0] },
  { name: "right", label: "js.cara_right", r: [0, 1, 0], d: [0, 0, -1], n: [1, 0, 0] },
  { name: "left", label: "js.cara_left", r: [0, -1, 0], d: [0, 0, -1], n: [-1, 0, 0] },
  { name: "top", label: "js.cara_top", r: [1, 0, 0], d: [0, -1, 0], n: [0, 0, 1] },
  { name: "bottom", label: "js.cara_bottom", r: [-1, 0, 0], d: [0, -1, 0], n: [0, 0, -1] },
];

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
// Vector del mundo → espacio de CSS (x derecha, y abajo, z hacia quien mira) con los ejes de la cámara [derecha(3), arriba(3), atrás(3)].
export function toCss(basis, v) {
  return [dot(basis.slice(0, 3), v), -dot(basis.slice(3, 6), v), dot(basis.slice(6, 9), v)];
}
// matrix3d de cada cara (columnas: derecha, abajo, normal; traslación: normal × mitad del lado) y si mira hacia quien mira (z > 0).
export function faceTransforms(basis, size) {
  return FACES.map((f) => {
    const r = toCss(basis, f.r), d = toCss(basis, f.d), n = toCss(basis, f.n), h = size / 2;
    const m = [...r, 0, ...d, 0, ...n, 0, n[0] * h, n[1] * h, n[2] * h, 1].map((x) => +x.toFixed(5));
    return { name: f.name, label: t(f.label), matrix: `matrix3d(${m.join(",")})`, facing: n[2] > 0.05, depth: n[2] };
  });
}

export function createViewCube(host, { size = 56, onView = () => {}, onFit = () => {} } = {}) {
  const box = document.createElement("div"); box.className = "viewcube";
  const cube = document.createElement("div"); cube.className = "viewcube-cubo";
  cube.style.cssText = `width:${size}px;height:${size}px;`;
  const faces = new Map();
  for (const f of FACES) {
    const el = document.createElement("button");
    el.type = "button"; el.className = "viewcube-cara"; el.dataset.cara = f.name;
    el.style.cssText = `width:${size}px;height:${size}px;left:0;top:0;`;
    el.addEventListener("click", () => onView(f.name));
    cube.append(el); faces.set(f.name, el);
  }
  const fit = document.createElement("button");
  fit.type = "button"; fit.className = "viewcube-fit"; fit.id = "fit";
  fit.addEventListener("click", onFit);
  const relabel = () => {
    for (const f of FACES) { const el = faces.get(f.name); el.textContent = t(f.label); el.title = t("js.vista", { cara: t(f.label) }); }
    fit.textContent = t("js.encuadrar"); fit.title = t("js.encuadrar_ayuda");
  };
  relabel(); globalThis.addEventListener?.("afm-lang", relabel);       // el idioma puede llegar después de armar el cubo
  box.append(cube, fit); host.append(box);
  return {
    update(basis) {
      for (const t of faceTransforms(basis, size)) {
        const el = faces.get(t.name);
        el.style.transform = t.matrix; el.dataset.frente = t.facing ? "1" : "0";
        el.tabIndex = t.facing ? 0 : -1;
      }
    },
    el: box,
  };
}
