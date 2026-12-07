"""El desplegable «Referencia (figura ya cortada)» no crece con el nombre del STL (necesita GTK y pantalla)."""
import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

if not Gtk.init_check():
    pytest.skip("sin pantalla", allow_module_level=True)

from afm.gui.widgets import limit_dropdown_width  # noqa: E402

LONG = "guemes_segmentado_lq_fixed_resized_" * 5 + ".stl"


def _widths(name: str, limit: bool = True) -> tuple[int, int]:
    """(mínimo, natural) del desplegable en una ventana, cambiándole el modelo después de armado como hace la app."""
    dd = Gtk.DropDown.new_from_strings(["x"])
    if limit:
        limit_dropdown_width(dd, 24)
    win = Gtk.Window()
    win.set_child(dd)
    win.present()
    dd.set_model(Gtk.StringList.new([name]))
    context = GLib.MainContext.default()
    for _ in range(200):
        context.iteration(False)
    minimum, natural, *_ = dd.measure(Gtk.Orientation.HORIZONTAL, -1)
    win.destroy()
    return minimum, natural


def test_long_name_does_not_widen_the_dropdown():
    assert _widths(LONG) == _widths(LONG * 3)
    unlimited_min, unlimited_nat = _widths(LONG, limit=False)
    minimum, natural = _widths(LONG)
    assert natural < unlimited_nat
    assert minimum < unlimited_min // 4        # se puede achicar: no empuja las casillas fuera del panel
