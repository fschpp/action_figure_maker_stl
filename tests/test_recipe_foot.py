"""Receta con pie de catálogo (lugar «pie»), `catalogo agregar --tobillo`, certificación y contrato de talles del tobillo."""
import pytest

from afm import interface as I
from afm import pipeline as P
from afm import solids as S
from afm.catalog import Catalog
from afm.extract import extract_all
from afm.project import demo_project
from afm.recipe import Recipe, RecipeError, assemble, foot_spec
from afm.testfigure import make_doll

WRIST = [(22.0, 0.0, 50.0), (14.0, 0.0, 50.0), (18.0, 4.0, 50.0)]
ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]


@pytest.fixture(scope="module")
def cat(tmp_path_factory):
    root = tmp_path_factory.mktemp("lineafoot") / "linea"
    c = Catalog.create(str(root), "test-100", 100.0, 0.4)
    r = extract_all(S.to_manifold(make_doll()), demo_project(), "muneco", wrist_points=WRIST, ankle_points=ANKLE, figure="doll")
    for e in r.pieces:
        c.add_piece(e.mesh, e.meta)
    return c


def _recipe(cat, **kw):
    refs = {m.tipo: m.ref for m in (cat.meta(x) for x in ("torso-muneco-01", "brazo-muneco-01", "pierna-muneco-01", "mano-muneco-01", "pie-muneco-01"))}
    lug = {"torso": refs["torso"], "brazo": refs["brazo"], "pierna": refs["pierna"], "mano": refs["mano"], "pie": refs["pie"]}
    return Recipe("t", cat.name, lugares={**lug, **kw.pop("lugares", {})}, **kw)


def test_the_catalog_has_the_foot_and_the_ankle_port(cat):
    assert cat.meta("pie-muneco-01").tipo == "pie" and "tobillo" in cat.meta("pierna-muneco-01").puertos
    assert cat.verify().ok


def test_recipe_with_foot_round_trips_and_validates(cat):
    r = _recipe(cat, ajustes={"pie": {"yaw": 10, "union": "giro"}})
    assert r.problems() == [] and r.parts_keys()["pie"] == "pie"
    assert Recipe.from_dict(r.to_dict()).to_dict() == r.to_dict()
    es = foot_spec(r)
    assert es.kind == "pie" and es.join == "giro" and es.yaw == 10.0
    assert foot_spec(_recipe(cat)) is None                                  # sin «ajustes.pie» no hay EndSpec: va por defecto


@pytest.mark.parametrize("ajuste,texto", [({"union": "pegada"}, "union"), ({"giros": 1}, "ajuste de pie desconocido")])
def test_recipe_foot_adjust_problems(cat, ajuste, texto):
    assert any(texto in p for p in _recipe(cat, ajustes={"pie": ajuste}).problems())


def test_assemble_a_recipe_with_a_catalog_foot(cat):
    a = assemble(_recipe(cat), cat.root)
    assert a.res.report["pie"]["miembro"] == "pierna"
    v = P.validate(a.res, a.params, a.limbs, joints=a.joints)
    assert v["ok"], v["problems"]
    assert a.res.pieces["pierna_izq"].volume() > 0


def test_assemble_with_a_swivel_foot_makes_it_a_separate_piece(cat):
    a = assemble(_recipe(cat, ajustes={"pie": {"union": "giro"}}), cat.root)
    assert {"pie_izq", "pie_der"} <= set(a.res.pieces) and a.res.report["pie"]["union"] == "giro"


def test_recipe_without_foot_still_builds_and_says_so(cat):
    a = assemble(_recipe(cat, lugares={"pie": None}), cat.root)
    assert "pie" not in a.res.report
    assert any("sin pie" in n for n in a.res.report["piezas"]["pierna"]["avisos"])


def test_contract_has_an_ankle_size_class_without_lateral_position(cat):
    assert "tobillo" in I.HARD_CLASSES and "tobillo" not in I.LATERAL_CLASSES
    prop = I.propose(cat)
    assert "tobillo" in prop.contract.clases
    assert prop.contract.clases["tobillo"].x_mm is None and prop.contract.clases["tobillo"].talles


def test_certify_knows_the_foot(cat):
    from afm import certify as C
    assert C.CLASS_OF_TIPO["pie"] == "tobillo" and C.PLACE_OF_TIPO["pie"] == "pie"
    assert C.host_tipos_of("pie") == ("pierna", "pantorrilla")
