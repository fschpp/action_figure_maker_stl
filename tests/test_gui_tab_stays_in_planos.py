"""Al empezar una silueta desde la pestaña Planos («Dibujar silueta» en la lista) la ventana no salta a Miembros."""
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")

from afm.gui import window as W                      # noqa: E402
from afm.gui.controller import Mode                  # noqa: E402


def _win(current: int, trim: bool = False):
    tabs = SimpleNamespace(get_current_page=lambda: current)
    return SimpleNamespace(ctrl=SimpleNamespace(mode=Mode.POLYGON, trim_cfg=object() if trim else None), tabs=tabs)


def test_outline_from_planos_stays_in_planos():
    assert W.MainWindow._tab_for_mode(_win(W.TAB_PLANOS)) is None


@pytest.mark.parametrize("current", [W.TAB_FIGURA, W.TAB_CATALOGO, W.TAB_PARAMS, W.TAB_GENERAR])
def test_outline_from_other_tabs_still_goes_to_miembros(current):
    assert W.MainWindow._tab_for_mode(_win(current)) == W.TAB_MIEMBROS


def test_trim_outline_still_goes_to_recortes():
    assert W.MainWindow._tab_for_mode(_win(W.TAB_PLANOS, trim=True)) == W.TAB_RECORTES
