"""Al terminar una herramienta que saltó de Planos a otra pestaña (p. ej. «Pasador»), la ventana vuelve a Planos."""
from afm.gui.mode_bar import follow_mode_tab as f

PLANOS, MIEMBROS, PARAMS, RECORTES = 1, 3, 5, 4


def test_pin_from_planos_goes_to_miembros_and_comes_back():
    page, saved = f(False, MIEMBROS, PLANOS, PLANOS, None)           # clic en «Pasador» estando en Planos
    assert page == MIEMBROS and saved == (PLANOS, MIEMBROS)
    page, saved = f(True, None, MIEMBROS, PLANOS, saved)             # termina el trabajo (Esc / «Terminar»)
    assert page == PLANOS and saved is None


def test_manual_tab_change_during_the_tool_is_respected():
    _, saved = f(False, MIEMBROS, PLANOS, PLANOS, None)
    page, saved = f(True, None, PARAMS, PLANOS, saved)               # la persona se fue a Parámetros a mano
    assert page is None and saved is None


def test_tool_started_from_another_tab_does_not_return():
    page, saved = f(False, MIEMBROS, PARAMS, PLANOS, None)
    assert page == MIEMBROS and saved is None
    assert f(True, None, MIEMBROS, PLANOS, saved) == (None, None)


def test_tool_that_stays_in_planos_changes_nothing():
    assert f(False, None, PLANOS, PLANOS, None) == (None, None)
    assert f(False, PLANOS, PLANOS, PLANOS, None) == (None, None)


def test_tool_to_tool_keeps_remembering_the_origin():
    _, saved = f(False, MIEMBROS, PLANOS, PLANOS, None)
    page, saved = f(False, RECORTES, MIEMBROS, PLANOS, saved)        # de la herramienta a otra de otra pestaña
    assert page == RECORTES and saved == (PLANOS, RECORTES)
    assert f(True, None, RECORTES, PLANOS, saved) == (PLANOS, None)


def test_view_without_a_jump_changes_nothing():
    assert f(True, None, MIEMBROS, PLANOS, None) == (None, None)
