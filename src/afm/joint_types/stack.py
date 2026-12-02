"""`JointStack`: dos tipos de articulación en serie sobre el mismo corte (plan de plugins §4.4, Fase 6). El caso de uso es la cabeza «ball disc» del
despiece: una rótula en el cuello (la cabeza se inclina) y, un poco más afuera, un disco que la hace girar sobre su eje (la cabeza gira).

El tipo EXTERNO (`outer`, el que toca al anfitrión: `ball`, `tcrotch`, `mushroom`…) arma la hija entera con su pasador y el zócalo del
anfitrión. El INTERNO (`inner`, el que parte el miembro: `swivel`) parte esa hija en un plano paralelo a la cara, a `offset` mm hacia afuera,
y deja el tramo intermedio entre los dos. Resultado: `prox` (la bola, el cuello y el tramo hasta el plano) y `dist` (el resto con el pasador del disco).

El movimiento principal del resultado es el del tipo interno (`dist` contra `prox`, es lo que mide el kit de conformidad); el del externo
(`prox` + `dist` contra el anfitrión) va en `report["outer_motion"]`. `JointStack` en sí no está registrado (es una forma de componer dos tipos); lo que sí se registra es la pila concreta
`ball_swivel` (rótula + giro, hombro y cadera, `BallSwivel` abajo), que `pipeline.build` arma en un solo corte. Otras pilas se
arman por API (`JointStack(Ball(), Swivel())`) o desde un plugin.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .. import solids as S
from ..limbs import ContactFace
from ..params import Params
from ..planes import Plane
from ..params import PinSpec
from .base import API_VERSION, FaceRequirements, JointResult, JointSite


@dataclass(frozen=True)
class StackSpec:
    """Medidas de la pila: las del tipo externo, las del interno y la distancia de la cara al plano del interno (mm)."""
    outer: object = None          # None = las medidas por defecto del tipo externo
    inner: object = None          # None = las medidas por defecto del tipo interno
    offset: float = 14.0


def stack_plane(face: ContactFace, offset: float) -> Plane:
    """Plano del tipo interno: paralelo a la cara de contacto, `offset` mm hacia adentro del miembro (contra `face.outward`).
    Lo usan `JointStack.build` y `pipeline.build` (que arma la `JointSpec` equivalente), así que los dos cortan en el mismo lugar."""
    d = np.asarray(face.outward, float)
    d = d / np.linalg.norm(d)
    return Plane.from_normal(np.asarray(face.center, float) - d * float(offset), d, "giro")


class JointStack:
    api_version = API_VERSION
    params_cls = StackSpec
    slots = frozenset()           # ningún lugar lo pide todavía

    def __init__(self, outer, inner):
        self.outer, self.inner = outer, inner
        self.id = f"{outer.id}+{inner.id}"
        self.labels = {k: f"{outer.labels.get(k, outer.id)} + {inner.labels.get(k, inner.id)}" for k in ("es", "en", "pt")}

    def default_params(self, params: Params, slot: str) -> StackSpec:
        return StackSpec()

    def _jps(self, jp: StackSpec, params: Params, slot: str):
        return (jp.outer if jp.outer is not None else self.outer.default_params(params, slot),
                jp.inner if jp.inner is not None else self.inner.default_params(params, slot))

    def requires(self, jp: StackSpec, params: Params, slot: str | None = None) -> FaceRequirements | None:
        """Lo que pide el externo (es el que toca al anfitrión); el interno vive fuera de él."""
        return self.outer.requires(self._jps(jp, params, slot or "")[0], params, slot)

    def pin_shift(self, jp, params: Params, slot: str | None = None) -> float:
        return 0.0

    def build(self, site: JointSite) -> JointResult:
        jp = site.jp
        ojp, ijp = self._jps(jp, site.params, site.slot)
        if jp.offset <= 0:
            raise ValueError(f"{self.id} «{site.slot}»: el plano del tipo interno tiene que quedar hacia afuera de la cara (offset {jp.offset:g} mm)")
        o = self.outer.build(replace(site, jp=ojp))
        plane = stack_plane(site.face, jp.offset)
        i = self.inner.build(replace(site, child=o.pieces["child"], jp=ijp, plane=plane, flex=None))
        outer_motion = o.motion.with_limb(S.union(i.pieces["prox"], i.pieces["dist"]))
        warnings = list(o.warnings) + list(i.warnings)
        return JointResult(pieces={"prox": i.pieces["prox"], "dist": i.pieces["dist"]},
                           cutters={"parent": list(o.cutters.get("parent", [])) + list(i.cutters.get("parent", [])),
                                    "host": list(o.cutters.get("host", [])) + list(i.cutters.get("host", []))},
                           parent_adds=list(o.parent_adds) + list(i.parent_adds), motion=i.motion, warnings=warnings,
                           extras={**o.extras, **i.extras}, native=i.native, assembly="post_assembly" if (o.extras or i.extras) else "print_in_place",
                           report={"outer": {"tipo": self.outer.id, **o.report}, "inner": {"tipo": self.inner.id, **i.report},
                                   "outer_motion": outer_motion, "offset_mm": float(jp.offset), "avisos": warnings})

    def test_site(self):
        """Brazo de ejemplo: cilindro Ø8 que sale de la cara x = 0 hacia +X contra un padre en x ≤ 0; rótula de 3° y giro a 15 mm de la cara."""
        from .ball import BallSpec
        from .swivel import DEFAULT_PIN
        p = Params()
        child = S.cylinder_along((0.0, 0.0, -8.0), (1.0, 0.0, 0.0), 4.0, 40.0, 48)
        parent = S.Manifold.cube((20.0, 40.0, 60.0)).translate((-20.0, -20.0, -45.0))
        face = ContactFace(center=np.array([0.0, 0.0, -8.0]), outward=np.array([-1.0, 0.0, 0.0]), area=50.0)
        jp = StackSpec(outer=BallSpec(half_angle=3.0), inner=DEFAULT_PIN, offset=15.0)
        return JointSite(slot="cabeza", side="izq", child=child, face=face, params=p, jp=jp, parent=parent), parent


@dataclass(frozen=True)
class BallSwivelSpec:
    """Medidas de la pila rótula + giro en un corte (mm absolutos de impresión, figura de ~130 mm): las de `BallSpec` (rótula en la cara),
    el plano del giro a `offset` mm de la cara y las del pasador del giro (`PinSpec`)."""
    ball_d: float = 7.0
    neck_d: float = 3.0
    neck_len: float = 1.5
    half_angle: float = 20.0
    twist: float = 0.0
    relief_step: float = 0.0
    offset: float = 14.0         # de la cara al plano del giro
    shaft_d: float = 3.0
    shaft_len: float = 3.0
    head_d: float = 5.0
    head_h: float = 1.2

    def ball(self):
        from .ball import BallSpec
        return BallSpec(self.ball_d, self.neck_d, self.neck_len, self.half_angle, self.twist, self.relief_step)

    def pin(self) -> PinSpec:
        return PinSpec(self.shaft_d, self.shaft_len, self.head_d, self.head_h)


class BallSwivel(JointStack):
    """Rótula en la cara de contacto + giro libre sobre el eje del miembro, un poco más afuera, en UN solo corte (hombro y cadera).
    El corte único (un plano y una silueta) da las dos articulaciones: `pipeline.build` lo arma con `JointStack.build` y deja el giro como un
    eslabón más de la cadena del miembro (pieza distal `<miembro>_giro`), así que la validación de cadena, la pose y el informe lo leen
    igual que un giro hecho a mano."""
    params_cls = BallSwivelSpec
    form_cls = BallSwivelSpec
    slots = frozenset({"hombro", "cadera"})
    param_ranges = {"ball_d": (4.0, 12.0, 0.1), "neck_d": (2.0, 8.0, 0.1), "neck_len": (0.5, 5.0, 0.1), "half_angle": (5.0, 45.0, 1.0),
                    "twist": (0.0, 90.0, 5.0), "relief_step": (0.0, 30.0, 1.0), "offset": (4.0, 40.0, 0.5),
                    "shaft_d": (2.0, 8.0, 0.1), "shaft_len": (0.5, 8.0, 0.1), "head_d": (3.0, 12.0, 0.1), "head_h": (0.5, 4.0, 0.05)}
    face_what = "el cono del cuello"

    def __init__(self):
        from .ball import Ball
        from .swivel import Swivel
        super().__init__(Ball(), Swivel())
        self.id = "ball_swivel"
        self.labels = {"es": "Rótula + giro", "en": "Ball joint + swivel", "pt": "Rótula + giro"}

    def default_params(self, params: Params, slot: str) -> BallSwivelSpec:
        return BallSwivelSpec()

    def _jps(self, jp, params: Params, slot: str):
        return jp.ball(), jp.pin()

    def face_radius(self, jp: BallSwivelSpec, params: Params, slot: str | None = None) -> float:
        return self.outer.face_radius(jp.ball(), params, slot)

    def test_site(self):
        site, parent = super().test_site()
        return replace(site, jp=BallSwivelSpec(half_angle=3.0, offset=15.0)), parent
