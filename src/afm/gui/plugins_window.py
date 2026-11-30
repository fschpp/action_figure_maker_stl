"""Ventana «Plugins de articulación»: lista de los plugins de terceros, su estado y Aprobar / Revocar. Solo dibuja: todo lo que decide sale
de `plugins_state.PluginsState` (que se prueba sin GTK). Se abre desde el panel «Tipo de articulación por lugar» de Parámetros."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from ..i18n import tr  # noqa: E402
from . import plugins_state as PS  # noqa: E402

STATE_CSS = {PS.APROBADO: "success", PS.SIN_APROBAR: "warning", PS.CAMBIADO: "error", PS.AUSENTE: "dim-label", PS.ERROR: "error"}


def _label(text: str = "", *, css: tuple = (), selectable: bool = False, wrap: bool = True) -> Gtk.Label:
    lb = Gtk.Label(label=text, xalign=0.0, wrap=wrap, selectable=selectable)
    lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in css:
        lb.add_css_class(c)
    return lb


class PluginsWindow(Gtk.Window):
    def __init__(self, parent: Gtk.Window | None, *, state: PS.PluginsState | None = None):
        super().__init__(title=tr("plugins.titulo"), transient_for=parent, default_width=860, default_height=520)
        self.st = state or PS.PluginsState()
        self._selected: str | None = None
        self._updating = False
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("start", "end", "top", "bottom"):
            getattr(outer, f"set_margin_{side}")(8)
        self.set_child(outer)
        outer.append(_label(tr("plugins.ayuda"), css=("dim-label",)))
        bar = Gtk.Box(spacing=6)
        self.lbl_summary = _label("", css=("dim-label",), wrap=False)
        self.lbl_summary.set_hexpand(True)
        bar.append(self.lbl_summary)
        btn = Gtk.Button(label=tr("plugins.actualizar"))
        btn.connect("clicked", lambda *_: self._populate())
        bar.append(btn)
        outer.append(bar)
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True, position=300, shrink_start_child=False)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.connect("row-selected", self._on_row_selected)
        paned.set_start_child(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox))
        self.detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("start", "end", "top", "bottom"):
            getattr(self.detail, f"set_margin_{side}")(8)
        paned.set_end_child(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.detail))
        outer.append(paned)
        self._populate()

    def _populate(self) -> None:
        self._updating = True
        while (r := self.listbox.get_first_child()) is not None:
            self.listbox.remove(r)
        rows = self.st.refresh()
        for r in rows:
            lrow = Gtk.ListBoxRow()
            lrow.item = r
            box = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_top=6, margin_bottom=6)
            title = _label(r.key, wrap=False, css=("heading",))
            title.set_hexpand(True)
            box.append(title)
            box.append(_label(r.state_text, wrap=False, css=(STATE_CSS[r.state],)))
            lrow.set_child(box)
            self.listbox.append(lrow)
        self.lbl_summary.set_text(self.st.summary())
        self._updating = False
        idx = next((i for i, r in enumerate(rows) if r.key == self._selected), None)
        if idx is not None:
            self.listbox.select_row(self.listbox.get_row_at_index(idx))
        else:
            self._selected = None
            self._show(None, tr("plugins.ninguno") if not rows else None)

    def _on_row_selected(self, _lb, row) -> None:
        if self._updating:
            return
        self._selected = None if row is None else row.item.key
        self._show(None if row is None else row.item)

    def _show(self, r: PS.PluginRow | None, text: str | None = None) -> None:
        while (c := self.detail.get_first_child()) is not None:
            self.detail.remove(c)
        if r is None:
            self.detail.append(_label(text or tr("plugins.elegi"), css=("dim-label",)))
            return
        self.detail.append(_label(r.key, css=("title-2",), selectable=True))
        self.detail.append(_label(r.state_text, css=(STATE_CSS[r.state],)))
        grid = Gtk.Grid(column_spacing=12, row_spacing=2)
        for i, (k, v) in enumerate(self.st.detail_rows(r)):
            grid.attach(_label(k, css=("dim-label",), wrap=False), 0, i, 1, 1)
            val = _label(v, selectable=True)
            val.set_hexpand(True)
            grid.attach(val, 1, i, 1, 1)
        self.detail.append(grid)
        buttons = Gtk.Box(spacing=6, halign=Gtk.Align.START)
        ap = Gtk.Button(label=tr("plugins.aprobar"))
        ap.add_css_class("suggested-action")
        ap.set_sensitive(r.can_approve)
        ap.connect("clicked", lambda *_: self._on_approve(r))
        buttons.append(ap)
        rv = Gtk.Button(label=tr("plugins.revocar"))
        rv.add_css_class("destructive-action")
        rv.set_sensitive(r.can_revoke)
        rv.connect("clicked", lambda *_: self._on_revoke(r))
        buttons.append(rv)
        self.detail.append(buttons)

    def _message(self, title: str, text: str) -> None:
        Gtk.AlertDialog(message=title, detail=text, buttons=[tr("plugins.cerrar")]).choose(self, None, lambda *_: None)

    def _on_approve(self, r: PS.PluginRow) -> None:
        title, lines = self.st.approval_warning(r)
        dlg = Gtk.AlertDialog(message=title, detail="\n".join(lines), buttons=[tr("plugins.cancelar"), tr("plugins.aprobar")],
                              cancel_button=0, default_button=0)

        def answered(d, res):
            try:
                choice = d.choose_finish(res)
            except GLib.Error:
                return
            if choice != 1:
                return
            try:
                msg = self.st.approve(r.key)
            except Exception as exc:  # noqa: BLE001 — el motivo se dice, la ventana no se cierra
                self._message(tr("plugins.error_titulo"), str(exc))
                return
            self._populate()
            self._message(tr("plugins.aprobado_titulo"), msg)

        dlg.choose(self, None, answered)

    def _on_revoke(self, r: PS.PluginRow) -> None:
        try:
            msg = self.st.revoke(r.key)
        except Exception as exc:  # noqa: BLE001
            self._message(tr("plugins.error_titulo"), str(exc))
            return
        self._populate()
        self._message(tr("plugins.revocado_titulo"), msg)


__all__ = ["PluginsWindow"]
