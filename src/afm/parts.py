"""Piezas crudas con puertos (plan de piezas intercambiables, §3.2 y Apéndice A).

Una pieza es una malla CRUDA (sin pasadores, cavidades, clic ni lengüetas: eso se genera al armar con los parámetros de
la línea) más un JSON `afm-pieza-1` con sus puertos. Este módulo solo define el formato y su lectura/escritura; el
orden en disco y las versiones los maneja `catalog.py`.

Convenciones:

* Mm reales, sin reescalar. `altura_figura_mm` es la altura de la figura de origen (pies → coronilla).
* Lado de trabajo +X (izquierda); la derecha sale por espejo. Las piezas asimétricas llevan `espejable: false`.
* La malla se guarda en el marco de la figura de origen (Z arriba, +Y frente, x = 0 simetría); la mano estándar
  (`afm-mano-1`) conserva su marco local con el origen en la muñeca.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

import numpy as np

from . import __version__
from . import solids as S
from .ports import PORT_CLASSES, Port, PortError, PortFrame, face_from_mesh, port_class

PIECE_FORMAT = "afm-pieza-1"
TYPES = ("cabeza", "torso", "torso_sup", "pelvis", "brazo", "pierna", "mano",
         "antebrazo", "pantorrilla", "bota", "pie", "accesorio")
STATES = ("borrador", "validada", "impresa")
TAGS = ("estandar", "propia")
SIDES = ("izq", "der", "centro")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# Puertos por tipo de pieza: nombre -> (rol, requerido). El nombre empieza con la clase del puerto (`hombro_izq`).
PORT_SPEC: dict[str, dict[str, tuple[str, bool]]] = {
    "cabeza": {"cuello": ("enchufe", True)},
    "torso": {"cuello": ("toma", False), "hombro_izq": ("toma", True), "hombro_der": ("toma", True),
              "cadera_izq": ("toma", True), "cadera_der": ("toma", True)},
    "torso_sup": {"cuello": ("toma", False), "hombro_izq": ("toma", True), "hombro_der": ("toma", True),
                  "cintura": ("toma", True)},
    "pelvis": {"cintura": ("enchufe", True), "cadera_izq": ("toma", True), "cadera_der": ("toma", True)},
    "brazo": {"hombro": ("enchufe", True), "muneca": ("toma", False), "codo": ("enchufe", False)},
    "pierna": {"cadera": ("enchufe", True), "rodilla": ("enchufe", False), "tobillo": ("toma", False)},
    "mano": {"muneca": ("enchufe", True)},
    "antebrazo": {"codo": ("toma", True), "muneca": ("toma", False)},
    "pantorrilla": {"rodilla": ("toma", True), "tobillo": ("toma", False)},
    "bota": {"rodilla": ("enchufe", True)},
    "pie": {"tobillo": ("enchufe", True)},
    "accesorio": {},
}


class PieceError(ValueError):
    """La pieza no cumple el formato (tipo desconocido, puertos que faltan, hash que no coincide…)."""


NAME_MAX = 60


def clean_name(text: str) -> str:
    """Nombre para mostrar ya limpio (espacios colapsados). Vacío = quitar el nombre y volver a mostrar el `id`."""
    name = " ".join((text or "").split())
    if any(ord(c) < 32 for c in name):
        raise PieceError("el nombre no puede llevar caracteres de control")
    if len(name) > NAME_MAX:
        raise PieceError(f"el nombre es demasiado largo ({len(name)} > {NAME_MAX} caracteres)")
    return name


def stl_name(piece_id: str, version: int) -> str:
    return f"{piece_id}@{version}.stl"


def meta_name(piece_id: str, version: int) -> str:
    return f"{piece_id}@{version}.pieza.json"


def color_name(piece_id: str, version: int) -> str:
    """Nombre del FBX de color de una pieza, junto a su STL (T35)."""
    return f"{piece_id}@{version}.fbx"


def colorrgb_name(piece_id: str, version: int) -> str:
    """Nombre del color extraído de un FBX (`colorrgb`, sin el FBX) de una pieza `rgb` publicada con «incluir el color»."""
    return f"{piece_id}@{version}.colorrgb.npz"


ROLE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")        # igual que `palette.Role`


def roles_name(piece_id: str, version: int) -> str:
    """Nombre del paquete de roles de color de una pieza, junto a su STL (T42)."""
    return f"{piece_id}@{version}.color.npz"


def retouch_name(piece_id: str, version: int) -> str:
    """Nombre del archivo de retoque manual del color de una pieza, junto a su STL (`PLAN_retoque_color_pieza.md`, R03)."""
    return f"{piece_id}@{version}.retoque.json"


COLOR_MODES = ("rgb", "roles")


def color_mode(color) -> str:
    """Modo del bloque `color`: `"rgb"` (el FBX entero, T35; es el de las fichas sin `modo`) o `"roles"` (paquete `.color.npz`, T42)."""
    return str((color or {}).get("modo") or "rgb")


def color_problems(color) -> list[str]:
    """Problemas de formato del bloque `color` de una pieza (no abre el FBX ni el paquete). Valida los dos modos."""
    if not color:
        return []
    out = []
    mode = color_mode(color)
    if mode not in COLOR_MODES:
        return [f"color: modo desconocido «{mode}» (hay {', '.join(COLOR_MODES)})"]
    for k in ("fuente", "sha256", "similitud") + (("roles",) if mode == "roles" else ()):
        if k not in color:
            out.append(f"color: falta «{k}»")
    if mode == "roles" and "roles" in color:
        r = color["roles"]
        if not isinstance(r, list) or not r or not all(isinstance(x, str) and ROLE_ID_RE.match(x) for x in r) or len(set(r)) != len(r):
            out.append("color: «roles» tiene que ser una lista no vacía de ids de rol sin repetir")
    if "retoque" in color:                       # R03: retoque manual (solo piezas por roles); el bloque es aditivo
        rt = color["retoque"]
        if mode != "roles":
            out.append("color: «retoque» solo vale para piezas con color por roles")
        elif not isinstance(rt, dict):
            out.append("color: «retoque» tiene que ser un diccionario")
        else:
            for k in ("fuente", "sha256"):
                if not isinstance(rt.get(k), str) or not rt.get(k):
                    out.append(f"color.retoque: falta «{k}»")
            if not isinstance(rt.get("n"), int) or isinstance(rt.get("n"), bool) or rt["n"] < 0:
                out.append("color.retoque: «n» tiene que ser un entero ≥ 0")
            rr = rt.get("roles")
            if not isinstance(rr, list) or not all(isinstance(x, str) and ROLE_ID_RE.match(x) for x in rr) or len(set(rr)) != len(rr):
                out.append("color.retoque: «roles» tiene que ser una lista de ids de rol sin repetir")
    sim = color.get("similitud")
    if sim is not None:
        try:
            M = np.asarray(sim, float)
            if M.shape != (4, 4) or not np.all(np.isfinite(M)) or abs(np.linalg.det(M[:3, :3])) < 1e-12:
                out.append("color: «similitud» no es una matriz 4×4 válida")
        except (TypeError, ValueError):
            out.append("color: «similitud» no es una matriz 4×4 válida")
    return out


MOUNT_BLOCK_FORMAT = "afm-montura-pieza-1"
MOUNT_HOST_TYPES = ("torso", "torso_sup", "pelvis")      # piezas que pueden llevar una montura horneada (M17)


def mount_block_problems(block, tipo: str) -> list[str]:
    """Problemas de formato del bloque `montura` de una pieza (M17; no abre la malla ni el arma). Una pieza lleva una lista de
    monturas ya unidas a su malla: cada una con su `MountSpec` (`spec`), la normal con la que se construyó, la pared y la ficha del arma."""
    if not block:
        return []
    if tipo not in MOUNT_HOST_TYPES:
        return [f"montura: una pieza «{tipo}» no lleva monturas (solo {', '.join(MOUNT_HOST_TYPES)})"]
    if not isinstance(block, dict) or block.get("formato") != MOUNT_BLOCK_FORMAT:
        return [f"montura: el formato tiene que ser «{MOUNT_BLOCK_FORMAT}»"]
    items = block.get("monturas")
    if not isinstance(items, list) or not items:
        return ["montura: «monturas» tiene que ser una lista no vacía"]
    from .mount import MountError, MountSpec

    out = []
    for i, it in enumerate(items, start=1):
        if not isinstance(it, dict):
            out.append(f"montura {i}: tiene que ser un diccionario")
            continue
        try:
            MountSpec.from_dict(it.get("spec"))
        except MountError as exc:
            out.append(f"montura {i}: {exc}")
        n = it.get("normal_construccion")
        if not (isinstance(n, list) and len(n) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in n)):
            out.append(f"montura {i}: «normal_construccion» tiene que ser [x, y, z]")
        w = it.get("min_wall_mm")
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not w > 0:
            out.append(f"montura {i}: «min_wall_mm» tiene que ser un número mayor que 0")
        if not isinstance(it.get("arma_sha256"), str) or not it.get("arma_sha256"):
            out.append(f"montura {i}: falta «arma_sha256»")
    return out


def color_block(mesh, fbx_path: str, *, similarity=None, frame=None, front_confirmed: bool = False, **kw) -> dict:
    """Bloque `color` para una pieza con su FBX: alinea el FBX con la malla de la pieza (`colorpiece.align_fbx_to_piece`, que levanta
    `PieceColorError` si no calza) y devuelve `{fuente, sha256, similitud, texturas, estado, alineacion}`. `fuente` queda con el
    nombre que se le pone al copiarlo (`write_piece(..., color_fbx=)`).

    `similarity` (4×4 FBX → pieza, p. ej. la de la figura entera para una pieza recortada de una figura): no se alinea, se usa esa matriz y la
    alineación queda como `{origen: "figura"}`. `frame` (un `FigureFrame` ya calculado): igual, con su informe. `front_confirmed`: si en una cabeza
    (`front=` en `kw`) la cara del FBX quedó hacia atrás o no se pudo decidir (`PieceFrontError`), se guarda igual y el informe anota `frente_confirmado`;
    sin esto el error se propaga."""
    import io

    from PIL import Image

    from .colorpiece import PieceColorError, PieceFrontError, align_fbx_to_piece
    from .fbxio import load_textured

    if similarity is not None and frame is not None:
        raise PieceColorError("la pose es o la similitud dada o la ya calculada, no las dos")
    tm = load_textured(fbx_path)
    if frame is not None:
        matrix, report = np.asarray(frame.matrix, float), dict(frame.report)
    elif similarity is not None:
        try:
            matrix = np.asarray(similarity, float)
        except (TypeError, ValueError):
            matrix = None
        if matrix is None or matrix.shape != (4, 4) or not np.all(np.isfinite(matrix)) or abs(np.linalg.det(matrix[:3, :3])) < 1e-12:
            raise PieceColorError("la similitud FBX → pieza tiene que ser una matriz 4×4 válida")
        report = {"origen": "figura"}                     # la dio quien llama: no se midió contra esta pieza
    else:
        try:
            fr = align_fbx_to_piece(tm, _as_trimesh(mesh), **kw)
        except PieceFrontError as exc:
            if not front_confirmed:
                raise
            fr = exc.frame                                # la persona vio el aviso y confirmó guardar con la cara al revés
            fr.report["frente_confirmado"] = True
        matrix, report = np.asarray(fr.matrix, float), dict(fr.report)
    with Image.open(io.BytesIO(tm.images["base_color"])) as im:
        w, h = im.size
    return {"fuente": "", "sha256": sha256_file(fbx_path), "similitud": matrix.tolist(),
            "texturas": {"base": f"{w}x{h}"}, "estado": "alineada",
            "alineacion": {k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in report.items()}}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class PieceMeta:
    """Metadatos `afm-pieza-1` de una pieza (ver Apéndice A del plan)."""

    id: str
    version: int
    tipo: str
    puertos: dict                       # nombre -> Port
    descripcion: str = ""
    origen: dict = field(default_factory=dict)
    altura_figura_mm: float | None = None
    lado: str = "izq"
    espejable: bool = True
    stl: str = ""
    sha256: str = ""
    volumen_mm3: float = 0.0
    bbox: list = field(default_factory=lambda: [[0.0] * 3, [0.0] * 3])
    articulaciones: list = field(default_factory=list)    # JointSpec internos, en el marco de la pieza (más adelante)
    mecanismo: dict | None = None
    estado: str = "borrador"
    etiquetas: list = field(default_factory=list)
    nombre: str = ""                    # nombre para mostrar (opcional, editable); el `id` y la `ref` no cambian nunca
    color: dict | None = None           # color propio (T35): {fuente, sha256, similitud 4×4 FBX→STL, texturas, estado}; None = sin color
    montura: dict | None = None         # M17: monturas de armas ya incluidas en la malla (`mount_bake`); None = pieza cruda sin montura

    @property
    def display_name(self) -> str:
        """Nombre que se ve en las listas: el `nombre` si lo tiene, si no el `id`."""
        return self.nombre or self.id

    @property
    def ref(self) -> str:
        """Referencia inmutable `id@version`."""
        return f"{self.id}@{self.version}"

    def problems(self) -> list[str]:
        """Problemas de formato (no abre la malla)."""
        out: list[str] = []
        if not ID_RE.match(self.id or ""):
            out.append(f"id inválido «{self.id}»: minúsculas, números y guiones (p. ej. pierna-botas-01)")
        if self.version < 1:
            out.append(f"versión inválida: {self.version}")
        if self.tipo not in TYPES:
            out.append(f"tipo desconocido «{self.tipo}» (hay {', '.join(TYPES)})")
            return out
        if self.estado not in STATES:
            out.append(f"estado desconocido «{self.estado}» (hay {', '.join(STATES)})")
        if self.lado not in SIDES:
            out.append(f"lado desconocido «{self.lado}» (hay {', '.join(SIDES)})")
        for t in self.etiquetas:
            if t not in TAGS:
                out.append(f"etiqueta desconocida «{t}» (hay {', '.join(TAGS)})")
        out += color_problems(self.color)
        out += mount_block_problems(self.montura, self.tipo)
        spec = PORT_SPEC[self.tipo]
        for name, (rol, required) in spec.items():
            if required and name not in self.puertos:
                out.append(f"falta el puerto «{name}» ({rol}) de una pieza «{self.tipo}»")
        for name, p in self.puertos.items():
            if name.split("_")[0] not in PORT_CLASSES:
                out.append(f"puerto «{name}»: clase desconocida")
                continue
            if p.clase != port_class(name):
                out.append(f"puerto «{name}»: la clase «{p.clase}» no coincide con el nombre")
            if name in spec and p.rol != spec[name][0]:
                out.append(f"puerto «{name}»: el rol es «{p.rol}» y una pieza «{self.tipo}» lleva «{spec[name][0]}»")
            if name not in spec:
                out.append(f"puerto «{name}» no previsto en una pieza «{self.tipo}» (válidos: {', '.join(spec) or 'ninguno'})")
            if abs(np.linalg.norm(p.frame.axis) - 1) > 1e-3 or abs(np.linalg.norm(p.frame.ref) - 1) > 1e-3 \
                    or abs(float(p.frame.axis @ p.frame.ref)) > 1e-3:
                out.append(f"puerto «{name}»: el marco (eje, ref) no es ortonormal")
            if p.face is not None and p.face.area <= 0:
                out.append(f"puerto «{name}»: la cara no tiene área")
        return out

    def to_dict(self) -> dict:
        d = self._base_dict()
        if self.nombre:                 # solo si se renombró: las fichas viejas quedan idénticas
            d["nombre"] = self.nombre
        if self.color:                  # solo con color propio: las fichas sin color quedan idénticas
            d["color"] = self.color
        if self.montura:                # solo con montura horneada (M17): las fichas sin montura quedan idénticas
            d["montura"] = self.montura
        return d

    def _base_dict(self) -> dict:
        return {"formato": PIECE_FORMAT, "id": self.id, "version": int(self.version), "tipo": self.tipo,
                "descripcion": self.descripcion, "origen": self.origen,
                "altura_figura_mm": self.altura_figura_mm, "lado": self.lado, "espejable": bool(self.espejable),
                "stl": self.stl, "sha256": self.sha256, "volumen_mm3": round(float(self.volumen_mm3), 4),
                "bbox": self.bbox, "puertos": {k: p.to_dict() for k, p in self.puertos.items()},
                "articulaciones": self.articulaciones, "mecanismo": self.mecanismo,
                "estado": self.estado, "etiquetas": list(self.etiquetas)}

    @classmethod
    def from_dict(cls, d: dict) -> "PieceMeta":
        if d.get("formato") != PIECE_FORMAT:
            raise PieceError(f"no es una pieza de esta versión (formato {d.get('formato')!r}, se esperaba {PIECE_FORMAT!r})")
        return cls(id=d["id"], version=int(d["version"]), tipo=d["tipo"],
                   puertos={k: Port.from_dict(v) for k, v in d.get("puertos", {}).items()},
                   descripcion=d.get("descripcion", ""), origen=d.get("origen", {}),
                   altura_figura_mm=d.get("altura_figura_mm"), lado=d.get("lado", "izq"),
                   espejable=bool(d.get("espejable", True)), stl=d.get("stl", ""), sha256=d.get("sha256", ""),
                   volumen_mm3=float(d.get("volumen_mm3", 0.0)), bbox=d.get("bbox", [[0.0] * 3, [0.0] * 3]),
                   articulaciones=d.get("articulaciones", []), mecanismo=d.get("mecanismo"),
                   estado=d.get("estado", "borrador"), etiquetas=list(d.get("etiquetas", [])),
                   nombre=str(d.get("nombre") or ""), color=d.get("color") or None, montura=d.get("montura") or None)


def _as_trimesh(mesh):
    import trimesh

    if isinstance(mesh, trimesh.Trimesh):
        return mesh
    return S.to_printable_trimesh(mesh)


def as_read_from_stl(mesh):
    """`mesh` como la devolvería `load_mesh` después de grabarla en STL (precisión simple y vértices soldados), sin tocar el disco."""
    import io

    import trimesh

    out = trimesh.load(io.BytesIO(mesh.export(file_type="stl")), file_type="stl", force="mesh").copy()
    out.merge_vertices()
    if out.volume < 0:
        out.invert()
    return out


def make_origin(figure: str = "", project: str = "", note: str = "") -> dict:
    o = {"figura": figure, "proyecto": project, "motor": __version__, "fecha": datetime.date.today().isoformat()}
    if note:
        o["nota"] = note
    return o


def write_piece(directory: str, meta: PieceMeta, mesh, color_fbx: str | None = None, color_roles=None) -> PieceMeta:
    """Escribe `<id>@<version>.stl` y `<id>@<version>.pieza.json` en `directory` y completa el hash, el volumen y la caja.
    Con `color_fbx` copia además el FBX como `<id>@<version>.fbx` (`meta.color` ya armado con `color_block`). Con `color_roles`
    (un `colorroles.RolesPackage`, T42) guarda `<id>@<version>.color.npz` y completa `meta.color["fuente"]` y `["sha256"]`
    (`meta.color` ya trae `modo`, `similitud`, `roles`, `origen`). Los dos a la vez no.

    `mesh` puede ser un `trimesh.Trimesh` o un `Manifold`. No sobrescribe: si el archivo ya existe es un error (las
    piezas son inmutables; un cambio es una versión nueva)."""
    from . import meshio

    bad = meta.problems()
    if bad:
        raise PieceError("; ".join(bad))
    tm = _as_trimesh(mesh)
    if not tm.is_watertight or not as_read_from_stl(tm).is_watertight:
        raise PieceError(f"la malla de «{meta.id}» no es estanca: no se guarda una pieza cruda con huecos")
    stl, js = os.path.join(directory, stl_name(meta.id, meta.version)), os.path.join(directory, meta_name(meta.id, meta.version))
    if os.path.exists(stl) or os.path.exists(js):
        raise PieceError(f"«{meta.ref}» ya existe: las piezas son inmutables, guardá una versión nueva")
    if color_fbx and color_roles is not None:
        raise PieceError(f"«{meta.ref}»: el color es o un FBX entero o un paquete de roles, no los dos")
    os.makedirs(directory, exist_ok=True)
    meshio.save_stl(tm, stl)
    if color_roles is not None:         # T42: paquete de roles; si falla algo no queda el STL a medias
        if color_mode(meta.color) != "roles":
            os.remove(stl)
            raise PieceError(f"«{meta.ref}»: falta el bloque `color` con modo «roles»")
        npz = os.path.join(directory, roles_name(meta.id, meta.version))
        try:
            color_roles.save(npz)
            meta.color["fuente"] = roles_name(meta.id, meta.version)
            meta.color["sha256"] = sha256_file(npz)
        except Exception:
            for f in (stl, npz):
                if os.path.exists(f):
                    os.remove(f)
            raise
    if color_fbx:                       # T35: el FBX se copia entero junto al STL; la ficha (que va al final) es lo que lo da por guardado
        import shutil

        if not meta.color:
            raise PieceError(f"«{meta.ref}»: falta el bloque `color` (usá `color_block`)")
        meta.color["fuente"] = color_name(meta.id, meta.version)
        shutil.copyfile(color_fbx, os.path.join(directory, meta.color["fuente"]))
    saved = load_mesh(stl)
    meta.stl = stl_name(meta.id, meta.version)
    meta.sha256 = sha256_file(stl)
    meta.volumen_mm3 = abs(float(saved.volume))
    meta.bbox = [[round(float(x), 4) for x in saved.bounds[0]], [round(float(x), 4) for x in saved.bounds[1]]]
    with open(js, "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta.to_dict(), f, indent=2, ensure_ascii=False)
    return meta


def read_meta(path: str) -> PieceMeta:
    with open(path, encoding="utf-8") as f:
        return PieceMeta.from_dict(json.load(f))


def load_mesh(path: str):
    """Malla (trimesh) de un STL de pieza: vértices soldados y orientada hacia afuera."""
    import trimesh

    mesh = trimesh.load(path, force="mesh")
    if len(mesh.faces) == 0:
        raise PieceError(f"«{path}» no tiene triángulos")
    mesh = mesh.copy()
    mesh.merge_vertices()
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def read_piece(directory: str, piece_id: str, version: int, check_hash: bool = True):
    """(meta, malla trimesh) de una pieza guardada. Verifica el hash del STL salvo `check_hash=False`."""
    meta = read_meta(os.path.join(directory, meta_name(piece_id, version)))
    stl = os.path.join(directory, meta.stl)
    if check_hash and meta.sha256 and sha256_file(stl) != meta.sha256:
        raise PieceError(f"«{meta.ref}»: el STL no coincide con el hash guardado (¿se modificó el archivo?)")
    return meta, load_mesh(stl)


def piece_from_standard_hand(stl_path: str, piece_id: str | None = None, version: int = 1, estado: str = "borrador",
                             etiquetas=("estandar",)) -> tuple[PieceMeta, object]:
    """Convierte una mano estándar `afm-mano-1` (STL + `.mano.json`) en pieza `mano` con su puerto `muneca`.

    La malla sigue en el marco local de la mano (origen en la muñeca, dedos hacia +Z); el puerto sale hacia −Z."""
    from .hand import HAND_FORMAT, HandError, load_standard_hand

    _mf, hand_meta = load_standard_hand(stl_path)
    if hand_meta is None:
        raise PieceError(f"«{stl_path}» no trae su `.mano.json` ({HAND_FORMAT}): no se sabe de qué figura salió ni a qué altura")
    mesh = load_mesh(stl_path)
    frame = PortFrame.hand_standard()
    try:
        face = face_from_mesh(mesh, frame)
    except PortError as exc:
        raise HandError(f"«{stl_path}»: {exc}") from exc
    stem = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(stl_path))[0].lower()).strip("-") or "mano"
    pid = piece_id or (stem if stem.startswith("mano") else f"mano-{stem}")
    if not re.search(r"-\d+$", pid):
        pid += "-01"
    side = {"izquierda": "izq", "derecha": "der"}.get(hand_meta.get("lado_origen"), "izq")
    meta = PieceMeta(id=pid, version=version, tipo="mano", puertos={"muneca": Port("muneca", "enchufe", frame, face)},
                     descripcion="Mano estándar importada de afm-mano-1",
                     origen=make_origin(hand_meta.get("origen_figura", ""), note="afm-mano-1"),
                     altura_figura_mm=hand_meta.get("altura_figura_mm"), lado=side, estado=estado, etiquetas=list(etiquetas))
    if hand_meta.get("agarre"):                          # mano taladrada con `afm agarre`: el catálogo sabe qué accesorios admite
        from .props import grip_problems
        bad = grip_problems(hand_meta["agarre"], "mano")
        if bad:
            raise PieceError(f"«{stl_path}»: {'; '.join(bad)}")
        meta.mecanismo = {"agarre": hand_meta["agarre"]}
    return meta, mesh


def piece_accessory(mesh, piece_id: str, agarre: dict, descripcion: str = "", figura: str = "", version: int = 1,
                    estado: str = "borrador", etiquetas=("propia",), extra: dict | None = None) -> tuple[PieceMeta, object]:
    """Pieza `accesorio` (arma, herramienta…) con empuñadura de agarre. La malla va en el marco del accesorio (ver
    `props.GRIP_FRAME_NOTE`); `agarre` es `props.accessory_grip(...)`. No lleva puertos: se sujeta por el taladro de la mano."""
    from .props import grip_problems

    bad = grip_problems(agarre, "accesorio")
    if bad:
        raise PieceError("; ".join(bad))
    meta = PieceMeta(id=piece_id, version=version, tipo="accesorio", puertos={}, descripcion=descripcion or "Accesorio con empuñadura dentada",
                     origen=make_origin(figura, note="afm agarre"), altura_figura_mm=None, lado="centro", espejable=False,
                     estado=estado, etiquetas=list(etiquetas), mecanismo={**(extra or {}), "agarre": agarre})
    return meta, mesh
