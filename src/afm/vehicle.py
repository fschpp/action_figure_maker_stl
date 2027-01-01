"""Vehículos (etapa V1, `docs/PLAN_vehiculos.md`): importar un STL armado con varias cáscaras, separar las piezas que giran y
articularlas al chasis con un tipo de articulación de `joint_types` (`split_axle`).

Convenciones: Z arriba; el STL puede venir en cualquier unidad (se escala a `largo_mm`). Una «cáscara» es una componente conexa de
la malla de entrada; se numeran de forma determinista y el JSON del vehículo las usa para decir qué forma cada pieza.
"""
from __future__ import annotations

import colorsys
import contextlib
import json
import os
from dataclasses import dataclass, replace

import numpy as np
import trimesh

from . import joint_types as JT
from . import solids as S
from .limbs import ContactFace
from .meshio import _meshfix, _pyfix
from .params import Params

FORMAT = "afm-vehiculo-1"
TYPES = ("rueda", "volante", "helice")       # las puertas (bisagra) son la etapa V2
PINNED = "pieza"                             # parte separada con un corte, articulada con pasador
AXES = {"x": 0, "y": 1, "z": 2}
MIN_LOOSE_RATIO = 0.01                       # una parte suelta del chasis más chica que esto (vs. la mayor) se descarta


@dataclass
class Part:
    name: str
    kind: str
    shells: list[int]
    axis: str                                # «x» | «y» | «z»: dirección del eje
    joint: dict                              # {"tipo": "split_axle", ...medidas}


def load_shells(path: str, largo_mm: float) -> list[trimesh.Trimesh]:
    """Cáscaras del STL escaladas a `largo_mm` (lado horizontal más largo), apoyadas en z = 0 y centradas en planta."""
    mesh = trimesh.load(path, force="mesh")
    mesh.merge_vertices()
    lo, hi = mesh.bounds
    scale = float(largo_mm) / float(max(hi[:2] - lo[:2]))
    mesh.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    mesh.apply_scale(scale)
    shells = list(mesh.split(only_watertight=False))

    def key(s):
        return (-len(s.faces), *np.round(s.bounds.ravel(), 3).tolist())

    return sorted(shells, key=key)


def _inside_cylinder(shell, center, k: int, radius: float, lo: float, hi: float) -> bool:
    v = shell.vertices
    radial = np.linalg.norm(np.delete(v - center, k, axis=1), axis=1)
    return bool(radial.max() <= radius and v[:, k].min() >= lo and v[:, k].max() <= hi)


def detect_wheels(shells: list[trimesh.Trimesh]) -> list[Part]:
    """Ruedas: discos bajos, finos en X o en Y, con un gemelo espejado. Se llevan todas las cáscaras que entran en su cilindro."""
    bounds = np.array([s.bounds for s in shells])
    lo, hi = bounds[:, 0].min(0), bounds[:, 1].max(0)
    length = float(max(hi[:2] - lo[:2]))
    mid = (lo + hi) / 2
    discs = []
    for i, (a, b) in enumerate(bounds):
        e, c = b - a, (a + b) / 2
        for k in (0, 1):
            other = e[[1 - k, 2]]
            d = float(other.max())
            if d >= 0.1 * length and other.min() >= 0.88 * d and 0.08 * d < e[k] <= 0.7 * d and c[2] < lo[2] + 0.5 * (hi[2] - lo[2]):
                discs.append((i, k, c, d, e[k]))
    paired = []
    for i, k, c, d, w in discs:
        mirror = c.copy()
        mirror[k] = 2 * mid[k] - c[k]
        if abs(c[k] - mid[k]) > w / 2 and any(k2 == k and abs(d2 - d) < 0.1 * d and np.linalg.norm(c2 - mirror) < 0.15 * d
                                              for _j, k2, c2, d2, _w in discs):
            paired.append((i, k, c, d, w))
    wheels, taken = [], set()
    for i, k, c, d, w in sorted(paired, key=lambda x: (-x[3], -x[4], x[0])):     # la más grande primero: la cubierta
        if i in taken:
            continue
        a, b = bounds[i][0][k], bounds[i][1][k]
        members = [j for j, s in enumerate(shells)
                   if j not in taken and _inside_cylinder(s, c, k, d / 2 * 1.03, a - 0.35 * w, b + 0.35 * w)]
        taken.update(members)
        wheels.append((c, k, members))
    wheels.sort(key=lambda x: (round(float(x[0][1 - x[1]]), 1), float(x[0][x[1]])))
    return [Part(f"rueda_{n}", "rueda", m, "xy"[k], {"tipo": "split_axle"}) for n, (_c, k, m) in enumerate(wheels, 1)]


def analyze(path: str, largo_mm: float = 150.0) -> tuple[dict, list[trimesh.Trimesh]]:
    shells = load_shells(path, largo_mm)
    parts = detect_wheels(shells)
    cfg = {"formato": FORMAT, "origen": path, "largo_mm": float(largo_mm),
           "piezas": [{"nombre": p.name, "tipo": p.kind, "cascaras": p.shells, "eje": p.axis, "articulacion": p.joint} for p in parts]}
    return cfg, shells


def preview(shells: list[trimesh.Trimesh], cfg: dict, path: str) -> None:
    """PLY a color: el chasis en gris y cada pieza móvil de un color (para revisar la separación en cualquier visor)."""
    color = {}
    for n, p in enumerate(cfg["piezas"]):
        rgb = [int(255 * x) for x in colorsys.hsv_to_rgb((n * 0.618) % 1.0, 0.8, 0.95)]
        for i in resolve_shells(p, shells):
            color[i] = [*rgb, 255]
    out = []
    for i, s in enumerate(shells):
        m = s.copy()
        m.visual.face_colors = color.get(i, [170, 170, 170, 255])
        out.append(m)
    trimesh.util.concatenate(out).export(path)


def resolve_shells(part: dict, shells: list[trimesh.Trimesh]) -> list[int]:
    """Cáscaras de una pieza: las listadas en `cascaras` más las que caben enteras en `caja` ([[x,y,z],[x,y,z]] en mm)."""
    ids = set(int(i) for i in part.get("cascaras", []))
    bad = [i for i in ids if not 0 <= i < len(shells)]
    if bad:
        raise ValueError(f"{part.get('nombre')}: cáscaras inexistentes {sorted(bad)} (hay {len(shells)})")
    if part.get("caja"):
        a, b = np.asarray(part["caja"], float)
        ids |= {i for i, s in enumerate(shells) if (s.bounds[0] >= a).all() and (s.bounds[1] <= b).all()}
    if not ids:
        raise ValueError(f"{part.get('nombre')}: la pieza no tiene ninguna cáscara")
    return sorted(ids)


@contextlib.contextmanager
def _quiet_stderr():
    try:
        saved = os.dup(2)
        null = os.open(os.devnull, os.O_WRONLY)
    except OSError:
        yield
        return
    try:
        os.dup2(null, 2)
        yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)
        os.close(null)


def _fan_fill(shell: trimesh.Trimesh) -> "trimesh.Trimesh | None":
    """Cierra cada borde abierto con un abanico hacia su centro. No borra nada: sirve para las cáscaras con agujeros."""
    edges = shell.edges
    have = set(map(tuple, edges.tolist()))
    following: dict[int, list[int]] = {}
    for a, b in edges.tolist():
        if (b, a) not in have:
            following.setdefault(a, []).append(b)
    if not following:
        return None
    verts, faces = list(shell.vertices), list(shell.faces)
    while following:
        start = next(iter(following))
        path = [start]
        while path[-1] in following:
            v = path[-1]
            nxt = following[v].pop()
            if not following[v]:
                del following[v]
            if nxt in path:                                       # lazo cerrado (puede ser uno interno del camino)
                i = path.index(nxt)
                loop = path[i:]
                centre = len(verts)
                verts.append(shell.vertices[loop].mean(0))
                faces += [[b, a, centre] for a, b in zip(loop, loop[1:] + loop[:1])]
                del path[i + 1:]
                if len(path) == 1 and path[0] not in following:
                    break
            else:
                path.append(nxt)
    return trimesh.Trimesh(np.asarray(verts), np.asarray(faces), process=False)


def _same_size(a: trimesh.Trimesh, b: trimesh.Trimesh) -> bool:
    """La reparación no tiene que haber recortado nada (MeshFix a veces tira media cáscara sin avisar)."""
    return bool(np.abs(a.bounds - b.bounds).max() <= max(0.3, 0.03 * float(a.extents.max())))


def solidify(shell: trimesh.Trimesh) -> "S.Manifold | None":
    """La cáscara como sólido. Si está abierta se prueba, en orden: tal cual, cerrar bordes, MeshFix y, para las grandes,
    voxelizar (conserva la forma con una piel de ~0,4 mm). `None` si no encierra volumen (calcomanías, caras sueltas)."""
    def meshfix():
        with _quiet_stderr():                                     # MeshFix escribe desde C por cada cáscara que no cierra
            return _meshfix(shell)

    for make in (lambda: shell, lambda: _fan_fill(shell), lambda: _pyfix(shell), meshfix):
        candidate = make()
        if candidate is None or len(candidate.faces) < 4 or not _same_size(shell, candidate):
            continue
        try:
            mf = S.to_manifold(candidate)
            if mf.volume() < 0:
                flipped = candidate.copy()
                flipped.invert()
                mf = S.to_manifold(flipped)
        except S.MeshNotManifold:
            continue
        if mf.volume() > 1e-3:
            return mf
    if float(shell.extents.max()) >= 8.0 and float(shell.extents.min()) > 0.4:
        vox = shell.voxelized(0.4).fill()
        skin = vox.marching_cubes
        skin.apply_transform(vox.transform)
        skin.merge_vertices()
        trimesh.repair.fix_normals(skin)
        try:
            return S.to_manifold(skin)
        except S.MeshNotManifold:
            return None
    return None


def cut_shell(shells: list, cut: dict) -> tuple[list, np.ndarray, np.ndarray]:
    """Corta la cáscara `cut["cascara"]` con el plano de `cut["puntos"]` (3 puntos, mm).

    Devuelve `(cáscaras, centro de la cara, normal)`: la parte separada (la más chica) queda AL FINAL de la lista, el resto
    conserva el número de la cáscara original. `normal` va de la parte separada hacia la que queda (hacia donde entra el pasador).
    """
    i = int(cut["cascara"])
    p = np.asarray(cut["puntos"], float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.linalg.norm(n) < 1e-6:
        raise ValueError("los 3 puntos del corte están en línea")
    n /= np.linalg.norm(n)
    mf = solidify(shells[i])
    if mf is None:
        raise ValueError("esa cáscara no encierra volumen: no se puede cortar")
    offset = float(n @ p[0])
    plus, minus = mf.split_by_plane(tuple(n), offset)
    if plus.is_empty() or minus.is_empty():
        raise ValueError("el plano no atraviesa la cáscara")
    child_side, parent_side, into = (plus, minus, -n) if plus.volume() <= minus.volume() else (minus, plus, n)
    # el plano es infinito: de lo que quede del lado chico, se separa solo el cuerpo más cercano a los puntos marcados
    bodies = child_side.decompose()
    mark = p.mean(0)
    child = min(bodies, key=lambda b: float(np.linalg.norm(S.to_trimesh(b).vertices - mark, axis=1).min()))
    parent = S.union(parent_side, *[b for b in bodies if b is not child])
    tm = S.to_trimesh(child)
    on = np.abs(tm.triangles @ n - offset).max(axis=1) < 1e-3
    if not on.any():
        raise ValueError("no quedó una cara de corte")
    centre = np.average(tm.triangles_center[on], axis=0, weights=tm.area_faces[on])
    out = list(shells)
    out[i] = S.to_trimesh(parent)
    out.append(tm)
    return out, centre, into


def apply_cuts(shells: list, cuts: list) -> list:
    for c in cuts:
        shells = cut_shell(shells, c)[0]
    return shells


def _swell(mf: "S.Manifold", by: float = 0.01) -> "S.Manifold":
    """Agranda la cáscara `by` mm por lado: dos cáscaras que apenas se tocan en una arista pasan a solaparse (sin esto el STL sale
    con aristas de 4 caras, «non-manifold» en el laminador)."""
    lo, hi = np.array(mf.bounding_box()).reshape(2, 3)
    c, size = (lo + hi) / 2, np.maximum(hi - lo, 0.1)
    return mf.translate(tuple(-c)).scale(tuple(1.0 + 2.0 * by / size)).translate(tuple(c))


def _clean(mf: "S.Manifold", label: str, warnings: list[str]) -> "S.Manifold":
    """Descarta las motas y avisa de las partes que quedaron sueltas (no se unen a nada y se imprimirían aparte)."""
    parts = mf.decompose()
    if len(parts) <= 1:
        return mf
    parts = sorted(parts, key=lambda p: -p.volume())
    keep = [p for p in parts if p.volume() >= MIN_LOOSE_RATIO * parts[0].volume()]
    if len(parts) > len(keep):
        warnings.append(f"{label}: se descartaron {len(parts) - len(keep)} partes sueltas diminutas")
    if len(keep) > 1:
        warnings.append(f"{label}: quedan {len(keep)} partes que no se tocan entre sí; revisalas antes de imprimir")
    return S.union(*keep)


def build(cfg: dict, shells: list[trimesh.Trimesh] | None = None, params: Params | None = None, progress=None) -> dict:
    """`{"chasis": Manifold, "piezas": {nombre: Manifold}, "informe": {...}}`."""
    say = progress or (lambda _m: None)
    params = params or Params()
    if cfg.get("formato") != FORMAT:
        raise ValueError(f"no es un vehículo {FORMAT}")
    shells = shells if shells is not None else apply_cuts(load_shells(cfg["origen"], cfg["largo_mm"]), cfg.get("cortes", []))
    if not cfg.get("piezas"):
        raise ValueError("el vehículo no tiene piezas móviles")
    warnings: list[str] = []

    say("Convirtiendo cáscaras en sólidos…")
    solids = [None if m is None else _swell(m, 0.01 + 0.003 * (i % 7)) for i, m in enumerate(solidify(s) for s in shells)]
    dropped = sum(m is None for m in solids)
    if dropped:
        warnings.append(f"{dropped} cáscaras sin volumen (abiertas o planas) quedaron fuera")

    owned: dict[int, str] = {}
    entries = []
    for p in cfg["piezas"]:
        name, kind = p["nombre"], p["tipo"]
        if kind not in TYPES + (PINNED,):
            raise ValueError(f"{name}: tipo «{kind}» no disponible todavía (válidos: {', '.join(TYPES)})")
        ids = resolve_shells(p, shells)
        for i in ids:
            if i in owned:
                raise ValueError(f"{name}: la cáscara {i} ya es de «{owned[i]}»")
            owned[i] = name
        entries.append((name, p, ids))
    if len({e[0] for e in entries}) != len(entries) or any(e[0] == "chasis" for e in entries):
        raise ValueError("los nombres de las piezas tienen que ser distintos y no pueden ser «chasis»")

    rest = [m for i, m in enumerate(solids) if m is not None and i not in owned]
    if not rest:
        raise ValueError("no queda nada para el chasis")
    say("Uniendo el chasis…")
    chassis = S.union(*rest)
    lo, hi = np.array(chassis.bounding_box()).reshape(2, 3)
    mid = (lo + hi) / 2

    # 1) geometría de cada pieza móvil: centro, dirección hacia afuera y sólido con un cubo macizo donde va el agujero
    wheels, pinned = [], []
    for name, p, ids in entries:
        members = [solids[i] for i in ids if solids[i] is not None]
        if not members:
            raise ValueError(f"{name}: ninguna de sus cáscaras encierra volumen")
        if p["tipo"] == PINNED:
            pinned.append((name, dict(p["articulacion"]), _clean(S.union(*members), name, warnings)))
            continue
        k = AXES[p["eje"]]
        joint = dict(p.get("articulacion") or {"tipo": "split_axle"})
        t = JT.get(joint.pop("tipo", "split_axle"))
        if "rueda" not in t.slots:
            raise ValueError(f"{name}: el tipo «{t.id}» no sirve para un vehículo")
        jp = replace(t.default_params(params, "rueda"), **joint)
        main = max(members, key=lambda m: m.volume()) if len(members) > 1 else members[0]
        boxes = np.array([m.bounding_box() for m in members]).reshape(-1, 2, 3)
        a, b = boxes[:, 0].min(0), boxes[:, 1].max(0)
        mbox = np.array(main.bounding_box()).reshape(2, 3)
        center = (mbox[0] + mbox[1]) / 2 if p["tipo"] == "rueda" else (a + b) / 2
        out = 1.0 if center[k] >= mid[k] else -1.0
        d = np.zeros(3)
        d[k] = out
        center = center.copy()
        if p.get("centro"):                                       # centro del eje a mano (mm); la coordenada del eje se ignora
            center = np.asarray(p["centro"], float).copy()
        center[k] = a[k] if out > 0 else b[k]                     # cara interior
        hub = S.cylinder_along(center, d, jp.bore_r + params.min_wall + 0.4, float(b[k] - a[k]), 64)
        solid = _clean(S.union(hub, *members), name, warnings)
        wheels.append((name, t, jp, center, d, solid))

    # 2) el chasis gana un buje por pieza y un eje que lo une con el gemelo (o con el cuerpo)
    supports = []
    used: set[int] = set()
    for n, (name, t, jp, c, d, _w) in enumerate(wheels):
        boss_r = jp.axle_d / 2 + jp.relief + params.min_wall
        back = jp.axial_gap + jp.root_depth + 2.5
        supports.append(S.cylinder_along(c, d, boss_r, back, 64, start=-back))
        if n in used:
            continue
        twin = next((m for m, o in enumerate(wheels) if m != n and m not in used and np.dot(o[4], d) < -0.99
                     and np.linalg.norm(np.cross(o[3] - c, d)) < 0.5), None)
        if twin is not None:
            used |= {n, twin}
            span = float(np.linalg.norm(wheels[twin][3] - c)) - 2 * (back - 0.5)
            if span > 0:
                supports.append(S.cylinder_along(c, -d, jp.axle_d / 2 + 1.0, span + 1.0, 64, start=back - 1.0))
        else:
            for reach in range(1, 41):
                rod = S.cylinder_along(c, -d, jp.axle_d / 2 + 1.0, float(reach) + 1.0, 64, start=back - 1.0)
                if (rod ^ chassis).volume() > 5.0:
                    supports.append(rod)
                    break
            else:
                warnings.append(f"{name}: no se encontró chasis detrás del eje")
    chassis = S.union(chassis, *supports)

    # 3) articular
    cutters, adds, pieces, report = [], [], {}, []
    for name, t, jp, c, d, solid in wheels:
        say(f"Articulando {name}…")
        face = ContactFace(center=c, outward=-d, area=float(np.pi * jp.head_r ** 2))
        res = t.build(JT.JointSite(slot="rueda", side="izq", child=solid, face=face, params=params, jp=jp))
        pieces[name] = res.pieces["child"]
        cutters += res.cutters["parent"]
        adds += res.parent_adds
        warnings += [f"{name}: {w}" for w in res.warnings]
        report.append({"nombre": name, "articulacion": t.id, "eje": [round(float(x), 3) for x in d],
                       "centro_mm": [round(float(x), 2) for x in c], **res.report})
    chassis = _clean(S.difference(chassis, *cutters), "chasis", warnings)
    chassis = S.union(chassis, *adds)

    # 4) piezas cortadas: pasador hongo en la pieza y cavidad en el chasis (se imprimen armadas, como en las figuras)
    for name, joint, solid in pinned:
        say(f"Articulando {name}…")
        t = JT.get(joint.pop("tipo", "mushroom"))
        centre = np.asarray(joint.pop("punto"), float)
        into = np.asarray(joint.pop("normal"), float)
        jp = replace(t.default_params(params, "hombro"), **joint)
        c = params.clearance
        probe = S.cylinder_along(centre, into, jp.head_d / 2 + c + params.min_wall, jp.head_h + c + params.min_wall, 48,
                                 start=jp.shaft_len)
        if (probe ^ chassis).volume() < 0.97 * probe.volume():
            warnings.append(f"{name}: la cabeza del pasador no queda rodeada de material; movelo o achicalo")
        face = ContactFace(center=centre, outward=into, area=float(np.pi * jp.head_d ** 2 / 4))
        res = t.build(JT.JointSite(slot="hombro", side="izq", child=solid, face=face, params=params, jp=jp))
        chassis = _clean(S.difference(chassis, *res.cutters["parent"]), "chasis", warnings)
        pieces[name] = res.pieces["child"]
        report.append({"nombre": name, "articulacion": t.id, "atrapada": True, "eje": [round(float(x), 3) for x in into],
                       "centro_mm": [round(float(x), 2) for x in centre]})
    for i, a in enumerate(report):
        a["interferencia_mm3"] = round(float((pieces[a["nombre"]] ^ chassis).volume()), 3)
        for b in report[i + 1:]:
            if (pieces[a["nombre"]] ^ pieces[b["nombre"]]).volume() > 1.0:
                warnings.append(f"{a['nombre']} y {b['nombre']} se superponen")
    return {"chasis": chassis, "piezas": pieces,
            "informe": {"piezas": report, "avisos": warnings, "armado": "post_assembly"}}


def print_ready(mf: "S.Manifold", direction) -> trimesh.Trimesh:
    """La pieza acostada para imprimir: el eje vertical, la cara interior sobre la cama."""
    tm = S.to_printable_trimesh(mf)
    d = np.asarray(direction, float)
    tm.apply_transform(trimesh.geometry.align_vectors(d / np.linalg.norm(d), [0.0, 0.0, 1.0]))
    tm.apply_translation([0.0, 0.0, -tm.bounds[0][2]])
    return tm


def export(result: dict, outdir: str) -> list[str]:
    os.makedirs(outdir, exist_ok=True)
    files = []

    def save(mesh, name):
        path = os.path.join(outdir, name)
        mesh.export(path)
        files.append(path)

    chassis = S.to_printable_trimesh(result["chasis"])
    bad = int((np.unique(chassis.edges_sorted, axis=0, return_counts=True)[1] != 2).sum())
    if bad:
        result["informe"]["avisos"].append(f"chasis: {bad} aristas no-variedad (cáscaras que se rozan); revisalas en el laminador")
    trapped = [a["nombre"] for a in result["informe"]["piezas"] if a.get("atrapada")]
    # las piezas con pasador van dentro de chasis.stl, en su lugar: se imprimen armadas
    whole = trimesh.util.concatenate([chassis] + [S.to_printable_trimesh(result["piezas"][n]) for n in trapped])
    save(whole, "chasis.stl")
    for a in result["informe"]["piezas"]:
        if a.get("atrapada"):
            continue
        save(print_ready(result["piezas"][a["nombre"]], a["eje"]), f"{a['nombre']}.stl")
    save(trimesh.util.concatenate([S.to_printable_trimesh(m) for m in (result["chasis"], *result["piezas"].values())]),
         "armado_vista.stl")
    info = os.path.join(outdir, "informe.json")
    with open(info, "w", encoding="utf-8") as f:
        json.dump(result["informe"], f, ensure_ascii=False, indent=2)
    return files + [info]
