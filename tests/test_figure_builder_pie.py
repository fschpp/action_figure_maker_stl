"""«Armar figura desde catálogo»: el lugar «pie» (lógica sin GTK)."""
import pytest

from afm import solids as S
from afm.catalog import Catalog
from afm.extract import extract_all
from afm.gui import figure_builder as FB
from afm.project import demo_project
from afm.testfigure import make_doll

WRIST = [(22.0, 0.0, 50.0), (14.0, 0.0, 50.0), (18.0, 4.0, 50.0)]
ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("linea") / "linea")
    c = Catalog.create(path, "test-100", 100.0, 0.4)
    for e in extract_all(S.to_manifold(make_doll()), demo_project(), "muneco", wrist_points=WRIST, ankle_points=ANKLE, figure="doll").pieces:
        c.add_piece(e.mesh, e.meta)
    return path


def test_the_foot_is_a_place_that_accepts_only_feet_and_attaches_to_the_leg(root):
    assert "pie" in FB.PLACE_ORDER and FB.PLACE_LABELS["pie"]
    b = FB.FigureBuilder(root, "con-pie")
    assert [m.ref for m in b.pieces_for("pie")] == ["pie-muneco-01@1"]
    with pytest.raises(ValueError, match="pide «pie»"):
        b.set_choice("pie", "pierna-muneco-01@1")
    assert b.anchor_for("pie") is None
    b.set_choice("pierna", "pierna-muneco-01@1")
    assert b.anchor_for("pie") == "pierna-muneco-01@1"
    assert b.fit_labels("pie")["pie-muneco-01@1"] in ("ok", "aviso")


def test_a_foot_without_a_leg_is_a_problem(root):
    b = FB.FigureBuilder(root, "con-pie")
    b.set_choice("torso", "torso-muneco-01@1")
    b.set_choice("pie", "pie-muneco-01@1")
    assert any("pie se acopla a la pierna" in p for p in b.problems())
    b.set_choice("pierna", "pierna-muneco-01@1")
    assert b.problems() == []


def test_foot_adjustments_go_to_the_recipe_and_come_back(root):
    b = FB.FigureBuilder(root, "con-pie")
    b.set_choice("torso", "torso-muneco-01@1")
    b.set_choice("pierna", "pierna-muneco-01@1")
    b.set_choice("pie", "pie-muneco-01@1")
    assert "pie" not in b.recipe().ajustes and b.hand == b.foot          # por defecto no escribe nada
    b.set_foot(yaw=15.0, union="giro")
    assert b.hand["union"] == "solape"                                   # la mano no se toca
    r = b.recipe()
    assert r.ajustes["pie"] == {"yaw": 15.0, "union": "giro"} and r.problems() == []
    with pytest.raises(ValueError, match="unión del pie"):
        b.set_foot(union="pegada")
    with pytest.raises(ValueError, match="solape del pie"):
        b.set_foot(solape=9.0)
    assert b.foot == {"yaw": 15.0, "union": "giro", "solape": b.foot["solape"]}       # un valor malo no cambia nada
    b2 = FB.FigureBuilder(root, "otra")
    assert b2.load_recipe(b.save_recipe()) == []
    assert b2.foot["union"] == "giro" and b2.foot["yaw"] == 15.0 and b2.choices["pie"] == "pie-muneco-01@1"
