"""`Catalog.cut_ankle` / `afm catalogo cortar-tobillo`: cortarle el pie a una pierna que ya está en el catálogo (camino B, etapa 4)."""
import pytest

from afm import solids as S
from afm.catalog import Catalog, CatalogError
from afm.cli import main
from afm.extract import extract_all
from afm.ports import coupling_transform
from afm.project import demo_project
from afm.testfigure import make_doll

ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]      # plano horizontal del tobillo izquierdo (+X) del muñeco


@pytest.fixture(scope="module")
def doll():
    return S.to_manifold(make_doll())


@pytest.fixture
def cat(tmp_path, doll):
    """Catálogo con la pierna del muñeco CON el pie pegado y un brazo (para probar el error de tipo)."""
    c = Catalog.create(str(tmp_path / "linea"), "test-100", 100.0, 0.4)
    r = extract_all(doll, demo_project(), "muneco", places=["pierna", "brazo"])
    for e in r.pieces:
        c.add_piece(e.mesh, e.meta)
    assert "tobillo" not in c.meta("pierna-muneco-01").puertos
    return c


def vol(mesh):
    return abs(float(mesh.volume))


def test_cut_ankle_gives_leg_without_foot_and_a_separate_foot(cat):
    old_meta, old_mesh = cat.load("pierna-muneco-01")
    res = cat.cut_ankle("pierna-muneco-01", ANKLE)
    assert res.kind == "pie" and (res.from_ref, res.arm.ref, res.hand.ref) == ("pierna-muneco-01@1", "pierna-muneco-01@2", "pie-muneco-01@1")
    leg_meta, leg = cat.load("pierna-muneco-01@2")
    foot_meta, foot = cat.load("pie-muneco-01")
    assert leg_meta.puertos["tobillo"].rol == "toma" and set(old_meta.puertos) <= set(leg_meta.puertos)
    assert foot_meta.tipo == "pie" and foot_meta.puertos["tobillo"].rol == "enchufe"
    assert leg_meta.estado == "borrador" and leg_meta.problems() == [] and foot_meta.problems() == []
    assert leg.is_watertight and foot.is_watertight
    assert vol(leg) + vol(foot) == pytest.approx(vol(old_mesh), rel=1e-3)
    T = coupling_transform(foot_meta.puertos["tobillo"].frame, leg_meta.puertos["tobillo"].frame)       # el acople deja el pie donde estaba
    placed = foot.copy()
    placed.apply_transform(T)
    assert placed.bounds[1][2] == pytest.approx(6.0, abs=1e-3) and placed.bounds[0][2] == pytest.approx(old_mesh.bounds[0][2], abs=1e-3)
    again_meta, _ = cat.load("pierna-muneco-01@1")
    assert again_meta.sha256 == old_meta.sha256 and "tobillo" not in again_meta.puertos          # la versión 1 queda intacta
    assert cat.verify().ok


def test_ankle_points_on_the_negative_side_are_mirrored(cat):
    res = cat.cut_ankle("pierna-muneco-01", [(-x, y, z) for x, y, z in ANKLE])
    assert any("espejaron" in w for w in res.warnings)


def test_ankle_errors_write_nothing_and_say_pie(cat):
    n = len(cat.list(all_versions=True))
    with pytest.raises(CatalogError, match="corte de tobillo es para un «pierna»"):
        cat.cut_ankle("brazo-muneco-01", ANKLE)
    with pytest.raises(CatalogError, match="tobillo de «pierna-muneco-01@1»"):
        cat.cut_ankle("pierna-muneco-01", [(60, 0, 70), (60, -2, 60), (60, 2, 60)])             # plano fuera de la pierna
    with pytest.raises(CatalogError, match="id de pie inválido"):
        cat.cut_ankle("pierna-muneco-01", ANKLE, foot_id="Pie Malo")
    assert len(cat.list(all_versions=True)) == n


def test_existing_foot_id_needs_new_version_and_a_cut_leg_cannot_be_cut_again(cat):
    cat.cut_ankle("pierna-muneco-01", ANKLE)
    with pytest.raises(CatalogError, match="el pie «pie-muneco-01» ya existe"):
        cat.cut_ankle("pierna-muneco-01@1", ANKLE)
    with pytest.raises(CatalogError, match="ya está sin pie"):
        cat.cut_ankle("pierna-muneco-01@2", ANKLE, foot_id="pie-otro-01")
    res = cat.cut_ankle("pierna-muneco-01@1", ANKLE, new_foot_version=True)
    assert res.hand.ref == "pie-muneco-01@2"


def test_wrist_cut_messages_are_unchanged(cat):
    with pytest.raises(CatalogError, match="el corte de muñeca es para un «brazo»"):
        cat.cut_wrist("pierna-muneco-01", ANKLE)


def test_cli_cortar_tobillo(cat, capsys):
    root = cat.root
    flat = [str(c) for q in ANKLE for c in q]
    assert main(["catalogo", "cortar-tobillo", root, "pierna-muneco-01", "--tobillo", *flat]) == 0
    out = capsys.readouterr().out
    assert "Pierna sin pie: pierna-muneco-01@2" in out and "Pie: pie-muneco-01@1" in out and "tobillo Ø" in out and "siguen armando igual" in out
    assert main(["catalogo", "verificar", root]) == 0
    assert main(["catalogo", "cortar-tobillo", root, "pierna-muneco-01@1", "--tobillo", *flat]) == 2          # el pie ya existe
    assert "ya existe" in capsys.readouterr().err
    assert Catalog.open(root).versions("pierna-muneco-01") == [1, 2]
