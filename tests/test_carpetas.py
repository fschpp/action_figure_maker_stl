"""Dónde viven los catálogos instalados y cómo se le muestra a la persona (`gui/carpetas.py`, sin GTK)."""
import json
import os

import pytest

from afm.gui import carpetas as CP


@pytest.fixture
def datos(tmp_path, monkeypatch):
    """`XDG_DATA_HOME` como en un Flatpak: una ruta propia de la app, lejos de `~/.local/share`."""
    base = tmp_path / ".var" / "app" / "io.github.fschpp.ActionFigureMaker" / "data"
    monkeypatch.setenv("XDG_DATA_HOME", str(base))
    monkeypatch.delenv("AFM_CATALOGO", raising=False)
    return base


def make_catalog(base, name, with_line=True):
    d = base / "afm" / "catalogos" / name
    d.mkdir(parents=True)
    if with_line:
        (d / "linea.json").write_text(json.dumps({"nombre": name}), encoding="utf-8")
    return str(d)


def test_catalogs_dir_sigue_xdg_data_home(datos):
    assert CP.catalogs_dir() == str(datos / "afm" / "catalogos")


def test_catalogs_dir_ignora_afm_catalogo(datos, monkeypatch):
    monkeypatch.setenv("AFM_CATALOGO", "/otro/lado")
    assert CP.catalogs_dir() == str(datos / "afm" / "catalogos")


def test_installed_catalogs_vacio_si_no_existe_la_carpeta(datos):
    assert CP.installed_catalogs() == []


def test_installed_catalogs_lista_solo_los_que_tienen_linea_json(datos):
    a = make_catalog(datos, "proceres-100")
    make_catalog(datos, "basura", with_line=False)
    b = make_catalog(datos, "heroes-130")
    assert CP.installed_catalogs() == sorted([a, b])


def test_short_path_abrevia_la_casa(monkeypatch):
    monkeypatch.setenv("HOME", "/home/ana")
    assert CP.short_path("/home/ana/.var/app/x/data") == "~/.var/app/x/data"
    assert CP.short_path("/home/ana") == "~"
    assert CP.short_path("/home/anabel/x") == "/home/anabel/x"          # otro usuario con el mismo prefijo
    assert CP.short_path("/tmp/x") == "/tmp/x"


def test_ensure_dir_crea_y_es_idempotente(tmp_path):
    p = str(tmp_path / "a" / "b")
    assert CP.ensure_dir(p) and os.path.isdir(p) and CP.ensure_dir(p)


def test_ensure_dir_devuelve_false_si_no_puede(tmp_path):
    f = tmp_path / "archivo"
    f.write_text("x")
    assert CP.ensure_dir(str(f / "sub")) is False


def test_in_flatpak_por_variable(monkeypatch):
    monkeypatch.setenv("FLATPAK_ID", "io.github.fschpp.ActionFigureMaker")
    assert CP.in_flatpak() is True
