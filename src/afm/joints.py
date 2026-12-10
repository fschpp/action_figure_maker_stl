"""Articulaciones de bisagra (rodilla, codo): lengüeta en ranura con dos bulones, print-in-place.

Plan: docs/PLAN_articulaciones_rodilla_codo_cadera.md (§3).

Un miembro ya separado del torso (`limbs.separate_limb` + pasador de hombro/cadera) se parte por el
«plano de articulación» en proximal (muslo, brazo) y distal (pantorrilla, antebrazo):

* distal = parte del miembro del otro lado del plano + **lengüeta** (disco de radio R alrededor del eje,
  de espesor `tongue_t`, que se mete en la pieza proximal) + **dos bulones** (uno a cada lado de la lengüeta);
* proximal = parte del lado del torso menos el **barrido** del distal dilatado (holgura radial `clearance`,
  axial `axial_clearance`) al girar por el rango; la ranura y los agujeros ciegos de los bulones salen solos.

El tope no se agrega aparte: es el material del proximal que queda fuera del barrido (igual que el límite
de cadera). El eje queda `h` mm del lado proximal del plano; hace falta h ≥ radio del bulón + holguras + pared
para que alrededor del bulón quede material (ver `HingeSpec` y `min_shoulder`).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from . import solids as S
from .params import HingeSpec, Params
from .planes import Plane

KINDS = ("knee", "elbow")
JOINT_KIND_BY_LIMB = {"leg": "knee", "arm": "elbow"}
DEFAULT_NAMES = {"knee": ("muslo", "pantorrilla"), "elbow": ("brazo", "antebrazo")}
# Lugares del tipo `swivel` (giro libre sobre el eje del miembro; plan de plugins §4.1, Fase 3 corte 4): no flexionan, así que su rango y su
# flexión de pose impresa son 0°. Van en cadena con rodilla/codo (bíceps + codo, muslo + rodilla, canilla + tobillo): se dan `prox_name`/`dist_name`.
SWIVEL_KINDS = ("biceps", "muslo", "canilla", "tobillo")
DEFAULT_NAMES.update({"biceps": ("brazo_alto", "brazo_bajo"), "muslo": ("muslo_alto", "muslo_bajo"),
                      "canilla": ("canilla_alta", "canilla_baja"), "tobillo": ("canilla", "pie")})
BOLT_OVERLAP = 0.3       # cuánto entra el bulón en la lengüeta (unión sólida)
BOLT_CHAMFER = 0.4
SHOULDER_WALL = 1.0      # pared mínima recomendada entre el bulón (con su holgura) y el barrido del hombro


@dataclass
class JointSpec:
    """Articulación de un miembro del lado de trabajo (+X)."""

    name: str                          # p. ej. "rodilla"
    limb: str                          # nombre del `LimbSpec` que se parte, p. ej. "pierna"
    kind: str                          # "knee" | "elbow"
    plane: Plane                       # plano de articulación (3 puntos): corta proximal / distal
    axis_center: tuple                 # punto 3D del eje del bulón (centro de la bisagra)
    axis_dir: tuple = (1.0, 0.0, 0.0)  # dirección del eje (transversal; X en las figuras actuales)
    hinge: HingeSpec | None = None     # None = `Params.hinge_pin`
    flex_range: tuple | None = None    # (min, max) de flexión en grados, hiperextensión negativa; None = según Params
    flex_sign: int | None = None       # signo del giro en torno a `axis_dir` para flexionar; None = según el tipo
    prox_name: str | None = None
    dist_name: str | None = None
    type: str = "hinge"                # id del tipo de articulación en `joint_types.REGISTRY`; `kind` queda como LUGAR (rodilla/codo)
    type_params: dict | None = None    # medidas propias del tipo (claves de su `params_cls`; para `hinge`, las de HingeSpec)
    print_flex: float | None = None    # flexión de la pose impresa; None = la de `Params` según el lugar (`knee_print_angle`/`elbow_print_angle`)

    def names(self) -> tuple[str, str]:
        d = DEFAULT_NAMES[self.kind]
        return self.prox_name or d[0], self.dist_name or d[1]

    def sign(self) -> int:
        """+1/−1: sentido del giro en torno a +X que flexiona. Con eje +X un miembro que cuelga hacia −Z va hacia
        +Y (adelante) con ángulo positivo: el codo flexiona hacia adelante (+1) y la rodilla hacia atrás (−1)."""
        if self.flex_sign is not None:
            return 1 if self.flex_sign >= 0 else -1
        return -1 if self.kind == "knee" else 1

    def transformed(self, T, limb: str | None = None) -> "JointSpec":
        """La articulación llevada por la transformación rígida `T` (4x4) —p. ej. de la pieza de catálogo a su lugar—, para el
        miembro `limb` (por defecto el mismo). Si el giro invierte el sentido del eje (el motor lo toma con x ≥ 0), el sentido
        de flexión se invierte con él para que el miembro doble hacia el mismo lado."""
        import dataclasses
        T = np.asarray(T, float)
        R, t = T[:3, :3], T[:3, 3]
        n = R @ np.asarray(self.plane.normal, float)
        o = R @ np.asarray(self.plane.origin, float) + t
        ax = R @ np.asarray(self.axis_dir, float)
        ax = ax / np.linalg.norm(ax)
        flip = self.flex_sign
        if ax[0] < 0:
            ax = -ax
            flip = -self.sign()
        return dataclasses.replace(self, limb=limb or self.limb, plane=Plane.from_normal(o, n, self.plane.name),
                                   axis_center=tuple(float(x) for x in R @ np.asarray(self.axis_center, float) + t),
                                   axis_dir=tuple(float(x) for x in ax), flex_sign=flip)

    def to_dict(self) -> dict:
        d = {"name": self.name, "limb": self.limb, "kind": self.kind, "plane": self.plane.to_dict(),
             "axis_center": list(self.axis_center), "axis_dir": list(self.axis_dir),
             "hinge": None if self.hinge is None else vars(self.hinge).copy(),
             "flex_range": None if self.flex_range is None else list(self.flex_range),
             "flex_sign": self.flex_sign, "prox_name": self.prox_name, "dist_name": self.dist_name}
        if self.type != "hinge":                  # solo si no es el de siempre: los proyectos anteriores no cambian
            d["type"] = self.type
        if self.type_params:
            d["type_params"] = dict(self.type_params)
        if self.print_flex is not None:
            d["print_flex"] = float(self.print_flex)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "JointSpec":
        return cls(name=d["name"], limb=d["limb"], kind=d["kind"], plane=Plane.from_dict(d["plane"]),
                   axis_center=tuple(d["axis_center"]), axis_dir=tuple(d.get("axis_dir", (1, 0, 0))),
                   hinge=None if d.get("hinge") is None else HingeSpec(**d["hinge"]),
                   flex_range=None if d.get("flex_range") is None else tuple(d["flex_range"]),
                   flex_sign=d.get("flex_sign"), prox_name=d.get("prox_name"), dist_name=d.get("dist_name"),
                   type=d.get("type") or "hinge", type_params=dict(d["type_params"]) if d.get("type_params") else None,
                   print_flex=None if d.get("print_flex") is None else float(d["print_flex"]))


def hinge_for(joint: JointSpec, p: Params) -> HingeSpec:
    """Medidas de la bisagra: `joint.hinge` o `Params.hinge_pin`, con encima las del perfil de línea y `type_params` si las hay."""
    from .joint_types.resolve import joint_overrides, replace_params
    base = joint.hinge or p.hinge_pin
    over = joint_overrides(joint, p)
    return replace_params(base, over, joint.name) if over else base


def flex_range(joint: JointSpec, p: Params) -> tuple[float, float]:
    """(mínimo, máximo) de flexión en grados; el mínimo es −hiperextensión."""
    if joint.flex_range is not None:
        return float(joint.flex_range[0]), float(joint.flex_range[1])
    if joint.kind in SWIVEL_KINDS:
        return 0.0, 0.0
    lo, hi = p.knee_range if joint.kind == "knee" else p.elbow_range
    hyper = p.knee_hyperext if joint.kind == "knee" else p.elbow_hyperext
    return float(lo) - float(hyper), float(hi)


def print_flex(joint: JointSpec, p: Params) -> float:
    if joint.print_flex is not None:
        return float(joint.print_flex)
    if joint.kind in SWIVEL_KINDS:
        return 0.0
    return p.knee_print_angle if joint.kind == "knee" else p.elbow_print_angle


def min_shoulder(hinge: HingeSpec, p: Params) -> float:
    """Distancia mínima del eje al plano para que alrededor del bulón quede pared (ver módulo)."""
    return hinge.pin_d / 2 + p.clearance + p.clearance + SHOULDER_WALL


PIN_HOLE_EXTRA = 3.0      # mm que el agujero del brazo sigue más allá de la punta del eje suelto (`pin_hinge`)


def _unit_axis(d) -> np.ndarray:
    ax = np.asarray(d, float)
    ax = ax / np.linalg.norm(ax)
    return ax if ax[0] >= 0 else -ax


def _bolt(center, direction, spec: HingeSpec, segments: int = 32) -> S.Manifold:
    """Bulón que arranca en el costado de la lengüeta y sale `pin_len` mm, con la punta achaflanada."""
    d = np.asarray(direction, float)
    r = spec.pin_d / 2
    ch = min(BOLT_CHAMFER, spec.pin_len / 2, r / 2)
    start = spec.tongue_t / 2 - BOLT_OVERLAP
    body = S.cylinder_along(center, d, r, spec.pin_len - ch + BOLT_OVERLAP, segments, start=start)
    cone = S.Manifold.cylinder(ch + 0.05, r, r - ch, segments)
    cone = cone.transform(Plane.from_normal(np.asarray(center, float) + d * (spec.tongue_t / 2 + spec.pin_len - ch - 0.05),
                                            d).matrix()[:3, :])
    return S.union(body, cone)


def _chamfer_cone(center, d, r: float, ch: float, dist: float) -> S.Manifold:
    """Cono de chaflán de un extremo de revolución: arranca a `dist − ch` del centro y termina en `dist` (hacia `d`)."""
    cone = S.Manifold.cylinder(ch + 0.05, r, r - ch, 32)
    return cone.transform(Plane.from_normal(np.asarray(center, float) + np.asarray(d, float) * (dist - ch - 0.05),
                                            d).matrix()[:3, :])


def _rod(center, axis, spec: HingeSpec, lo: float, hi: float, segments: int = 32) -> S.Manifold:
    """Bastago de revolución sobre el eje, de −`lo` a +`hi` mm del centro, con las dos puntas achaflanadas."""
    ax = np.asarray(axis, float)
    r = spec.pin_d / 2
    ch = min(BOLT_CHAMFER, r / 2, (lo + hi) / 4)
    body = S.cylinder_along(center, ax, r, lo + hi - 2 * ch, segments, start=-lo + ch)
    return S.union(body, _chamfer_cone(center, ax, r, ch, hi), _chamfer_cone(center, -ax, r, ch, lo))


def rod_extent(proximal0: S.Manifold, center, axis, need_r: float, above: S.Manifold | None = None,
               step: float = 0.25, limit: float = 30.0, start: float = 0.0) -> tuple[float, float] | None:
    """Hasta dónde puede llegar el bastago a cada lado del centro: (hacia −eje, hacia +eje) en mm.

    Se avanza por el eje mientras un disco de radio `need_r` (radio del orificio + pared) quede entero dentro del
    cuerpo proximal (la parte que cae del lado distal de `above`, si se da, no cuenta: ahí no hay brazo sino ranura).
    Donde el brazo se afina o termina, el bastago se corta: así la pared alrededor del orificio nunca es menor que
    `need_r − radio del orificio`. `start`: desde qué distancia del centro se empieza (para saltar la ranura de la
    lengüeta, que en `proximal0` ya está tallada). None si ni al empezar entra el disco."""
    c, ax = np.asarray(center, float), np.asarray(axis, float)
    out = []
    for sgn in (-1.0, 1.0):
        reach = 0.0
        t = start
        while t < limit:
            slab = S.cylinder_along(c, ax, need_r, step, 24, start=sgn * t if sgn > 0 else -t - step)
            if above is not None:
                slab = S.intersection(slab, above)
            if slab.is_empty() or float(S.difference(slab, proximal0).volume()) > 1e-3 * float(slab.volume()):
                break
            reach = t + step
            t += step
        out.append(reach)
    return None if out[0] <= 0.0 and out[1] <= 0.0 else (out[0], out[1])


def dilate_anisotropic(mf: S.Manifold, radial: float, axial: float, axis, segments: int = 12) -> S.Manifold:
    """Dilata `radial` mm en el plano perpendicular a `axis` y `axial` mm a lo largo de `axis`
    (suma de Minkowski con un elipsoide circunscrito, como `solids.dilate`)."""
    if radial <= 0 and axial <= 0:
        return mf
    k = 1.0 / np.cos(np.pi / segments)
    ell = S.Manifold.sphere(1.0, segments).scale((max(radial, 1e-3) * k, max(radial, 1e-3) * k, max(axial, 1e-3) * k))
    rot = Plane.from_normal((0, 0, 0), axis).matrix()[:3, :]
    rot[:, 3] = 0
    # `simplify()` sin tolerancia: solo quita los vértices redundantes (la suma de Minkowski deja 5 veces más triángulos de los que
    # la forma necesita) y no mueve la forma. Las ~20 copias rotadas que se unen después pasan de 500 000 a 170 000 triángulos: la
    # unión del barrido, lo más caro de la articulación, tarda un tercio (en Pyodide, minutos).
    return mf.minkowski_sum(ell.transform(rot)).simplify()


@dataclass
class JointBuild:
    proximal: S.Manifold
    distal: S.Manifold
    center: np.ndarray
    axis: np.ndarray
    sign: int
    flex: tuple                 # (mín, máx) de flexión, en grados
    angles: list                # ángulos crudos (alrededor de `axis`) del barrido
    shoulder_h: float
    radius: float
    warnings: list = field(default_factory=list)
    sweep: S.Manifold | None = None     # barrido del distal ensanchado en todo el rango de flexión (talla padre y, en brazos, torso)
    tips: tuple = (0.0, 0.0)            # distancia del centro a la punta del bulón / bastago en (−eje, +eje)
    pin: S.Manifold | None = None       # eje SUELTO (`pin_hinge`), en su sitio y pegado a la pieza proximal; None si el bastago es parte del distal

    def raw(self, flex_deg: float) -> float:
        return self.sign * flex_deg

    def rotate_distal(self, flex_deg: float, mf: S.Manifold | None = None) -> S.Manifold:
        return S.rotate_about_axis(self.distal if mf is None else mf, self.center, self.axis, self.raw(flex_deg))


def build_joint(limb: S.Manifold, joint: JointSpec, toward: np.ndarray, p: Params, segments: int = 12,
                rod_step: float = 0.25, loose_pin: bool = False, pin_fit: float = 0.1) -> JointBuild:
    """Parte `limb` (miembro de pie, con su pasador) en proximal y distal. `toward` es un punto del lado
    proximal (la cara de contacto con el torso): orienta la normal del plano hacia él.

    `segments` (resolución de la dilatación por holgura) y `rod_step` (paso con que se mide el largo del bastago) solo
    los baja la vista previa (`joint_preview`); con los valores por omisión sale lo de siempre.

    `loose_pin` (tipo `pin_hinge`, plan de plugins §4.4): el bastago no se suelda a la lengüeta sino que es una pieza aparte (`JointBuild.pin`),
    el EJE de la bisagra, que se mete a mano por un agujero pasante abierto en el brazo. La lengüeta lleva un agujero con la holgura de siempre
    (gira libre sobre el eje) y el brazo, uno de `pin_fit` mm de holgura radial (el ajuste que sostiene el eje: se calibra con la probeta)."""
    if joint.kind not in KINDS:
        raise ValueError(f"tipo de articulación desconocido: {joint.kind!r}")
    hinge = hinge_for(joint, p)
    if loose_pin:
        hinge = replace(hinge, rod=True, rod_wall=0.0)     # eje de lado a lado: el agujero queda abierto en el brazo para poder meterlo
    axis = _unit_axis(joint.axis_dir)
    c = np.asarray(joint.axis_center, float)
    n = np.asarray(joint.plane.normal, float)
    n = n / np.linalg.norm(n)
    if (np.asarray(toward, float) - joint.plane.origin) @ n < 0:
        n = -n                                           # la normal apunta al lado proximal
    if abs(n @ axis) > 0.5:
        raise ValueError(f"«{joint.name}»: el eje de la bisagra no puede ser perpendicular al plano de articulación")
    h = float((c - joint.plane.origin) @ n)
    if h < 0.5:
        raise ValueError(f"«{joint.name}»: el eje debe quedar al menos 0,5 mm del lado proximal del plano "
                         f"de articulación (queda a {h:.2f} mm)")
    warnings = []
    need = min_shoulder(hinge, p)
    if h < need - 1e-9:
        warnings.append(f"{joint.name}: el eje queda a {h:.2f} mm del plano de articulación (< {need:.2f} mm): "
                        "poca pared alrededor del bulón")
    radius = max(hinge.end_r, h + 0.3)                   # el disco tiene que alcanzar el cuerpo distal
    if radius > hinge.end_r + 1e-9:
        warnings.append(f"{joint.name}: radio de la lengüeta subido a {radius:.2f} mm (eje a {h:.2f} mm del plano)")

    up = S.halfspace(Plane.from_normal(joint.plane.origin, n))
    prox0 = S.intersection(limb, up)
    below = S.difference(limb, up)
    slab = S.cylinder_along(c, axis, 400.0, hinge.tongue_t, 16, start=-hinge.tongue_t / 2)
    disc = S.cylinder_along(c, axis, radius, 400.0, 64, start=-200.0)
    if hinge.neck:
        # Cuello recto: un ancho 2·radio (tangente al disco) que baja del eje hasta el cuerpo distal, de modo que la
        # lengüeta sea una «U» invertida (lados rectos y punta redonda) y no un círculo que apenas toca el cuerpo: más
        # resistente y sin el voladizo redondo que pide soportes.
        w = np.cross(n, axis)
        w = w / np.linalg.norm(w)
        n_ax = np.cross(axis, w)                                   # normal al plano de corte, ortogonal al eje
        if n_ax @ n < 0:                                           # base (eje, w, n_ax) siempre directa
            w, n_ax = -w, -n_ax
        length = h + 0.5
        box = S.Manifold.cube((hinge.tongue_t, 2 * radius, length)).translate((-hinge.tongue_t / 2, -radius, -length))
        m = np.column_stack([axis, w, n_ax, c])
        disc = S.union(disc, box.transform(m))
    tongue = S.intersection(S.intersection(limb, slab), disc)      # llega bajo el plano: se funde con `below`
    tip = hinge.tongue_t / 2 + hinge.pin_len
    tips = (tip, tip)
    body_dist = S.largest_component(S.union(below, tongue))

    lo, hi = flex_range(joint, p)
    sgn = joint.sign()
    raw = sorted((sgn * lo, sgn * hi))
    step = p.sweep_step
    angles = list(np.arange(raw[0], raw[1] + 1e-9, step)) if raw[1] > raw[0] else [raw[0]]
    if angles[-1] < raw[1] - 1e-9:
        angles.append(raw[1])
    # Los bulones / el bastago son cuerpos de revolución sobre el propio eje: girarlos no los mueve, y unir 20 copias casi
    # idénticas (facetas que coinciden casi pero no del todo) deja aristas de 4 caras en la pieza proximal. Se ensanchan
    # una vez y se suman sin rotar; el resto del distal sí se barre. Dilatar distribuye sobre la unión: el sólido es el mismo.
    grown = dilate_anisotropic(body_dist, p.clearance, p.axial_clearance, axis, segments)
    sweep_body = S.union(*[S.rotate_about_axis(grown, c, axis, a) for a in angles])
    if hinge.rod:
        # Material que de verdad queda alrededor del eje una vez tallado el barrido del cuerpo distal: con el eje inclinado
        # respecto del plano de corte, ese núcleo se afina hacia un lado, y el bastago tiene que acabar donde todavía hay pared.
        need_r = hinge.pin_d / 2 + p.clearance + SHOULDER_WALL            # orificio + pared mínima alrededor
        slot = hinge.tongue_t / 2 + p.axial_clearance + 0.1
        ext = rod_extent(S.compact(S.difference(prox0, sweep_body)), c, axis, need_r, up, step=rod_step, start=slot)
        floor = hinge.tongue_t / 2 + 0.5
        keep = max(hinge.rod_wall, 0.0) + (p.axial_clearance if hinge.rod_wall > 0 else 0.0)
        tips = tuple((e - keep) if (ext is not None and e - keep >= floor) else tip for e in (ext or (0.0, 0.0)))
        sides = [lbl for lbl, e in zip(("−", "+"), ext or (0.0, 0.0)) if e - keep < floor]
        if sides:
            warnings.append(f"{joint.name}: el brazo es angosto o se afina junto al eje: el bastago queda corto "
                            f"({tip:.1f} mm) del lado {' y '.join(sides)} del eje")
        bolts = [_rod(c, axis, hinge, tips[0], tips[1])]
    else:
        bolts = [_bolt(c, axis * s, hinge, 32) for s in (1.0, -1.0)]
    grown_bolts = [dilate_anisotropic(b, p.clearance, p.axial_clearance, axis, segments) for b in bolts]
    sweep = S.union(sweep_body, *grown_bolts)
    pin = None
    if loose_pin:
        pin = bolts[0]
        distal = S.largest_component(S.difference(body_dist, grown_bolts[0]))          # agujero pasante en la lengüeta, con holgura: gira libre
        # el agujero del brazo se prolonga PIN_HOLE_EXTRA mm más allá de las puntas del eje hasta salir por el costado: así se puede meter y el
        # eje queda unas décimas hundido (se empuja con un punzón)
        hole_rod = _rod(c, axis, hinge, tips[0] + PIN_HOLE_EXTRA, tips[1] + PIN_HOLE_EXTRA)
        hole = S.union(sweep_body, dilate_anisotropic(hole_rod, max(float(pin_fit), 0.0), 0.0, axis, segments))
        proximal = S.largest_component(S.difference(prox0, hole))                    # agujero del brazo ajustado al eje
        warnings.append(f"{joint.name}: eje suelto (Ø{hinge.pin_d:g} × {sum(tips):.1f} mm): no es print-in-place, hay que meterlo a mano "
                        f"por el agujero del brazo (ajuste {pin_fit:g} mm)")
    else:
        distal = S.largest_component(S.union(body_dist, *bolts))
        proximal = S.largest_component(S.difference(prox0, sweep))
    return JointBuild(proximal, distal, c, axis, sgn, (lo, hi), [float(a) for a in angles], h, radius, warnings,
                      sweep, tips, pin)
