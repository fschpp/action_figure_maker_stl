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
    base = os.path.abspath(os.path.join(os.sep, "home"))
    casa = os.path.join(base, "ana")
    monkeypatch.setenv("HOME", casa)
    monkeypatch.setenv("USERPROFILE", casa)                             # lo que mira `expanduser` en Windows
    assert CP.short_path(os.path.join(casa, "x", "data")) == os.path.join("~", "x", "data")
    assert CP.short_path(casa) == "~"
    otro = os.path.join(base, "anabel", "x")                            # otro usuario con el mismo prefijo
    assert CP.short_path(otro) == otro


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


def test_line_name_lee_linea_json_y_si_no_el_nombre_de_la_carpeta(datos):
    a = make_catalog(datos, "carpeta-a")
    (datos / "afm" / "catalogos" / "carpeta-a" / "linea.json").write_text(json.dumps({"nombre": "proceres-100"}), encoding="utf-8")
    sin = datos / "afm" / "catalogos" / "sin-json"
    sin.mkdir()
    assert CP.line_name(a) == "proceres-100"
    assert CP.line_name(str(sin)) == "sin-json"


def test_catalog_choices_une_instalados_recordados_y_abierto_sin_repetir(datos, tmp_path):
    a = make_catalog(datos, "proceres-100")
    b = make_catalog(datos, "heroes-130")
    afuera = tmp_path / "mio"
    afuera.mkdir()
    (afuera / "linea.json").write_text(json.dumps({"nombre": "armas-90"}), encoding="utf-8")
    sin_linea = tmp_path / "no-es-catalogo"
    sin_linea.mkdir()
    out = CP.catalog_choices(open_root=a, recorded=[str(afuera), b, str(sin_linea), "/no/existe"])
    assert out == [("armas-90", str(afuera)), ("heroes-130", b), ("proceres-100", a)]       # ordenados por nombre, sin duplicados ni basura


def test_catalog_choices_vacio_si_no_hay_nada(datos):
    assert CP.catalog_choices() == []


def test_catalog_choices_distingue_dos_catalogos_con_el_mismo_nombre(datos, tmp_path):
    a = make_catalog(datos, "x1")
    otro = tmp_path / "copia"
    otro.mkdir()
    (otro / "linea.json").write_text(json.dumps({"nombre": "x1"}), encoding="utf-8")
    out = CP.catalog_choices(recorded=[str(otro)])
    assert len(out) == 2 and len({n for n, _ in out}) == 2 and all(n.startswith("x1 — ") for n, _ in out)
    assert {r for _, r in out} == {a, str(otro)}
