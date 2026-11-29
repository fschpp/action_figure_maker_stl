"""Camino A del pie (`docs/PLAN_pie_tobillo.md`): el tobillo es un `swivel` en el lugar `tobillo`, en cadena con la rodilla."""
import dataclasses

import numpy as np
import pytest

from afm import pipeline as P, solids as S
from afm.joints import JointSpec
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll


@pytest.fixture(scope="module")
def ankle_build():
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    knee = JointSpec(name="rodilla", limb="pierna", kind="knee", plane=Plane.from_normal((0, 0, 20.0), (0, 0, 1), "art"),
                     axis_center=(9.0, 0.0, 23.4), prox_name="muslo", dist_name="canilla")
    ankle = JointSpec(name="tobillo", limb="pierna", kind="tobillo", type="swivel",
                      plane=Plane.from_normal((0, 0, 6.0), (0, 0, 1), "tobillo"), axis_center=(9.0, 0.0, 6.0),
                      prox_name="canilla", dist_name="pie")
    joints = [ankle, knee]                                  # desordenadas a propósito
    res = P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry, joints=joints)
    return res, p, proj, joints


def test_knee_and_ankle_make_three_leg_pieces_from_the_hip_to_the_foot(ankle_build):
    res, *_ = ankle_build
    assert list(res.report["joints"]) == ["rodilla", "tobillo"]
    assert P._limb_piece_names(res, "pierna") == ["muslo", "canilla", "pie"]
    assert all(res.pieces[f"{n}_izq"].volume() > 100 for n in ("muslo", "canilla", "pie"))


def test_ankle_swivel_validates_free_and_with_wall(ankle_build):
    res, p, proj, joints = ankle_build
    v = P.validate(res, p, proj.limbs, joints=joints)
    assert v["problems"] == [], v["problems"]
    rec = v["articulaciones"]["tobillo"]
    assert rec["recorrido_mm3"] <= 1e-3 and rec["retencion_libre"] == [] and rec["pared_mm"] >= p.min_wall


def test_ankle_chain_flat_print_keeps_the_foot_piece(ankle_build):
    res, p, *_ = ankle_build
    pieces, _info = P.flat_for_print(res, 1.0, p)
    assert {"muslo_izq", "canilla_izq", "pie_izq"} <= set(pieces)
