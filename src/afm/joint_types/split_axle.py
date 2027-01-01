"""Tipo `split_axle`: eje partido a presión entre un chasis y una rueda (también hélices y volantes).

El eje sale del PADRE (chasis) como dos uñas separadas por una ranura; cada una termina en una cabeza con chaflán. La HIJA (rueda)
lleva un agujero pasante: al empujarla, las uñas se cierran, la cabeza cruza el agujero y vuelve a abrirse del otro lado. Se imprime
en dos piezas y se arma a mano (`assembly="post_assembly"`). Alrededor de la raíz del eje el chasis lleva un rebaje que alarga la
parte que flexiona sin que el eje sobresalga más.

Convención del corte: `face.center` = centro del eje sobre la cara interior de la rueda; `face.outward` apunta de la rueda al chasis.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import solids as S
from ..params import Params
from .base import API_VERSION, FaceRequirements, JointResult, JointSite, RevoluteMotion

PRINT_UP = (0.0, 0.0, 1.0)      # el chasis se imprime de pie: la ranura queda horizontal y las capas corren a lo largo de cada uña
MAX_STRAIN = 0.02               # deformación admisible al armar (PLA; PETG aguanta más)
SEG = 64


@dataclass(frozen=True)
class SplitAxleSpec:
    axle_d: float = 5.0          # diámetro del eje
    bore_clearance: float = 0.25  # holgura radial entre eje y agujero
    slot_w: float = 1.4          # ancho de la ranura entre las uñas (tiene que ser > 2·lip)
    lip: float = 0.4             # cuánto agarra la cabeza detrás del agujero (radial)
    head_len: float = 2.0        # largo de la cabeza con chaflán
    axial_gap: float = 0.3       # juego a lo largo del eje, a cada lado de la rueda
    root_depth: float = 4.0      # profundidad del rebaje en la raíz del eje
    relief: float = 1.0          # ancho radial del rebaje
    wheel_gap: float = 0.8       # luz radial entre la rueda y el chasis

    @property
    def bore_r(self) -> float:
        return self.axle_d / 2 + self.bore_clearance

    @property
    def head_r(self) -> float:
        return self.bore_r + self.lip

    def strain(self, wheel_w: float) -> float:
        """Deformación máxima de una uña en voladizo al cruzar el agujero: 1,5·espesor·flecha / largo²."""
        thickness = (self.axle_d - self.slot_w) / 2
        length = self.root_depth + 2 * self.axial_gap + wheel_w
        return 1.5 * thickness * self.lip / length ** 2


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class SplitAxle:
    id = "split_axle"
    api_version = API_VERSION
    labels = {"es": "Eje partido a presión", "en": "Snap-fit split axle", "pt": "Eixo bipartido de encaixe"}
    params_cls = SplitAxleSpec
    slots = frozenset({"rueda"})

    def default_params(self, params: Params, slot: str) -> SplitAxleSpec:
        return SplitAxleSpec()

    def requires(self, jp: SplitAxleSpec, params: Params, slot: str | None = None) -> FaceRequirements:
        return FaceRequirements(jp.axial_gap + jp.root_depth, float(params.min_wall), jp.head_r)

    def pin_shift(self, jp, params: Params, slot: str | None = None) -> float:
        return 0.0

    def test_site(self):
        p = Params()
        from ..limbs import ContactFace
        wheel = S.cylinder_along((0.0, 0.0, -8.0), (1.0, 0.0, 0.0), 8.0, 6.0, SEG)
        parent = S.Manifold.cube((20.0, 40.0, 40.0)).translate((-20.0, -20.0, -28.0))
        face = ContactFace(center=np.array([0.0, 0.0, -8.0]), outward=np.array([-1.0, 0.0, 0.0]), area=200.0)
        return JointSite(slot="rueda", side="izq", child=wheel, face=face, params=p, jp=SplitAxleSpec(), parent=parent), parent

    def build(self, site: JointSite) -> JointResult:
        jp: SplitAxleSpec = site.jp
        if jp.slot_w <= 2 * jp.lip:
            raise ValueError(f"split_axle: la ranura ({jp.slot_w} mm) tiene que ser mayor que 2·lip ({2 * jp.lip} mm) o las uñas no cierran")
        if jp.slot_w >= jp.axle_d - 1.6:
            raise ValueError("split_axle: la ranura deja uñas de menos de 0,8 mm")
        c = np.asarray(site.face.center, float)
        d = -_unit(site.face.outward)                       # del chasis hacia la rueda
        v = S.to_trimesh(site.child).vertices - c
        t = v @ d
        width = float(t.max())
        radius = float(np.linalg.norm(v - np.outer(t, d), axis=1).max())
        if width <= 0 or radius <= jp.head_r + 0.8:
            raise ValueError(f"split_axle: la rueda (radio {radius:.1f} mm) es chica para un eje de {jp.axle_d:g} mm")
        axle_r, g = jp.axle_d / 2, jp.axial_gap
        bottom = -g - jp.root_depth                          # fondo del rebaje, medido desde la cara de la rueda

        bore = S.cylinder_along(c, d, jp.bore_r, width + 2.0, SEG, start=-1.0)
        wheel = S.difference(site.child, bore)
        envelope = S.cylinder_along(c, d, radius + jp.wheel_gap, width + 2 * g, SEG, start=-g)
        pocket = S.cylinder_along(c, d, axle_r + jp.relief, jp.root_depth + 0.01, SEG, start=bottom)

        root = bottom - 0.6                                  # 0,6 mm metidos en el chasis para que se unan
        head_at = width + g
        shaft = S.cylinder_along(c, d, axle_r, head_at - root + 0.01, SEG, start=root)
        cone = S.Manifold.cylinder(jp.head_len, jp.head_r, jp.bore_r - 0.3, SEG)
        head = cone.transform(_frame(c + d * head_at, d))
        prongs = S.union(shaft, head)

        n = np.asarray(PRINT_UP, float) - d * float(np.dot(PRINT_UP, d))
        n = _unit(n) if np.linalg.norm(n) > 1e-6 else _unit(np.cross(d, (1.0, 0.0, 0.0)))
        w = np.cross(d, n)
        length = head_at + jp.head_len + 1.0 - bottom
        big = 2 * jp.head_r + 2.0
        slot = S.Manifold.cube((big, jp.slot_w, length)).translate((-big / 2, -jp.slot_w / 2, 0.0))
        m = np.column_stack([w, n, d, c + d * bottom])
        prongs = S.difference(prongs, slot.transform(m))

        strain = jp.strain(width)
        warnings = [] if strain <= MAX_STRAIN else [
            f"eje partido: las uñas se deforman {strain * 100:.1f} % al armar (máx. {MAX_STRAIN * 100:g} %); subí root_depth o bajá lip"]
        axis = d if d[0] >= 0 else -d
        rng = site.flex if site.flex is not None else (0.0, 360.0)
        return JointResult(pieces={"child": wheel}, cutters={"parent": [envelope, pocket], "host": []},
                           parent_adds=[prongs], motion=RevoluteMotion(wheel, c, axis, tuple(rng)), warnings=warnings,
                           assembly="post_assembly",
                           report={"rueda_radio_mm": round(radius, 2), "rueda_ancho_mm": round(width, 2),
                                   "deformacion_pct": round(strain * 100, 2)})


def _frame(origin, z_axis) -> np.ndarray:
    """3×4 que lleva +Z local a `z_axis` con origen en `origin`."""
    z = _unit(z_axis)
    x = _unit(np.cross((0.0, 0.0, 1.0) if abs(z[2]) < 0.9 else (0.0, 1.0, 0.0), z))
    return np.column_stack([x, np.cross(z, x), z, origin])
