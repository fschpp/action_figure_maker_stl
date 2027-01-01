"""Ventana «Vehículo»: el estado (sin GTK) y un recorrido con GTK 4 real (`xvfb-run -a pytest ...`; si no hay pantalla, se saltea)."""
import os
import time

import numpy as np
import pytest

from afm.gui.vehicle_state import VehicleState
from test_vehicle import AVION, car  # noqa: F401

HELICE = {16, 30, 31, 38, 54}


def test_estado_crear_y_quitar_piezas():
    st = VehicleState()
    st.load_stl(AVION, 150.0)
    assert len(st.parts) == 4
    st.selection = set(HELICE)
    name = st.add_part("helice")
    part = st.parts[-1]
    assert name == "helice_1" and part["eje"] == "y" and not st.selection
    assert part["centro"][2] == pytest.approx(30.1, abs=0.2)             # el buje, no el centro de la caja de las palas
    st.set_length(200.0)                                                 # reescalar no pierde las piezas
    assert len(st.parts) == 5 and st.parts[-1]["centro"][2] == pytest.approx(40.13, abs=0.3)
    st.remove_part(4)
    assert len(st.parts) == 4


def test_estado_json_ida_y_vuelta(car, tmp_path):  # noqa: F811
    st = VehicleState()
    st.load_stl(car, 90.0)
    st.set_axle("lip", 0.5)
    path = str(tmp_path / "v.json")
    st.save_json(path)
    other = VehicleState()
    other.load_json(path)
    assert other.axle["lip"] == 0.5 and [p["nombre"] for p in other.parts] == [p["nombre"] for p in st.parts]
    with pytest.raises(ValueError, match="armar"):
        other.export(str(tmp_path))
    other.build()
    assert len(other.export(str(tmp_path / "out"))) == 7                  # chasis, 4 ruedas, vista y el informe


def test_estado_clic_elige_la_cascara(car):  # noqa: F811
    st = VehicleState()
    st.load_stl(car, 90.0)
    shell = st.shell_at((0.0, 0.0, 500.0), (0.0, 0.0, -1.0))
    st.toggle(shell)
    assert st.selection == {shell}
    st.toggle(shell)
    assert not st.selection and st.shell_at((500.0, 500.0, 500.0), (0.0, 0.0, 1.0)) is None


def test_ventana_abre_arma_y_muestra(car):  # noqa: F811
    gi = pytest.importorskip("gi")
    try:
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib, Gtk  # noqa: F401  (importar Gtk abre la pantalla)
    except (ImportError, ValueError):
        pytest.skip("sin GTK4")
    if Gdk.Display.get_default() is None:
        pytest.skip("sin pantalla (usar xvfb-run)")
    from afm.gui.vehicle_window import VehicleWindow

    def pump(cond, timeout=40.0):
        ctx, t0 = GLib.MainContext.default(), time.monotonic()
        while not cond():
            ctx.iteration(False)
            assert time.monotonic() - t0 < timeout, "se agotó el tiempo"
            time.sleep(0.005)

    win = VehicleWindow()
    win.present()
    win.open_path(car)
    pump(lambda: not win.busy)
    assert len(win.st.parts) == 4 and win.btn_build.get_sensitive() and not win.btn_export.get_sensitive()
    win._on_build()
    pump(lambda: not win.busy)
    assert win.st.result is not None and win.chk_result.get_active() and win.btn_export.get_sensitive()
    win.destroy()
