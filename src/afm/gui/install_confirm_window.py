"""Diálogo de confirmación e instalación (D19): lo que se instala, de quién es, con qué licencia, qué toca y qué conflictos hay, **antes** de escribir.

Solo dibuja: todo lo que decide sale de `install_confirm.InstallFlow`, que se prueba sin GTK. Con un `import_zip.LocalZipFlow` (D22) es el mismo diálogo para un `.zip`
que la persona eligió o soltó; si es un zip heredado (sin `paquete.json`) abre primero un formulario de autor, licencia y origen, y deja «Cambiar los datos». Lo lento (bajar y verificar los zips, instalar, verificar el
catálogo y medir la cobertura) corre en un hilo (`Task`) y el diálogo solo recibe el aviso por `GLib.idle_add`. **Sin apretar «Instalar» no se escribe nada**:
cerrar o cancelar deja el catálogo como estaba, y un fallo al instalar lo deshace todo. Se abre desde «Instalar» / «Actualizar» de la ficha de
«Explorar catálogos en línea…» (`catalog_online_window`).
"""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from .. import paquete as Q  # noqa: E402
from ..i18n import tr  # noqa: E402
from . import carpetas as CP  # noqa: E402
from . import catalog_online as CO  # noqa: E402
from . import install_confirm as IC  # noqa: E402
from . import publish as PB  # noqa: E402


def _label(text: str = "", *, css: tuple = (), selectable: bool = True, wrap: bool = True) -> Gtk.Label:
    lb = Gtk.Label(label=text, xalign=0.0, wrap=wrap, selectable=selectable)
    lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in css:
        lb.add_css_class(c)
    return lb


class InstallConfirmDialog(Gtk.Window):
    """`flow` es un `InstallFlow` (si no se pasa, se arma con `state` y `entry`). `on_installed(results)` se llama cuando la instalación terminó bien
    (antes del informe), para que quien abrió el diálogo refresque su lista. `is_open(carpeta)` dice si ese catálogo ya está abierto en la ventana principal y
    `on_use(carpeta)` lo abre (devuelve True si pudo): con ellos el informe ofrece «Usar este catálogo». «Abrir carpeta» está siempre."""

    def __init__(self, parent: Gtk.Window | None, state: CO.OnlineState | None = None, entry=None, version: str | None = None, *, flow: IC.InstallFlow | None = None,
                 on_installed=None, start: bool = True, on_use=None, is_open=None):
        super().__init__(title=tr("install_confirm_window.titulo"), transient_for=parent, modal=True, default_width=760, default_height=680)
        self.flow = flow or IC.InstallFlow(state, entry, version)
        self.on_installed = on_installed
        self.on_use, self.is_open = on_use, is_open
        self._task: CO.Task | None = None
        self._on_done = None
        self._tick = 0
        self._closed = False
        self._updating = False
        self._build()
        self.connect("close-request", self._on_close)
        if start:
            self._show_form() if self.flow.pide_datos else self.propose()

    # ------------------------------------------------------------------------------------------------------------------ armado
    def _build(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for side in ("start", "end", "top", "bottom"):
            getattr(outer, f"set_margin_{side}")(12)
        self.set_child(outer)
        self.lbl_title = _label(self.flow.title, css=("title-2",))
        outer.append(self.lbl_title)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.append(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=self.body))

        self.progress_row = Gtk.Box(spacing=6, visible=False)
        self.bar = Gtk.ProgressBar(hexpand=True, show_text=True)
        self.btn_cancel_task = Gtk.Button(label=tr("install_confirm_window.cancelar"))
        self.btn_cancel_task.connect("clicked", lambda *_: self._task and self._task.cancel())
        self.progress_row.append(self.bar)
        self.progress_row.append(self.btn_cancel_task)
        outer.append(self.progress_row)

        row = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        self.btn_change = None                                      # solo un zip heredado tiene datos que cambiar
        if getattr(self.flow, "heredado", False):
            self.btn_change = Gtk.Button(label=tr("import_zip_window.cambiar_datos"), visible=False)
            self.btn_change.connect("clicked", lambda *_: self._on_change_data())
            row.append(self.btn_change)
        self.btn_close = Gtk.Button(label=tr("install_confirm_window.cancelar"))
        self.btn_close.connect("clicked", lambda *_: self.close())
        self.btn_install = Gtk.Button(label=tr("install_confirm.boton_instalar"), sensitive=False)
        self.btn_install.add_css_class("suggested-action")
        self.btn_install.connect("clicked", self._on_install)
        row.append(self.btn_close)
        row.append(self.btn_install)
        outer.append(row)

    def _clear(self) -> None:
        child = self.body.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.body.remove(child)
            child = nxt

    # ------------------------------------------------------------------------------------------------------------------ tareas
    def _start(self, task: CO.Task, on_done) -> None:
        self._task, self._on_done = task, on_done
        self.progress_row.set_visible(True)
        self.btn_install.set_sensitive(False)
        self.bar.set_text(task.text)
        task.start()
        if not self._tick:
            self._tick = GLib.timeout_add(120, self._on_tick)

    def _notify(self) -> None:
        GLib.idle_add(self._poll)

    def _poll(self) -> bool:
        t = self._task
        if t is None or self._closed:
            return False
        self.bar.set_text(t.text)
        self.btn_cancel_task.set_sensitive(t.cancelable)
        if t.finished:
            self.progress_row.set_visible(False)
            self._task = None
            done, self._on_done = self._on_done, None
            if done:
                done(t)
        return False

    def _on_tick(self) -> bool:
        t = self._task
        if t is None or t.finished or self._closed:
            self._tick = 0
            return False
        frac = t.fraction
        self.bar.set_fraction(frac) if frac is not None else self.bar.pulse()
        return True

    # ------------------------------------------------------------------------------------------------------------------ formulario de un zip heredado (D22)
    def _show_form(self, problems=()) -> None:
        """Autor, licencia y origen de un zip sin `paquete.json`: la app los explica pero no los verifica (igual que «Publicar…»). No escribe nada."""
        d = self.flow.datos
        self._clear()
        self.lbl_title.set_text(tr("import_zip_window.datos_titulo"))
        self.body.append(_label(tr("import_zip_window.datos_ayuda"), css=("dim-label",)))
        self.body.append(_label(tr("import_zip_window.l_autores"), css=("heading",), selectable=False))
        self.txt_autores = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=4, bottom_margin=4, left_margin=6, right_margin=6)
        self.txt_autores.get_buffer().set_text(d.autores)
        self.body.append(Gtk.ScrolledWindow(min_content_height=64, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.txt_autores))
        self.body.append(_label(tr("import_zip_window.l_licencia"), css=("heading",), selectable=False))
        self.dd_lic = Gtk.DropDown.new_from_strings([tr("publish_window.elegir"), *Q.LICENSES])
        self.dd_lic.set_selected(Q.LICENSES.index(d.licencia) + 1 if d.licencia in Q.LICENSES else 0)
        self.body.append(self.dd_lic)
        self.lbl_lic = _label("", css=("dim-label",))
        self.body.append(self.lbl_lic)
        self.body.append(_label(tr("import_zip_window.l_origen"), css=("heading",), selectable=False))
        self.dd_org = Gtk.DropDown.new_from_strings([tr("publish_window.elegir"), *Q.ORIGINS])
        self.dd_org.set_selected(Q.ORIGINS.index(d.origen) + 1 if d.origen in Q.ORIGINS else 0)
        self.body.append(self.dd_org)
        self.lbl_org = _label("", css=("dim-label",))
        self.body.append(self.lbl_org)
        self.entries = {}
        for key, label, value in (("id", "l_id", d.id), ("nombre", "l_nombre", d.nombre), ("version", "l_version", d.version)):
            self.body.append(_label(tr(f"import_zip_window.{label}"), css=("dim-label",), selectable=False))
            self.entries[key] = Gtk.Entry(text=value)
            self.body.append(self.entries[key])
        self.lbl_form_err = _label("\n".join(f"• {t}" for t in problems), css=("error",))
        self.body.append(self.lbl_form_err)
        self.btn_form_go = Gtk.Button(label=tr("import_zip_window.seguir"), halign=Gtk.Align.END)
        self.btn_form_go.add_css_class("suggested-action")
        self.btn_form_go.connect("clicked", lambda *_: self._on_form_go())
        self.body.append(self.btn_form_go)
        for dd in (self.dd_lic, self.dd_org):
            dd.connect("notify::selected", self._on_choice_changed)
        self._on_choice_changed()
        self.btn_install.set_visible(False)
        if self.btn_change is not None:
            self.btn_change.set_visible(False)
        self.btn_close.set_label(tr("install_confirm_window.cancelar"))

    @staticmethod
    def _choice(dd: Gtk.DropDown, values) -> str:
        n = dd.get_selected()
        return values[n - 1] if 0 < n <= len(values) else ""

    def _on_choice_changed(self, *_) -> None:
        """Cada licencia y cada origen se explican al elegirlos (los mismos textos que «Publicar…»)."""
        self.lbl_lic.set_text(PB.license_help(self._choice(self.dd_lic, Q.LICENSES)))
        self.lbl_org.set_text(PB.origin_help(self._choice(self.dd_org, Q.ORIGINS)))

    def _on_form_go(self, *_) -> None:
        """Pasa lo del formulario al flujo; si falta algo lo dice y no avanza, si está todo prepara la confirmación (todavía sin escribir)."""
        buf = self.txt_autores.get_buffer()
        d = self.flow.datos
        d.autores = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        d.licencia, d.origen = self._choice(self.dd_lic, Q.LICENSES), self._choice(self.dd_org, Q.ORIGINS)
        d.id, d.nombre, d.version = (self.entries[k].get_text().strip() for k in ("id", "nombre", "version"))
        problems = self.flow.confirmar_datos()
        if problems:
            self._show_form(problems)
        else:
            self.propose()

    def _on_change_data(self) -> None:
        """«Cambiar los datos»: vuelve al formulario con lo ya cargado; la confirmación que se vio era de otros datos y no se escribió nada."""
        if self._task is not None:
            return
        self.flow.volver_a_datos()
        self._show_form()

    # ------------------------------------------------------------------------------------------------------------------ proponer
    def propose(self) -> None:
        """Baja y verifica los zips y arma el plan (no escribe). Al terminar muestra la confirmación."""
        self._clear()
        self.body.append(_label(self.flow.preparing_text, css=("dim-label",)))
        self._start(self.flow.task_propose(notify=self._notify), self._after_propose)

    def _after_propose(self, t: CO.Task) -> None:
        if t.status == CO.FAILED:
            self._show_failure(tr("install_confirm_window.propuesta_error", error=t.error_text))
        elif t.status == CO.CANCELLED:
            self.close()
        else:
            self._show_confirmation()

    def _show_failure(self, text: str) -> None:
        self._clear()
        self.body.append(_label(text, css=("error",)))
        self.btn_install.set_visible(False)
        if self.btn_change is not None:
            self.btn_change.set_visible(True)
        self.btn_close.set_label(tr("install_confirm_window.cerrar"))

    def _show_confirmation(self) -> None:
        c = self.flow.confirmation
        if c is None:
            return
        self._updating = True
        self._clear()
        self.lbl_title.set_text(c.titulo)
        grid = Gtk.Grid(column_spacing=12, row_spacing=4)
        for n, (k, v) in enumerate(c.rows):
            grid.attach(_label(k, css=("dim-label",), selectable=False), 0, n, 1, 1)
            grid.attach(_label(v), 1, n, 1, 1)
        self.body.append(grid)
        if c.trae:
            self.body.append(_label(c.trae, css=("heading",)))
        if c.nada_que_hacer:
            self.body.append(_label(tr("install_confirm_window.nada_que_hacer"), css=("success",)))
        if c.errores:
            self.body.append(_label(tr("install_confirm_window.errores"), css=("heading", "error"), selectable=False))
            self.body.append(_label("\n".join(f"• {t}" for t in c.errores), css=("error",)))
        if c.avisos:
            self.body.append(_label(tr("install_confirm_window.avisos"), css=("heading", "warning"), selectable=False))
            self.body.append(_label("\n".join(f"• {t}" for t in c.avisos), css=("warning",)))
        for n, s in enumerate(c.secciones):
            ex = Gtk.Expander(label=s.titulo, expanded=n < 2)
            ex.set_child(_label("\n".join(s.lineas)))
            self.body.append(ex)
        # opciones que obligan a pensar o a proponer de nuevo
        self.chk_origen = self.chk_linea = self.chk_fbx = None
        if c.pide_origen:
            self.chk_origen = Gtk.CheckButton(label=tr("install_confirm_window.chk_origen"), active=self.flow.confirmar_origen)
            self.chk_origen.connect("toggled", self._on_origin_toggled)
            self.body.append(self.chk_origen)
        if c.ofrece_su_linea or self.flow.como_linea:
            self.chk_linea = Gtk.CheckButton(label=tr("install_confirm_window.chk_linea"), active=self.flow.como_linea)
            self.chk_linea.connect("toggled", self._on_option_toggled)
            self.body.append(self.chk_linea)
        if c.ofrece_fbx or self.flow.allow_fbx:
            self.chk_fbx = Gtk.CheckButton(label=tr("install_confirm_window.chk_fbx"), active=self.flow.allow_fbx)
            self.chk_fbx.connect("toggled", self._on_option_toggled)
            self.body.append(self.chk_fbx)
        self.body.append(_label(c.no_verificado, css=("dim-label",)))
        self.btn_install.set_label(c.boton)
        self.btn_install.set_visible(True)
        if self.btn_change is not None:
            self.btn_change.set_visible(True)
        self.btn_install.set_sensitive(c.puede_instalar)
        self.btn_close.set_label(tr("install_confirm_window.cancelar"))
        self._updating = False

    # ------------------------------------------------------------------------------------------------------------------ opciones
    def _on_origin_toggled(self, btn: Gtk.CheckButton) -> None:
        if self._updating:
            return
        self.flow.confirmar_origen = btn.get_active()
        c = self.flow.confirmation
        self.btn_install.set_sensitive(bool(c and c.puede_instalar))

    def _on_option_toggled(self, *_) -> None:
        """Cambiar la línea destino o el FBX cambia el plan: hay que proponer de nuevo (la confirmación que se vio era de otro plan)."""
        if self._updating:
            return
        if self.chk_linea is not None:
            self.flow.como_linea = self.chk_linea.get_active()
        if self.chk_fbx is not None:
            self.flow.allow_fbx = self.chk_fbx.get_active()
        self.propose()

    # ------------------------------------------------------------------------------------------------------------------ instalar
    def _on_install(self, *_) -> None:
        """Recién acá se escribe: la persona apretó «Instalar» con la confirmación a la vista."""
        c = self.flow.confirmation
        if c is None or not c.puede_instalar:
            return
        self.btn_close.set_sensitive(False)
        self._start(self.flow.task_install(acepto=True, notify=self._notify), self._after_install)

    def _after_install(self, t: CO.Task) -> None:
        self.btn_close.set_sensitive(True)
        if t.status != CO.DONE:
            self._show_failure(tr("install_confirm_window.instalar_error", error=t.error_text))
            return
        rep = t.result
        if self.on_installed is not None:
            try:
                self.on_installed(rep.results)
            except Exception:                                  # noqa: BLE001 — refrescar la lista de quien abrió no puede esconder el informe
                pass
        self._show_report(rep)

    def _show_report(self, rep: IC.Report) -> None:
        self._clear()
        self.lbl_title.set_text(tr("install_confirm_window.resultado_titulo", id=self.flow.name))
        self.body.append(_label("\n".join(rep.resumen), css=("success",)))
        self.body.append(_label(tr("install_confirm_window.carpeta", carpeta=CP.short_path(rep.carpeta)), css=("dim-label",)))
        self._append_catalog_actions(rep.carpeta)
        self.body.append(_label(tr("install_confirm_window.verificar_ok" if rep.verificar_ok else "install_confirm_window.verificar_mal"),
                                css=("heading", "success" if rep.verificar_ok else "error"), selectable=False))
        ex = Gtk.Expander(label=tr("install_confirm_window.detalle_verificar"), expanded=not rep.verificar_ok)
        ex.set_child(_label("\n".join(rep.verificar)))
        self.body.append(ex)
        if rep.cobertura:
            ex = Gtk.Expander(label=tr("install_confirm_window.cobertura_titulo"))
            ex.set_child(_label("\n".join(rep.cobertura)))
            self.body.append(ex)
        self.btn_install.set_visible(False)
        if self.btn_change is not None:
            self.btn_change.set_visible(False)
        self.btn_close.set_label(tr("install_confirm_window.cerrar"))

    def _append_catalog_actions(self, carpeta: str) -> None:
        """Bajo la carpeta del informe: «Abrir carpeta» y, si el catálogo no está abierto en la ventana principal, «Usar este catálogo»."""
        if not carpeta:
            return
        opened = bool(self.is_open is not None and self.is_open(carpeta))
        note = _label(tr("install_confirm_window.catalogo_abierto"), css=("success",), selectable=False)
        note.set_visible(opened)
        self.body.append(note)
        row = Gtk.Box(spacing=6, halign=Gtk.Align.START)
        btn_folder = Gtk.Button(label=tr("install_confirm_window.abrir_carpeta"))
        btn_folder.connect("clicked", lambda *_: CP.open_folder(self, carpeta))
        row.append(btn_folder)
        if self.on_use is not None:
            btn_use = Gtk.Button(label=tr("install_confirm_window.usar_catalogo"), visible=not opened)
            btn_use.add_css_class("suggested-action")

            def use(*_):
                if self.on_use(carpeta):
                    btn_use.set_visible(False)
                    note.set_visible(True)

            btn_use.connect("clicked", use)
            row.append(btn_use)
        self.body.append(row)

    # ------------------------------------------------------------------------------------------------------------------ cierre
    def _on_close(self, *_) -> bool:
        """Cerrar o cancelar antes de «Instalar» no escribe nada. Mientras se escribe el catálogo no se cierra (la instalación no se corta a la mitad)."""
        if self.flow.stage == IC.INSTALANDO and self._task is not None and not self._task.finished:
            return True
        self._closed = True
        if self._task is not None:
            self._task.cancel()
        self.flow.close()                                          # un zip heredado deja una carpeta de trabajo: se borra
        return False


__all__ = ["InstallConfirmDialog"]
