"""La altura de la figura vive en la pestaña Figura; la radiografía también vuelve translúcida la simulación de la articulación."""
import os
from types import SimpleNamespace

import pytest

STEPS = os.path.join(os.path.dirname(__file__), "..", "src", "afm", "gui", "steps")


def _src(name: str) -> str:
    with open(os.path.join(STEPS, name + ".py"), encoding="utf-8") as f:
        return f.read()


def test_height_field_is_built_in_the_figura_step_not_in_parametros():
    assert "win.spin_height" in _src("figura") and "win._on_apply_height" in _src("figura")
    assert "spin_height" not in _src("parametros")


def _renderer(xray: bool, joint: bool):
    pytest.importorskip("moderngl")
    from afm.gui.render import SceneRenderer

    r = SceneRenderer.__new__(SceneRenderer)
    r.xray, r.xray_joint = xray, joint
    return r


def _mesh(ghost=False):
    return SimpleNamespace(kind="mesh", visible=True, ghost=ghost)


def test_joint_xray_is_independent_of_the_figure_xray():
    r = _renderer(xray=False, joint=True)                      # solo la simulación en radiografía: la figura sigue opaca
    assert r._xray_item("junta:prox", _mesh()) and r._xray_item("junta:dist", _mesh())
    assert not r._xray_item("figura", _mesh()) and not r._xray_item("pose:brazo", _mesh())
    r = _renderer(xray=True, joint=False)                      # radiografía de la figura sola: la simulación sigue opaca
    assert r._xray_item("figura", _mesh()) and not r._xray_item("junta:prox", _mesh())


def test_joint_xray_skips_the_axis_line_and_ghosts():
    r = _renderer(xray=True, joint=True)
    assert not r._xray_item("junta:eje", SimpleNamespace(kind="lines", visible=True, ghost=False))
    assert not r._xray_item("pasador:fantasma", _mesh(ghost=True))
    r = _renderer(xray=False, joint=False)
    assert not r._xray_item("junta:prox", _mesh())


def test_mode_bar_offers_the_simulation_xray_button_only_with_a_simulation():
    from afm.gui import mode_bar as MB
    from afm.gui.controller import Controller, Mode

    for mode in (Mode.POLYGON, Mode.PIN, Mode.JOINT_SIDE, Mode.JOINT_AXIS):
        assert "sim_xray" in MB.help_for(mode)[1], mode
    assert "sim_xray" in MB.ACTION_LABELS
    c = Controller()
    assert c.joint_xray is False
    c.toggle_joint_xray()
    assert c.joint_xray is True
    c.toggle_joint_xray()
    assert c.joint_xray is False
