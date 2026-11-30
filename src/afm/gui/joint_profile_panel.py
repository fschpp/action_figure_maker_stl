"""Dibujo GTK del panel «Tipo de articulación por lugar» (pestaña Parámetros). La lógica vive en `joint_profile.py`."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from ..i18n import tr  # noqa: E402
from . import joint_profile as JP  # noqa: E402


class JointProfilePanel:
    """Una fila por lugar (hombro, cadera, codo, rodilla, bíceps, muslo, canilla, tobillo): lista de tipos y, debajo, las medidas del
    tipo elegido. Las listas se arman una vez; los campos se rearman solo cuando cambia el tipo del lugar."""

    def __init__(self, win, parent: Gtk.Box) -> None:
        self.win = win
        self.ctrl = win.ctrl
        self._blocks: dict[str, dict] = {}
        self._widgets: dict[str, dict[str, tuple]] = {}      # lugar -> campo -> (control, botón de restaurar)
        self._sigs: dict[str, tuple] = {}
        for row in JP.slot_rows(self.ctrl):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            head = Gtk.Box(spacing=6)
            head.append(Gtk.Label(label=row.label, xalign=0, hexpand=True))
            dd = Gtk.DropDown.new_from_strings([JP.default_label(), *row.type_labels])
            dd.connect("notify::selected", lambda w, _p, s=row.slot: None if self.win._updating else JP.choose_type(self.ctrl, s, w.get_selected()))
            head.append(dd)
            box.append(head)
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_start=12)
            box.append(body)
            parent.append(box)
            self._blocks[row.slot] = {"dd": dd, "body": body}
        self.lbl_summary = Gtk.Label(label="", xalign=0, wrap=True)
        self.lbl_summary.add_css_class("dim-label")
        parent.append(self.lbl_summary)
        self._plugins_win = None
        btn = Gtk.Button(label=tr("plugins.boton"), tooltip_text=tr("plugins.boton_tip"), halign=Gtk.Align.START)
        btn.connect("clicked", self._on_plugins)
        parent.append(btn)
        self.refresh()

    def _on_plugins(self, *_) -> None:
        """«Plugins…»: ventana para ver, aprobar y revocar los tipos de terceros (una sola a la vez)."""
        if self._plugins_win is not None:
            self._plugins_win.present()
            return
        from .plugins_window import PluginsWindow
        self._plugins_win = PluginsWindow(self.win)
        self._plugins_win.connect("close-request", self._on_plugins_closed)
        self._plugins_win.present()

    def _on_plugins_closed(self, *_) -> bool:
        self._plugins_win = None
        return False

    # ------------------------------------------------------------------------------------------------------------ refresco
    def refresh(self) -> None:
        """Pone la ventana al día con el perfil (se llama desde `MainWindow._refresh`, que ya marca `_updating`)."""
        for row in JP.slot_rows(self.ctrl):
            blk = self._blocks.get(row.slot)
            if blk is None:
                continue
            if blk["dd"].get_selected() != row.selected:
                blk["dd"].set_selected(row.selected)
            if self._sigs.get(row.slot) != row.signature:
                self._rebuild(row)
                self._sigs[row.slot] = row.signature
            for f in row.fields:
                ctl, reset = self._widgets[row.slot][f.name]
                if f.kind == "bool":
                    if ctl.get_active() != (f.value >= 0.5):
                        ctl.set_active(f.value >= 0.5)
                elif abs(ctl.get_value() - f.value) > 1e-9:
                    ctl.set_value(f.value)
                reset.set_visible(f.modified)
        self.lbl_summary.set_label(JP.summary(self.ctrl))

    def _rebuild(self, row: JP.SlotRow) -> None:
        body = self._blocks[row.slot]["body"]
        child = body.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            body.remove(child)
            child = nxt
        widgets: dict[str, tuple] = {}
        for f in row.fields:
            line = Gtk.Box(spacing=6)
            line.append(Gtk.Label(label=f.label, xalign=0, hexpand=True, wrap=True))
            reset = Gtk.Button(icon_name="document-revert-symbolic", visible=False, valign=Gtk.Align.CENTER, tooltip_text=tr("parametros.restaurar_valor_del_tipo"))
            reset.add_css_class("flat")
            reset.connect("clicked", lambda *_, s=row.slot, n=f.name: JP.reset_field(self.ctrl, s, n))
            line.append(reset)
            if f.kind == "bool":
                ctl = Gtk.Switch(valign=Gtk.Align.CENTER)
                ctl.set_active(f.value >= 0.5)
                ctl.connect("notify::active", lambda w, _p, s=row.slot, n=f.name: None if self.win._updating
                            else JP.set_field(self.ctrl, s, n, 1.0 if w.get_active() else 0.0))
            else:
                ctl = Gtk.SpinButton.new_with_range(f.lo, f.hi, f.step)
                ctl.set_digits(f.decimals)
                ctl.set_width_chars(6)
                self.win.param_size_group.add_widget(ctl)
                ctl.set_value(f.value)
                ctl.connect("value-changed", lambda w, s=row.slot, n=f.name: None if self.win._updating
                            else JP.set_field(self.ctrl, s, n, w.get_value()))
            line.append(ctl)
            body.append(line)
            widgets[f.name] = (ctl, reset)
        self._widgets[row.slot] = widgets
