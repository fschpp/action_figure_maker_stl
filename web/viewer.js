// Visor three.js (M2): cámara ORTOGRÁFICA, Z arriba, selección de puntos por Raycaster con ajuste al vértice más cercano.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";

const SNAP_PX = 14;   // radio de ajuste al vértice, en píxeles de pantalla

export function createViewer(canvas, { onPick = () => {}, onPickChange = () => {} } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.localClippingEnabled = true;   // para atenuar una mitad (setHalf)
  renderer.setPixelRatio(window.devicePixelRatio);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x15181c);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x333840, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.2); scene.add(sun);

  const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, -10000, 10000);
  cam.up.set(0, 0, 1);
  const controls = new OrbitControls(cam, canvas);
  controls.enableDamping = false;

  let mesh = null, group = null, fitted = false, ghost = null, markers = [], planes = new Map(), picking = null, bboxSize = 100, hiddenPlanes = new Set();
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();

  function resize() {
    const w = canvas.clientWidth || 640, h = canvas.clientHeight || 480;
    renderer.setSize(w, h, false);
    const half = bboxSize * 0.65, a = w / h;
    cam.left = -half * a; cam.right = half * a; cam.top = half; cam.bottom = -half;
    cam.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(canvas);
  const frame = () => { sun.position.copy(cam.position); renderer.render(scene, cam); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);

  const cameraListeners = [];
  const notifyCamera = () => { for (const f of cameraListeners) f(); };
  controls.addEventListener("change", notifyCamera);
  function setView(name) {   // vistas ortogonales a los ejes; el modelo mira a ±Y según el proyecto
    const target = mesh ?? group;
    if (!target) return;
    const c = new THREE.Box3().setFromObject(target).getCenter(new THREE.Vector3());
    const d = { front: [0, -1, 0], back: [0, 1, 0], right: [1, 0, 0], left: [-1, 0, 0], top: [0, 0, 1], bottom: [0, 0, -1] }[name];
    if (!d) return;
    cam.zoom = 1; cam.updateProjectionMatrix();
    cam.position.copy(c).addScaledVector(new THREE.Vector3(...d), bboxSize * 3);
    controls.target.copy(c); cam.lookAt(c); controls.update(); notifyCamera();
  }
  // «Encuadrar»: vuelve a centrar la figura y el zoom sin cambiar desde dónde se mira.
  function fit() {
    const target = mesh ?? group;
    if (!target) return;
    const c = new THREE.Box3().setFromObject(target).getCenter(new THREE.Vector3());
    const dir = cam.position.clone().sub(controls.target).normalize();
    cam.zoom = 1; cam.updateProjectionMatrix();
    cam.position.copy(c).addScaledVector(dir, bboxSize * 3);
    controls.target.copy(c); cam.lookAt(c); controls.update(); notifyCamera();
  }
  // Ejes de la cámara en el mundo (derecha, arriba, hacia quien mira), 9 números: lo que necesita el cubo de vista.
  function cameraBasis() { cam.updateMatrixWorld(); const e = cam.matrixWorld.elements; return [e[0], e[1], e[2], e[4], e[5], e[6], e[8], e[9], e[10]]; }
  const onCamera = (f) => { cameraListeners.push(f); f(); };

  function loadStl(bytes) {
    const geo = new STLLoader().parse(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
    if (mesh) { scene.remove(mesh); mesh.geometry.dispose(); }
    if (ghost) { scene.remove(ghost); ghost.material.dispose(); ghost = null; }
    clearMarkers();
    mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0xc8ccd2, roughness: 0.8, metalness: 0, side: THREE.DoubleSide }));
    scene.add(mesh);
    geo.computeBoundingBox();
    const s = geo.boundingBox.getSize(new THREE.Vector3());
    bboxSize = Math.max(s.x, s.y, s.z);
    resize(); setView("front");
    return { min: geo.boundingBox.min.toArray(), max: geo.boundingBox.max.toArray(), triangles: geo.attributes.position.count / 3 };
  }

  // Piezas de la figura generada ({nombre: {v: Float32Array xyz, i: Uint32Array}}, marco de la figura: Z arriba, frente +Y).
  // Reemplaza la geometría de cada pieza sin recrear la escena (el slider de la pose lo llama muchas veces);
  // `colliding` pinta en rojo las piezas que chocan con el torso.
  const PALETTE = { torso: 0xc8ccd2, pelvis: 0xb6bcc4, cabeza: 0xe3c9a8, pierna: 0x6fa8dc, brazo: 0xdc8f6f };
  function showPieces(pieces, colliding = []) {
    if (!group) { group = new THREE.Group(); scene.add(group); }
    const bad = new Set(colliding);
    for (const child of [...group.children]) if (!(child.name in pieces)) { group.remove(child); child.geometry.dispose(); child.material.dispose(); }
    for (const [name, { v, i }] of Object.entries(pieces)) {
      let m = group.getObjectByName(name);
      if (!m) {
        const base = Object.keys(PALETTE).find((k) => name.startsWith(k));
        m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ color: PALETTE[base] ?? 0x9fbf8f, roughness: 0.8, metalness: 0, side: THREE.DoubleSide }));
        m.name = name; group.add(m);
      }
      m.geometry.dispose();
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(v, 3));
      g.setIndex(new THREE.BufferAttribute(i, 1));
      g.computeVertexNormals();
      m.geometry = g;
      m.material.emissive.setHex(bad.has(name) ? 0xaa0000 : 0x000000);
    }
    if (!fitted) {
      const b = new THREE.Box3().setFromObject(group), s = b.getSize(new THREE.Vector3());
      bboxSize = Math.max(s.x, s.y, s.z); fitted = true; resize(); setView("right");
    }
  }

  function clearMarkers() { for (const m of markers) scene.remove(m); markers = []; }
  function addMarker(p) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(bboxSize * 0.008, 12, 8), new THREE.MeshBasicMaterial({ color: 0xff5533, depthTest: false }));
    m.renderOrder = 10; m.position.fromArray(p); scene.add(m); markers.push(m);
  }

  // Punto bajo el puntero ajustado al vértice más cercano (de la cara tocada) si está a ≤ SNAP_PX píxeles.
  function pickAt(ev) {
    if (!mesh) return null;
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const hit = ray.intersectObject(mesh, false)[0];
    if (!hit) return null;
    const pos = mesh.geometry.attributes.position;
    let best = hit.point.clone(), bd = Infinity;
    for (const i of [hit.face.a, hit.face.b, hit.face.c]) {
      const v = new THREE.Vector3().fromBufferAttribute(pos, i);
      const s = v.clone().project(cam);
      const px = Math.hypot((s.x - ndc.x) * r.width / 2, (s.y - ndc.y) * r.height / 2);
      if (px < bd) { bd = px; if (px <= SNAP_PX) best = v; }
    }
    return best.toArray();
  }

  // Modo de selección: n clics → onDone(puntos). Un arrastre (órbita) no cuenta como clic.
  // `mode` es solo una etiqueta para quien dibuja la barra contextual (VIS-4); `onPickChange` avisa cada vez que cambia el estado de la selección.
  function startPicking(n, onDone, mode = "") { picking = { n, pts: [], onDone, mode }; clearMarkers(); canvas.style.cursor = "crosshair"; onPickChange(pickState()); }
  function cancelPicking() { const was = !!picking; picking = null; canvas.style.cursor = ""; if (was) onPickChange(null); }
  // Qué se está marcando: {mode, n, count} o null si no hay selección en curso.
  function pickState() { return picking ? { mode: picking.mode, n: picking.n, count: picking.pts.length } : null; }
  // Teclas Retroceso/Supr y Esc (VIS-5): quita el último punto marcado / cancela la selección. `undoPick` devuelve {quedan, de} o null si no se está marcando.
  function undoPick() {
    if (!picking) return null;
    if (picking.pts.length) { picking.pts.pop(); const m = markers.pop(); if (m) scene.remove(m); }
    onPickChange(pickState());
    return { quedan: picking.pts.length, de: picking.n };
  }
  const isPicking = () => !!picking;
  let down = null;
  canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", (e) => {
    if (!picking || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const p = pickAt(e); if (!p) return;
    picking.pts.push(p); addMarker(p); onPick(p, picking.pts.length, picking.n);
    if (picking.pts.length === picking.n) { const { pts, onDone } = picking; cancelPicking(); onDone(pts); }
    else onPickChange(pickState());
  });

  // Plano translucente (cuadrado de lado ~ tamaño del modelo) a partir de {origin, normal}. Uno por `key`
  // (simetría, brazo, pierna, cuello, cintura…): volver a llamar con la misma clave lo reemplaza; pl = null lo quita.
  function showPlane(pl, color = 0x3fa9f5, key = "plano") {
    const old = planes.get(key);
    if (old) { scene.remove(old); old.geometry.dispose(); old.material.dispose(); planes.delete(key); }
    if (!pl) return;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(bboxSize * 1.2, bboxSize * 1.2),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.25, side: THREE.DoubleSide, depthWrite: false }));
    m.position.fromArray(pl.origin);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(...pl.normal));
    m.visible = !hiddenPlanes.has(key);
    scene.add(m); planes.set(key, m);
  }
  // Ojo de la lista de planos (PLA-22, VIS-10): solo cambia si se ve; el plano sigue existiendo y la clave se recuerda aunque se vuelva a dibujar.
  function setPlaneVisible(key, visible) {
    if (visible) hiddenPlanes.delete(key); else hiddenPlanes.add(key);
    const m = planes.get(key); if (m) m.visible = visible;
  }
  const isPlaneVisible = (key) => !hiddenPlanes.has(key);

  // Trabajo en un lado: la mitad que `side` ("+" = hacia donde apunta la normal, "-" = la opuesta) queda opaca y la
  // otra se ve como fantasma translúcido. side = null o plano null → todo opaco. Solo cambia la vista (el motor espeja).
  function setHalf(pl, side) {
    if (!mesh) return;
    if (ghost) { scene.remove(ghost); ghost.material.dispose(); ghost = null; }
    if (!pl || !side) { mesh.material.clippingPlanes = null; mesh.material.needsUpdate = true; return; }
    const n = new THREE.Vector3(...pl.normal).normalize(), o = new THREE.Vector3(...pl.origin);
    if (side === "-") n.negate();
    const keep = new THREE.Plane(n.clone(), -n.dot(o)), drop = new THREE.Plane(n.clone().negate(), n.dot(o));
    mesh.material.clippingPlanes = [keep]; mesh.material.needsUpdate = true;
    ghost = new THREE.Mesh(mesh.geometry, new THREE.MeshStandardMaterial({
      color: 0xc8ccd2, roughness: 0.8, metalness: 0, side: THREE.DoubleSide, transparent: true, opacity: 0.12,
      depthWrite: false, clippingPlanes: [drop] }));
    scene.add(ghost);
  }

  const resetFit = () => { fitted = false; };       // la próxima vez que se muestren piezas se vuelve a encuadrar
  return { loadStl, showPieces, resetFit, setView, fit, cameraBasis, onCamera, startPicking, cancelPicking, pickState, undoPick, isPicking, showPlane, setPlaneVisible, isPlaneVisible, setHalf, clearMarkers, addMarker };
}
