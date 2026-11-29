"""Camino B, etapa 2: el pie estándar en el pipeline (`build(..., foot=EndSpec(kind="pie"))`), la misma mecánica que la mano."""
import dataclasses

import numpy as np
import pytest

from afm import pipeline as P, solids as S
from afm.hand import EndSpec, extract_standard_hand, hand_meta, save_standard_hand
from afm.joints import JointSpec
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll

ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]        # plano horizontal del tobillo izquierdo (+X) del muñeco


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    proj = demo_project()
    body = S.to_manifold(make_doll())
    foot, sp = extract_standard_hand(body.trim_by_plane((1, 0, 0), 0.0), ANKLE)
    path = str(tmp_path_factory.mktemp("pie") / "pie.stl")
    save_standard_hand(path, foot, hand_meta(sp, height_mm=129.0, source="muneco"))
    return proj, body, dataclasses.replace(proj.params, decimate=0), path


@pytest.fixture(scope="module")
def swivel(setup):
    proj, body, p, path = setup
    res = P.build(body, proj.limbs, p, proj.symmetry, foot=EndSpec(path, tuple(ANKLE), join="giro", kind="pie"))
    return res, P.validate(res, p, proj.limbs), setup


def test_swivel_foot_is_a_separate_piece_on_both_sides(swivel):
    res, _val, _ = swivel
    assert res.foot is not None and res.foot["limb"] == "pierna" and res.hand is None
    assert set(res.ends) == {"pie"}
    assert res.pieces["pie_izq"].volume() > 100
    assert res.pieces["pie_der"].volume() == pytest.approx(res.pieces["pie_izq"].volume())
    assert res.report["pie"]["pieza"] == "pie" and res.report["pie"]["union"] == "giro"
    assert "hand" not in res.report
    assert P._limb_piece_names(res, "pierna") == ["pierna", "pie"]


def test_swivel_foot_validates_free_and_captive(swivel):
    _res, val, _ = swivel
    assert val["problems"] == []
    assert val["pie"]["giro_libre"] and val["pie"]["cautiva"]
    assert val["mano"] == {}
    assert any(a.startswith("pie: ") for a in val["avisos"])             # el pie se midió a otra altura de figura


def test_swivel_foot_travels_in_posed_pieces(swivel):
    res, _val, (proj, *_rest) = swivel
    posed = P.posed_pieces(res, 90.0)
    assert "pie_izq" in posed and "pie_der" in posed


def test_welded_foot_adds_no_piece_and_stays_in_the_leg(setup):
    proj, body, p, path = setup
    plain = P.build(body, proj.limbs, p, proj.symmetry)
    res = P.build(body, proj.limbs, p, proj.symmetry, foot=EndSpec(path, tuple(ANKLE), join="solape", kind="pie"))
    assert "pie_izq" not in res.pieces and res.foot is None
    assert res.report["pie"]["union"] == "solape" and res.report["pie"]["cobertura"] == pytest.approx(1.0, abs=0.02)
    assert res.pieces["pierna_izq"].volume() == pytest.approx(plain.pieces["pierna_izq"].volume(), rel=0.2)


def test_a_figure_without_foot_is_unchanged(setup):
    proj, body, p, _ = setup
    res = P.build(body, proj.limbs, p, proj.symmetry)
    assert res.ends == {} and res.hand is None and res.foot is None and "pie" not in res.report


def test_rejects_a_hand_kind_or_missing_points(setup):
    proj, body, p, path = setup
    with pytest.raises(ValueError, match="extremidad «pie»"):
        P.build(body, proj.limbs, p, proj.symmetry, foot=EndSpec(path, tuple(ANKLE), kind="mano"))
    with pytest.raises(ValueError, match="plano del tobillo"):
        P.build(body, proj.limbs, p, proj.symmetry, foot=EndSpec(path, (), kind="pie"))


def test_rejects_a_foot_next_to_an_ankle_joint_called_pie(setup):
    proj, body, p, path = setup
    ankle = JointSpec(name="tobillo", limb="pierna", kind="tobillo", type="swivel",
                      plane=Plane.from_normal((0, 0, 6.0), (0, 0, 1), "tobillo"), axis_center=(9.0, 0.0, 6.0),
                      prox_name="canilla", dist_name="pie")
    with pytest.raises(ValueError, match="se llaman igual"):
        P.build(body, proj.limbs, p, proj.symmetry, joints=[ankle], foot=EndSpec(path, tuple(ANKLE), kind="pie"))


def test_swivel_foot_leg_prints_without_non_manifold_edges(swivel):
    """El `simplify` de `to_printable_trimesh` dejaba 1 arista de 4 caras en la pierna con el pie en `giro`."""
    res, _val, _ = swivel
    for nm in ("pierna_izq", "pierna_der", "pie_izq", "pie_der"):
        tm = S.to_printable_trimesh(res.pieces[nm])
        assert S._bad_edges(tm) == 0 and tm.is_watertight, nm
