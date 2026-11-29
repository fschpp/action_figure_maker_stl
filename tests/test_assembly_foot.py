"""Pie de catálogo (camino B, etapa 4): la pieza `pie` va en el puerto `tobillo` de una pierna de catálogo, como la mano en la muñeca."""
import pytest

from afm import solids as S
from afm.assembly import PartChoice
from afm.extract import extract_all
from afm.hand import EndSpec
from afm.pipeline import build, validate
from afm.project import demo_project
from afm.testfigure import make_doll

ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]      # plano horizontal del tobillo izquierdo (+X) del muñeco


@pytest.fixture(scope="module")
def doll():
    return S.to_manifold(make_doll())


@pytest.fixture(scope="module")
def project():
    return demo_project()


@pytest.fixture(scope="module")
def direct(doll, project):
    return build(doll, project.limbs, project.params, head=project.head)


@pytest.fixture(scope="module")
def pieces(doll, project):
    r = extract_all(doll, project, "muneco", ankle_points=ANKLE, figure="doll")
    return {e.meta.tipo: e for e in r.pieces}


def _choice(e):
    return PartChoice(e.meta, e.mesh)


def _vol(res, name):
    return float(res.pieces[name].volume())


def test_extract_gives_leg_without_foot_and_a_standard_foot(pieces):
    assert {"pierna", "pie"} <= set(pieces)
    assert pieces["pierna"].meta.puertos["tobillo"].rol == "toma"
    assert pieces["pie"].meta.puertos["tobillo"].rol == "enchufe"
    assert pieces["pie"].meta.problems() == [] and pieces["pierna"].meta.problems() == []


def test_extract_without_ankle_points_has_no_foot(doll, project):
    r = extract_all(doll, project, "muneco", figure="doll")
    assert "pie" not in {e.meta.tipo for e in r.pieces}
    assert not any("tobillo" in e.meta.puertos for e in r.pieces)


def test_catalog_foot_on_catalog_leg_rebuilds_the_original_leg(doll, project, pieces, direct):
    res = build(doll, project.limbs, project.params, head=project.head,
                parts={"pierna": _choice(pieces["pierna"]), "pie": _choice(pieces["pie"])})
    assert res.report["pie"]["miembro"] == "pierna" and res.report["pie"]["cobertura"] == pytest.approx(1.0, abs=1e-3)
    assert _vol(res, "pierna_izq") == pytest.approx(_vol(direct, "pierna_izq"), rel=0.03)
    assert "pierna_der" in res.pieces
    val = validate(res, project.params, project.limbs)
    assert val["ok"], val["problems"]


def test_leg_without_foot_is_reported(doll, project, pieces):
    res = build(doll, project.limbs, project.params, head=project.head, parts={"pierna": _choice(pieces["pierna"])})
    assert "pie" not in res.report
    assert any("sin pie" in a for a in res.report["piezas"]["pierna"]["avisos"])


def test_catalog_foot_must_be_a_foot(doll, project, pieces):
    with pytest.raises(ValueError, match="pie"):
        build(doll, project.limbs, project.params, head=project.head,
              parts={"pierna": _choice(pieces["pierna"]), "pie": _choice(pieces["pierna"])})


def test_catalog_foot_needs_ankle_points_if_the_leg_is_the_models(doll, project, pieces):
    with pytest.raises(ValueError, match="plano del tobillo"):
        build(doll, project.limbs, project.params, head=project.head, parts={"pie": _choice(pieces["pie"])})


def test_catalog_foot_swivel_is_a_separate_piece_with_its_pocket(doll, project, pieces):
    res = build(doll, project.limbs, project.params, head=project.head, foot=EndSpec(path="", join="giro", kind="pie"),
                parts={"pierna": _choice(pieces["pierna"]), "pie": _choice(pieces["pie"])})
    assert {"pie_izq", "pie_der"} <= set(res.pieces) and res.report["pie"]["union"] == "giro"
    leg, foot = res.pieces["pierna_izq"], res.pieces["pie_izq"]
    assert (leg ^ foot).volume() < 1e-6
    assert leg.min_gap(foot, 5.0) == pytest.approx(project.params.clearance, abs=0.1)
