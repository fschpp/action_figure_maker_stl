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


def test_xray_covers_the_joint_simulation_but_not_marks_or_ghosts():
    pytest.importorskip("moderngl")
    from afm.gui.render import SceneRenderer

    r = SceneRenderer.__new__(SceneRenderer)
    r.xray = True
    mesh = lambda ghost=False: SimpleNamespace(kind="mesh", visible=True, ghost=ghost)
    assert r._xray_item("junta:prox", mesh()) and r._xray_item("junta:dist", mesh())
    assert not r._xray_item("junta:eje", SimpleNamespace(kind="lines", visible=True, ghost=False))   # el eje es una línea
    assert not r._xray_item("pasador:fantasma", mesh(ghost=True))
    r.xray = False
    assert not r._xray_item("junta:prox", mesh())
