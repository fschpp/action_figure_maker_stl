"""Cabeza articulada: corte por el plano del cuello + pasador tipo hongo (como los hombros).

Tutorial de Onshape, pasos 001–004 (plano «cabeza cuerpo» por 3 puntos, intersección) para el corte, y
pasos 030–033 (vástago + cabeza del hongo, cavidad con holgura) para la articulación. Aquí el plano del
cuello hace de herramienta única: lo que queda del lado de la cabeza es la cabeza; el resto, el cuerpo.

Convenciones (marco de trabajo: plano de simetría en x = 0, Z arriba):

* El plano del cuello se simetriza: su normal se proyecta sobre x = 0 (la cabeza es simétrica) y apunta
  hacia arriba. Así la cara del corte es simétrica y el pasador queda centrado en x = 0.
* La cabeza es UNA sola pieza (a diferencia de brazos y piernas no hay «izquierda/derecha»): se corta del
  cuerpo ENTERO (así la cara del cuello es un único polígono y no hay costura en x = 0). Solo si hay
  recortes manuales sobre la cabeza se trabaja la mitad de trabajo y se espeja. El pasador se agrega a la entera.
* Entre la cara del corte y el torso queda `clearance` mm de aire; el pasador entra en una cavidad con
  la misma holgura (dilatación del pasador), igual que en los hombros.

Cabeza de reemplazo (`HeadSpec.replacement_path`): se descarta la cabeza original y se pone otra malla (STL).
La original solo sirve para medir la BASE (la cara del corte en el cuello). La nueva se escala UNIFORMEMENTE
(sin deformarla) hasta que su base tenga el mismo área que la original, se apoya sobre el plano con el centroide
de su base sobre el de la original y se usa tal cual: no se simetriza ni se espeja nada. El pasador se calcula
sobre la base de la cabeza nueva.
"""
from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass, field

import numpy as np

from . import solids as S
from .limbs import ContactFace, _face_shape, close_seams, pin_fit
from .params import Params, PinSpec
from .pins import mushroom_pin
from .planes import Plane

log = logging.getLogger(__name__)

HEAD_NAME = "cabeza"
REPLACEMENT_UPS = ("+Z", "-Z", "+Y", "-Y", "+X", "-X")   # eje de la malla importada que apunta hacia arriba
BASE_SLICE_FRAC = 0.03    # si la cabeza nueva no trae base plana, se corta a esta fracción de su alto
MIN_BASE_IOU = 0.80       # por debajo, la base nueva se parece poco a la del cuello: aviso
MIN_UP = 0.3          # |n·Z| mínimo del plano del cuello (un plano casi vertical no separa cabeza de cuerpo)
MAX_SIDE = 0.5        # |n·X| máximo antes de simetrizar (el plano tiene que contener el eje izquierda-derecha)
REPLACEMENT_SCALE_RANGE = (0.0, 5.0)   # factor manual sobre la escala automática: (mín, máx]; el mínimo es exclusivo (cualquier valor > 0)
MIN_CUT_UP = 0.3      # |n·Z| mínimo del plano de corte de la base de la cabeza importada (casi vertical no sirve)
CAVITY_SLICES = 360       # cortes horizontales con los que se sigue una cavidad abierta en la base de la cabeza importada
MIN_CAVITY_FRAC = 0.01    # huecos de la base menores a esta fracción de su área (agujeritos) no se rellenan


@dataclass
class HeadSpec:
    """Cabeza: plano del cuello (3 puntos) y, opcionalmente, centro del pasador.

    La cabeza gira libre sobre el cuello (giro «no»): el pasador es un cilindro cuyo eje pasa por el centro de
    una cara plana perpendicular a él, así que ningún ángulo de giro la acerca al cuerpo; no hace falta barrido."""

    plane: Plane
    name: str = HEAD_NAME
    pin_center: tuple | None = None       # centro del pasador (mundo); None = círculo inscrito mayor de la cara
    auto: bool = True
    replacement_path: str | None = None   # STL de la cabeza de reemplazo; None = la cabeza original del modelo
    replacement_yaw: float = 0.0          # giro (°) sobre el eje vertical de la cabeza importada (+ = antihorario)
    replacement_up: str = "+Z"            # eje de la malla importada que apunta hacia arriba
    replacement_rx: float = 0.0           # giro fino (°) de la malla importada sobre X, tras el eje «arriba»
    replacement_ry: float = 0.0           # idem sobre Y
    replacement_scale: float = 1.0        # factor manual sobre la escala automática (1 = base igual a la del cuello)
    replacement_cut_points: tuple | None = None   # 3 puntos (x, y, z) del plano que corta la base, en coordenadas del STL
    replacement_color_path: str | None = None     # FBX con la textura de ESTA cabeza (T34); None = sin color propio
    replacement_color_sha256: str | None = None   # hash del FBX (¿el archivo de esa ruta es el mismo?)
                                                  # importado (sin girar ni escalar); None = base plana propia o corte automático

    def to_dict(self) -> dict:
        d = {"name": self.name, "plane": self.plane.to_dict(),
             "pin_center": None if self.pin_center is None else list(self.pin_center),
             "auto": self.auto, "replacement_path": self.replacement_path,
             "replacement_yaw": self.replacement_yaw, "replacement_up": self.replacement_up,
             "replacement_rx": self.replacement_rx, "replacement_ry": self.replacement_ry,
             "replacement_scale": self.replacement_scale,
             "replacement_cut_points": None if self.replacement_cut_points is None
             else [list(map(float, q)) for q in self.replacement_cut_points]}
        if self.replacement_color_path:            # solo si existe: sin color propio el JSON queda igual que siempre
            d["replacement_color_path"] = self.replacement_color_path
            d["replacement_color_sha256"] = self.replacement_color_sha256 or ""
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "HeadSpec":
        return cls(plane=Plane.from_dict(d["plane"]), name=d.get("name", HEAD_NAME),
                   pin_center=None if d.get("pin_center") is None else tuple(d["pin_center"]),
                   auto=d.get("auto", True), replacement_path=d.get("replacement_path"),
                   replacement_yaw=float(d.get("replacement_yaw", 0.0)),
                   replacement_up=d.get("replacement_up", "+Z"),
                   replacement_rx=float(d.get("replacement_rx", 0.0)),
                   replacement_ry=float(d.get("replacement_ry", 0.0)),
                   replacement_scale=float(d.get("replacement_scale", 1.0)),
                   replacement_cut_points=None if d.get("replacement_cut_points") is None
                   else tuple(tuple(map(float, q)) for q in d["replacement_cut_points"]),
                   replacement_color_path=d.get("replacement_color_path") or None,
                   replacement_color_sha256=d.get("replacement_color_sha256") or None)


@dataclass
class HeadSplit:
    head: S.Manifold             # cabeza entera, sin pasador
    body_half: S.Manifold        # mitad de trabajo (x >= 0) del cuerpo, ya con la holgura del cuello
    plane: Plane                 # plano del cuello simetrizado, normal hacia la cabeza
    face: ContactFace            # cara del corte (la de la cabeza que se usa), normal hacia el cuerpo
    replacement: dict | None = None   # datos del ajuste de la cabeza de reemplazo (escala, coincidencia de base…)
    placed: object | None = None      # assembly.PlacedPart si la cabeza viene del catálogo (sin escala: mm reales)


@dataclass
class HeadBuild:
    head: S.Manifold             # cabeza entera con su pasador (pieza final)
    pocket: S.Manifold           # cavidad (pasador dilatado por la holgura) que se resta del cuerpo
    face: ContactFace            # center = centro del pasador
    axis: np.ndarray             # eje del cuello (hacia la cabeza): eje de giro
    pin_margin: float | None
    motion: object | None = None     # con rótula en el cuello: el `ConeMotion` de la cabeza respecto del cuerpo (None = giro libre del hongo)
    ball: object | None = None       # con rótula: el `JointResult` de `Ball.build` (informe del labio, boca del zócalo…)


def neck_plane(spec: HeadSpec) -> Plane:
    """Plano del cuello simetrizado: normal en el plano YZ y apuntando hacia arriba, origen en x = 0."""
    n = np.asarray(spec.plane.normal, float)
    n = n / np.linalg.norm(n)
    if n[2] < 0:
        n = -n
    if n[2] < MIN_UP:
        raise ValueError(f"el plano del cuello está casi vertical (|n·Z| = {abs(n[2]):.2f} < {MIN_UP}): "
                         "elegí 2 puntos en la nuca y 1 bajo el mentón")
    if abs(n[0]) > MAX_SIDE:
        raise ValueError("el plano del cuello está girado de costado: tiene que contener la dirección "
                         "izquierda–derecha (2 puntos a cada lado de la nuca, 1 bajo el mentón)")
    n = np.array([0.0, n[1], n[2]])
    n /= np.linalg.norm(n)
    o = np.asarray(spec.plane.origin, float).copy()
    o[0] = 0.0
    return Plane.from_normal(o, n, spec.name)


def _plane_faces(mf: S.Manifold, plane: Plane, tol: float = 1e-3) -> np.ndarray:
    """Triángulos (n,3,3) de `mf` que yacen sobre `plane` (los 3 vértices a menos de `tol`)."""
    tm = S.to_trimesh(mf)
    tri = tm.triangles
    d = np.abs((tri.reshape(-1, 3) - plane.origin) @ plane.normal).reshape(-1, 3)
    return tri[(d < tol).all(axis=1)]


def _face_from_head(head: S.Manifold, plane: Plane) -> ContactFace:
    """Cara del corte de `head` sobre `plane` (normal hacia el cuerpo, centro = centroide con x = 0)."""
    tri = _plane_faces(head, plane)
    if len(tri) == 0:
        raise ValueError("el plano del cuello no atraviesa el cuello (la cara del corte quedó vacía)")
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area_f = 0.5 * np.linalg.norm(cross, axis=1)
    centroid = (tri.mean(axis=1) * area_f[:, None]).sum(axis=0) / area_f.sum()
    centroid[0] = 0.0
    return ContactFace(center=centroid, outward=-plane.normal.copy(), area=float(area_f.sum()), triangles=tri)


def below_neck(body: S.Manifold, plane: Plane, p: Params) -> S.Manifold:
    """El cuerpo por debajo del plano del cuello, bajado `clearance` mm (holgura de la cabeza)."""
    below = Plane.from_normal(plane.origin - plane.normal * p.clearance, -plane.normal)
    return S.intersection(body, S.halfspace(below))


def split_head(body: S.Manifold, spec: HeadSpec, p: Params, head_part=None) -> HeadSplit:
    """Corta el cuerpo entero por el plano del cuello. El cuerpo se baja `clearance` mm (holgura).

    Con `spec.replacement_path` la cabeza original se descarta y se devuelve la importada, ya escalada y
    colocada sobre el plano (la original solo aporta la base a igualar).
    `head_part` (assembly.PartChoice, pieza `cabeza` de catálogo) tiene prioridad sobre `replacement_path`: se acopla su
    puerto `cuello` con el cuello del modelo, rígido y sin escalar; la compatibilidad queda en `HeadSplit.placed`."""
    plane = neck_plane(spec)
    head = S.largest_component(S.intersection(body, S.halfspace(plane)))
    if head.is_empty() or head.volume() < 1.0:
        raise ValueError("el plano del cuello no corta ninguna cabeza (¿está por encima de la figura?)")
    body_half = below_neck(body, plane, p).trim_by_plane((1.0, 0.0, 0.0), 0.0)
    if body_half.is_empty():
        raise ValueError("el plano del cuello deja la figura sin cuerpo (¿está por debajo de los pies?)")
    face = _face_from_head(head, plane)
    info = None
    placed = None
    if head_part is not None:
        from .assembly import place_part
        placed = place_part(head_part, "head", face, p, p.ref_height, host_mesh=body_half)    # descarta la cabeza original
        head = placed.mesh
        face = _face_from_head(head, plane)
    elif spec.replacement_path:
        head, info = fit_replacement(spec, plane, face)      # descarta la cabeza original
        face = _face_from_head(head, plane)
    return HeadSplit(head, body_half, plane, face, info, placed)


# ------------------------------------------------------------- cabeza de reemplazo
_UP_ROTATIONS = {            # rotación que lleva el eje «arriba» de la malla importada a +Z
    "+Z": np.eye(3),
    "-Z": np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float),
    "+Y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),
    "-Y": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),
    "+X": np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float),
    "-X": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float),
}


_REPAIR_CACHE: dict = {}
REPLACEMENT_VOXEL_RES = 160     # remallado por voxelización si la cabeza importada no es estanca (el cuerpo usa 700: pide GB de RAM)


def _repaired(path: str, pre: float, mesh):
    """Malla reparada de la cabeza importada, en caché por (archivo, fecha, tamaño).

    Reparar puede remallar por voxelización (lento y con mucha RAM); girar o cambiar el eje «arriba» no cambia la
    reparación, así que se hace una sola vez por archivo. Una cabeza no necesita la resolución de 700 del cuerpo."""
    import os

    from . import meshio

    st = os.stat(path)
    key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    hit = _REPAIR_CACHE.get(key)
    if hit is None:
        _REPAIR_CACHE.clear()                      # una sola cabeza en memoria
        hit = _REPAIR_CACHE[key] = meshio.repair(mesh, voxel_res=REPLACEMENT_VOXEL_RES)
    return hit.copy()


def _rot_z(deg: float) -> np.ndarray:
    a = np.radians(deg)
    return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])


def _orientation(up: str, rx_deg: float, ry_deg: float) -> np.ndarray:
    """Rotación 3×3 «eje arriba» → Rx → Ry (sin el giro Z, que va al final)."""
    b, c = np.radians(ry_deg), np.radians(rx_deg)
    Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(c), -np.sin(c)], [0, np.sin(c), np.cos(c)]])
    return Ry @ Rx @ _UP_ROTATIONS[up]


def _cut_rotation(points: np.ndarray):
    """(rotación 3×3 que deja horizontal el plano de `points`, un punto del plano, normal «hacia arriba»).

    La normal se toma con n·Z > 0: lo que queda del lado de arriba es la cabeza y lo de abajo se descarta."""
    p0, p1, p2 = (np.asarray(q, float) for q in points)
    n = np.cross(p1 - p0, p2 - p0)
    if np.linalg.norm(n) < 1e-9 * max(1.0, np.linalg.norm(p1 - p0) * np.linalg.norm(p2 - p0)):
        raise ValueError("los 3 puntos del corte están alineados: elegí 3 puntos que formen un triángulo")
    n = n / np.linalg.norm(n)
    if n[2] < 0:
        n = -n
    if n[2] < MIN_CUT_UP:
        raise ValueError(f"el plano de corte de la base está casi vertical (|n·Z| = {n[2]:.2f} < {MIN_CUT_UP}): "
                         "elegí 3 puntos en la base de la cabeza, con la cabeza ya apoyada en el cuello")
    axis = np.cross(n, [0.0, 0.0, 1.0])
    s_, c_ = float(np.linalg.norm(axis)), float(n[2])
    if s_ < 1e-12:
        return np.eye(3), p0, n
    axis = axis / s_
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + s_ * K + (1 - c_) * (K @ K), p0, n


def _oriented_replacement(path: str, up: str, yaw_deg: float, rx_deg: float, ry_deg: float, cut_points=None):
    """Carga y repara el STL y lo deja orientado. Devuelve (malla, pre_escala, T_raw 4×4, z_corte o None).

    `T_raw` lleva las coordenadas del archivo a las de la malla devuelta (pre-escala, orientación, giro del
    corte y giro Z); sirve para pasar puntos del mundo a coordenadas del STL y que el plano de corte
    acompañe a la malla cuando se cambia la orientación. `z_corte` es la cota (horizontal) del plano de corte."""
    import trimesh

    if up not in _UP_ROTATIONS:
        raise ValueError(f"replacement_up debe ser uno de {REPLACEMENT_UPS}, no {up!r}")
    mesh = trimesh.load(path, force="mesh")
    if len(mesh.faces) == 0:
        raise ValueError(f"«{path}» no tiene triángulos")
    mesh = mesh.copy()
    ext = float(mesh.extents.max())
    if ext <= 0:
        raise ValueError(f"«{path}» tiene tamaño cero")
    pre = 30.0 / ext
    mesh.apply_scale(pre)
    mesh = _repaired(path, pre, mesh)
    R4 = np.eye(4)
    R4[:3, :3] = _orientation(up, rx_deg, ry_deg)
    Q4 = np.eye(4)
    z_cut = None
    if cut_points is not None:
        pts = np.asarray(cut_points, float)
        if pts.shape != (3, 3):
            raise ValueError("el plano de corte necesita 3 puntos")
        pr = (R4[:3, :3] @ (pre * pts).T).T                     # los 3 puntos en el marco orientado y pre-escalado
        Q, p0, _n = _cut_rotation(pr)
        Q4[:3, :3] = Q
        Q4[:3, 3] = p0 - Q @ p0                                  # gira alrededor de un punto del plano de corte
        z_cut = float(p0[2])                                     # el plano queda horizontal a esta cota
    Yaw = np.eye(4)
    Yaw[:3, :3] = _rot_z(yaw_deg)
    apply = Yaw @ Q4 @ R4                                        # sobre la malla ya pre-escalada
    mesh = mesh.copy()
    mesh.apply_transform(apply)
    return mesh, float(pre), apply @ np.diag([pre, pre, pre, 1.0]), z_cut


def load_replacement(path: str, up: str = "+Z", yaw_deg: float = 0.0, rx_deg: float = 0.0, ry_deg: float = 0.0,
                     cut_points=None):
    """Carga y repara el STL de la cabeza importada y la deja con Z arriba (según `up`) y girada.

    Orden de giros: primero el eje «arriba» (`up`), luego `rx_deg` sobre X, `ry_deg` sobre Y y por último
    `yaw_deg` sobre Z (con rx = ry = 0 es exactamente el comportamiento anterior). Con `cut_points` (3 puntos en
    coordenadas del STL) la malla se inclina además para que ese plano quede horizontal (el giro Z va después).
    No se centra ni se escala (eso lo hace `fit_replacement`). Se pre-escala a ~30 mm solo para que las
    tolerancias absolutas de la reparación sean razonables. Devuelve (malla, pre_escala): la malla ya
    multiplicada por `pre_escala` respecto de las unidades del archivo."""
    mesh, pre, _T, _z = _oriented_replacement(path, up, yaw_deg, rx_deg, ry_deg, cut_points)
    return mesh, pre


def _section_shape(mf: S.Manifold, z: float):
    """Sección horizontal de `mf` a la cota z como geometría shapely (relleno par-impar: respeta agujeros)."""
    from functools import reduce

    from shapely.geometry import Polygon

    rings = [Polygon(r).buffer(0) for r in mf.slice(z).to_polygons() if len(r) >= 3]
    if not rings:
        return Polygon()
    return reduce(lambda a, b: a.symmetric_difference(b), rings)


def _flat_bottom_area(mesh, z0: float, tol: float) -> float:
    """Área de las caras que miran hacia abajo y yacen sobre el plano z = z0 (base plana de la malla)."""
    tri = mesh.triangles
    flat = (mesh.face_normals[:, 2] < -0.999) & (np.abs(tri[:, :, 2] - z0).max(axis=1) < tol)
    return float(mesh.area_faces[flat].sum())


def _cavity_parts(shape):
    """(huella exterior rellena, lista de polígonos hueco) de una sección con relleno par-impar."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    polys = [q for q in (shape.geoms if hasattr(shape, "geoms") else [shape])
             if q.geom_type == "Polygon" and not q.is_empty]
    if not polys:
        return Polygon(), []
    filled = unary_union([Polygon(q.exterior) for q in polys])
    cav = filled.difference(shape)
    parts = [c for c in (cav.geoms if hasattr(cav, "geoms") else [cav]) if c.geom_type == "Polygon" and c.area > 1e-9]
    return filled, parts


def _cavity_plug(mf: S.Manifold, z_base: float, z_top: float, tol: float, wall: float, cut: bool):
    """Relleno de la cavidad de una cabeza importada HUECA (cáscara de pared fina, abierta por la base).

    Si la sección de la base tiene huecos (la base es un anillo fino, no un disco), sigue esos huecos hacia arriba
    con cortes horizontales (solo los que continúan el hueco del corte anterior) y arma un sólido que los llena,
    levemente solapado con la pared. Se une a la malla: la superficie exterior queda intacta y la cabeza pasa a ser
    maciza. Devuelve None si la base no tiene huecos apreciables. `wall` es el espesor estimado de la pared."""
    from .solids import m3
    from shapely.ops import unary_union

    filled0, parts = _cavity_parts(_section_shape(mf, z_base + 2 * tol))
    if not parts or sum(c.area for c in parts) < MIN_CAVITY_FRAC * max(filled0.area, 1e-12):
        return None
    # separación de cortes: 0.6 × espesor de pared (así el relleno no puede asomar fuera de la pared al subir de un corte
    # al siguiente); si habría que pasar de CAVITY_SLICES cortes se usa la intersección de cortes vecinos (más segura)
    n = int(np.ceil((z_top - z_base) / max(0.6 * wall, 1e-9)))
    safe_union = n <= CAVITY_SLICES
    zs = np.linspace(z_base + 2 * tol, z_top - 2 * tol, int(np.clip(n, 40, CAVITY_SLICES)))
    dz = float(zs[1] - zs[0])
    prev = unary_union(parts)
    z_prev = z_base - (3 * tol if cut else 0.0)        # si se corta, el relleno asoma bajo la base y el corte lo recorta limpio
    h = 0.2 * wall                                     # cortes que difieren menos que esto comparten una sola lámina
    layers = []
    run, z_run = prev, z_prev                          # lámina en curso: unión de los huecos de varios cortes parecidos
    for z in zs[1:]:
        _f, cur_parts = _cavity_parts(_section_shape(mf, float(z)))
        keep = [c for c in cur_parts if c.intersection(prev).area > 1e-9]       # solo el hueco que continúa el anterior
        if not keep:                                                            # el hueco termina entre este corte y el anterior
            layers.append((z_run, float(z), run))
            break
        cur = unary_union(keep)
        if run.hausdorff_distance(cur) <= h:
            run = run.union(cur)
        else:
            layers.append((z_run, float(z), run.union(cur) if safe_union else run.intersection(cur)))   # unión: sin rendijas entre láminas
            run, z_run = cur, float(z)
        prev = cur
    else:
        layers.append((z_run, float(zs[-1]) + dz, run))
    e = 0.35 * wall                                    # solapa la pared sin atravesarla
    z_floor = z_base - (3 * tol if cut else 0.0)
    solids = []
    for z_lo, z_hi, poly in layers:
        g = poly.simplify(0.25 * wall)                 # el contorno interior no necesita precisión: lo cubre el solape `e`
        g = g.buffer(e, join_style=2) if e > 0 else g
        contours = []
        for q in (g.geoms if hasattr(g, "geoms") else [g]):
            if q.geom_type == "Polygon" and not q.is_empty:
                contours.append(np.asarray(q.exterior.coords)[:-1])
                contours += [np.asarray(r.coords)[:-1] for r in q.interiors]
        if not contours:
            continue
        lo, hi = max(z_lo - 0.1 * dz, z_floor), z_hi + 0.1 * dz       # sin base cortada, el relleno no puede asomar bajo la base plana
        solids.append(m3.Manifold.extrude(m3.CrossSection(contours, m3.FillRule.EvenOdd), hi - lo).translate((0.0, 0.0, lo)))
    return S.union(*solids) if solids else None


def fit_replacement(spec: HeadSpec, plane: Plane, face: ContactFace):
    """Escala y coloca la cabeza importada sobre el plano del cuello.

    Devuelve (cabeza como Manifold con su base sobre `plane`, info). Escala uniforme k tal que el área de su
    base == área de `face`; el centroide de la base nueva va al de la original; la «cara» de la cabeza
    importada mira hacia +v del plano (hacia adelante, +Y en un plano horizontal), como el frente de la figura.
    No se espeja ni simetriza nada. Si la malla no trae base plana se corta una fracción baja de su alto
    (`BASE_SLICE_FRAC`) para tener una cara plana donde apoyar y poner el pasador."""
    lo_s, hi_s = REPLACEMENT_SCALE_RANGE
    if not (lo_s < spec.replacement_scale <= hi_s):
        raise ValueError(f"la escala de la cabeza tiene que ser mayor que ×{lo_s:g} y no pasar de ×{hi_s:g}")
    mesh, pre, T_raw, z_cut = _oriented_replacement(spec.replacement_path, spec.replacement_up, spec.replacement_yaw,
                                                    spec.replacement_rx, spec.replacement_ry,
                                                    spec.replacement_cut_points)
    mf = S.to_manifold(mesh)
    z0 = float(mesh.bounds[0, 2])
    height = float(mesh.extents[2])
    tol = 1e-3 * height
    if z_cut is not None:                                     # corte pedido: plano de 3 puntos, ya horizontal
        if not (z0 + 2 * tol < z_cut < z0 + height - 2 * tol):
            raise ValueError("el plano de corte no atraviesa la cabeza (¿quedó fuera de la malla?)")
        z_base, cut = z_cut, True
        base = _section_shape(mf, z_base + 2 * tol)
    else:
        sec_f = _section_shape(mf, z0 + BASE_SLICE_FRAC * height)
        flat_area = _flat_bottom_area(mesh, z0, tol)
        if flat_area >= 0.85 * sec_f.area and flat_area > 0:
            z_base, cut = z0, False                          # ya trae una base plana: se usa entera
            base = _section_shape(mf, z0 + 2 * tol)
        else:
            z_base, cut = z0 + BASE_SLICE_FRAC * height, True
            base = sec_f
    if base.is_empty or base.area <= 1e-9:
        raise ValueError("no se pudo medir la base de la cabeza importada (¿está vacía o al revés? probá otro «arriba»)")
    wall = 2.0 * abs(float(mesh.volume)) / max(float(mesh.area), 1e-12)     # espesor medio de la pared (≈ el de una cáscara)
    plug = _cavity_plug(mf, z_base, z0 + height, tol, wall, cut)
    hueca = plug is not None
    if hueca:                                   # cabeza hueca abierta por la base: se rellena por dentro y se mide el disco entero
        mf = S.union(mf, plug)
        base = _section_shape(mf, z_base + 2 * tol)
        log.info("La cabeza importada es hueca (cáscara abierta por la base): se rellenó por dentro")
        if base.is_empty or base.area <= 1e-9:
            raise ValueError("no se pudo medir la base de la cabeza importada tras rellenarla")
    orig = _face_shape_in(plane, face)
    k_auto = float(np.sqrt(orig.area / base.area))
    k = k_auto * float(spec.replacement_scale)          # la escala manual multiplica el ajuste automático
    c_new, c_old = np.array(base.centroid.coords[0]), np.array(orig.centroid.coords[0])
    # local (malla) -> plano: centroide de la base al de la original, base sobre el plano, escala k
    A = np.eye(4)
    A[:3, :3] *= k
    A[:3, 3] = [-c_new[0] * k + c_old[0], -c_new[1] * k + c_old[1], -z_base * k]
    M = plane.matrix() @ A
    placed = mf.transform(M[:3, :])
    if cut:
        placed = S.intersection(placed, S.halfspace(plane))   # quita lo que queda bajo la base
    parts = placed.decompose()
    placed = S.union(*[q for q in parts if q.volume() > 1e-3 * max(r.volume() for r in parts)]) \
        if len(parts) > 1 else placed
    if placed.is_empty() or placed.volume() < 1.0:
        raise ValueError("la cabeza importada quedó vacía al apoyarla sobre el cuello")
    from shapely import affinity
    moved = affinity.translate(affinity.scale(base, k, k, origin=(0, 0)),
                               c_old[0] - c_new[0] * k, c_old[1] - c_new[1] * k)
    iou = float(moved.intersection(orig).area / max(moved.union(orig).area, 1e-12))
    bounds = placed.bounding_box()
    # "escala" es respecto de las unidades del archivo importado (k es respecto de la malla ya pre-escalada)
    info = {"escala": k * pre, "base_igualada_mm2": float(orig.area), "coincidencia_base": iou,
            "base_cortada": bool(cut), "cavidad_rellenada": bool(hueca), "alto_mm": float((height - (z_base - z0)) * k),
            "escala_manual": float(spec.replacement_scale), "corte_plano": z_cut is not None,
            "raw_a_mundo": (M @ T_raw).tolist(),
            "volumen_mm3": float(placed.volume()), "bbox": [list(map(float, b)) for b in
                                                           (bounds[:3], bounds[3:])]}
    if iou < MIN_BASE_IOU:
        log.warning("La base de la cabeza importada coincide solo %.0f %% con la del cuello", 100 * iou)
    return placed, info


def _face_shape_in(plane: Plane, face: ContactFace):
    """Huella de `face` como geometría shapely en las coordenadas (u, v) de `plane` (la del cuello)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    polys = [Polygon(plane.to_uv(t)).buffer(0) for t in face.triangles]
    return close_seams(unary_union([q for q in polys if q.area > 1e-12]))


def propose_pin_center(face: ContactFace) -> np.ndarray:
    """Centro del mayor círculo inscrito en la cara del corte, sobre x = 0."""
    from shapely.ops import polylabel

    plane, shape = _face_shape(face)
    geoms = list(shape.geoms) if hasattr(shape, "geoms") else [shape]
    big = max(geoms, key=lambda g: g.area)
    pole = polylabel(big, tolerance=0.01)
    c = plane.to_world(np.array([[pole.x, pole.y]]))[0]
    c[0] = 0.0          # el plano contiene al eje X: seguir en x = 0 no lo saca de la cara
    return c


def pin_center_of(split: HeadSplit, spec: HeadSpec) -> np.ndarray:
    """Dónde va el pasador del cuello: el `pin_center` del proyecto (proyectado sobre el plano y sobre x = 0), el centro del
    círculo inscrito mayor de la cara (`auto`) o el centro de la cara. Es el mismo que usa `build_head`, y el que tiene que
    llevar el puerto `cuello` al catalogar (si no, un cuello inclinado o asimétrico deja el pasador fuera de la cara)."""
    return pin_center_on(split.face, split.plane, spec)


def pin_center_on(face, plane: Plane, spec: HeadSpec) -> np.ndarray:
    """`pin_center_of` para una cara y un plano sueltos (la base de una cabeza de reemplazo ya colocada)."""
    if spec.pin_center is not None:
        c = np.asarray(spec.pin_center, float)
        c = c - ((c - plane.origin) @ plane.normal) * plane.normal   # sobre el plano
        c[0] = 0.0
        return c
    if spec.auto:
        return propose_pin_center(face)
    return face.center.copy()


def build_head(split: HeadSplit, spec: HeadSpec, p: Params, trims=None, neck=None, say=None) -> HeadBuild:
    """Cabeza entera con pasador + cavidad (el pasador dilatado por la holgura, como en los hombros).

    `neck = ("ball", BallSpec)`: el cuello lleva una RÓTULA en vez del hongo (plan de plugins, Fase 7): la cabeza se inclina hasta `half_angle` y
    gira sobre el cuello (la bola gira libre en su zócalo), todo en UNA pieza, sin línea de unión. El zócalo (cono del cuello + el relieve de la
    cabeza al inclinarse) sale como `pocket` y el movimiento como `HeadBuild.motion`."""
    from .limbs import pin_margin
    from .trims import apply_trims

    mine = [t for t in (trims or []) if t.target == spec.name]
    whole = split.head
    if mine and (spec.replacement_path or split.placed is not None):   # cabeza importada o de catálogo: sin simetría, los recortes se aplican tal cual
        from .trims import apply_trims as _apply
        whole = _apply(whole, mine, spec.name)
    elif mine:     # los recortes se dibujan en el lado de trabajo: se aplican a la mitad y se espeja
        half = apply_trims(whole.trim_by_plane((1.0, 0.0, 0.0), 0.0), mine, spec.name)
        whole = S.union(half, S.mirror_x(half))
    c = pin_center_of(split, spec)
    face = dataclasses.replace(split.face, center=c)
    if neck is not None and neck[0] == "ball":
        from . import joint_types as JT
        jr = JT.get("ball").build(JT.JointSite(slot="cuello", side="izq", child=whole, face=face, params=p, jp=neck[1],
                                               print_hint={"print_tilt": (0.0, 0.0, 0.0)}, opts={"relief_twist": 0.0}, say=say or (lambda _m: None)))
        return HeadBuild(head=jr.pieces["child"], pocket=S.union(*jr.cutters["parent"]), face=face, axis=split.plane.normal.copy(),
                         pin_margin=None, motion=jr.motion, ball=jr)
    pin = mushroom_pin(c, face.outward, p.neck_pin)
    return HeadBuild(head=S.union(whole, pin), pocket=S.dilate(pin, p.clearance), face=face,
                     axis=split.plane.normal.copy(), pin_margin=pin_margin(face, p.neck_pin.shaft_d))


def head_fit(split: HeadSplit, uv, shaft_d: float) -> tuple[bool, float]:
    """(centro dentro de la cara, margen vástago–borde) para un centro (u, v) sobre el plano de la cara."""
    _plane, shape = _face_shape(split.face)
    return pin_fit(shape, uv, shaft_d)


# ------------------------------------------------------- elegir el pasador desde la vista de costado
@dataclass
class HeadPinPreview:
    """Cara del cuello + centro automático del pasador, para elegir el centro a mano mirando de costado.

    El plano del cuello contiene el eje X (está simetrizado), así que de costado (mirando a lo largo de X) se ve de
    canto, como una línea: el pasador solo se desplaza a lo largo de ella (adelante / atrás) y siempre en x = 0.
    Un punto cualquiera de la vista de costado se lleva al pasador por proyección ortogonal sobre el plano."""

    split: HeadSplit
    default_center: np.ndarray       # el que usaría `build_head` sin `pin_center`
    _shape: object = field(default=None, repr=False)

    @property
    def plane(self) -> Plane:
        return self.split.plane

    @property
    def along(self) -> np.ndarray:
        """Dirección sobre el plano del cuello, de costado (x = 0), apuntando hacia adelante (+Y)."""
        n = self.plane.normal
        t = np.array([0.0, n[2], -n[1]])
        return t / np.linalg.norm(t)

    def project(self, point) -> np.ndarray:
        """Punto del mundo -> centro de pasador: sobre el plano del cuello y con x = 0."""
        c = np.asarray(point, float).copy()
        c = c - ((c - self.plane.origin) @ self.plane.normal) * self.plane.normal
        c[0] = 0.0
        return c

    def _face(self):
        if self._shape is None:
            self._shape = _face_shape(self.split.face)
        return self._shape

    def fit(self, point, shaft_d: float) -> tuple[bool, float]:
        """(centro dentro de la cara, margen vástago–borde) para un centro del mundo."""
        plane, shape = self._face()
        uv = plane.to_uv(np.asarray(point, float)[None])[0]
        return pin_fit(shape, uv, shaft_d)

    def trace(self) -> list[np.ndarray]:
        """Tramos (2×3) donde la cara del cuello corta el plano x = 0: lo que se ve de canto de costado."""
        from shapely.geometry import LineString

        plane, shape = self._face()
        c0, t = self.split.face.center, self.along
        line = LineString(plane.to_uv(np.array([c0 - 1e3 * t, c0 + 1e3 * t])))
        hit = shape.intersection(line)
        parts = list(hit.geoms) if hasattr(hit, "geoms") else [hit]
        return [plane.to_world(np.asarray(g.coords, float)) for g in parts if g.geom_type == "LineString" and not g.is_empty]

    def profile(self, center, pin: PinSpec) -> np.ndarray:
        """Contorno de costado del pasador (vástago + cabeza, sin chaflán), 8 puntos 3D en x = 0."""
        c, t, a = np.asarray(center, float), self.along, self.split.face.outward
        rs, rh, L, H = pin.shaft_d / 2, pin.head_d / 2, pin.shaft_len, pin.head_h
        pts = [(-rs, 0), (rs, 0), (rs, L), (rh, L), (rh, L + H), (-rh, L + H), (-rh, L), (-rs, L)]
        return np.array([c + x * t + y * a for x, y in pts])


def head_pin_preview(split: HeadSplit, spec: HeadSpec) -> HeadPinPreview:
    """Vista previa del pasador de la cabeza (misma regla de centro automático que `build_head`)."""
    c = propose_pin_center(split.face) if spec.auto else split.face.center
    return HeadPinPreview(split, np.asarray(c, float))
