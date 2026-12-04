"""Cambiar la inclinación del eje del codo con la simulación abierta: la lista de planos no se rearma (perdía el foco y el
programa se cerraba) y la simulación no se corre de costado."""
import dataclasses
import os

import pytest

pytest.importorskip("gi")
try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk
except (ImportError, ValueError):
    pytest.skip("sin GTK4", allow_module_level=True)

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("sin pantalla (probar con xvfb-run)", allow_module_level=True)

from afm.gui.controller import Controller
from afm.gui.window import MainWindow
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll


def _spins(widget):
    found, child = [], widget.get_first_child()
    while child is not None:
        found += [child] if isinstance(child, Gtk.SpinButton) else _spins(child)
        child = child.get_next_sibling()
    return found


@pytest.fixture()
def opened(tmp_path):
    stl = str(tmp_path / "muneco.stl")
    make_doll().export(stl)
    app = Gtk.Application(application_id="ar.afm.test.tilt")
    app.register(None)
    ctrl = Controller()
    win = MainWindow(app, ctrl)
    ctrl.open_stl(stl)
    ctrl.auto_symmetry()
    ctrl.session.project.limbs = demo_project().limbs
    ctrl.session.project.params = dataclasses.replace(ctrl.session.project.params, decimate=0)
    joint = ctrl.session.add_joint("brazo", Plane.from_normal((18.5, 0, 59.0), (0, 0.5, 1.0), "articulación"),
                                   anchor=(18.5, 0, 59.0))
    ctrl.session.set_joint_axis(joint.name, None, 9.46)
    win._refresh()
    yield win, ctrl, joint.name
    win.destroy()


def test_changing_the_tilt_keeps_the_same_widgets(opened):
    win, ctrl, name = opened
    before = _spins(win.planes_box)
    tilt = before[2]
    for value in (12.0, 13.0, 14.0):
        tilt.set_value(value)
        assert ctrl.joint_tilt(name) == pytest.approx(value)
    assert _spins(win.planes_box) == before and tilt.get_root() is win


def test_leaving_the_selector_does_not_round_the_tilt(opened):
    win, ctrl, name = opened
    tilt = _spins(win.planes_box)[2]
    tilt.update()                                    # lo que hace GTK al perder el foco: releer el texto
    assert ctrl.joint_tilt(name) == pytest.approx(9.46)


def test_outside_changes_reach_the_selectors(opened):
    win, ctrl, name = opened
    spins = _spins(win.planes_box)
    ctrl.set_joint_range(name, -5.0, 80.0)
    assert [s.get_value() for s in spins[:2]] == [-5.0, 80.0]


def test_the_simulation_does_not_move_sideways(opened):
    win, ctrl, name = opened
    ctrl.camera.set_view("frente")
    ctrl.start_joint_axis(name)
    ctrl.toggle_joint_preview_here()

    class Scene:                                     # solo interesa dónde queda dibujada la pieza proximal
        def __init__(self):
            self.items = {}

        def set_mesh(self, key, mesh, **_kw):
            self.items[key] = mesh

        def set_lines(self, *_a, **_kw):
            pass

        def show(self, *_a):
            pass

        def remove(self, key):
            self.items.pop(key, None)

    scene, shifts = Scene(), []
    ctrl.call_in_main = None                         # el cálculo en el mismo hilo
    for tilt in (9.0, 12.0, 20.0, 30.0):
        ctrl.set_joint_tilt(name, tilt)
        ctrl._sync_joint_preview(scene)
        shifts.append(ctrl._jp["layout"][0].copy())
    assert all(s == pytest.approx(shifts[0]) for s in shifts)


def test_moving_the_pin_along_x(opened):
    win, ctrl, name = opened
    spins = _spins(win.planes_box)
    assert len(spins) == 4
    joint = ctrl.session.joint(name)
    before, height = list(joint.axis_center), ctrl.joint_height(name)
    spins[3].set_value(before[0] - 2.0)
    assert ctrl.joint_x(name) == pytest.approx(before[0] - 2.0, abs=0.05)
    assert ctrl.joint_height(name) == pytest.approx(height) and joint.axis_center[1] == before[1]
    assert _spins(win.planes_box) == spins
