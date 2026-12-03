"""Tipo `double_hinge` (doble pivote, «double pin» del despiece): dos bisagras en serie para llegar a ~150° de flexión (plan de plugins §4.4, Fase 6).

Decidido con el cliente (P2): el doble pin es para tener MÁS RANGO, no más firmeza (la firmeza ya la da el bastago pasante de la bisagra).
Es una cadena de dos `hinge` (Fase 3): el codo o la rodilla se parte en dos planos separados `spacing` mm y entre ambos queda un
eslabón. Cada bisagra aporta la mitad de la flexión (`total_flex / 2`, lo mismo con la hiperextensión). Los dos ejes son paralelos y la
flexión va en el mismo sentido.

`expand(joint, toward, params)` devuelve las dos `JointSpec` de la cadena (`<nombre>_a` y `<nombre>_b`) y `pipeline.build` las arma como
cualquier cadena de bisagras. `DoubleHinge.build(site)` hace lo mismo sobre el miembro entero y devuelve `prox`, `mid` y `dist`; el
movimiento principal es el de la primera bisagra (el eslabón respecto de la pieza proximal) y la segunda queda en `report["motions"]`.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ..joints import SHOULDER_WALL, JointSpec, build_joint, flex_range, hinge_for, min_shoulder, print_flex
from ..limbs import ContactFace
from ..params import Params
from ..planes import Plane
from .base import API_VERSION, FaceRequirements, JointResult, JointSite, RevoluteMotion
from .. import solids as S

DEFAULT_TOTAL_FLEX = 150.0


@dataclass(frozen=True)
class DoubleHingeSpec:
    """Medidas del doble pivote (mm y grados absolutos). `total_flex`: flexión total de las dos bisagras sumadas."""
    spacing: float = 14.0          # distancia entre los dos planos de articulación (= largo del eslabón)
    total_flex: float = DEFAULT_TOTAL_FLEX
    loose_pins: bool = False       # cada eje es un pasador suelto (`pin_hinge`, la rodilla del render): pide `Params.allow_loose_pieces`
    pin_fit: float = 0.1           # con `loose_pins`: holgura radial del agujero del brazo (el ajuste del eje), mm


def min_spacing(joint: JointSpec, params: Params) -> float:
    """Largo mínimo del eslabón: el eje de la segunda bisagra queda a `min_shoulder` de su plano y el barrido de su lengüeta (radio
    `end_r`) más una pared tiene que caber en lo que queda entre los dos planos."""
    hg = hinge_for(joint, params)
    return float(min_shoulder(hg, params) + hg.end_r + 2.0 * params.clearance + SHOULDER_WALL)


def link_name(joint: JointSpec) -> str:
    return f"eslabon_{joint.name}"


def spec_of(joint: JointSpec, params: Params) -> DoubleHingeSpec:
    """Medidas del doble pivote de una articulación: las del tipo con encima las del perfil de línea y las propias (`type_params`)."""
    from .resolve import joint_slot, profile_entry, replace_params
    over: dict = {}
    e = profile_entry(params, joint_slot(joint))
    if e and e["type"] == "double_hinge":
        over.update(e.get("params") or {})
    if joint.type == "double_hinge":
        over.update(joint.type_params or {})
    return replace_params(DoubleHingeSpec(), over, joint.name) if over else DoubleHingeSpec()


def expand(joint: JointSpec, toward: np.ndarray, params: Params, spec: DoubleHingeSpec | None = None) -> list[JointSpec]:
    """Las dos bisagras en serie que arman el doble pivote. `toward` es un punto del lado proximal (la cara de contacto): orienta el
    plano. Con el miembro de pie la segunda bisagra queda `spacing` mm más hacia la punta que la primera."""
    spec = spec or spec_of(joint, params)
    if spec.loose_pins:
        from .pin_hinge import require_loose
        require_loose(params, f"double_hinge «{joint.name}»")
    kind = "pin_hinge" if spec.loose_pins else "hinge"
    tp = {"fit": float(spec.pin_fit)} if spec.loose_pins else None
    need = min_spacing(joint, params)
    if spec.spacing < need - 1e-9:
        raise ValueError(f"«{joint.name}»: el eslabón del doble pivote mide {spec.spacing:g} mm y necesita al menos {need:.1f} mm "
                         "(eje a la distancia mínima del plano + radio de la lengüeta + pared)")
    n = np.asarray(joint.plane.normal, float)
    n = n / np.linalg.norm(n)
    if (np.asarray(toward, float) - np.asarray(joint.plane.origin, float)) @ n < 0:
        n = -n                                          # `n` apunta al lado proximal
    step = -n * float(spec.spacing)                     # hacia la punta
    lo, _hi = flex_range(joint, params) if joint.flex_range is None else joint.flex_range
    hi = float(spec.total_flex) if joint.flex_range is None else float(joint.flex_range[1])
    half = (float(lo) / 2.0, hi / 2.0)
    hg = hinge_for(replace(joint, type="hinge", type_params=None), params)
    pf = print_flex(joint, params) / 2.0
    prox, dist = joint.names()
    mid = link_name(joint)
    plane_b = Plane.from_normal(np.asarray(joint.plane.origin, float) + step, n, joint.plane.name)
    a = replace(joint, name=f"{joint.name}_a", type=kind, type_params=tp, hinge=hg, flex_range=half, print_flex=pf,
                prox_name=prox, dist_name=mid)
    b = replace(joint, name=f"{joint.name}_b", type=kind, type_params=tp, hinge=hg, flex_range=half, print_flex=pf,
                plane=plane_b, axis_center=tuple(float(x) for x in np.asarray(joint.axis_center, float) + step),
                prox_name=mid, dist_name=dist)
    return [a, b]


class DoubleHinge:
    id = "double_hinge"
    api_version = API_VERSION
    labels = {"es": "Doble pivote", "en": "Double pin", "pt": "Pivô duplo"}
    params_cls = DoubleHingeSpec
    slots = frozenset({"rodilla", "codo"})
    param_ranges = {"spacing": (6.0, 30.0, 0.5), "total_flex": (30.0, 180.0, 5.0), "pin_fit": (0.0, 0.4, 0.05)}
    form_cls = DoubleHingeSpec

    def default_params(self, params: Params, slot: str) -> DoubleHingeSpec:
        return DoubleHingeSpec()

    def form_defaults(self, params: Params, slot: str) -> DoubleHingeSpec:
        return DoubleHingeSpec()

    def requires(self, jp, params: Params, slot: str | None = None) -> FaceRequirements | None:
        return None                       # como la bisagra: no le pide pasador al anfitrión

    def pin_shift(self, jp, params: Params, slot: str | None = None) -> float:
        return 0.0

    def build(self, site: JointSite) -> JointResult:
        joint = site.jp if isinstance(site.jp, JointSpec) else None
        if joint is None:
            raise ValueError("double_hinge: `site.jp` tiene que ser el JointSpec (plano y eje) de la articulación")
        a, b = expand(joint, site.face.center, site.params)
        site.say(f"Articulación {joint.name} (doble pivote)…")
        loose = a.type == "pin_hinge"
        kw = {"loose_pin": True, "pin_fit": float(a.type_params["fit"])} if loose else {}
        ja = build_joint(site.child, a, site.face.center, site.params, site.segments, site.opts.get("rod_step", 0.25), **kw)
        jb = build_joint(ja.distal, b, site.face.center, site.params, site.segments, site.opts.get("rod_step", 0.25), **kw)
        ms = [RevoluteMotion(j.distal, j.center, np.asarray(j.axis, float) * j.sign, tuple(j.flex)) for j in (ja, jb)]
        host = [j.sweep for j in (ja, jb) if j.sweep is not None]
        warnings = list(ja.warnings) + list(jb.warnings)
        extras = {"pasador_a": ja.pin, "pasador_b": jb.pin} if loose else {}
        return JointResult(pieces={"prox": ja.proximal, "mid": jb.proximal, "dist": jb.distal},
                           cutters={"parent": [], "host": host}, motion=ms[0], extras=extras,
                           assembly="post_assembly" if loose else "print_in_place",
                           report={"motions": ms, "spacing_mm": float(spec_of(joint, site.params).spacing), "avisos": warnings},
                           warnings=warnings, native=[ja, jb])

    def test_site(self):
        """Brazo de ejemplo: cilindro Ø14 que cuelga de z = 60 a z = 0, con el codo a 3,4 mm sobre el plano z = 36 (eslabón de 14 mm)."""
        p = Params()
        child = S.Manifold.cylinder(60.0, 7.0, 7.0, 48).translate((9.0, 0.0, 0.0))
        joint = JointSpec(name="codo", limb="brazo", kind="elbow", plane=Plane.from_normal((0, 0, 36.0), (0, 0, 1), "art"),
                          axis_center=(9.0, 0.0, 39.4))
        face = ContactFace(center=np.array([9.0, 0.0, 60.0]), outward=np.array([0.0, 0.0, 1.0]), area=154.0)
        return JointSite(slot="codo", side="izq", child=child, face=face, params=p, jp=joint), None
