"""Tipo `tcrotch` (T-crotch): rótula de cono asimétrico para la cadera, mucho balanceo adelante y atrás y poca abertura (plan de plugins §2.2 y §4.4, Fase 6).

Es `ball` con un zócalo que no es un cono de revolución sino la envolvente del cuello al recorrer una elipse de inclinaciones
(`EllipticConeMotion`): `swing` grados hacia adelante/atrás (+Y) y `spread` grados hacia el costado. La retención es la de la rótula:
el labio donde la envolvente corta la esfera del zócalo tiene que ser más angosto que la bola. El peor azimut es el del mayor de los
dos ángulos, así que el margen se mide como el de una rótula de ese semiángulo (`ball.lip_margin`).

Límite que viene de la geometría y no del tipo: cuanto más balanceo, más ancho el labio y menos retiene la bola. Con las medidas por
defecto (bola Ø8, cuello Ø2,5, holgura 0,5) el margen es 0,57 mm a 30° y se anula cerca de 45°; con bola Ø9 llega a ~45°. Con 90° la bola
sale siempre: la pose sentada sigue siendo del hongo o el clic. Si el cliente quiere sentar con el T-crotch hace falta una barra transversal
(otro tipo, no incluido). `build` rechaza con un mensaje claro lo que no retiene.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import solids as S
from ..params import Params
from .ball import MIN_LIP_MM, Ball, BallSpec, _EXIT, _OVERLAP, equivalent_pin, lip_margin, mouth_radius
from .base import API_VERSION, EllipticConeMotion, FaceRequirements, JointResult, JointSite, moved

MAX_SWING = 60.0
RIM_AZIMUTHS = 24


@dataclass(frozen=True)
class TCrotchSpec:
    """Medidas del T-crotch, en mm absolutos de impresión (figura de ~130 mm)."""
    ball_d: float = 8.0
    neck_d: float = 2.5
    neck_len: float = 1.5
    swing: float = 30.0          # balanceo adelante/atrás, grados
    spread: float = 12.0         # abertura hacia el costado, grados
    twist: float = 0.0           # giro propio ± que se valida, grados
    relief_step: float = 0.0     # paso (°) del relieve del cuerpo de la hija en el zócalo; 0 = sin relieve


def as_ball(jp: TCrotchSpec) -> BallSpec:
    """La rótula de revolución que cubre el cono (semiángulo = el mayor de los dos): sirve para el labio, la boca y la capacidad."""
    return BallSpec(jp.ball_d, jp.neck_d, jp.neck_len, max(float(jp.swing), float(jp.spread)), jp.twist, jp.relief_step)


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class TCrotch(Ball):
    id = "tcrotch"
    api_version = API_VERSION
    labels = {"es": "T-crotch", "en": "T-crotch", "pt": "T-crotch"}
    params_cls = TCrotchSpec
    slots = frozenset({"cadera", "pierna"})
    param_ranges = {"ball_d": (4.0, 12.0, 0.1), "neck_d": (2.0, 8.0, 0.1), "neck_len": (0.5, 5.0, 0.1), "swing": (5.0, MAX_SWING, 1.0),
                    "spread": (2.0, MAX_SWING, 1.0), "twist": (0.0, 90.0, 5.0), "relief_step": (0.0, 30.0, 1.0)}

    def default_params(self, params: Params, slot: str) -> TCrotchSpec:
        return TCrotchSpec()

    def requires(self, jp: TCrotchSpec, params: Params, slot: str | None = None) -> FaceRequirements:
        return Ball.requires(self, as_ball(jp), params, slot)

    def face_radius(self, jp: TCrotchSpec, params: Params, slot: str | None = None) -> float:
        return mouth_radius(as_ball(jp), float(params.clearance))

    def build(self, site: JointSite) -> JointResult:
        jp, p, face = site.jp, site.params, site.face
        if not 0.0 < jp.swing <= MAX_SWING or not 0.0 < jp.spread <= MAX_SWING:
            raise ValueError(f"tcrotch «{site.slot}»: swing {jp.swing:g}° y spread {jp.spread:g}° tienen que estar en (0, {MAX_SWING:g}]°")
        if not 0.0 < jp.neck_d < jp.ball_d:
            raise ValueError(f"tcrotch «{site.slot}»: el cuello (Ø{jp.neck_d:g}) tiene que ser más fino que la bola (Ø{jp.ball_d:g})")
        eq = as_ball(jp)
        c, R = float(p.clearance), jp.ball_d / 2
        margin = lip_margin(eq, c)
        if margin <= 0:
            raise ValueError(f"tcrotch «{site.slot}»: con {eq.half_angle:g}° de balanceo el labio no retiene la bola (margen {margin:.2f} mm); "
                             "bajá el ángulo, afiná el cuello o agrandá la bola")
        d = _unit(face.outward)
        o = np.asarray(face.center, float)
        reach = jp.neck_len + R
        center = o + d * reach
        neck = S.cylinder_along(o, d, jp.neck_d / 2, reach + _OVERLAP, 48, start=-_OVERLAP)
        ball = S.Manifold.sphere(R, 48).translate(tuple(center))
        limb = S.union(site.child, neck, ball)

        fwd = np.asarray(site.print_hint.get("swing_dir", (0.0, 1.0, 0.0)), float)       # adelante (+Y) salvo que el sitio diga otra cosa
        tw = float(jp.twist)
        tilt = tuple(float(x) for x in site.print_hint.get("print_tilt", (0.0, 0.0, 0.0)))
        motion = EllipticConeMotion(limb, center, d, float(jp.swing), (-tw, tw), tilt, float(jp.spread), tuple(fwd))

        site.say(f"Zócalo de {site.slot}…")
        grown = S.dilate(limb, c, site.segments)
        a = jp.neck_d / 2 + c
        th = np.radians(max(float(jp.swing), float(jp.spread)))
        # el cuello inclinado cruza el plano de la cara más allá de `reach`: a 30° son ~0,85 mm más el borde del cilindro (a·tan θ)
        h = reach / np.cos(th) + a * np.tan(th) + _EXIT
        probe = S.cylinder_along(center, -d, a, h, 32)                  # el cuello (con holgura) de la bola hacia afuera
        parts = [grown] + [moved(probe, T) for T in motion.rim_poses(RIM_AZIMUTHS)]
        if jp.relief_step > 0:
            site.say(f"Relieve de {site.slot}…")
            parts += [moved(grown, T) for T in motion.poses(float(jp.relief_step))]
        socket = S.union(*parts)

        warnings = []
        if margin < MIN_LIP_MM:
            warnings.append(f"{site.slot}: el labio retiene la bola solo {margin:.2f} mm (< {MIN_LIP_MM:g} mm): puede saltar")
        if jp.neck_d < p.min_pin_d:
            warnings.append(f"{site.slot}: el cuello es de Ø{jp.neck_d:g} mm (< mínimo {p.min_pin_d:g} mm)")
        return JointResult(pieces={"child": limb}, cutters={"parent": [socket], "host": []}, motion=motion,
                           report={"lip_margin_mm": round(margin, 3), "mouth_radius_mm": round(mouth_radius(eq, c), 3),
                                   "half_angle": float(jp.swing), "spread_angle": float(jp.spread), "avisos": list(warnings)},
                           warnings=warnings)

    def test_site(self):
        """Como la rótula de ejemplo (cilindro Ø6 contra un padre en x ≤ 0), con balanceo 4° y abertura 2° (con más el borde del cuerpo de la hija toca la cara del anfitrión: pide `relief_step`)."""
        from ..limbs import ContactFace
        p = Params()
        jp = TCrotchSpec(swing=4.0, spread=2.0)
        child = S.cylinder_along((0.0, 0.0, -8.0), (1.0, 0.0, 0.0), 3.0, 30.0, 48)
        parent = S.Manifold.cube((20.0, 40.0, 60.0)).translate((-20.0, -20.0, -45.0))
        face = ContactFace(center=np.array([0.0, 0.0, -8.0]), outward=np.array([-1.0, 0.0, 0.0]), area=28.0)
        return JointSite(slot="cadera", side="izq", child=child, face=face, params=p, jp=jp, parent=parent), parent
