"""Plugins de articulación, Fase 6: `tcrotch` (rótula de cono asimétrico), `double_hinge` (doble pivote, P2 = más rango), `disc_pin` (pasador suelto,
P3 = apagado por defecto) y `JointStack` (dos tipos en un corte)."""
import dataclasses

import numpy as np
import pytest

from afm import joint_types as JT
from afm import pipeline as P
from afm import solids as S
from afm.joint_types import EllipticConeMotion, testing as K
from afm.joint_types.ball import MIN_LIP_MM, BallSpec, lip_margin
from afm.joint_types.pin_hinge import PinHinge, PinHingeSpec, spec_of as pin_spec_of
from afm.joint_types.double_hinge import DoubleHinge, DoubleHingeSpec, expand, link_name, min_spacing, spec_of
from afm.joint_types.resolve import class_pin, class_requirements, class_signature, class_type_id
from afm.joint_types.tcrotch import TCrotch, TCrotchSpec, as_ball
from afm.joints import JointSpec
from afm.params import HingeSpec, Params
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll

TOL = 1e-4


def _cut(parent, res):
    for c in res.cutters["parent"] + res.cutters.get("access", []):           # «access»: el canal por donde se mete una pieza suelta
        parent = S.difference(parent, c)
    return parent


# --- registro ----------------------------------------------------------------------------------------------------------
def test_phase6_types_are_registered_builtin_with_labels_and_only_the_concrete_stack_is():
    for tid in ("tcrotch", "double_hinge", "pin_hinge"):
        t = JT.get(tid)
        assert tid in JT.BUILTIN and set(t.labels) >= {"es", "en", "pt"} and all(t.labels.values())
    assert {"cadera"} <= JT.get("tcrotch").slots and {"rodilla", "codo"} <= JT.get("double_hinge").slots
    assert JT.get("pin_hinge").needs_loose           # la pieza suelta solo se ofrece con `allow_loose_pieces` (P3)
    assert "disc_pin" not in JT.REGISTRY             # la lectura equivocada del render se sacó
    assert JT.cache_key_info(Params(joints={"cadera": {"type": "tcrotch"}})) == {}      # interno: la clave de caché no cambia
    assert not [t for t in JT.REGISTRY if "+" in t]                           # `JointStack` suelto no se registra: se registra la pila concreta
    s = JT.get("ball_swivel")
    assert "ball_swivel" in JT.BUILTIN and isinstance(s, JT.JointStack) and s.slots == {"hombro", "cadera"} and all(s.labels.values())


# --- EllipticConeMotion -------------------------------------------------------------------------------------------------
def _motion(swing=30.0, spread=10.0):
    return EllipticConeMotion(S.Manifold.cube((1, 1, 1)), np.zeros(3), np.array([-1.0, 0, 0]), swing, (0.0, 0.0), (0.0, 0.0, 0.0), spread, (0.0, 1.0, 0.0))


def test_elliptic_limit_is_the_swing_forward_and_the_spread_sideways():
    m = _motion()
    assert m.tilt_limit(0.0) == pytest.approx(30.0) and m.tilt_limit(90.0) == pytest.approx(10.0)
    assert 10.0 < m.tilt_limit(45.0) < 30.0
    assert m.contains(25.0, 0.0) and not m.contains(25.0, 90.0) and m.revolute() is None
    with pytest.raises(ValueError, match="spread_angle"):
        _motion(spread=0.0)


def test_elliptic_poses_stay_inside_the_ellipse_and_reach_both_limits():
    m = _motion()
    ax = np.array([-1.0, 0, 0])
    tilts = []
    for T in m.poses(5.0):
        v = T[:3, :3] @ ax                                                   # hacia dónde queda apuntando el eje de reposo
        tilt = np.degrees(np.arccos(np.clip(v @ ax, -1, 1)))
        tilts.append(tilt)
        if tilt > 1e-6:
            tangent = v - (v @ ax) * ax
            az = np.degrees(np.arctan2(tangent @ np.cross(ax, [0, 1.0, 0]), tangent @ [0, 1.0, 0]))
            assert tilt <= m.tilt_limit(az) + 1e-6
    assert max(tilts) == pytest.approx(30.0, abs=1e-6)
    rim = m.rim_poses(24)
    assert len(rim) == 1 + 24 * 2 and np.allclose(rim[0], np.eye(4))
    assert isinstance(m.with_limb(S.Manifold.cube((2, 2, 2))), EllipticConeMotion)


# --- tcrotch ------------------------------------------------------------------------------------------------------------
def test_tcrotch_defaults_retain_the_ball_and_the_cone_is_the_widest_of_the_two_angles():
    jp = TCrotchSpec()
    assert lip_margin(as_ball(jp), 0.5) >= MIN_LIP_MM
    assert as_ball(jp).half_angle == max(jp.swing, jp.spread)
    assert JT.get("tcrotch").requires(jp, Params(), "cadera").to_dict()["profundidad_mm"] > jp.ball_d


def test_tcrotch_rejects_what_does_not_retain_the_ball():
    t = TCrotch()
    site, _ = t.test_site()
    with pytest.raises(ValueError, match="labio"):
        t.build(dataclasses.replace(site, jp=TCrotchSpec(swing=55.0, spread=10.0)))
    with pytest.raises(ValueError, match="más fino"):
        t.build(dataclasses.replace(site, jp=TCrotchSpec(neck_d=9.0)))


def test_tcrotch_socket_is_between_the_narrow_and_the_wide_ball_and_the_neck_leaves_it_outside_the_ellipse():
    t = TCrotch()
    site, parent = t.test_site()
    assert (site.jp.swing, site.jp.spread) == (4.0, 2.0)
    jp = TCrotchSpec(swing=4.0, spread=1.0)
    r = t.build(dataclasses.replace(site, jp=jp))
    assert isinstance(r.motion, EllipticConeMotion) and r.motion.half_angle == 4.0 and r.motion.spread_angle == 1.0
    assert r.report["spread_angle"] == 1.0 and r.report["half_angle"] == 4.0
    target = _cut(parent, r)
    hit = lambda tilt, az: float(S.intersection(JT.moved(r.motion.limb, r.motion.pose(tilt, az)), target).volume())
    assert hit(4.0, 0.0) < TOL and hit(1.0, 90.0) < TOL          # los dos límites declarados
    assert hit(10.0, 90.0) > TOL and hit(10.0, 0.0) > TOL        # fuera de la elipse el cuello choca con el anfitrión
    ball = JT.get("ball")
    vol = lambda tp, jp_: float(tp.build(dataclasses.replace(site, jp=jp_)).cutters["parent"][0].volume())
    narrow, wide = vol(ball, BallSpec(jp.ball_d, jp.neck_d, jp.neck_len, 1.0)), vol(ball, BallSpec(jp.ball_d, jp.neck_d, jp.neck_len, 4.0))
    assert narrow < vol(t, jp) < wide                              # el zócalo asimétrico queda entre el de 1° y el de 4°


def test_tcrotch_is_dispatched_on_the_hip_by_the_pipeline_and_by_the_class_helpers():
    p = Params(joints={"cadera": {"type": "tcrotch", "params": {"swing": 1.0, "spread": 0.5}}})
    assert class_type_id("cadera", p) == "tcrotch"
    assert class_requirements("cadera", p) is not None and class_pin("cadera", p).head_d > 0
    assert class_signature("cadera", p)[0] == "tcrotch"
    proj = demo_project()
    pp = dataclasses.replace(proj.params, decimate=0)
    limbs = [dataclasses.replace(l, mechanism="tcrotch", mechanism_params={"swing": 1.0, "spread": 0.5}) if l.name == "pierna" else l for l in proj.limbs]
    res = P.build(S.to_manifold(make_doll()), limbs, pp, proj.symmetry)
    assert isinstance(res.motion["pierna"], EllipticConeMotion) and res.report["limbs"]["pierna"]["mecanismo"] == "rotula"
    v = P.validate(res, pp, limbs)
    assert not [x for x in v["problems"] if "pierna" in x and "interfiere" in x], v["problems"]


# --- double_hinge -------------------------------------------------------------------------------------------------------
def _elbow(**kw):
    return JointSpec(name="codo", limb="brazo", kind="elbow", plane=Plane.from_normal((0, 0, 59.0), (0, 0, 1), "art"), axis_center=(18.5, 0.0, 62.0),
                     hinge=HingeSpec(pin_d=2.0, pin_len=0.6, tongue_t=2.0, end_r=3.0), **kw)


def test_double_hinge_expands_to_two_hinges_in_series_that_split_the_flexion():
    p = Params()
    j = _elbow(type="double_hinge", type_params={"spacing": 9.0})
    a, b = expand(j, np.array([18.5, 0.0, 59.5]), p)
    assert (a.name, b.name) == ("codo_a", "codo_b") and a.type == b.type == "hinge"
    assert (a.prox_name, a.dist_name, b.prox_name, b.dist_name) == ("brazo", link_name(j), link_name(j), "antebrazo")
    assert np.allclose(np.asarray(b.plane.origin) - np.asarray(a.plane.origin), [0, 0, -9.0])          # la punta está hacia −Z
    assert np.allclose(np.asarray(b.axis_center) - np.asarray(a.axis_center), [0, 0, -9.0])
    assert a.flex_range == b.flex_range and a.flex_range[1] * 2 == DoubleHingeSpec().total_flex
    assert a.sign() == b.sign()


def test_double_hinge_needs_a_link_long_enough_and_reads_the_line_profile():
    p = Params()
    with pytest.raises(ValueError, match="eslabón"):
        expand(_elbow(type="double_hinge", type_params={"spacing": 4.0}), np.array([18.5, 0.0, 59.5]), p)
    assert min_spacing(_elbow(), p) == pytest.approx(8.0)
    prof = Params(joints={"codo": {"type": "double_hinge", "params": {"spacing": 11.0, "total_flex": 120.0}}})
    plain = _elbow()                                   # una bisagra común: el perfil de línea la vuelve doble pivote
    assert JT.resolve.joint_type_id(plain, prof) == "double_hinge" and spec_of(plain, prof) == DoubleHingeSpec(11.0, 120.0)
    a, _b = expand(plain, np.array([18.5, 0.0, 59.5]), prof)
    assert a.flex_range[1] == 60.0 and a.hinge.end_r == 3.0       # sus medidas no se mezclan con las de la bisagra


def test_double_hinge_type_builds_three_pieces_with_both_motions():
    t = DoubleHinge()
    site, _ = t.test_site()
    r = t.build(site)
    assert set(r.pieces) == {"prox", "mid", "dist"} and all(v.volume() > 50 for v in r.pieces.values())
    assert len(r.report["motions"]) == 2 and r.report["spacing_mm"] == 14.0


@pytest.fixture(scope="module")
def double_elbow():
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    j = _elbow(type="double_hinge", type_params={"spacing": 9.0})
    res = P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry, joints=[j])
    return res, p, proj, j


def test_pipeline_builds_the_double_elbow_as_a_chain_of_two_hinges(double_elbow):
    res, _p, _proj, _j = double_elbow
    assert {"brazo_izq", "eslabon_codo_izq", "antebrazo_izq"} <= set(res.pieces)
    assert list(res.report["joints"]) == ["codo_a", "codo_b"] and [x.name for x in res.joint_specs] == ["codo_a", "codo_b"]
    assert P._limb_piece_names(res, "brazo") == ["brazo", "eslabon_codo", "antebrazo"]
    lo, hi = res.joints["codo_a"].flex
    assert hi * 2 >= 140.0 and res.joints["codo_b"].flex == (lo, hi)          # entre las dos suman ~150°


def test_double_elbow_validates_clean_and_the_forearm_travels_twice_as_far(double_elbow):
    res, p, proj, j = double_elbow
    v = P.validate(res, p, proj.limbs, joints=[j])
    assert v["problems"] == [], v["problems"]
    c = lambda d, n: np.asarray(d[n].bounding_box(), float).reshape(2, 3).mean(axis=0)
    one = P.posed_pieces(res, 0.0, {"codo_a": 60.0, "codo_b": 0.0})
    two = P.posed_pieces(res, 0.0, {"codo_a": 60.0, "codo_b": 60.0})
    straight = P.posed_pieces(res, 0.0, {"codo_a": 0.0, "codo_b": 0.0})
    assert np.allclose(np.asarray(straight["brazo_izq"].bounding_box()), np.asarray(two["brazo_izq"].bounding_box()))     # la proximal no se mueve
    assert np.linalg.norm(c(two, "antebrazo_izq") - c(straight, "antebrazo_izq")) > np.linalg.norm(c(one, "antebrazo_izq") - c(straight, "antebrazo_izq"))


# --- pin_hinge (bisagra con pasador suelto, el «double pin» del render) ---------------------------------------------------
def test_pin_hinge_is_refused_until_loose_pieces_are_allowed_and_round_trips_the_switch():
    t = PinHinge()
    site, _ = t.test_site()
    with pytest.raises(ValueError, match="allow_loose_pieces"):
        t.build(dataclasses.replace(site, params=Params()))
    assert "allow_loose_pieces" not in Params().to_dict()                           # las líneas anteriores no cambian
    assert Params.from_dict(Params(allow_loose_pieces=True).to_dict()).allow_loose_pieces is True


def test_pin_hinge_loose_axis_goes_through_both_parts_without_touching_and_the_tongue_turns_free():
    t = PinHinge()
    site, _ = t.test_site()
    r = t.build(site)
    jb = r.native
    pin = r.extras["pasador"]
    assert r.assembly == "post_assembly" and set(r.pieces) == {"prox", "dist"} and any("eje suelto" in w for w in r.warnings)
    assert float(S.intersection(pin, r.pieces["prox"]).volume()) < TOL               # el eje cabe en el agujero del brazo (con su ajuste)
    lo, hi = jb.flex
    for ang in np.linspace(lo, hi, 9):                                               # y la lengüeta gira libre sobre él
        assert float(S.intersection(pin, jb.rotate_distal(float(ang))).volume()) < TOL
    fixed = JT.get("hinge").build(JT.get("hinge").test_site()[0]).native             # la lengüeta pierde el volumen del agujero
    assert jb.distal.volume() < fixed.distal.volume() - 1.0


def test_pin_hinge_axis_enters_from_the_side_the_hole_is_open_and_the_axis_retains_the_tongue():
    site, _ = PinHinge().test_site()
    r = PinHinge().build(site)
    jb, pin = r.native, r.extras["pasador"]
    ax, c = np.asarray(jb.axis, float), np.asarray(jb.center, float)
    for k, sgn in enumerate((-1.0, 1.0)):                                            # más allá de la punta del eje no hay material: el agujero sale
        probe = S.Manifold.sphere(0.05, 8).translate(tuple(c + ax * sgn * (jb.tips[k] + 0.5)))
        assert float(S.intersection(probe, r.pieces["prox"]).volume()) < 1e-9
    stop = S.union(r.pieces["prox"], pin)                                            # con el eje puesto la lengüeta no se va para ningún lado de la ranura
    assert float(S.intersection(jb.rotate_distal(0.0).translate((0.0, 1.0, 0.0)), stop).volume()) > TOL
    assert float(S.intersection(jb.rotate_distal(0.0).translate((0.0, -1.0, 0.0)), stop).volume()) > TOL


def test_pin_hinge_reads_its_fit_from_the_joint_and_the_line_profile_without_mixing_it_with_the_hinge():
    p = Params()
    j = _elbow(type="pin_hinge", type_params={"fit": 0.2})
    assert pin_spec_of(j, p) == PinHingeSpec(0.2) and JT.resolve.joint_overrides(j, p) == {}
    prof = Params(joints={"codo": {"type": "pin_hinge", "params": {"fit": 0.05}}})
    assert pin_spec_of(_elbow(), prof) == PinHingeSpec(0.05) and JT.get("pin_hinge").needs_loose
    off = lambda q: {o.type_id for o in JT.offer(q, "rodilla")}
    assert "pin_hinge" not in off(p) and "pin_hinge" in off(Params(allow_loose_pieces=True))      # solo se ofrece con el interruptor


def test_double_hinge_with_loose_pins_expands_to_two_pin_hinges_and_needs_the_switch():
    j = _elbow(type="double_hinge", type_params={"spacing": 9.0, "loose_pins": True, "pin_fit": 0.15})
    toward = np.array([18.5, 0.0, 59.5])
    with pytest.raises(ValueError, match="allow_loose_pieces"):
        expand(j, toward, Params())
    a, b = expand(j, toward, Params(allow_loose_pieces=True))
    assert a.type == b.type == "pin_hinge" and a.type_params == b.type_params == {"fit": 0.15}
    t = DoubleHinge()
    site, _ = t.test_site()
    r = t.build(dataclasses.replace(site, jp=dataclasses.replace(site.jp, type="double_hinge", type_params={"loose_pins": True}),
                                    params=Params(allow_loose_pieces=True)))
    assert set(r.extras) == {"pasador_a", "pasador_b"} and r.assembly == "post_assembly"
    assert all(float(S.intersection(r.extras["pasador_a"], r.pieces[k]).volume()) < TOL for k in ("prox", "dist"))


# --- JointStack ---------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def head_stack():
    st = JT.JointStack(JT.get("ball"), JT.get("swivel"))
    site, parent = st.test_site()
    return st, site, parent, st.build(site)


def test_stack_passes_the_conformance_kit_and_splits_the_limb_at_the_inner_plane(head_stack):
    st, _site, _parent, r = head_stack
    assert st.id == "ball+swivel" and not K.failures(K.check_type(st))
    assert set(r.pieces) == {"prox", "dist"} and r.assembly == "print_in_place"
    assert r.report["outer"]["tipo"] == "ball" and r.report["inner"]["tipo"] == "swivel" and r.report["offset_mm"] == 15.0
    assert JT.RevoluteMotion is type(r.motion).__mro__[0] and tuple(r.motion.range) == (0.0, 360.0)      # lo principal: el giro del disco


def test_stack_outer_ball_still_tilts_free_of_the_host_with_both_parts_attached(head_stack):
    _st, _site, parent, r = head_stack
    worst, n = JT.motion_interference(r.report["outer_motion"], _cut(parent, r), 2.5)
    assert n > 1 and worst < TOL
    with pytest.raises(ValueError, match="hacia afuera"):
        JT.JointStack(JT.get("ball"), JT.get("swivel")).build(dataclasses.replace(_site, jp=dataclasses.replace(_site.jp, offset=0.0)))
