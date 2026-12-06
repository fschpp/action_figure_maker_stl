"""Archivo de proyecto (.proyecto / JSON): planos, siluetas y parámetros (plan §4)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from .hand import EndSpec, HandSpec
from .head import HeadSpec
from .joints import JointSpec
from .limbs import LimbSpec
from .params import Params, PinSpec
from .accessories import AccessoryRef
from .planes import Plane
from .trims import Trim
from .waist import WaistSpec


@dataclass
class PartRef:
    """Pieza de catálogo elegida para un lugar del modelo (plan de piezas intercambiables, §3.4). Guarda la línea y el id
    (nunca rutas absolutas: el catálogo se resuelve con `--catalogo`, `$AFM_CATALOGO` o la ruta por defecto de la línea)."""

    id: str
    version: int | None = None            # None = la última al armar; el CLI la fija al elegirla
    linea: str | None = None

    @property
    def ref(self) -> str:
        return self.id if self.version is None else f"{self.id}@{self.version}"

    def to_dict(self) -> dict:
        return {"id": self.id, "version": self.version, "linea": self.linea}

    @classmethod
    def from_dict(cls, d: dict) -> "PartRef":
        return cls(id=d["id"], version=d.get("version"), linea=d.get("linea"))


def _scale_from_json(v):
    """Escala guardada: un número (proyectos viejos y uniformes) o tres números por eje."""
    if isinstance(v, (list, tuple)):
        k = [float(x) for x in v]
        return k[0] if len(k) == 1 else k
    return float(v)


def _override_from_json(v) -> dict:
    """`paleta_override` guardado → `{rol: "#RRGGBB"}` con el hex en mayúscula. Un hex mal escrito es `PaletteError` (un `ValueError`) con el rol."""
    if not v:
        return {}
    if not isinstance(v, dict):
        from .palette import PaletteError
        raise PaletteError("paleta_override: se esperaba un objeto {rol: \"#RRGGBB\"}")
    from .palette import normalize_hex                      # `palette` no importa nada pesado
    return {str(k): normalize_hex(h, f"paleta_override[{k}]") for k, h in v.items()}


def sha256_of(path: str) -> str:
    """SHA-256 (hexadecimal) del contenido de un archivo, leído por bloques (un FBX con texturas pesa decenas de MB)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class ColorSpec:
    """Configuración de color del proyecto (plan §7, T23): qué FBX es la fuente y cómo se hornea. El hash permite saber si el FBX
    que está en `source_path` es el mismo con el que se armó el proyecto (la GUI lo usa para relocalizarlo)."""
    source_path: str = ""                 # ruta del FBX (como la dio el usuario; puede ser relativa al proyecto)
    source_sha256: str = ""               # hash del contenido del FBX; "" = no se calculó
    eps: float = 0.15                     # mm: distancia máxima para que un punto de la pieza «venga» de la figura original
    texel_mm: float = 0.2                 # tamaño de texel del atlas de cada pieza
    fill: str = "extend"                  # superficies nuevas: "extend" (color vecino) o un color plano "#RRGGBB"
    symmetric: bool = False               # True: el lado derecho copia el color del izquierdo
    # T44 · color por roles de la figura base (plan de paleta de línea, §6). Ambos son aditivos: sin ellos el JSON es el de siempre.
    roles: str = ""                       # paquete de roles `.color.npz` de la figura (ruta; relativa = junto al proyecto); "" = el color sale del FBX
    paleta_override: dict = field(default_factory=dict)   # {rol: "#RRGGBB"}: colores de ESTA figura; la paleta de la línea no cambia

    def to_dict(self) -> dict:
        d = {"source_path": self.source_path, "source_sha256": self.source_sha256, "eps": float(self.eps),
             "texel_mm": float(self.texel_mm), "fill": self.fill, "symmetric": bool(self.symmetric)}
        if self.roles:                                     # solo si hay: los proyectos anteriores no cambian ni un byte
            d["roles"] = self.roles
        if self.paleta_override:
            d["paleta_override"] = {str(k): str(v) for k, v in self.paleta_override.items()}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ColorSpec":
        base = cls()
        return cls(source_path=d.get("source_path", base.source_path), source_sha256=d.get("source_sha256", base.source_sha256),
                   eps=float(d.get("eps", base.eps)), texel_mm=float(d.get("texel_mm", base.texel_mm)),
                   fill=d.get("fill", base.fill), symmetric=bool(d.get("symmetric", base.symmetric)),
                   roles=str(d.get("roles") or ""), paleta_override=_override_from_json(d.get("paleta_override")))

    @classmethod
    def from_file(cls, path: str, **kw) -> "ColorSpec":
        """`ColorSpec` para el FBX `path`, con su hash calculado; `kw`: `eps`, `texel_mm`, `fill`, `symmetric`."""
        return cls(source_path=path, source_sha256=sha256_of(path), **kw)

    def matches(self, path: str) -> bool:
        """¿El archivo `path` es el mismo FBX con el que se armó el proyecto? (sin hash guardado: no se puede saber → False)."""
        return bool(self.source_sha256) and sha256_of(path) == self.source_sha256


PROJECT_VERSION = 2        # 1 = hasta los plugins de articulación; 2 = + tipos de articulación (se escribe solo si se usan)


@dataclass
class Project:
    params: Params = field(default_factory=Params)
    symmetry: Plane | None = None
    crown_z: float | None = None          # cota de la coronilla en unidades del STL original
    front: str = "+Y"                     # hacia dónde mira la figura en el STL ("+Y" o "-Y")
    limbs: list[LimbSpec] = field(default_factory=list)
    # Figura asimétrica: miembros del lado derecho (−X) con sus propias siluetas, en coordenadas reales de la figura (los de `limbs`
    # son los del lado izquierdo, +X). None = figura simétrica: el derecho sale por espejo del izquierdo (lo de siempre).
    limbs_right: list[LimbSpec] | None = None
    trims: list[Trim] = field(default_factory=list)
    joints: list[JointSpec] = field(default_factory=list)   # rodillas / codos (bisagras); vacío = miembro rígido
    head: HeadSpec | None = None          # cabeza articulada (plano del cuello + pasador); None = cabeza fija al torso
    waist: WaistSpec | None = None        # cintura articulada (plano de corte + pasador robusto); None = torso de una pieza
    hand: HandSpec | None = None          # mano estándar (STL) pegada en la muñeca; None = la mano original del modelo
    foot: EndSpec | None = None           # pie estándar (STL, `kind = "pie"`) pegado en el tobillo; None = el pie original del modelo
    parts: dict[str, PartRef] = field(default_factory=dict)  # pieza de catálogo por nombre de miembro (LimbSpec.name)
    accesorios: list = field(default_factory=list)          # accesorios.AccessoryRef: armas/accesorios del catálogo que viajan con la figura

    # escala de la pieza de cada lugar (torso, pelvis, cabeza, nombre de miembro): un número = uniforme; [sx, sy, sz] = por eje
    part_scales: dict[str, float | list[float]] = field(default_factory=dict)
    color: ColorSpec | None = None        # fuente y ajustes del color (FBX con textura); None = sin color

    def to_dict(self) -> dict:
        d = self._to_dict_base()
        if self._uses_v2():                                   # solo si usa lo nuevo: los proyectos anteriores quedan en la versión 1
            d["version"] = 2
        if self.accesorios:                                   # solo si hay: los proyectos anteriores no cambian
            d["accesorios"] = [a.to_dict() for a in self.accesorios]
        if self.foot is not None:                             # solo si hay: los proyectos anteriores no cambian ni un byte
            d["foot"] = self.foot.to_dict()
        if self.limbs_right is not None:
            d["limbs_right"] = [l.to_dict() for l in self.limbs_right]
        if self.color is not None:                            # solo si hay: los proyectos anteriores no cambian
            d["color"] = self.color.to_dict()
        return d

    def _uses_v2(self) -> bool:
        """Versión 2 (plan de plugins §3.6): tipos de articulación elegidos (`mechanism_params`, `JointSpec.type`/`type_params`,
        `Params.joints`) y el pie estándar (`foot`: un motor anterior lo ignoraría sin avisar). Un proyecto sin nada de eso se guarda como versión 1 y se lee igual que siempre."""
        limbs = list(self.limbs) + list(self.limbs_right or [])
        return bool(self.params.joints) or self.foot is not None or any(l.mechanism_params for l in limbs) or any(
            j.type != "hinge" or j.type_params for j in self.joints)

    def _to_dict_base(self) -> dict:
        return {
            "version": 1,
            "params": self.params.to_dict(),
            "symmetry": None if self.symmetry is None else self.symmetry.to_dict(),
            "crown_z": self.crown_z,
            "front": self.front,
            "limbs": [l.to_dict() for l in self.limbs],
            "trims": [t.to_dict() for t in self.trims],
            "head": None if self.head is None else self.head.to_dict(),
            "waist": None if self.waist is None else self.waist.to_dict(),
            "hand": None if self.hand is None else self.hand.to_dict(),
            "joints": [j.to_dict() for j in self.joints],
            "parts": {k: v.to_dict() for k, v in self.parts.items()},
            "part_scales": {k: (list(v) if isinstance(v, (list, tuple)) else v) for k, v in self.part_scales.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        if int(d.get("version") or 1) > PROJECT_VERSION:
            raise ValueError(f"el proyecto es de la versión {d['version']} y este motor lee hasta la {PROJECT_VERSION}: actualizá afm")
        return cls(
            params=Params.from_dict(d.get("params", {})),
            symmetry=None if d.get("symmetry") is None else Plane.from_dict(d["symmetry"]),
            crown_z=d.get("crown_z"),
            front=d.get("front", "+Y"),
            limbs=[LimbSpec.from_dict(x) for x in d.get("limbs", [])],
            limbs_right=None if d.get("limbs_right") is None else [LimbSpec.from_dict(x) for x in d["limbs_right"]],
            trims=[Trim.from_dict(x) for x in d.get("trims", [])],
            head=None if d.get("head") is None else HeadSpec.from_dict(d["head"]),
            waist=None if d.get("waist") is None else WaistSpec.from_dict(d["waist"]),
            hand=None if d.get("hand") is None else HandSpec.from_dict(d["hand"]),
            foot=None if d.get("foot") is None else EndSpec.from_dict(d["foot"]),
            joints=[JointSpec.from_dict(x) for x in d.get("joints", [])],
            parts={k: PartRef.from_dict(v) for k, v in (d.get("parts") or {}).items()},
            part_scales={k: _scale_from_json(v) for k, v in (d.get("part_scales") or {}).items()},
            accesorios=[AccessoryRef.from_dict(x) for x in (d.get("accesorios") or [])],
            color=None if d.get("color") is None else ColorSpec.from_dict(d["color"]),
        )

    def scale_geometry(self, k: float) -> None:
        """Multiplica por `k` todo lo que está medido sobre la figura (planos, polígonos, centros, espesores de
        las herramientas de corte, desplazamientos). No toca las medidas absolutas de impresión de `params`."""
        import numpy as np

        def pl(plane: Plane | None) -> Plane | None:
            return None if plane is None else Plane.from_normal(plane.origin * k, plane.normal, plane.name)

        def pt(p):
            return None if p is None else tuple(float(x) * k for x in p)

        def opt(x):
            return None if x is None else float(x) * k

        self.symmetry = pl(self.symmetry)
        def cut(c):
            if c is not None:
                c.plane = pl(c.plane)
                c.polygon = np.asarray(c.polygon, float) * k
                c.thickness = float(c.thickness) * k

        for l in list(self.limbs) + list(self.limbs_right or []):
            l.plane = pl(l.plane)
            l.polygon = np.asarray(l.polygon, float) * k
            l.thickness = float(l.thickness) * k
            l.pin_center = pt(l.pin_center)
            l.cut_offset = opt(l.cut_offset)
            l.cap_radius = opt(l.cap_radius)
            l.cap_center = pt(l.cap_center)
            cut(l.cross)
            cut(l.cross2)
        for t in self.trims:
            t.plane = pl(t.plane)
            t.polygon = np.asarray(t.polygon, float) * k
            t.distance = float(t.distance) * k
        for j in self.joints:
            j.plane = pl(j.plane)
            j.axis_center = pt(j.axis_center)
        if self.head is not None:
            self.head.plane = pl(self.head.plane)
            self.head.pin_center = pt(self.head.pin_center)
        if self.waist is not None:
            self.waist.plane = pl(self.waist.plane)
            self.waist.pin_center = pt(self.waist.pin_center)
        if self.hand is not None:
            self.hand.points = tuple(pt(q) for q in self.hand.points)       # el STL de la mano y el solape son mm reales
        if self.foot is not None:
            self.foot.points = tuple(pt(q) for q in self.foot.points)       # ídem el pie

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str) -> "Project":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


def demo_project() -> Project:
    """Proyecto de ejemplo para la figura sintética (afm.testfigure)."""
    import numpy as np
    fp = Plane.from_normal((0, 0, 0), (0, 1, 0), "corte al medio")
    arm = LimbSpec("brazo", "arm", fp,
                   np.array([[15, 0, 43], [26, 0, 43], [26, 0, 76], [15, 0, 76]], float), 25.0)
    leg = LimbSpec("pierna", "leg", fp,
                   np.array([[0, 0, -1], [17, 0, -1], [17, 0, 34], [14, 0, 34], [14, 0, 42], [0, 0, 42]], float),
                   25.0)
    neck = HeadSpec(Plane.from_points((-5, -5, 80), (5, -5, 80), (0, 5, 80), "cabeza cuerpo"))
    # cuello del muñeco: Ø8 mm; pasador fino para dejar pared (vástago 3,2 + holgura)
    params = Params(neck_pin=PinSpec(3.2, 2.0, 5.2, 1.2))
    return Project(params=params, symmetry=Plane.from_normal((0, 0, 0), (1, 0, 0), "simetría"), limbs=[arm, leg],
                   head=neck)
