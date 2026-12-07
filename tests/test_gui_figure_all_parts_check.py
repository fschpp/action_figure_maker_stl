"""«Ver todas las piezas juntas» es una casilla marcada de entrada (necesita GTK y pantalla)."""
import shutil

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

if not Gtk.init_check():
    pytest.skip("sin pantalla", allow_module_level=True)

from test_color_catalog_palette import base_line  # noqa: E402,F401  (fixture)

from afm.gui.figure_window import FigureBuilderWindow  # noqa: E402


def test_checked_by_default_and_single_piece_when_the_figure_cannot_be_shown(tmp_path, base_line, monkeypatch):
    d = str(tmp_path / "linea")
    shutil.copytree(base_line, d)
    win = FigureBuilderWindow(Gtk.Window(), d)
    try:
        assert isinstance(win.tgl_all, Gtk.CheckButton) and win.tgl_all.get_active()
        ref = next(refs[0] for refs in win._refs.values() if refs)

        def no_group():
            raise ValueError("falta el torso")

        monkeypatch.setattr(win.builder, "preview", no_group)
        win._show_piece(ref)
        assert win._group is None and win._shown is not None and win.tgl_all.get_active()
    finally:
        win.destroy()
