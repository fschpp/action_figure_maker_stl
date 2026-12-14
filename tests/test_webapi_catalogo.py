"""`EngineSession.add_catalog / catalog_info / armar` (fase F de la web): el catálogo viaja como {ruta relativa: bytes}, sin rutas del usuario."""
import json
import os

import pytest

from afm.webapi import MAX_CATALOG_BYTES, EngineSession

ROOT = os.path.join(os.path.dirname(__file__), "..", "catalogo", "ejemplo")


def _files(prefix: str = "") -> dict:
    out = {}
    for r, _d, fs in os.walk(ROOT):
        for fn in fs:
            full = os.path.join(r, fn)
            with open(full, "rb") as f:
                out[prefix + os.path.relpath(full, ROOT).replace(os.sep, "/")] = f.read()
    return out


def test_catalog_info_empty_without_files():
    info = EngineSession().catalog_info()
    assert info["linea"] is None and info["recetas"] == [] and info["archivos"] == 0


@pytest.mark.parametrize("prefix", ["", "ejemplo/", "mis catalogos/ejemplo/"])
def test_catalog_root_is_found_whatever_folder_the_person_picked(prefix):
    s = EngineSession()
    info = s.add_catalog(_files(prefix))
    assert info["linea"] == {"nombre": "ejemplo-100", "altura_mm": 100.0}
    assert [r["personaje"] for r in info["recetas"]] == ["muneco"] and info["recetas"][0]["receta"]["linea"] == "ejemplo-100"
    assert info["archivos"] == len(_files()) and info["bytes"] > 0 and info["paleta"] is False


def test_catalog_can_arrive_in_batches():
    s = EngineSession()
    todo = _files()
    items = list(todo.items())
    s.add_catalog(dict(items[:4]))
    info = s.add_catalog(dict(items[4:]))
    assert info["archivos"] == len(todo) and info["linea"]["nombre"] == "ejemplo-100"


@pytest.mark.parametrize("bad", ["../x.stl", "piezas/../../x", "..", ""])
def test_catalog_rejects_paths_that_climb_out(bad):
    with pytest.raises(ValueError, match="no válida"):
        EngineSession().add_catalog({bad: b"x"})


def test_catalog_size_limit(monkeypatch):
    monkeypatch.setattr("afm.webapi.MAX_CATALOG_BYTES", 10)
    with pytest.raises(ValueError, match="el catálogo pesa más de"):
        EngineSession().add_catalog({"linea.json": b"x" * 11})
    assert MAX_CATALOG_BYTES >= 100 * 1024 * 1024


def test_armar_without_catalog_says_what_is_missing():
    with pytest.raises(RuntimeError, match="add_catalog"):
        EngineSession().armar("{}")


def test_armar_builds_the_example_figure_from_the_copied_catalog():
    s = EngineSession()
    info = s.add_catalog(_files("ejemplo/"))
    msgs = []
    r = s.armar(info["recetas"][0]["receta"], progress_cb=msgs.append)
    assert r["informe"]["validacion"]["ok"] is True
    assert any(a.endswith(".stl") for a in r["archivos"]) and "Comprimiendo el ZIP…" in msgs
    assert isinstance(r["zip"], bytes) and r["avisos"] == []
    json.dumps(r["informe"])              # serializable: la página lo recibe como JSON


def test_armar_with_a_piece_missing_names_it():
    s = EngineSession()
    info = s.add_catalog(_files("ejemplo/"))
    receta = info["recetas"][0]["receta"]
    receta["lugares"]["cabeza"] = "no-existe@1"
    with pytest.raises(ValueError, match="no-existe@1"):
        s.armar(receta)


def test_catalog_info_lists_the_palette_roles():
    s = EngineSession()
    files = _files("ejemplo/")
    files["ejemplo/paleta.json"] = json.dumps({"formato": "afm-paleta-1", "roles": [
        {"id": "piel", "nombre": "piel", "hex": "#EABF97"}, {"id": "rojo", "hex": "#E01B24"}, {"id": "roto"}]}).encode()
    info = s.add_catalog(files)
    assert info["paleta"] is True
    assert info["roles"] == [{"id": "piel", "nombre": "piel", "hex": "#EABF97"}, {"id": "rojo", "nombre": "rojo", "hex": "#E01B24"}]
    assert EngineSession().catalog_info()["roles"] == []


# ------------------------------------------------------------------ catalogar la figura cortada (CAT-2, CAT-3)
@pytest.fixture(scope="module")
def doll_bytes(tmp_path_factory):
    from afm.testfigure import make_doll

    path = str(tmp_path_factory.mktemp("doll") / "muneco.stl")
    make_doll().export(path)
    with open(path, "rb") as f:
        return f.read()


def _doll_session(doll_bytes) -> EngineSession:
    s = EngineSession()
    s.load_stl(doll_bytes)
    return s


def test_catalog_add_needs_a_catalog_and_a_stl(doll_bytes):
    from afm.project import demo_project

    with pytest.raises(RuntimeError, match="cargar un STL"):
        EngineSession().catalog_add(demo_project().to_dict(), "muneco")
    with pytest.raises(ValueError, match="abrí un catálogo"):
        _doll_session(doll_bytes).catalog_add(demo_project().to_dict(), "muneco")


def test_new_catalog_validates_the_name_and_refuses_a_second_one(doll_bytes):
    s = _doll_session(doll_bytes)
    with pytest.raises(ValueError, match="nombre de línea inválido"):
        s.new_catalog("con espacios", 100)
    info = s.new_catalog("prueba", 100)
    assert info["linea"] == {"nombre": "prueba", "altura_mm": 100.0} and info["piezas"] == []
    with pytest.raises(ValueError, match="ya hay un catálogo"):
        s.new_catalog("otra", 100)


def test_catalog_the_cut_figure_with_the_desktop_code(doll_bytes):
    from afm.project import demo_project

    s = _doll_session(doll_bytes)
    s.new_catalog("prueba", 100)
    proj = demo_project().to_dict()
    opts = s.catalog_add_options(proj, "muneco")
    assert opts["prefijo"] == "muneco" and [r["lugar"] for r in opts["lugares"]] == ["cabeza", "torso", "brazo", "pierna"]
    assert all(r["disponible"] and not r["existentes"] for r in opts["lugares"])
    res = s.catalog_add(proj, "muneco", places=["brazo", "pierna"])
    assert sorted(p["ref"] for p in res["piezas"]) == ["brazo-muneco-01@1", "pierna-muneco-01@1"]
    assert sorted(p["ref"] for p in res["catalogo"]["piezas"]) == ["brazo-muneco-01@1", "pierna-muneco-01@1"]
    again = s.catalog_add_options(proj, "muneco")
    assert {r["lugar"]: r["existentes"] for r in again["lugares"]}["brazo"] == ["brazo-muneco-01@1"]
    with pytest.raises(ValueError, match="ya están en el catálogo"):
        s.catalog_add(proj, "muneco", places=["brazo"])
    v2 = s.catalog_add(proj, "muneco", places=["brazo"], new_version=True)
    assert [p["ref"] for p in v2["piezas"]] == ["brazo-muneco-01@2"]


def test_catalogued_pieces_reach_the_page_and_survive_a_new_worker(doll_bytes):
    """Lo catalogado se entrega por `catalog_changed`/`catalog_read`; otro motor que reciba esos archivos ve las mismas piezas."""
    from afm.project import demo_project

    s = _doll_session(doll_bytes)
    s.add_catalog(_files())                              # lo que la página ya tiene
    assert s.catalog_changed() == []
    s2 = EngineSession()
    s2.load_stl(doll_bytes)
    s2.new_catalog("prueba", 100)
    s2.catalog_add(demo_project().to_dict(), "muneco", places=["cabeza"])
    changed = s2.catalog_changed()
    assert "prueba/linea.json" in changed and any(c.startswith("prueba/piezas/cabeza/cabeza-muneco-01") and c.endswith(".stl") for c in changed)
    files = {c: s2.catalog_read(c) for c in changed}
    assert s2.catalog_changed() == []
    s3 = EngineSession()
    info = s3.add_catalog(files)
    assert [p["ref"] for p in info["piezas"]] == ["cabeza-muneco-01@1"] and s3.catalog_changed() == []
    with pytest.raises(ValueError, match="no válida"):
        s2.catalog_read("../x")


def test_catalog_zip_has_the_line_and_the_pieces(doll_bytes):
    import io
    import zipfile

    from afm.project import demo_project

    s = _doll_session(doll_bytes)
    s.new_catalog("prueba", 100)
    s.catalog_add(demo_project().to_dict(), "muneco", places=["cabeza"])
    z = s.catalog_zip()
    names = zipfile.ZipFile(io.BytesIO(z["zip"])).namelist()
    assert z["nombre"] == "prueba" and "prueba/linea.json" in names and any(n.startswith("prueba/piezas/cabeza/cabeza-muneco-01") for n in names)
