// Editor 2D del pasador (MIE-9, como el modo PIN del escritorio): la cara de contacto del miembro vista de frente y el pasador
// como un círculo que se pone con un clic, se arrastra o se ajusta con las flechas (0,1 mm; Mayús 1 mm).
// Coordenadas del modelo: (u, v) del plano de la cara, en mm. La parte pura (sin DOM) se prueba en Node: web/tests/pin_node.mjs.
import { bounds, fitView, toScreen, toModel, zoomAt } from "./polygon-editor.js";

export const NUDGE_MM = 0.1;            // paso de las flechas (Mayús = 10 veces más), igual que `NUDGE_MM` del escritorio

// Huella de la cara: `[{exterior, holes}]` en (u, v). Distancia de un punto al borde (exteriores y agujeros) y si cae dentro (par-impar).
function segDist(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
  const t = l2 === 0 ? 0 : Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}
function inRing(p, ring) {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
export function faceDistance(face, uv) {
  let d = Infinity, inside = false;
  for (const g of face) {
    const rings = [g.exterior, ...(g.holes ?? [])];
    for (const r of rings) for (let i = 0; i + 1 < r.length; i++) d = Math.min(d, segDist(uv, r[i], r[i + 1]));
    if (inRing(uv, g.exterior) && !(g.holes ?? []).some((h) => inRing(uv, h))) inside = true;
  }
  return { inside, dist: d };
}

// Como `limbs.pin_fit` + `pin_ghost.evaluate_pin`: margen entre el vástago y el borde (negativo: sobresale), nivel y Ø máximo que cabe ahí.
export function pinFit(face, uv, shaftD, minWall) {
  const { inside, dist } = faceDistance(face, uv);
  const margin = (inside ? dist : -dist) - shaftD / 2;
  const level = !inside || margin < 0 ? "no" : margin < minWall ? "aviso" : "ok";
  return { inside, margin, level, maxShaft: inside ? 2 * dist : 0 };
}

// El vástago tiene que tocar la cara: con el centro a más de un diámetro del borde (por fuera) no entra ni rozando (`Session.set_limb_pin`).
export const touchesFace = (fit, shaftD) => fit.margin > -shaftD;

export const nudged = (uv, du, dv, big = false) => [uv[0] + du * NUDGE_MM * (big ? 10 : 1), uv[1] + dv * NUDGE_MM * (big ? 10 : 1)];

// Pasador del cuello o de la cintura: solo se mueve por una recta de la cara, `line = {p0, d}` en (u, v) con `d` unitaria apuntando hacia adelante.
export function snapLine(line, uv) {
  const t = (uv[0] - line.p0[0]) * line.d[0] + (uv[1] - line.p0[1]) * line.d[1];
  return [line.p0[0] + line.d[0] * t, line.p0[1] + line.d[1] * t];
}
// Flechas sobre la recta: derecha / arriba = adelante, izquierda / abajo = atrás (`Controller.nudge_head_pin`: du + dv pasos).
export const nudgedLine = (line, uv, du, dv, big = false) => snapLine(line, nudged(uv, line.d[0] * (du + dv), line.d[1] * (du + dv), big));
// Cuánto está `uv` corrido de `ref` sobre la recta (mm; + = adelante).
export const offsetOnLine = (line, uv, ref) => (uv[0] - ref[0]) * line.d[0] + (uv[1] - ref[1]) * line.d[1];

// Lado de la celda del barrido del mapa de calor (o paso sobre la recta): la menor distancia entre dos puntos distintos; 1 mm si no se puede saber.
export function heatStep(puntos) {
  const pts = Object.values(puntos ?? {}).flat();
  let best = Infinity;
  for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) { const d = Math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]); if (d > 1e-6 && d < best) best = d; }
  return Number.isFinite(best) ? best : 1;
}

// (u, v) → 3D sobre el plano de la cara (`origin`, `u`, `v` como los devuelve `pin_editor`).
export const uvToPoint = (plane, uv) => [0, 1, 2].map((k) => plane.origin[k] + uv[0] * plane.u[k] + uv[1] * plane.v[k]);

// ------------------------------------------------------------------------------------------------------------------
// Controlador del canvas (necesita DOM). `state` = { face, pin: {shaft_d, head_d}, clearance, min_wall, center, onChange(uv) }.
export function createPinEditor(canvas, { onMove = () => {}, onSnap = () => {}, onHeat = () => {} } = {}) {
  const ctx = canvas.getContext("2d");
  let span = null, line = null, heat = null, face = [], pin = { shaft_d: 3, head_d: 6 }, clearance = 0.3, minWall = 0.8, center = [0, 0], view = { s: 1, ox: 0, oy: canvas.height }, drag = null;
  const COLORS = { face: "#cfd6dd", line: "#8892a0", ok: "#2fbf4a", aviso: "#f2c230", no: "#e03a3a", cross: "#334" };

  const pos = (ev) => { const r = canvas.getBoundingClientRect(); return [(ev.clientX - r.left) * (canvas.width / r.width), (ev.clientY - r.top) * (canvas.height / r.height)]; };
  const path = (ring) => ring.forEach((p, i) => { const [x, y] = toScreen(view, p); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
  const circle = (uv, d, fill, stroke, dash = []) => {
    const [x, y] = toScreen(view, uv);
    ctx.beginPath(); ctx.arc(x, y, (d / 2) * view.s, 0, 2 * Math.PI);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    ctx.setLineDash(dash); ctx.strokeStyle = stroke; ctx.lineWidth = 2; ctx.stroke(); ctx.setLineDash([]);
  };
  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "#667"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(16, canvas.height - 16); ctx.lineTo(16 + 10 * view.s, canvas.height - 16); ctx.stroke();   // regla de 10 mm
    ctx.fillStyle = "#667"; ctx.font = "11px sans-serif"; ctx.fillText("10 mm", 16, canvas.height - 22);
    for (const g of face) {
      ctx.beginPath(); path(g.exterior); ctx.closePath(); for (const h of g.holes ?? []) { path(h); ctx.closePath(); }
      ctx.fillStyle = COLORS.face; ctx.fill("evenodd"); ctx.strokeStyle = COLORS.line; ctx.lineWidth = 1.5; ctx.stroke();
    }
    if (heat) {                                                                           // mapa de calor del catálogo: un punto por celda del barrido
      const r = Math.max(2, Math.min(7, heat.step * view.s * 0.42));
      for (const nivel of ["no", "aviso", "ok"]) for (const p of heat.puntos[nivel] ?? []) { const [x, y] = toScreen(view, p); ctx.fillStyle = COLORS[nivel] + "8c"; ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill(); }
    }
    if (line && span) {                                                                  // la recta por la que se mueve el pasador (cuello, cintura)
      ctx.strokeStyle = "#445"; ctx.lineWidth = 2; ctx.setLineDash([2, 5]); ctx.beginPath();
      const a = toScreen(view, [line.p0[0] + line.d[0] * span[0], line.p0[1] + line.d[1] * span[0]]), b = toScreen(view, [line.p0[0] + line.d[0] * span[1], line.p0[1] + line.d[1] * span[1]]);
      ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); ctx.setLineDash([]);
    }
    const lvl = pinFit(face, center, pin.shaft_d, minWall).level, col = COLORS[lvl];
    circle(center, pin.head_d, null, "#667", [6, 4]);                                    // la cabeza (va del otro lado: contorno)
    circle(center, pin.shaft_d + 2 * clearance, null, col, [3, 3]);                      // el hueco del torso: vástago + holgura
    circle(center, pin.shaft_d, col + "55", col);                                        // el vástago
    const [x, y] = toScreen(view, center);
    ctx.strokeStyle = COLORS.cross; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x - 7, y); ctx.lineTo(x + 7, y); ctx.moveTo(x, y - 7); ctx.lineTo(x, y + 7); ctx.stroke();
  }
  function fit() {
    const pts = face.flatMap((g) => g.exterior);
    const box = bounds(pts);
    if (box) view = fitView(box, canvas.width, canvas.height, 36);
    draw();
  }
  const place = (uv, quiet = false) => { center = line ? snapLine(line, uv) : [uv[0], uv[1]]; draw(); if (!quiet) onMove(center); };

  canvas.addEventListener("pointerdown", (ev) => {
    if (ev.button === 2) return;
    canvas.focus?.(); canvas.setPointerCapture?.(ev.pointerId);
    const s = pos(ev);
    if (ev.button === 1 || ev.shiftKey) { drag = { pan: true, s, view }; return; }
    drag = { move: true };
    place(toModel(view, s));
  });
  canvas.addEventListener("pointermove", (ev) => {
    if (!drag) return;
    const s = pos(ev);
    if (drag.pan) { view = { ...drag.view, ox: drag.view.ox + s[0] - drag.s[0], oy: drag.view.oy + s[1] - drag.s[1] }; draw(); return; }
    place(toModel(view, s));
  });
  const end = () => { drag = null; };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  canvas.addEventListener("contextmenu", (ev) => ev.preventDefault());
  canvas.addEventListener("wheel", (ev) => { ev.preventDefault(); view = zoomAt(view, pos(ev), ev.deltaY < 0 ? 1.15 : 1 / 1.15); draw(); }, { passive: false });
  const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
  canvas.addEventListener("keydown", (ev) => {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (ev.key === "m" || ev.key === "M") { ev.preventDefault(); onSnap(); return; }
    if (ev.key === "h" || ev.key === "H") { ev.preventDefault(); onHeat(); return; }
    const a = ARROWS[ev.key]; if (!a) return;
    ev.preventDefault(); place(line ? nudgedLine(line, center, a[0], a[1], ev.shiftKey) : nudged(center, a[0], a[1], ev.shiftKey));
  });

  return {
    load(d) { line = d.line ?? null; span = d.span ?? null; face = d.face; pin = { ...d.pin }; clearance = d.clearance; minWall = d.min_wall; center = [d.center[0], d.center[1]]; fit(); },
    // Mapa de calor: `{puntos: {nivel: [[u, v], …]}}` del motor (o null para quitarlo); `step` = lado de la celda del barrido (mm), que se deduce de los mismos puntos.
    setHeat(h) { heat = h ? { puntos: h.puntos, step: heatStep(h.puntos) } : null; draw(); },
    setPin(p) { pin = { ...pin, ...p }; draw(); },
    setCenter: (uv, quiet = true) => place(uv, quiet),
    getCenter: () => [center[0], center[1]],
    nudge(du, dv, big = false) { place(line ? nudgedLine(line, center, du, dv, big) : nudged(center, du, dv, big)); },
    fit,
  };
}
