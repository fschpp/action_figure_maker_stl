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
