"""Tipo `pin_hinge` (bisagra con pasador suelto): rodilla y codo, el «double pin» del render de referencia (plan de plugins §4.4, Fase 6).

Es la misma bisagra de lengüeta en ranura de `hinge`, pero el eje NO es parte de la pieza distal: es un cilindro aparte (`extras["pasador"]`,
el cilindro amarillo del render) que se mete a mano de lado a lado por un agujero pasante del brazo y atraviesa la lengüeta. La lengüeta lleva
un agujero con la holgura de siempre (gira libre sobre el eje); el brazo, uno de `fit` mm de holgura radial, que es el ajuste que sostiene el
eje en su sitio (se calibra con la probeta). Con dos bisagras en serie y `loose_pins` (`double_hinge`) es la rodilla del render: un eslabón con
dos agujeros y un pasador en cada uno.

Deja de ser print-in-place: queda APAGADO salvo que se encienda `Params.allow_loose_pieces` (decisión P3 del cliente). El eje sale en su sitio
(`eje_<articulación>_izq/_der`): se puede imprimir así y empujarlo con un punzón, o sacarlo y pegarlo.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import solids as S
from ..joints import JointSpec, build_joint
from ..limbs import ContactFace
from ..params import HingeSpec, Params
from ..planes import Plane
from .base import API_VERSION, FaceRequirements, JointResult, JointSite, RevoluteMotion

DEFAULT_FIT = 0.1


@dataclass(frozen=True)
class PinHingeSpec:
    """Medidas propias del pasador suelto; las de la bisagra (Ø del eje, lengüeta…) son las de siempre (`JointSpec.hinge` / `Params.hinge_pin`)."""
    fit: float = DEFAULT_FIT          # holgura radial del agujero del brazo (el ajuste del eje), mm


def spec_of(joint: JointSpec, params: Params) -> PinHingeSpec:
    """Medidas del pasador de una articulación: las del tipo con encima las del perfil de línea y las propias (`type_params`)."""
    from .resolve import joint_slot, profile_entry, replace_params
    over: dict = {}
    e = profile_entry(params, joint_slot(joint))
    if e and e["type"] == "pin_hinge":
        over.update(e.get("params") or {})
    if joint.type == "pin_hinge":
        over.update(joint.type_params or {})
    return replace_params(PinHingeSpec(), over, joint.name) if over else PinHingeSpec()


def require_loose(params: Params, who: str) -> None:
    if not params.allow_loose_pieces:
        raise ValueError(f"{who}: lleva un eje suelto y deja de ser print-in-place; encendé `Params.allow_loose_pieces` si querés usarlo")


class PinHinge:
    id = "pin_hinge"
    api_version = API_VERSION
    labels = {"es": "Bisagra con pasador", "en": "Pin hinge", "pt": "Dobradiça com pino"}
    params_cls = PinHingeSpec
    slots = frozenset({"rodilla", "codo"})
    needs_loose = True            # solo se ofrece (GUI, `offer`) con `Params.allow_loose_pieces`; con el interruptor apagado `build` lo rechaza
    param_ranges = {"fit": (0.0, 0.4, 0.05)}
    form_cls = PinHingeSpec

    def default_params(self, params: Params, slot: str) -> PinHingeSpec:
        return PinHingeSpec()

    def form_defaults(self, params: Params, slot: str) -> PinHingeSpec:
        return PinHingeSpec()

    def requires(self, jp, params: Params, slot: str | None = None) -> FaceRequirements | None:
        return None                       # como la bisagra: no le pide pasador al anfitrión

    def pin_shift(self, jp, params: Params, slot: str | None = None) -> float:
        return 0.0

    def build(self, site: JointSite) -> JointResult:
        joint = site.jp
        if not isinstance(joint, JointSpec):
            raise ValueError("pin_hinge: `site.jp` tiene que ser el JointSpec (plano y eje) de la articulación")
        require_loose(site.params, f"pin_hinge «{joint.name}»")
        spec = spec_of(joint, site.params)
        site.say(f"Articulación {joint.name} (con pasador)…")
        jb = build_joint(site.child, joint, site.face.center, site.params, site.segments, site.opts.get("rod_step", 0.25),
                         loose_pin=True, pin_fit=spec.fit)
        motion = RevoluteMotion(jb.distal, jb.center, np.asarray(jb.axis, float) * jb.sign, tuple(jb.flex))
        return JointResult(pieces={"prox": jb.proximal, "dist": jb.distal},
                           cutters={"parent": [], "host": [jb.sweep] if jb.sweep is not None else []},
                           motion=motion, extras={"pasador": jb.pin}, assembly="post_assembly",
                           report={"avisos": list(jb.warnings), "fit_mm": float(spec.fit), "pin_len_mm": round(float(sum(jb.tips)), 3)},
                           warnings=list(jb.warnings), native=jb)

    def test_site(self):
        """Pierna del muñeco como la de `hinge`: cilindro Ø14 en x = 9 con la rodilla a 3,4 mm sobre el plano z = 14, con el interruptor encendido."""
        p = Params(allow_loose_pieces=True)
        child = S.Manifold.cylinder(38.0, 7.0, 7.0, 48).translate((9.0, 0.0, 0.0))
        joint = JointSpec(name="rodilla", limb="pierna", kind="knee", plane=Plane.from_normal((0, 0, 14.0), (0, 0, 1), "art"),
                          axis_center=(9.0, 0.0, 17.4))
        face = ContactFace(center=np.array([9.0, 0.0, 38.0]), outward=np.array([0.0, 0.0, 1.0]), area=154.0)
        return JointSite(slot="rodilla", side="izq", child=child, face=face, params=p, jp=joint), None
