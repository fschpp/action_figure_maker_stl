"""Tipo `disc_pin` (vástago con pasador cruzado suelto): la única articulación que NO es print-in-place (plan de plugins §2.3 y §4.5, Fase 6).

Decidido con el cliente (P3): se acepta una pieza suelta, pero queda APAGADA por defecto (`Params.allow_loose_pieces = False`): con el
interruptor apagado `build` rechaza el tipo con un mensaje claro, para que nadie pierda la impresión en una sola vez sin enterarse.

Qué hace [I: el render del brazo no permite confirmar para qué es el cilindro amarillo; esto es la lectura más común de ese dibujo]:
la hija lleva un vástago liso con una ranura circular; el anfitrión lleva la cavidad del vástago (de revolución, con holgura) y un
canal transversal tangente a la ranura que sale por el costado de atrás. Se imprime todo sin el pasador; después se desliza el
pasador (pieza suelta, `extras["pasador"]`) por el canal: su borde interior queda dentro de la ranura, de modo que el vástago gira
libre 360° pero no puede salir. El pasador se traba con una gota de pegamento o un tapón (no incluido) [P].
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import solids as S
from ..limbs import ContactFace
from ..params import Params
from .base import API_VERSION, FaceRequirements, JointResult, JointSite, RevoluteMotion, rotation_axis, sweep_angles

FULL_TURN = (0.0, 360.0)
_OVERLAP = 0.3                 # el vástago entra en la hija para soldarse a ella
CHANNEL_REACH = 60.0           # el canal sigue hasta salir por el costado del anfitrión


@dataclass(frozen=True)
class DiscPinSpec:
    """Medidas del vástago y del pasador, en mm absolutos de impresión (figura de ~130 mm)."""
    shaft_d: float = 5.0          # Ø del vástago liso
    shaft_len: float = 6.0        # de la cara de contacto al fondo del vástago
    groove_depth: float = 0.8     # profundidad de la ranura circular
    groove_at: float = 0.6        # posición de la ranura, como fracción de `shaft_len` contada desde la cara
    pin_d: float = 1.6            # Ø del pasador suelto
    pin_len: float = 10.0         # largo del pasador


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def pin_frame(face: ContactFace, hint_dir=None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`(d, u, w)`: `d` hacia adentro del anfitrión, `u` = dirección del pasador (hacia el costado por donde se inserta; por defecto hacia
    atrás, −Y) y `w` = hacia dónde queda corrido el pasador respecto del eje del vástago."""
    d = _unit(face.outward)
    ref = np.asarray(hint_dir, float) if hint_dir is not None else np.cross([0.0, 0.0, 1.0], d)
    u = ref - (ref @ d) * d
    if np.linalg.norm(u) < 1e-6:
        u = np.cross([0.0, 1.0, 0.0], d)
    u = _unit(u)
    return d, u, np.cross(d, u)


class DiscPin:
    id = "disc_pin"
    api_version = API_VERSION
    labels = {"es": "Vástago con pasador suelto", "en": "Shaft with loose cross-pin", "pt": "Haste com pino solto"}
    params_cls = DiscPinSpec
    slots = frozenset({"hombro", "cadera", "brazo", "pierna"})
    needs_loose = True            # solo se ofrece (GUI, `offer`) con `Params.allow_loose_pieces`; con el interruptor apagado `build` lo rechaza
    param_ranges = {"shaft_d": (3.0, 8.0, 0.1), "shaft_len": (3.0, 12.0, 0.5), "groove_depth": (0.4, 2.0, 0.1), "groove_at": (0.3, 0.8, 0.05),
                    "pin_d": (1.0, 3.0, 0.1), "pin_len": (6.0, 20.0, 0.5)}

    def default_params(self, params: Params, slot: str) -> DiscPinSpec:
        return DiscPinSpec()

    def requires(self, jp: DiscPinSpec, params: Params, slot: str | None = None) -> FaceRequirements:
        return FaceRequirements(float(jp.shaft_len) + float(params.clearance), float(params.min_wall), float(jp.shaft_d) / 2 + float(params.clearance))

    def pin_shift(self, jp, params: Params, slot: str | None = None) -> float:
        return 0.0

    def build(self, site: JointSite) -> JointResult:
        jp, p, face = site.jp, site.params, site.face
        if not p.allow_loose_pieces:
            raise ValueError(f"disc_pin «{site.slot}»: lleva una pieza suelta y deja de ser print-in-place; "
                             "encendé `Params.allow_loose_pieces` si querés usarlo")
        r_g = jp.shaft_d / 2 - jp.groove_depth
        if jp.groove_depth <= 0 or r_g < max(1.0, p.min_pin_d / 2):
            raise ValueError(f"disc_pin «{site.slot}»: la ranura deja un núcleo de Ø{2 * r_g:.2f} mm (mínimo {max(2.0, p.min_pin_d):g} mm)")
        c = float(p.clearance)
        d, u, w = pin_frame(face, site.print_hint.get("pin_dir"))
        o = np.asarray(face.center, float)
        z_g = jp.shaft_len * jp.groove_at
        band = jp.pin_d + 2.0 * c                                  # ancho de la ranura: el pasador con su holgura
        if z_g - band / 2 < 1.0 or z_g + band / 2 > jp.shaft_len - 1.0:
            raise ValueError(f"disc_pin «{site.slot}»: la ranura ({band:.1f} mm) no cabe en el vástago con 1 mm de pared a cada lado")
        stem = S.cylinder_along(o, d, jp.shaft_d / 2, jp.shaft_len + _OVERLAP, 48, start=-_OVERLAP)
        ring = S.difference(S.cylinder_along(o, d, jp.shaft_d, band, 48, start=z_g - band / 2),
                            S.cylinder_along(o, d, r_g, band, 48, start=z_g - band / 2))
        limb = S.union(site.child, S.difference(stem, ring))
        e = r_g + c + jp.pin_d / 2                                 # eje del pasador, corrido del eje del vástago
        q = o + d * z_g + w * e
        pin = S.cylinder_along(q, u, jp.pin_d / 2, jp.pin_len, 32, start=-jp.pin_len / 2)
        site.say(f"Cavidad y canal de {site.slot}…")
        # La cavidad es la del miembro con el vástago LISO (sin ranura: la ranura queda libre para el pasador), con holgura y barrida por el
        # recorrido (como el hongo): así talla el torso también alrededor del cuerpo del miembro.
        grown = S.dilate(S.union(site.child, stem), c, site.segments)
        axis = rotation_axis(face)
        cavity = S.union(*[S.rotate_about_axis(grown, o, axis, a) for a in sweep_angles(site.flex if site.flex is not None else (0.0, 0.0), p.sweep_step)])
        channel = S.cylinder_along(q, u, jp.pin_d / 2 + c, CHANNEL_REACH, 32, start=-jp.pin_len / 2 - c)
        warnings = [f"{site.slot}: pieza suelta (pasador Ø{jp.pin_d:g} × {jp.pin_len:g} mm): no es print-in-place, hay que insertarlo y trabarlo a mano"]
        motion = RevoluteMotion(limb, o, rotation_axis(face), FULL_TURN)
        return JointResult(pieces={"child": limb}, cutters={"parent": [cavity], "host": [], "access": [channel]}, motion=motion,
                           extras={"pasador": pin}, assembly="post_assembly", warnings=warnings,
                           report={"pin_d": float(jp.pin_d), "pin_len": float(jp.pin_len), "pin_offset_mm": round(float(e), 3),
                                   "core_d_mm": round(2 * r_g, 3), "avisos": list(warnings)})

    def test_site(self):
        """Brazo de ejemplo: cilindro Ø10 que sale de la cara x = 0 hacia +X, contra un padre en x ≤ 0 (el vástago entra en −X)."""
        p = Params(allow_loose_pieces=True)
        child = S.cylinder_along((0.0, 0.0, -8.0), (1.0, 0.0, 0.0), 5.0, 30.0, 48)
        parent = S.Manifold.cube((20.0, 40.0, 60.0)).translate((-20.0, -20.0, -45.0))
        face = ContactFace(center=np.array([0.0, 0.0, -8.0]), outward=np.array([-1.0, 0.0, 0.0]), area=78.0)
        return JointSite(slot="hombro", side="izq", child=child, face=face, params=p, jp=DiscPinSpec(), parent=parent), parent
