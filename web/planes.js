// Plano por 3 puntos: misma matemática que afm.planes.Plane.from_points (sin DOM ni three.js, para probarlo en Node).
import { t } from "./i18n.js";
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => Math.hypot(a[0], a[1], a[2]);

export function planeFromPoints(p0, p1, p2, name = "") {
  const n = cross(sub(p1, p0), sub(p2, p0));
  const len = norm(n);
  if (len < 1e-9) throw new Error(t("js.plano_colineales"));
  return { name, origin: [...p0], normal: n.map((x) => x / len) };
}

// Formato de `Plane` en el .proyecto (project.py: {"name", "origin", "normal"}).
export const planeToJson = (pl) => ({ name: pl.name, origin: pl.origin, normal: pl.normal });

// Fusiona lo elegido en el visor con un proyecto base (objeto o texto) y devuelve el texto del proyecto.
// `edits`: {symmetry?: plano, crown_z?: número, front?: "+Y"|"-Y"}. Los miembros (siluetas) vienen del proyecto base.
export function mergeProject(base, edits) {
  const p = typeof base === "string" ? JSON.parse(base) : structuredClone(base);
  if (edits.symmetry) p.symmetry = planeToJson(edits.symmetry);
  if (edits.crown_z != null) p.crown_z = edits.crown_z;
  if (edits.front) p.front = edits.front;
  return JSON.stringify(p, null, 2);
}

// Lleva puntos del STL crudo al marco de la figura: figura = k·archivo + offset (`figure_frame` del motor).
// Los planos del .proyecto están en ese marco; los puntos que se eligen en el visor, en el del archivo.
// «Frente hacia −Y»: el motor gira la figura 180° sobre Z (x, y → −x, −y) antes de usar los planos (cli.run, `Session._rebuild_frames`), así que los
// planos del proyecto están en la figura ya girada. Es su propia inversa.
export const flipFront = (pts) => pts.map(([x, y, z]) => [-x, -y, z]);

// Del STL crudo al marco del proyecto: escala y centrado (`frame`) y, con frente −Y, el giro.
export const toFigure = (pts, { k, offset }, front = "+Y") => {
  const fig = pts.map((p) => p.map((x, i) => k * x + offset[i]));
  return front === "-Y" ? flipFront(fig) : fig;
};

// «Simetría automática (x = 0)» (PLA-1, `Session.auto_symmetry`): el plano x = 0 del marco de la figura, con normal +X como en el escritorio. Devuelve 3 puntos
// del STL CRUDO (los que guarda `edits.symPts`) que, convertidos con `toFigure`, caen sobre ese plano en pies, y a `side` mm hacia atrás y hacia arriba.
export function autoSymmetryPoints(frame, refHeight, front = "+Y") {
  const side = Math.max(10, 0.4 * refHeight);
  const q = [[0, 0, 0], [0, side, 0], [0, 0, side]];          // en el marco del proyecto: (q1-q0) × (q2-q0) = +X
  const fig = front === "-Y" ? flipFront(q) : q;
  return fig.map((p) => p.map((x, i) => (x - frame.offset[i]) / frame.k));
}
