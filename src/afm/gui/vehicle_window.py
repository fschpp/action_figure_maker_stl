"""Ventana «Vehículo»: abrir un STL, revisar las ruedas detectadas, sumar hélices o volantes con clic, armar y exportar.

Solo dibuja; lo que decide está en `vehicle_state.VehicleState`. Analizar y armar corren en un hilo.
"""
from __future__ import annotations

import sys
import threading

import gi
import numpy as np

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from ..i18n import tr  # noqa: E402
from .camera import OrbitCamera  # noqa: E402
from .render import SceneRenderer  # noqa: E402
from .vehicle_state import AXLE_FIELDS, PIN_FIELDS, VehicleState, part_color  # noqa: E402

KINDS = ("rueda", "helice", "volante")
AXES = (None, "x", "y", "z")
CLICK_PX = 4.0


def _button(label: str, cb, css: str = "") -> Gtk.Button:
    b = Gtk.Button(label=label)
    b.connect("clicked", lambda *_: cb())
    if css:
        b.add_css_class(css)
    return b


def _dropdown(labels) -> Gtk.DropDown:
    return Gtk.DropDown(model=Gtk.StringList.new(list(labels)), hexpand=True)


class VehicleWindow(Gtk.Window):
    def __init__(self, parent: Gtk.Window | None = None, state: VehicleState | None = None):
        super().__init__(title=tr("vehicle_window.titulo"), transient_for=parent, default_width=1150, default_height=760)
        self.st = state or VehicleState()
        self.camera = OrbitCamera(yaw=220.0, pitch=20.0)
        self.scene = self.mgl = None
        self.busy = False
        self._dirty = True
        self._last = (0.0, 0.0)
        self._start = (0.0, 0.0)

        paned = Gtk.Box()
        self.set_child(paned)
        paned.append(self._build_viewer())
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for s in ("start", "end", "top", "bottom"):
            getattr(side, f"set_margin_{s}")(8)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=360)
        column.append(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=side, vexpand=True))
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)       # armar, exportar y avisos: siempre a la vista
        for s in ("start", "end", "top", "bottom"):
            getattr(bottom, f"set_margin_{s}")(8)
        column.append(bottom)
        paned.append(column)
        self.side = column

        row = Gtk.Box(spacing=6, homogeneous=True)
        row.append(_button(tr("vehicle_window.abrir_stl"), self._on_open_stl))
        row.append(_button(tr("vehicle_window.abrir_json"), self._on_open_json))
        row.append(_button(tr("vehicle_window.guardar_json"), self._on_save_json))
        side.append(row)
        self.spin_len = self._spin(side, tr("vehicle_window.largo"), 30, 600, 5, self.st.largo, 0)
        self.spin_len.connect("value-changed", self._on_length)

        side.append(Gtk.Label(label=tr("vehicle_window.piezas"), xalign=0, css_classes=["heading"]))
        self.list_parts = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        side.append(self.list_parts)

        side.append(Gtk.Label(label=tr("vehicle_window.corte"), xalign=0, css_classes=["heading"]))
        side.append(Gtk.Label(label=tr("vehicle_window.corte_ayuda"), xalign=0, wrap=True, max_width_chars=40, css_classes=["dim-label"]))
        row = Gtk.Box(spacing=6, homogeneous=True)
        self.btn_cut = Gtk.ToggleButton(label=tr("vehicle_window.cortar"))
        self.btn_cut.connect("toggled", self._on_mode)
        self.btn_pin = Gtk.ToggleButton(label=tr("vehicle_window.mover_pasador"))
        self.btn_pin.connect("toggled", self._on_mode)
        self.btn_undo = _button(tr("vehicle_window.deshacer_corte"), self._on_undo_cut)
        for b in (self.btn_cut, self.btn_pin, self.btn_undo):
            row.append(b)
        side.append(row)
        self.pin_spins = {}
        for name, lo, hi, step in PIN_FIELDS:
            spin = self._spin(side, tr(f"vehicle_window.pin_{name}"), lo, hi, step, lo, 2)
            spin.connect("value-changed", lambda s, n=name: (self.st.set_pin(n, s.get_value()), self._after_param(), self._redraw()))
            self.pin_spins[name] = spin

        side.append(Gtk.Label(label=tr("vehicle_window.nueva_pieza"), xalign=0, css_classes=["heading"]))
        side.append(Gtk.Label(label=tr("vehicle_window.ayuda"), xalign=0, wrap=True, max_width_chars=40, css_classes=["dim-label"]))
        self.lbl_sel = Gtk.Label(xalign=0)
        side.append(self.lbl_sel)
        row = Gtk.Box(spacing=6, homogeneous=True)
        row.append(_button(tr("vehicle_window.sumar_adentro"), lambda: (self.st.select_inside(), self.refresh())))
        row.append(_button(tr("vehicle_window.limpiar"), lambda: (self.st.selection.clear(), self.refresh())))
        side.append(row)
        row = Gtk.Box(spacing=6)
        self.dd_kind = _dropdown(tr(f"vehicle_window.tipo_{k}") for k in KINDS)
        self.dd_axis = _dropdown([tr("vehicle_window.eje_auto"), "X", "Y", "Z"])
        row.append(self.dd_kind)
        row.append(self.dd_axis)
        side.append(row)
        self.btn_add = _button(tr("vehicle_window.crear_pieza"), self._on_add)
        side.append(self.btn_add)

        side.append(Gtk.Label(label=tr("vehicle_window.eje_a_presion"), xalign=0, css_classes=["heading"]))
        self.axle_spins = {}
        for name, lo, hi, step in AXLE_FIELDS:
            spin = self._spin(side, tr(f"vehicle_window.{name}"), lo, hi, step, self.st.axle[name], 2)
            spin.connect("value-changed", lambda s, n=name: (self.st.set_axle(n, s.get_value()), self._after_param()))
            self.axle_spins[name] = spin

        self.btn_build = _button(tr("vehicle_window.armar"), self._on_build, "suggested-action")
        bottom.append(self.btn_build)
        self.chk_result = Gtk.CheckButton(label=tr("vehicle_window.ver_resultado"), sensitive=False)
        self.chk_result.connect("toggled", lambda *_: self._redraw())
        bottom.append(self.chk_result)
        self.btn_export = _button(tr("vehicle_window.exportar"), self._on_export)
        bottom.append(self.btn_export)
        self.lbl_status = Gtk.Label(xalign=0, wrap=True, selectable=True, max_width_chars=40)
        bottom.append(Gtk.ScrolledWindow(child=self.lbl_status, hscrollbar_policy=Gtk.PolicyType.NEVER, height_request=90))
        self.refresh()

    # ------------------------------------------------------------------ armado de widgets
    def _spin(self, box, label, lo, hi, step, value, digits) -> Gtk.SpinButton:
        row = Gtk.Box(spacing=6)
        row.append(Gtk.Label(label=label, xalign=0, hexpand=True))
        spin = Gtk.SpinButton.new_with_range(lo, hi, step)
        spin.set_digits(digits)
        spin.set_value(value)
        row.append(spin)
        box.append(row)
        return spin

    def _build_viewer(self) -> Gtk.Widget:
        self.gl = Gtk.GLArea(hexpand=True, vexpand=True)
        self.gl.set_required_version(3, 3)
        if sys.platform == "win32":
            self.gl.set_allowed_apis(Gdk.GLAPI.GL)
        self.gl.set_has_depth_buffer(True)
        self.gl.set_size_request(480, 360)
        self.gl.connect("render", self._on_render)
        self.gl.connect("unrealize", self._on_unrealize)
        drag = Gtk.GestureDrag()
        drag.set_button(0)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.gl.add_controller(drag)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", lambda _c, _dx, dy: (self.camera.zoom(1.1 ** dy), self.gl.queue_render(), True)[-1])
        self.gl.add_controller(scroll)
        return self.gl

    # ------------------------------------------------------------------ OpenGL
    def _on_render(self, area, _ctx) -> bool:
        if self.scene is None:
            import moderngl
            try:
                self.mgl = moderngl.create_context()
                self.scene = SceneRenderer(self.mgl)
            except Exception as e:  # noqa: BLE001 — se reintenta en el próximo dibujo
                self.mgl = self.scene = None
                self.lbl_status.set_text(str(e))
                return False
            self._dirty = True
        if self._dirty:
            self.scene.clear()
            for name, mesh, color in self.st.scene(self.chk_result.get_active(), self.btn_pin.get_active()):
                self.scene.set_mesh(name, mesh, color, ghost=color[3] < 1.0)
            self._dirty = False
        scale = area.get_scale_factor()
        w, h = area.get_width() * scale, area.get_height() * scale
        if w > 0 and h > 0:
            self.scene.draw(self.camera, w, h, self.mgl.detect_framebuffer())
        return True

    def _on_unrealize(self, area) -> None:
        area.make_current()
        if self.scene is not None:
            self.scene.clear()
        if self.mgl is not None:
            self.mgl.release()
        self.scene = self.mgl = None

    def _redraw(self) -> None:
        self._dirty = True
        self.gl.queue_render()

    def _frame(self) -> None:
        if not self.st.shells:
            return
        lo = np.min([s.bounds[0] for s in self.st.shells], axis=0)
        hi = np.max([s.bounds[1] for s in self.st.shells], axis=0)
        self.camera.target = (lo + hi) / 2
        self.camera.radius = float(np.linalg.norm(hi - lo) / 2)
        self.camera.distance = self.camera.radius * 3.2

    # ------------------------------------------------------------------ ratón
    def _on_drag_begin(self, g, x, y) -> None:
        pan = g.get_current_button() != 1 or bool(g.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK)
        self._start, self._last, self._pan, self._moved = (x, y), (0.0, 0.0), pan, False

    def _on_drag_update(self, _g, dx, dy) -> None:
        if not self._moved and np.hypot(dx, dy) < CLICK_PX:
            return
        self._moved = True
        ddx, ddy = dx - self._last[0], dy - self._last[1]
        self._last = (dx, dy)
        if self._pan:
            self.camera.pan(ddx, ddy, max(self.gl.get_height(), 1))
        else:
            self.camera.orbit(ddx, ddy)
        self.gl.queue_render()

    def _on_drag_end(self, *_) -> None:
        if not self._moved and not self._pan:
            self.pick(*self._start)

    def pick(self, x: float, y: float) -> None:
        if self.busy or self.chk_result.get_active():
            return
        ray = self.camera.ray(x, y, max(self.gl.get_width(), 1), max(self.gl.get_height(), 1))
        if self.btn_cut.get_active():
            self._cut_click(ray)
            return
        if self.btn_pin.get_active():
            if self.st.move_pin(*ray):
                self._after_param()
                self._redraw()
            return
        shell = self.st.shell_at(*ray)
        if shell is not None:
            self.st.toggle(shell)
            self.refresh()

    # ------------------------------------------------------------------ corte y pasador
    def _cut_click(self, ray) -> None:
        def show(name):
            if name:
                self.btn_pin.set_active(True)      # apaga «Cortar»: lo que sigue es ubicar el pasador
                self.lbl_status.set_text(tr("vehicle_window.cortado", nombre=name))
            elif self.st.points:
                self.lbl_status.set_text(tr("vehicle_window.punto", n=len(self.st.points)))
            self.refresh()

        try:
            show(self.st.add_cut_point(*ray))
        except ValueError as e:
            self.st.points = []
            self.lbl_status.set_text(tr("vehicle_window.error", error=e))
            self.refresh()

    def _on_mode(self, button) -> None:
        if button.get_active():
            other = self.btn_pin if button is self.btn_cut else self.btn_cut
            other.set_active(False)
            self.chk_result.set_active(False)
        if not self.btn_cut.get_active():
            self.st.points = []
        self._redraw()

    def _on_undo_cut(self) -> None:
        self.st.undo_cut()
        self.refresh()

    def _activate_pin(self, index: int) -> None:
        self.st.active = index
        self.refresh()
        self.btn_pin.set_active(True)

    # ------------------------------------------------------------------ estado → widgets
    def refresh(self) -> None:
        while (child := self.list_parts.get_first_child()) is not None:
            self.list_parts.remove(child)
        for n, p in enumerate(self.st.parts):
            row = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_top=4, margin_bottom=4)
            color = "#%02x%02x%02x" % tuple(int(255 * c) for c in part_color(n)[:3])
            row.append(Gtk.Label(use_markup=True, label=f'<span foreground="{color}">●</span>'))
            row.append(Gtk.Label(label=tr("vehicle_window.fila", nombre=p["nombre"], n=len(p["cascaras"]), eje=p["eje"].upper()),
                                 xalign=0, hexpand=True))
            if p["tipo"] == "pieza":
                e = Gtk.Button(icon_name="document-edit-symbolic", tooltip_text=tr("vehicle_window.editar_pasador"), css_classes=["flat"])
                e.connect("clicked", lambda _b, i=n: self._activate_pin(i))
                row.append(e)
            b = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=tr("vehicle_window.quitar"), css_classes=["flat"])
            b.connect("clicked", lambda _b, i=n: (self.st.remove_part(i), self.refresh()))
            row.append(b)
            self.list_parts.append(row)
        self.lbl_sel.set_text(tr("vehicle_window.elegidas", n=len(self.st.selection)))
        joint = self.st.active_joint()
        if joint is None:
            self.btn_pin.set_active(False)
        for name, spin in self.pin_spins.items():
            spin.set_sensitive(joint is not None)
            if joint is not None:
                spin.set_value(joint[name])
        self.btn_pin.set_sensitive(joint is not None)
        self.btn_undo.set_sensitive(bool(self.st.cuts))
        self.btn_cut.set_sensitive(bool(self.st.shells))
        self._after_param()
        self._redraw()

    def _after_param(self) -> None:
        if self.st.result is None:
            self.chk_result.set_active(False)
        self.chk_result.set_sensitive(self.st.result is not None)
        self.btn_add.set_sensitive(bool(self.st.selection))
        self.btn_build.set_sensitive(bool(self.st.parts))
        self.btn_export.set_sensitive(self.st.result is not None)

    def _sync_spins(self) -> None:
        self.spin_len.set_value(self.st.largo)
        for name, spin in self.axle_spins.items():
            spin.set_value(self.st.axle[name])

    # ------------------------------------------------------------------ acciones
    def run_task(self, message: str, work, done) -> None:
        """`work()` en un hilo; `done(resultado)` en el hilo de GTK. Mientras tanto la barra lateral no responde."""
        if self.busy:
            return
        self.busy = True
        self.side.set_sensitive(False)
        self.lbl_status.set_text(message)

        def finish(value, error):
            self.busy = False
            self.side.set_sensitive(True)
            if error is not None:
                self.lbl_status.set_text(tr("vehicle_window.error", error=error))
                self.spin_len.set_value(self.st.largo)
                self.refresh()
            else:
                done(value)
            return False

        def thread():
            try:
                GLib.idle_add(finish, work(), None)
            except Exception as e:  # noqa: BLE001 — el error se muestra en la ventana
                GLib.idle_add(finish, None, str(e))

        threading.Thread(target=thread, daemon=True).start()

    def open_path(self, path: str) -> None:
        load = self.st.load_json if path.lower().endswith(".json") else self.st.load_stl

        def done(_):
            self._sync_spins()
            self._frame()
            self.refresh()
            self.lbl_status.set_text(tr("vehicle_window.abierto", cascaras=len(self.st.shells), n=len(self.st.parts)))

        self.run_task(tr("vehicle_window.analizando"), lambda: load(path), done)

    def _on_length(self, spin) -> None:
        largo = spin.get_value()
        if not self.st.stl or self.busy or abs(largo - self.st.largo) < 1e-6:
            return

        def done(_):
            self._frame()
            self.refresh()
            self.lbl_status.set_text("")

        # se espera a que deje de cambiar: cada paso del botón no vuelve a leer el STL
        GLib.timeout_add(500, lambda: (spin.get_value() == largo and
                                       self.run_task(tr("vehicle_window.analizando"), lambda: self.st.set_length(largo), done), False)[-1])

    def _on_add(self) -> None:
        try:
            self.st.add_part(KINDS[self.dd_kind.get_selected()], AXES[self.dd_axis.get_selected()])
        except ValueError as e:
            self.lbl_status.set_text(tr("vehicle_window.error", error=e))
        self.refresh()

    def _on_build(self) -> None:
        def done(result):
            self.refresh()
            self.chk_result.set_active(True)
            warnings = result["informe"]["avisos"]
            self.lbl_status.set_text("\n".join([tr("vehicle_window.armado")] + [f"• {w}" for w in warnings]))

        self.run_task(tr("vehicle_window.armando"), self.st.build, done)

    def _dialog(self, action: str, finish: str, cb, name: str = "", pattern: str = "") -> None:
        dlg = Gtk.FileDialog(title=tr("vehicle_window.titulo"))
        if name:
            dlg.set_initial_name(name)
        if pattern:
            flt = Gtk.FileFilter(name=pattern)
            flt.add_pattern(pattern)
            store = Gio.ListStore.new(Gtk.FileFilter)
            store.append(flt)
            dlg.set_filters(store)

        def picked(d, res):
            try:
                f = getattr(d, finish)(res)
            except GLib.Error:
                return                              # cancelado
            cb(f.get_path())

        getattr(dlg, action)(self, None, picked)

    def _on_open_stl(self) -> None:
        self._dialog("open", "open_finish", self.open_path, pattern="*.stl")

    def _on_open_json(self) -> None:
        self._dialog("open", "open_finish", self.open_path, pattern="*.json")

    def _on_save_json(self) -> None:
        if self.st.stl:
            self._dialog("save", "save_finish", self._save_json, name="vehiculo.json")

    def _save_json(self, path: str) -> None:
        try:
            self.st.save_json(path)
            self.lbl_status.set_text(tr("vehicle_window.guardado", ruta=path))
        except OSError as e:
            self.lbl_status.set_text(tr("vehicle_window.error", error=e))

    def _on_export(self) -> None:
        def chosen(folder):
            self.run_task(tr("vehicle_window.exportando"), lambda: self.st.export(folder),
                          lambda files: self.lbl_status.set_text(tr("vehicle_window.exportado", n=len(files), ruta=folder)))

        self._dialog("select_folder", "select_folder_finish", chosen)
