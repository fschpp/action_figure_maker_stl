"""Fase 6 en `pipeline.build`: el pasador suelto (`disc_pin`) en hombro y cadera, y la «pila» de rótula + giro por la cadena de la Fase 3."""
import dataclasses

import numpy as np
import pytest

from afm import joint_types as JT
from afm.joint_types import fields as JF
from afm import pipeline as P
from afm import solids as S
from afm.joints import JointSpec
from afm.params import Params
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll

TOL = 1e-4


def _build(mech: str, name: str, loose: bool = True, **kw):
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0, allow_loose_pieces=loose)
    limbs = [dataclasses.replace(l, mechanism=mech, **kw) if l.name == name else l for l in proj.limbs]
    return P.build(S.to_manifold(make_doll()), limbs, p, proj.symmetry), p, limbs


@pytest.fixture(scope="module")
def arm():
    return _build("disc_pin", "brazo")


def test_disc_pin_is_refused_until_loose_pieces_are_allowed():
    with pytest.raises(ValueError, match="allow_loose_pieces"):
        _build("disc_pin", "brazo", loose=False)


def test_disc_pin_is_only_offered_when_loose_pieces_are_allowed():
    off = lambda p: {o.type_id for o in JT.offer(p, "hombro")}
    assert "disc_pin" not in off(Params()) and "disc_pin" in off(Params(allow_loose_pieces=True))
    assert "hombro" in JT.get("disc_pin").slots and JT.resolve.class_requirements("hombro", Params(joints={"hombro": {"type": "disc_pin"}})) is not None


def test_arm_with_a_loose_pin_has_one_pin_per_side_sitting_in_its_channel_without_touching(arm):
    res, p, limbs = arm
    assert {"pasador_brazo_izq", "pasador_brazo_der"} <= set(res.pieces)
    a, b = res.pieces["pasador_brazo_izq"], res.pieces["pasador_brazo_der"]
    assert abs(a.volume() - b.volume()) < TOL and a.volume() > 10                                     # el derecho es el espejo del izquierdo
    assert np.allclose(np.asarray(a.bounding_box(), float).reshape(2, 3)[:, 1], np.asarray(b.bounding_box(), float).reshape(2, 3)[:, 1])
    torso = res.pieces["torso"]
    for side in ("izq", "der"):
        pin = res.pieces[f"pasador_brazo_{side}"]
        assert float(S.intersection(pin, torso).volume()) < TOL and float(S.intersection(pin, res.pieces[f"brazo_{side}"]).volume()) < TOL
        assert pin.min_gap(torso, 3.0) >= p.clearance - 0.05                                           # canal con holgura


def test_arm_with_a_loose_pin_validates_and_reports_the_loose_piece(arm):
    res, p, limbs = arm
    v = P.validate(res, p, limbs)
    assert v["ok"], v["problems"]
    assert any("suelta" in x for x in v["avisos"])
    r = res.report["limbs"]["brazo"]
    assert r["mecanismo"] == "pasador_suelto" and r["pasador_suelto"]["pin_len"] == 10.0
    assert not any("vástago" in x and "brazo" in x for x in v["problems"])                              # no se mide como hongo


def test_leg_with_a_loose_pin_still_reaches_the_sitting_pose():
    res, p, limbs = _build("disc_pin", "pierna")
    assert res.report["limbs"]["pierna"]["sweep"][1] >= 90.0
    v = P.validate(res, p, limbs)
    assert v["ok"], v["problems"]
    assert {"pasador_pierna_izq", "pasador_pierna_der"} <= set(res.pieces)


def test_ball_at_the_shoulder_plus_a_twist_in_the_arm_is_a_stack_built_by_the_chain():
    """La «pila» a nivel de miembro (rótula en el hombro + giro en el brazo) ya la arma la cadena de la Fase 3; `JointStack` es lo mismo para un
    solo corte por API."""
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    limbs = [dataclasses.replace(l, mechanism="ball", mechanism_params={"half_angle": 2.0}) if l.name == "brazo" else l for l in proj.limbs]
    j = JointSpec(name="biceps", limb="brazo", kind="biceps", type="swivel", prox_name="brazo", dist_name="antebrazo",
                  plane=Plane.from_normal((0, 0, 52.0), (0, 0, 1), "art"), axis_center=(18.5, 0.0, 55.0))
    res = P.build(S.to_manifold(make_doll()), limbs, p, proj.symmetry, joints=[j])
    assert res.report["limbs"]["brazo"]["mecanismo"] == "rotula" and res.report["joints"]["biceps"]["limb"] == "brazo"
    assert {"brazo_izq", "antebrazo_izq", "brazo_der", "antebrazo_der"} <= set(res.pieces)
    assert isinstance(res.motion["brazo"], JT.ConeMotion) and "biceps" in res.joints


# --- JointStack en un solo corte (rótula + giro) ----------------------------------------------------------------------------------------
def _thick_arm_body():
    """El brazo del muñeco mide 7 mm en X (no cabe un giro además de la rótula): se lo engorda hacia afuera para que quepan los dos tipos."""
    thick = [S.Manifold.cylinder(30, 4, 4, 32).translate((sx * 22.0, 0, 45)) for sx in (+1, -1)]
    return S.union(S.to_manifold(make_doll()), *thick)


def _stack_build(extra_joints=None, **mp):
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    mp = {"half_angle": 1.0, "offset": 6.0, **mp}
    limbs = [dataclasses.replace(l, mechanism="ball_swivel", mechanism_params=mp) if l.name == "brazo" else l for l in proj.limbs]
    return P.build(_thick_arm_body(), limbs, p, proj.symmetry, joints=extra_joints), p, limbs


@pytest.fixture(scope="module")
def stack():
    return _stack_build()


def test_ball_swivel_is_a_registered_builtin_for_shoulder_and_hip_with_its_own_form():
    t = JT.get("ball_swivel")
    assert t.slots == {"hombro", "cadera"} and "ball_swivel" in JT.BUILTIN
    assert {o.type_id for o in JT.offer(Params(), "hombro")} >= {"ball", "ball_swivel"}
    names = {f.name for f in JF.fields_of("ball_swivel")}
    assert {"half_angle", "offset", "shaft_d", "head_d"} <= names                      # la rótula, el plano del giro y el pasador, en un solo formulario
    assert JT.resolve.class_requirements("hombro", Params(joints={"hombro": {"type": "ball_swivel"}})) is not None


def test_one_cut_gives_the_ball_at_the_face_and_a_swivel_split_further_out(stack):
    res, p, limbs = stack
    assert {"brazo_izq", "brazo_giro_izq", "brazo_der", "brazo_giro_der"} <= set(res.pieces)
    r = res.report["limbs"]["brazo"]
    assert r["mecanismo"] == "rotula" and r["pila"] == {"tipo": "ball_swivel", "giro": "brazo_giro", "offset_mm": 6.0}
    assert isinstance(res.motion["brazo"], JT.ConeMotion)                               # con el torso se mueve la rótula
    j = res.report["joints"]["brazo_giro"]
    assert j["tipo"] == "swivel" and j["limb"] == "brazo" and j["piezas"] == ["brazo", "brazo_giro"]
    face_x = res.report["limbs"]["brazo"]["pin_center"][0]
    assert abs(abs(j["center"][0] - face_x) - 6.0) < 1e-3 and abs(j["axis"][0]) > 0.999   # el giro corta a 6 mm de la cara, sobre su normal


def test_the_stack_validates_clean_and_the_swivel_spins_free(stack):
    res, p, limbs = stack
    v = P.validate(res, p, limbs)
    assert v["ok"], v["problems"]
    assert v["articulaciones"]["brazo_giro"]["recorrido_mm3"] <= 1e-4 and v["articulaciones"]["brazo_giro"]["retencion_libre"] == []


def test_the_stack_pieces_are_the_ones_jointstack_builds_and_pose_keeps_the_chain(stack):
    res, p, limbs = stack
    posed = P.posed_pieces(res, 0.0)
    assert {"brazo_izq", "brazo_giro_izq", "brazo_der", "brazo_giro_der"} <= set(posed)
    jb = res.joints["brazo_giro"]                                                            # lo que armó `JointStack.build`: la pieza del tipo interno
    assert abs(float(jb.proximal.volume()) - float(res.pieces["brazo_izq"].volume())) < 1e-3
    assert abs(float(jb.distal.volume()) - float(res.pieces["brazo_giro_izq"].volume())) < 1e-3


def test_a_joint_between_the_face_and_the_stack_swivel_is_refused_with_a_reason():
    near = JointSpec(name="giro_cerca", limb="brazo", kind="biceps", type="swivel", prox_name="brazo", dist_name="brazo_medio",
                     plane=Plane.from_normal((17.2, 0.0, 60.0), (1, 0, 0), "art"), axis_center=(17.2, 0.0, 60.0))
    with pytest.raises(ValueError, match="queda entre"):
        _stack_build(extra_joints=[near], offset=8.0)


# --- pasador suelto: vista en pose y figuras asimétricas ---------------------------------------------------------------------------------
def test_the_loose_pin_shows_in_the_posed_view_where_it_sits_in_the_torso(arm):
    res, p, limbs = arm
    for angle in (0.0, 60.0):
        posed = P.posed_pieces(res, angle)
        for side in ("izq", "der"):
            pin = posed[f"pasador_brazo_{side}"]
            assert abs(pin.volume() - res.pieces[f"pasador_brazo_{side}"].volume()) < TOL           # no gira con el miembro
            assert float(S.intersection(pin, posed[f"brazo_{side}"]).volume()) < TOL
            assert float(S.intersection(pin, res.pieces["torso"]).volume()) < TOL


@pytest.fixture(scope="module")
def asym_loose():
    """Brazo izquierdo de hongo y brazo derecho con pasador suelto: cada lado se corta y se arma con lo suyo."""
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0, allow_loose_pieces=True)
    right = [dataclasses.replace(l.mirrored(), mechanism="disc_pin") if l.name == "brazo" else l.mirrored() for l in proj.limbs]
    return P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry, limbs_right=right), p, proj.limbs


def test_asymmetric_figure_takes_the_loose_pin_from_the_side_that_has_it(asym_loose):
    res, p, limbs = asym_loose
    assert res.right is not None and "pasador_brazo_der" in res.pieces and "pasador_brazo_izq" not in res.pieces
    torso = res.pieces["torso"]
    pin = res.pieces["pasador_brazo_der"]
    assert np.asarray(pin.bounding_box(), float).reshape(2, 3)[:, 0].max() < 0       # queda del lado −X
    assert float(S.intersection(pin, torso).volume()) < TOL and float(S.intersection(pin, res.pieces["brazo_der"]).volume()) < TOL


def test_asymmetric_figure_validates_and_its_posed_view_uses_the_right_side_build(asym_loose):
    res, p, limbs = asym_loose
    v = P.validate(res, p, limbs)
    assert v["ok"], v["problems"]
    posed = P.posed_pieces(res, 30.0)
    assert "pasador_brazo_der" in posed and "pasador_brazo_izq" not in posed
    assert abs(posed["pasador_brazo_der"].volume() - res.pieces["pasador_brazo_der"].volume()) < TOL
