"""Fase 6 en `pipeline.build`: el pasador suelto (`disc_pin`) en hombro y cadera, y la «pila» de rótula + giro por la cadena de la Fase 3."""
import dataclasses

import numpy as np
import pytest

from afm import joint_types as JT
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
