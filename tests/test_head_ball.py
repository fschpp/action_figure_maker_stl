"""Cabeza con rótula en el cuello (Fase 7): se inclina 20° y gira sobre el cuello, en UNA pieza, sin línea de unión."""
import dataclasses

import numpy as np
import pytest

from afm import joint_types as JT
from afm import pipeline as P
from afm import solids as S
from afm.head import HEAD_NAME, HeadSpec
from afm.joint_types.resolve import class_ball, class_pin, class_type_id
from afm.params import Params
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll

TOL = 1e-4


def _neck(z):
    return HeadSpec(Plane.from_points((-5, -5, z), (5, -5, z), (0, 5, z), "cabeza cuerpo"))


def _params(**ball):
    p = dataclasses.replace(demo_project().params, decimate=0)
    return dataclasses.replace(p, joints={"cuello": {"type": "ball", "params": ball}})


@pytest.fixture(scope="module")
def body():
    return S.to_manifold(make_doll())


@pytest.fixture(scope="module")
def built(body):
    p = _params()
    res = P.build(body, [], p, head=_neck(76.0))
    return res, p


def test_neck_defaults_to_the_mushroom_and_a_line_profile_can_swap_it_for_a_ball():
    assert class_type_id("cuello", Params()) == "mushroom" and class_pin("cuello", Params()).head_d == Params().neck_pin.head_d
    p = Params(joints={"cuello": {"type": "ball", "params": {"half_angle": 25.0}}})
    assert class_type_id("cuello", p) == "ball" and class_ball("cuello", p).half_angle == 25.0
    d = class_ball("cuello", Params())
    assert (d.half_angle, d.twist, d.relief_step) == (20.0, 0.0, 10.0)               # 20° hacia cada lado; el relieve talla el collar
    assert class_pin("cuello", p).head_d == pytest.approx(class_ball("cuello", p).ball_d)    # el contrato de interfaz mide la bola


def test_neck_offers_the_mushroom_and_the_ball_but_not_the_click():
    ids = {o.type_id for o in JT.offer(Params(), "cuello")}
    assert ids == {"mushroom", "ball"}
    with pytest.raises(ValueError, match="desconocido"):
        class_type_id("cuello", Params(joints={"cuello": {"type": "detent"}}))


def test_head_with_a_ball_neck_is_one_piece_with_a_cone_motion_and_validates(built):
    res, p = built
    assert {HEAD_NAME, "torso"} <= set(res.pieces) and not [n for n in res.pieces if n.startswith("cabeza_")]    # una sola pieza: sin junta
    assert isinstance(res.motion[HEAD_NAME], JT.ConeMotion) and res.motion[HEAD_NAME].half_angle == 20.0
    h = res.report["head"]
    assert h["mecanismo"] == "rotula" and h["rotula"]["lip_margin_mm"] > 0.4 and h["rotula"]["boca_margen_mm"] > 0
    v = P.validate(res, p, [])
    assert v["ok"], v["problems"]
    assert len(S.to_trimesh(res.pieces[HEAD_NAME]).split(only_watertight=False)) == 1


def test_the_relief_carves_the_collar_so_the_head_can_tilt_without_hitting_the_torso(body, built):
    res, _p = built
    mo, torso = res.motion[HEAD_NAME], res.pieces["torso"]
    worst, n = JT.motion_interference(mo, torso, 5.0)
    assert n > 30 and worst < TOL                                                    # 20° hacia cualquier lado, libre
    bare = P.build(body, [], _params(relief_step=0.0), head=_neck(76.0))            # sin relieve la cabeza choca con el cuerpo
    assert JT.motion_interference(bare.motion[HEAD_NAME], bare.pieces["torso"], 5.0)[0] > 1.0
    v = P.validate(bare, _params(relief_step=0.0), [])
    assert not v["ok"] and any("interfiere" in x for x in v["problems"])


def test_the_head_also_turns_freely_on_the_neck(built):
    res, _p = built
    mo = dataclasses.replace(res.motion[HEAD_NAME], twist=(-30.0, 30.0))
    assert JT.motion_interference(mo, res.pieces["torso"], 10.0)[0] < TOL            # inclinada y girada ±30°


def test_the_default_neck_is_unchanged(body):
    p = dataclasses.replace(demo_project().params, decimate=0)
    res = P.build(body, [], p, head=_neck(80.0))
    assert isinstance(res.motion[HEAD_NAME], JT.RevoluteMotion) and "mecanismo" not in res.report["head"]
