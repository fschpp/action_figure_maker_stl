"""Plugins de articulación, Fase 3 (corte 4): el tipo `swivel` en la cadena de un miembro (muslo + rodilla en el muñeco)."""
import dataclasses

import numpy as np
import pytest

from afm import pipeline as P, solids as S
from afm.joints import DEFAULT_NAMES, SWIVEL_KINDS, JointSpec, flex_range, print_flex
from afm.params import HingeSpec, Params, PinSpec
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll


def _twist_and_knee(**twist_kw):
    twist = JointSpec(name="giro_muslo", limb="pierna", kind="muslo", type="swivel",
                      plane=Plane.from_normal((0, 0, 26.0), (0, 0, 1), "giro"), axis_center=(9.0, 0.0, 26.0),
                      prox_name="muslo_alto", dist_name="muslo_bajo", **twist_kw)
    knee = JointSpec(name="rodilla", limb="pierna", kind="knee", plane=Plane.from_normal((0, 0, 14.0), (0, 0, 1), "art"),
                     axis_center=(9.0, 0.0, 17.4), prox_name="muslo_bajo", dist_name="pantorrilla")
    return twist, knee


@pytest.fixture(scope="module")
def chain_build():
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    joints = list(reversed(_twist_and_knee()))                # desordenadas a propósito
    res = P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry, joints=joints)
    return res, p, proj, joints


def test_swivel_places_have_names_no_flexion_and_flat_print_pose():
    for kind in SWIVEL_KINDS:
        j = JointSpec(name=f"x_{kind}", limb="pierna", kind=kind, type="swivel", plane=Plane.from_normal((0, 0, 1), (0, 0, 1), "p"),
                      axis_center=(0, 0, 1))
        assert j.names() == DEFAULT_NAMES[kind] and flex_range(j, Params()) == (0.0, 0.0) and print_flex(j, Params()) == 0.0
    assert JointSpec.from_dict(_twist_and_knee()[0].to_dict()).type == "swivel"


def test_a_hinge_is_not_valid_in_a_swivel_place():
    j = JointSpec(name="g", limb="pierna", kind="muslo", plane=Plane.from_normal((0, 0, 1), (0, 0, 1), "p"), axis_center=(0, 0, 1))
    from afm.joint_types.resolve import joint_type_id
    with pytest.raises(ValueError, match=r"mecanismo desconocido .hinge. \(swivel\)"):
        joint_type_id(j, Params())


def test_swivel_and_hinge_in_one_limb_build_three_pieces_in_order(chain_build):
    res, _p, _proj, _j = chain_build
    assert list(res.report["joints"]) == ["giro_muslo", "rodilla"]
    assert res.report["joints"]["giro_muslo"]["tipo"] == "swivel" and "tipo" not in res.report["joints"]["rodilla"]
    assert res.report["joints"]["giro_muslo"]["giro"]["collar_mm"] > 0
    assert P._limb_piece_names(res, "pierna") == ["muslo_alto", "muslo_bajo", "pantorrilla"]
    assert all(res.pieces[f"{n}_izq"].volume() > 100 for n in ("muslo_alto", "muslo_bajo", "pantorrilla"))
    assert np.allclose(res.joints["giro_muslo"].flex, (0.0, 0.0))


def test_chain_with_a_swivel_validates_clean_and_the_twist_is_free_and_captive(chain_build):
    res, p, proj, joints = chain_build
    v = P.validate(res, p, proj.limbs, joints=joints)
    assert v["problems"] == [], v["problems"]
    rec = v["articulaciones"]["giro_muslo"]
    assert rec["recorrido_mm3"] <= 1e-3 and rec["retencion_libre"] == [] and rec["holgura_mm"] >= 0.9 * p.clearance
    assert rec["pared_mm"] is not None and rec["pared_mm"] >= p.min_wall                  # muslo de Ø14: pared de sobra
    assert "tope_flexion_mm3" in v["articulaciones"]["rodilla"]                    # la bisagra se valida como siempre


def test_swivel_spin_does_not_move_the_standing_pose_and_the_knee_still_bends(chain_build):
    res, _p, _proj, _j = chain_build
    straight = P.posed_pieces(res, 0.0, {"giro_muslo": 0.0, "rodilla": 0.0})
    bent = P.posed_pieces(res, 0.0, {"giro_muslo": 0.0, "rodilla": 40.0})
    bb = lambda d, n: np.asarray(d[n].bounding_box(), float)
    assert np.allclose(bb(straight, "muslo_alto_izq"), bb(bent, "muslo_alto_izq")) and np.allclose(bb(straight, "muslo_bajo_izq"), bb(bent, "muslo_bajo_izq"))
    assert not np.allclose(bb(straight, "pantorrilla_izq"), bb(bent, "pantorrilla_izq"))


def test_flat_print_and_color_seeds_accept_a_chain_with_a_swivel(chain_build):
    from afm.colorreg import _axes_for_piece, seeds_for_piece
    res, p, _proj, _j = chain_build
    pieces, info = P.flat_for_print(res, 1.0, p)
    assert {"muslo_alto_izq", "muslo_bajo_izq", "pantorrilla_izq"} <= set(pieces)
    assert len(_axes_for_piece("pantorrilla_izq", res)) == 3
    assert seeds_for_piece("pantorrilla_izq", res, p)


def test_swivel_measures_come_from_type_params_and_a_bad_key_is_an_error():
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    twist, knee = _twist_and_knee(type_params={"shaft_d": 3.5})
    assert P._swivel_spec(twist, p).shaft_d == 3.5 and P._swivel_spec(twist, p).head_d == PinSpec(3.0, 3.0, 5.0, 1.2).head_d
    bad = dataclasses.replace(twist, type_params={"nope": 1})
    with pytest.raises(ValueError, match="nope"):
        P._swivel_spec(bad, p)


def test_swivel_wall_is_measured_and_a_thin_limb_is_a_problem_not_a_surprise():
    from afm.joint_types.swivel import Swivel
    site, _ = Swivel().test_site()
    ok = Swivel().build(site)
    out = {"problems": [], "avisos": []}
    rec = P._validate_swivel(ok.native, "g", site.params, out, ok.report)
    assert out["problems"] == [] and 2.5 < rec["pared_mm"] < 3.5                       # Ø12 − cámara Ø(5 + 2·holgura) → ≈ 3 mm por lado
    thin = Swivel().build(dataclasses.replace(site, child=S.Manifold.cylinder(40.0, 3.3, 3.3, 48).translate((0.0, 0.0, -40.0))))
    out = {"problems": [], "avisos": []}
    rec = P._validate_swivel(thin.native, "g", site.params, out, thin.report)
    assert rec["pared_mm"] < 2 * site.params.nozzle and any("pared" in m for m in out["problems"])
