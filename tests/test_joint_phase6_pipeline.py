"""Fase 6 en `pipeline.build`: la bisagra con pasador suelto (`pin_hinge`, sola y en el doble pivote) y la «pila» de rótula + giro."""
import dataclasses

import numpy as np
import pytest

from afm import joint_types as JT
from afm.joint_types import fields as JF
from afm import pipeline as P
from afm import solids as S
from afm.joints import JointSpec
from afm.params import HingeSpec, Params
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll

TOL = 1e-4


ELBOW = dict(name="codo", limb="brazo", kind="elbow", plane=Plane.from_normal((0, 0, 59.0), (0, 0, 1), "art"), axis_center=(18.5, 0.0, 62.0),
             hinge=HingeSpec(pin_d=2.0, pin_len=0.6, tongue_t=2.0, end_r=3.0))


def _build_elbow(joint, loose=True):
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0, allow_loose_pieces=loose)
    return P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry, joints=[joint]), p, proj.limbs


@pytest.fixture(scope="module")
def pin_elbow():
    j = JointSpec(type="pin_hinge", **ELBOW)
    return _build_elbow(j) + (j,)


@pytest.fixture(scope="module")
def double_pin_elbow():
    j = JointSpec(type="double_hinge", type_params={"spacing": 9.0, "loose_pins": True}, **ELBOW)
    return _build_elbow(j) + (j,)


def test_pin_hinge_is_refused_until_loose_pieces_are_allowed():
    with pytest.raises(ValueError, match="allow_loose_pieces"):
        _build_elbow(JointSpec(type="pin_hinge", **ELBOW), loose=False)


def test_elbow_with_a_loose_axis_has_one_axis_per_side_that_touches_neither_part(pin_elbow):
    (res, p, limbs, j) = pin_elbow
    assert {"eje_codo_izq", "eje_codo_der"} <= set(res.pieces)
    a, b = res.pieces["eje_codo_izq"], res.pieces["eje_codo_der"]
    assert abs(a.volume() - b.volume()) < TOL and a.volume() > 10                      # el derecho es el espejo del izquierdo
    for side in ("izq", "der"):
        pin = res.pieces[f"eje_codo_{side}"]
        for part in ("brazo", "antebrazo", "torso"):
            assert float(S.intersection(pin, res.pieces[part if part == "torso" else f"{part}_{side}"]).volume()) < TOL
    assert res.report["joints"]["codo"]["tipo"] == "pin_hinge" and res.report["joints"]["codo"]["eje"]["fit_mm"] == 0.1


def test_elbow_with_a_loose_axis_validates_and_warns_that_it_is_loose(pin_elbow):
    (res, p, limbs, j) = pin_elbow
    v = P.validate(res, p, limbs, joints=[j])
    assert v["ok"], v["problems"]
    assert any("eje suelto" in x for x in v["avisos"])


def test_double_elbow_with_loose_pins_gives_four_axes_and_the_links_axis_follows_the_link(double_pin_elbow):
    (res, p, limbs, j) = double_pin_elbow
    assert {"eje_codo_a_izq", "eje_codo_b_izq", "eje_codo_a_der", "eje_codo_b_der"} <= set(res.pieces)
    v = P.validate(res, p, limbs, joints=[j])
    assert v["ok"], v["problems"]
    flex = {x.name: 40.0 for x in res.joint_specs}
    still = P.posed_pieces(res, 0.0, {k: 0.0 for k in flex})
    bent = P.posed_pieces(res, 0.0, flex)
    c = lambda m: np.asarray(m.bounding_box(), float).reshape(2, 3).mean(axis=0)
    assert np.linalg.norm(c(bent["eje_codo_a_izq"]) - c(still["eje_codo_a_izq"])) < 1e-6          # el primero es solidario con el brazo: no se mueve
    assert np.linalg.norm(c(bent["eje_codo_b_izq"]) - c(still["eje_codo_b_izq"])) > 1.0            # el segundo viaja con el eslabón
    assert float(S.intersection(bent["eje_codo_b_izq"], bent["eslabon_codo_izq"]).volume()) < TOL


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
