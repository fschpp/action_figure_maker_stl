"""Ventana principal GTK4: visor 3D (Gtk.GLArea + moderngl) y barra lateral de planos.

Capa fina sobre `Controller` (toda la lógica está ahí y se prueba sin pantalla). Esta capa solo
traduce eventos de GTK (ratón, teclas, botones, diálogos) y dibuja con el contexto GL del GLArea.
"""
from __future__ import annotations
from ..i18n import LANGUAGES, get_language, loc, lz, set_language, tr

import os
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from ..head import MIN_BASE_IOU, REPLACEMENT_UPS  # noqa: E402
from .catalog_manager import can_retune_joint, find_piece, piece_label  # noqa: E402
from .controller import EXPORT_ONLY_PARAMS, JOINT_PREFIX, TRIM_OP_LABELS, TRIM_SHAPES, Controller, Mode  # noqa: E402
from ..progress import CancelToken, TaskCancelled
from . import param_meta as PM
from . import param_tooltip
from . import carpetas as _carpetas
from . import settings as _settings
from .progress_panel import ProgressPanel  # noqa: E402
from .render import SceneRenderer  # noqa: E402
from .session import CatalogNeeded  # noqa: E402
from . import mode_bar  # noqa: E402
from .steps import STEPS, plane_panel, rail  # noqa: E402
from .ui_consts import HEAD_ADJUST_ATTR, TRIM_OPS as _TRIM_OPS  # noqa: E402
from .widgets import no_scroll_change as _no_scroll_change  # noqa: E402
from .viewcube import ViewCube, interpolate_view, view_angles  # noqa: E402


def _rgba(hex_text: str) -> Gdk.RGBA:
    c = Gdk.RGBA()
    c.parse(hex_text)
    return c


def _hex_of(rgba: Gdk.RGBA) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(int(round(max(0.0, min(1.0, v)) * 255)) for v in (rgba.red, rgba.green, rgba.blue)))

DRAG_THRESHOLD_PX = 4.0
# flechas -> (derecha, arriba) sobre la cara de contacto vista de frente
_ARROWS = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, 1), Gdk.KEY_Down: (0, -1)}
_MODE_TITLES = {Mode.VIEW: "", Mode.CROWN: lz("window.marcando_coronilla"), Mode.SYMMETRY: lz("window.plano_de_simetria"),
                Mode.LIMB_PLANE: lz("window.plano_de_un_miembro"), Mode.NECK_PLANE: lz("window.plano_del_cuello"), Mode.HEAD_CUT_PLANE: lz("window.corte_de_la_base_de_la"), Mode.WEAPON_CUT_PLANE: lz("window.corte_del_mango_del_arma"), Mode.WAIST_PLANE: lz("window.plano_de_la_cintura"), Mode.HAND_EXTRACT: lz("window.muneca_extraer_mano"), Mode.HAND_PLACE: lz("window.muneca_pegar_mano_estandar"), Mode.FOOT_EXTRACT: lz("window.tobillo_extraer_pie"), Mode.FOOT_PLACE: lz("window.tobillo_pegar_pie_estandar"), Mode.POLYGON: lz("window.dibujando_silueta"),
                Mode.GRIP_PLANE: lz("window.agarre_plano_de_la_empunadura"), Mode.GRIP_CENTER: lz("window.agarre_centro_del_taladro"), Mode.GRIP_END: lz("window.agarre_centro_al_final"),
                Mode.PIN: lz("window.colocando_pasador"), Mode.TRIM_PICK: lz("window.colocando_recorte"),
                Mode.JOINT_PLANE: lz("window.plano_de_articulacion"), Mode.JOINT_AXIS: lz("window.colocando_eje_de_bisagra"),
                Mode.JOINT_LINES: lz("window.codo_con_2_lineas_de_frente"), Mode.JOINT_SIDE: lz("window.guias_de_la_articulacion_de_costado"),
                Mode.FLAT_PLANE: lz("window.corte_con_la_cama_de_impresion"),
                Mode.FLOOR_CUT: lz("window.corte_paralelo_al_piso"),
                Mode.HEAD_PIN: lz("window.pasador_del_cuello_de_costado"), Mode.WAIST_PIN: lz("window.pasador_de_la_cintura_de_costado")}


TAB_FIGURA, TAB_PLANOS, TAB_CATALOGO, TAB_MIEMBROS, TAB_RECORTES, TAB_PARAMS, TAB_GENERAR = range(7)
CUBE_PX = 120
PAGE_MIN_W = 340              # ancho mínimo de una pestaña del panel lateral; si el contenido es más ancho, scroll horizontal
VIEW_ANIM_S = 0.25            # duración de la animación al elegir una vista en el cubo
_CSS = b"""
.afm-section-title { font-weight: 700; padding: 4px 0; border-bottom: 1px solid alpha(currentColor, 0.2); }
.afm-sub-title { font-weight: 600; opacity: 0.85; padding: 2px 0; }
.afm-help { background: alpha(currentColor, 0.08); border-left: 3px solid alpha(currentColor, 0.45);
            border-radius: 4px; padding: 6px 8px; }
.afm-banner { background: alpha(#f5c211, 0.30); padding: 6px 10px; border-bottom: 1px solid alpha(currentColor, 0.2); }
.afm-modified { font-weight: 700; }
.afm-diagram { border: 1px solid alpha(currentColor, 0.25); border-radius: 6px; margin: 6px 10px 0 10px; padding: 4px 8px; }
.afm-param-group { border: 1px solid alpha(currentColor, 0.2); border-radius: 6px; padding: 0 6px; }
.afm-param-group > title { padding: 2px 0; }
.afm-help-icon { opacity: 0.75; }
.afm-help-text { font-size: 0.9em; opacity: 0.9; }
.afm-task { font-weight: 600; }
.afm-cube-btn { color: #e6e8ec; background: alpha(#000, 0.35); border-radius: 6px; padding: 2px 10px; min-height: 0; }
.afm-cube-btn:hover { background: alpha(#00ae42, 0.8); }
.afm-mode-bar { color: #e6e8ec; background: alpha(#000, 0.55); border-radius: 8px; padding: 6px 12px; }
.afm-mode-title { font-weight: 700; }
.afm-thumb { border-radius: 6px; background: alpha(currentColor, 0.06); }
.afm-step-glyph { font-weight: 700; min-width: 1.4em; }
.afm-step-title { font-weight: 600; }
.afm-step-detail { font-size: 0.85em; opacity: 0.85; }
.afm-step-ok { color: #2ec27e; }
.afm-step-warn { color: #e5a50a; }
.afm-step-stale { color: #e66100; }
.afm-step-ready { color: #3584e4; }
.afm-step-bad { color: #e01b24; }
.afm-step-todo, .afm-step-info { opacity: 0.7; }
button:disabled, spinbutton:disabled, checkbutton:disabled, dropdown:disabled, switch:disabled { opacity: 0.65; }
"""


class _SwitchValue:
    """Hace que un `Gtk.Switch` se lea como un spin (`get_value` / `set_value` en 0 o 1): el resto de la ventana sincroniza ambos igual."""

    def __init__(self, switch: Gtk.Switch):
        self.switch = switch

    def get_value(self) -> float:
        return 1.0 if self.switch.get_active() else 0.0

    def set_value(self, v: float) -> None:
        self.switch.set_active(v >= 0.5)




class MainWindow(Gtk.ApplicationWindow):
    _catalog_win = None                                # ventana «Administrar catálogo» abierta (una sola)
    _vehicle_win = None                                # ventana «Vehículo» abierta (una sola)
    _online_win = None                                 # ventana «Explorar catálogos en línea…» abierta (una sola)
    _prop_win = None                                   # ventana «Comparar proporciones con un patrón» abierta (una sola)
    _build_win = None                                  # ventana «Armar figura desde catálogo» abierta (una sola)

    def __init__(self, app: Gtk.Application, ctrl: Controller):
        super().__init__(application=app, title=tr("window.action_figure_maker"), default_width=1240, default_height=780)
        self._ajustar_a_pantalla()
        self.ctrl = ctrl
        self.ctrl.on_change = self._refresh
        self.ctrl.defer_history = True                   # el historial de deshacer se registra tras una pausa (agrupa arrastres y giros de spin)
        self._hist_timer = 0
        self._jb_timer = 0                               # temporizador del cálculo de la simulación (ver `_joint_busy_sync`)
        self._task_serial = 0                            # cuenta de tareas: el plegado del progreso no pisa una tarea nueva
        # los cálculos largos del controlador (vista previa de la articulación) corren en un hilo y vuelven por acá
        self.ctrl.call_in_main = lambda f, *a: GLib.idle_add(lambda: (f(*a), False)[1])
        self.ctrl.pose_tex_launcher = lambda: GLib.idle_add(self._start_pose_texture)    # la textura de la pose se hornea en un hilo, con barra de avance
        self._joint_names: list[str] = []
        self.mgl = None
        self.scene: SceneRenderer | None = None
        self._gl_retry_logged = False
        self._updating = False
        self._base_tips: dict = {}              # tooltip original de cada control que `_gate` apaga con un motivo
        self._trim_names: list[str] = []
        self._drag = {"button": 0, "last": (0.0, 0.0), "moved": False, "start": (0.0, 0.0), "pan": False, "vertex": False}

        self._install_css()
        self._last_mode = self.ctrl.mode
        self._tab_return: tuple[int, int] | None = None     # (pestaña de origen, pestaña a la que se saltó): ver `mode_bar.follow_mode_tab`
        self.set_titlebar(self._build_header())
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True)
        paned.set_start_child(self._build_viewer())
        paned.set_end_child(self._build_sidebar())
        paned.set_resize_start_child(True)
        paned.set_shrink_start_child(False)
        paned.set_resize_end_child(False)
        paned.set_shrink_end_child(False)
        paned.set_vexpand(True)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(self._build_stale_banner())
        root.append(paned)
        root.append(Gtk.Separator())
        root.append(self._build_status())
        self.set_child(root)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        self._refresh()

    def _ajustar_a_pantalla(self) -> None:
        """Que el tamaño inicial entre en la pantalla (con margen para bordes y barra de tareas), sin bajar del mínimo de la ventana."""
        try:
            mons = Gdk.Display.get_default().get_monitors()
            g = mons.get_item(0).get_geometry()
        except Exception:      # noqa: BLE001  (sin monitor: queda el tamaño por defecto)
            return
        w = max(1000, min(1240, g.width - 60))
        h = max(560, min(780, g.height - 120))
        self.set_default_size(w, h)

    # ------------------------------------------------------------ construcción
    @staticmethod
    def _install_css() -> None:
        prov = Gtk.CssProvider()
        prov.load_from_data(_CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    @staticmethod
    def _icon_button(icon: str, label: str, tip: str, cb) -> Gtk.Button:
        """Botón de la cabecera con ícono y texto."""
        content = Gtk.Box(spacing=6)
        content.append(Gtk.Image.new_from_icon_name(icon))
        content.append(Gtk.Label(label=label))
        b = Gtk.Button(child=content)
        b.set_tooltip_text(tip)
        b.connect("clicked", cb)
        return b

    def _build_header(self) -> Gtk.HeaderBar:
        bar = Gtk.HeaderBar()
        # «Abrir ▾»: STL, proyecto o figura armada solo con piezas de catálogo (antes eran tres botones sueltos)
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        popover = Gtk.Popover(child=pop_box)
        self.btn_open = []

        def entry(label: str, tip: str, cb) -> Gtk.Button:
            b = Gtk.Button(label=label, halign=Gtk.Align.FILL)
            b.add_css_class("flat")
            b.get_child().set_halign(Gtk.Align.START)
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda *_: (popover.popdown(), cb()))
            pop_box.append(b)
            return b

        self.btn_open.append(entry(tr("window.abrir_stl_2"), tr("window.carga_el_cuerpo_de_la_figura"), lambda: self._on_open_stl()))
        self.btn_open.append(entry(tr("window.abrir_proyecto_2"), tr("window.retoma_un_archivo_proyecto_guardado"), lambda: self._on_open_project()))
        self.btn_build_cat = entry(tr("window.armar_desde_catalogo"),
                                   tr("window.figura_nueva_solo_con_piezas_del"),
                                   lambda: self._on_catalog_build())
        self.btn_vehicle = entry(tr("window.vehiculo_menu"), tr("window.vehiculo_menu_tip"), lambda: self._on_vehicle())
        self.menu_open = Gtk.MenuButton(popover=popover)
        self.menu_open.set_child(self._menu_content("document-open-symbolic", tr("window.abrir")))
        self.menu_open.set_tooltip_text(tr("window.abrir_un_stl_un_proyecto_o"))
        bar.pack_start(self.menu_open)
        self.btn_new = self._icon_button("document-new-symbolic", tr("window.nuevo"), tr("window.descarta_la_figura_cargada_y_vuelve"),\
                                         lambda *_: self._on_new())
        bar.pack_start(self.btn_new)
        self.btn_undo = Gtk.Button(icon_name="edit-undo-symbolic")
        self.btn_undo.connect("clicked", lambda *_: self.ctrl.undo())
        self.btn_redo = Gtk.Button(icon_name="edit-redo-symbolic")
        self.btn_redo.connect("clicked", lambda *_: self.ctrl.redo())
        for b in (self.btn_undo, self.btn_redo):
            bar.pack_start(b)
        self.btn_save = self._icon_button("document-save-symbolic", tr("common.guardar"), tr("window.guarda_el_proyecto_sobrescribe_el_proyecto"),
                                          self._on_save_project)
        self.menu_lang = self._build_language_menu()
        bar.pack_end(self.menu_lang)
        bar.pack_end(self.btn_save)
        self.btn_save_as = Gtk.Button(icon_name="document-save-as-symbolic", tooltip_text=tr("window.guardar_una_copia_del_proyecto_con"))
        self.btn_save_as.connect("clicked", self._on_save_project_as)
        bar.pack_end(self.btn_save_as)
        self.btn_export = self._icon_button("document-send-symbolic", tr("window.exportar"),
                                            tr("window.genera_y_guarda_las_piezas_para"), lambda *_: self._on_export())
        bar.pack_end(self.btn_export)                 # queda a la izquierda de «Guardar»
        return bar

    def _build_language_menu(self) -> Gtk.MenuButton:
        """«Idioma»: español, inglés o portugués. Al elegir uno la ventana se vuelve a armar en ese idioma (no se pierde la figura)."""
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        popover = Gtk.Popover(child=pop_box)
        self.btn_lang = {}
        current = get_language()
        for code, name in LANGUAGES.items():
            b = Gtk.Button(label=("✓ " if code == current else "    ") + name, halign=Gtk.Align.FILL)
            b.add_css_class("flat")
            b.get_child().set_halign(Gtk.Align.START)
            b.connect("clicked", lambda _b, c=code: (popover.popdown(), self._on_language(c)))
            pop_box.append(b)
            self.btn_lang[code] = b
        menu = Gtk.MenuButton(popover=popover)
        menu.set_child(self._menu_content("preferences-desktop-locale-symbolic", current.upper()))
        menu.set_tooltip_text(tr("window.idioma_de_la_interfaz"))
        return menu

    def _on_language(self, code: str) -> None:
        """Cambia el idioma de la interfaz en caliente (lo recuerda para el próximo arranque)."""
        if code == get_language():
            return
        if self.ctrl.busy:
            self.ctrl._changed(tr("window.espera_a_que_termine_la_tarea_para_cambiar_el_idioma"), scene=False)
            return
        app = self.get_application()
        if hasattr(app, "switch_language"):
            app.switch_language(code)

    @staticmethod
    def _menu_content(icon: str, label: str) -> Gtk.Widget:
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Image.new_from_icon_name(icon))
        box.append(Gtk.Label(label=label))
        return box

    def _build_viewer(self) -> Gtk.Widget:
        self.gl = Gtk.GLArea()
        self.gl.set_required_version(3, 3)
        if sys.platform == "win32":                 # OpenGL de escritorio: el visor usa GLSL 330, que GLES no admite
            self.gl.set_allowed_apis(Gdk.GLAPI.GL)
        self.gl.set_has_depth_buffer(True)
        self.gl.set_hexpand(True)
        self.gl.set_vexpand(True)
        self.gl.set_size_request(480, 360)
        self.gl.set_focusable(True)
        self.gl.connect("realize", self._on_realize)
        self.gl.connect("unrealize", self._on_unrealize)
        self.gl.connect("render", self._on_render)

        drag = Gtk.GestureDrag()
        drag.set_button(0)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.gl.add_controller(drag)

        hover = Gtk.EventControllerMotion()
        hover.connect("motion", self._on_gl_motion)
        hover.connect("leave", self._on_gl_leave)
        self.gl.add_controller(hover)
        self._hover_pos: tuple[float, float] | None = None
        self._hover_timer = 0

        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._on_scroll)
        self.gl.add_controller(scroll)

        overlay = Gtk.Overlay()
        overlay.set_child(self.gl)
        overlay.add_overlay(self._build_view_cube())
        overlay.add_overlay(mode_bar.build(self))
        return overlay

    def _build_view_cube(self) -> Gtk.Widget:
        """Cubo de vista (arriba a la derecha del visor): clic = ir a esa vista, arrastrar = orbitar."""
        self.view_cube = ViewCube(CUBE_PX)
        self._cube_pointer: tuple[float, float] | None = None
        self._cube_drag = {"last": (0.0, 0.0), "moved": False, "start": (0.0, 0.0)}
        self._anim_id = 0
        self.cube_area = Gtk.DrawingArea(content_width=CUBE_PX, content_height=CUBE_PX,
                                         halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.cube_area.set_draw_func(self._draw_cube)
        self.cube_area.set_tooltip_text(tr("window.cubo_de_vista_clic_en_una"))
        drag = Gtk.GestureDrag()
        drag.set_button(1)
        drag.connect("drag-begin", self._on_cube_drag_begin)
        drag.connect("drag-update", self._on_cube_drag_update)
        drag.connect("drag-end", self._on_cube_drag_end)
        self.cube_area.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_cube_motion)
        motion.connect("leave", self._on_cube_leave)
        self.cube_area.add_controller(motion)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, halign=Gtk.Align.END, valign=Gtk.Align.START)
        for side in ("end", "top"):
            getattr(box, f"set_margin_{side}")(10)
        box.append(self.cube_area)
        self.btn_frame = Gtk.Button(label=tr("window.encuadrar"), halign=Gtk.Align.CENTER, tooltip_text=tr("window.encuadrar_la_figura_en_el_visor"))
        self.btn_frame.add_css_class("afm-cube-btn")
        self.btn_frame.connect("clicked", lambda *_: self._frame())
        box.append(self.btn_frame)
        return box

    def _build_stale_banner(self) -> Gtk.Widget:
        """Franja superior: la figura generada ya no vale porque cambió el proyecto (aparece sola, sin abrir otra pestaña)."""
        row = Gtk.Box(spacing=8)
        row.add_css_class("afm-banner")
        lbl = Gtk.Label(label=tr("window.la_figura_generada_quedo_desactualizada_ca"),
                        xalign=0, hexpand=True, wrap=True)
        self.btn_stale_gen = Gtk.Button(label=tr("window.generar_de_nuevo"))
        self.btn_stale_gen.add_css_class("suggested-action")
        self.btn_stale_gen.connect("clicked", lambda *_: self._on_generate())
        row.append(lbl)
        row.append(self.btn_stale_gen)
        self.stale_banner = Gtk.Revealer(child=row, reveal_child=False, transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        return self.stale_banner

    def _build_status(self) -> Gtk.Widget:
        """Panel «Estado» al pie de la ventana: alto fijo de 2 líneas de texto (con scroll y tooltip si el mensaje es más largo)."""
        self.status_view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                        left_margin=8, right_margin=8, top_margin=4, bottom_margin=4)
        self._status_buf = self.status_view.get_buffer()
        click = Gtk.GestureClick()                            # clic en el estado = ir al próximo paso pendiente (R1)
        click.connect("released", lambda *_: rail.go_next_pending(self))
        self.status_view.add_controller(click)
        self.status_view.set_cursor_from_name("pointer")
        self._status_buf.create_tag("dim", foreground="gray", style=Pango.Style.ITALIC)
        self._status_text: tuple[str, str] | None = None
        line_h = self.status_view.create_pango_layout("Ag").get_pixel_size()[1]
        height = 2 * line_h + 8 + 2                              # 2 líneas: el mensaje y los pendientes (el texto completo va en el tooltip)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                      vexpand=False, propagate_natural_height=False)
        scroller.set_min_content_height(height)
        scroller.set_max_content_height(height)
        scroller.set_size_request(-1, height)
        scroller.set_child(self.status_view)
        self.progress_panel = ProgressPanel()                # porcentaje, tarea en curso, pendientes y tiempo estimado
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.progress_panel)
        body.append(scroller)
        self._task: dict | None = None                       # tarea larga en curso (ver `_run_task`)
        self.spinner = Gtk.Spinner(visible=False)
        self.lbl_task = Gtk.Label(xalign=0)
        self.lbl_task.add_css_class("afm-task")
        head = Gtk.Box(spacing=6)
        head.append(Gtk.Label(label=tr("common.estado")))
        head.append(self.spinner)
        head.append(self.lbl_task)
        self.btn_task_cancel = Gtk.Button(label=tr("common.cancelar"), visible=False)
        self.btn_task_cancel.set_tooltip_text(tr("window.corta_la_tarea_cuando_termine_el"))
        self.btn_task_cancel.connect("clicked", lambda *_: self._on_task_cancel())
        head.append(self.btn_task_cancel)
        frame = Gtk.Frame()
        frame.set_label_widget(head)
        for side in ("start", "end", "bottom"):
            getattr(frame, f"set_margin_{side}")(6)
        frame.set_child(body)
        return frame

    def _set_status(self, message: str, problems: str) -> None:
        if self._status_text == (message, problems):          # no se pisa el scroll si no cambió nada
            return
        self._status_text = (message, problems)
        self.status_view.set_tooltip_text(message + (("\n" + problems + ('\n' + tr("window.clic_ir_al_proximo_paso_pendiente"))) if problems else ""))
        buf = self._status_buf
        buf.set_text(message)
        if problems:
            buf.insert_with_tags_by_name(buf.get_end_iter(), "\n" + problems, "dim")

    def _build_sidebar(self) -> Gtk.Widget:
        """Pestañas por tema (como Bambu Studio); cada pestaña tiene secciones y subsecciones plegables (ver `gui/steps`)."""
        self.tabs = Gtk.Notebook(scrollable=True, tab_pos=Gtk.PositionType.TOP)
        self.tabs.set_size_request(400, -1)
        self.tabs.set_show_tabs(False)                # las páginas se eligen en el riel de pasos (etapa 5b); el Notebook sigue siendo el contenedor
        for step in STEPS:
            step.build(self)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.append(plane_panel.build(self))        # lista de planos fija, siempre a la vista (etapa 4b)
        body = Gtk.Box(spacing=4)
        body.set_vexpand(True)
        body.append(rail.build(self))                # riel de pasos con su estado (etapa 5b)
        self.tabs.set_vexpand(True)
        self.tabs.set_hexpand(True)
        body.append(self.tabs)
        side.append(body)
        return side

    def _joint_spin(self, sec: Gtk.Box, label: str, lo: float, hi: float, step: float, digits: int, on_change) -> Gtk.SpinButton:
        row = Gtk.Box(spacing=6)
        row.append(Gtk.Label(label=label, xalign=0, hexpand=True, wrap=True))
        spin = Gtk.SpinButton.new_with_range(lo, hi, step)
        spin.set_digits(digits)
        spin.connect("value-changed", lambda b: None if self._updating or self._jprev_name() is None
                     else on_change(self._jprev_name(), b.get_value()))
        row.append(spin)
        sec.append(row)
        return spin

    def _jprev_name(self) -> str | None:
        i = self.dd_jprev.get_selected()
        return self._joint_names[i] if 0 <= i < len(self._joint_names) else None

    def _on_jprev_choice(self, *_a) -> None:
        if self._updating:
            return
        if self.ctrl.show_joint_preview and self._jprev_name() is not None:
            self.ctrl.set_joint_preview(self._jprev_name(), True)     # cambió de articulación: se recalcula
        else:
            self._refresh()

    def _refresh_joint_preview(self) -> None:
        """Lista de articulaciones, controles de la vista previa y su texto (se llama dentro de `_refresh`)."""
        ctrl = self.ctrl
        names = ctrl.session.preview_names() if ctrl.loaded else []
        if names != self._joint_names:
            keep = self._jprev_name()
            self._joint_names = names
            self.dd_jprev.set_model(Gtk.StringList.new([n.capitalize() for n in names] or [tr("common.ninguna")]))
            self.dd_jprev.set_selected(names.index(keep) if keep in names else 0)
        if ctrl.show_joint_preview and ctrl._jp["name"] in names:
            self.dd_jprev.set_selected(names.index(ctrl._jp["name"]))
        name = self._jprev_name()
        has = name is not None
        hip = has and ctrl.is_hip_preview(name)               # la cadera se ve girar, no se ajusta acá
        editable = has and ctrl.joint_editable(name)          # la de una pieza de catálogo solo se ve
        for w in (self.chk_jprev, self.spin_jflex):
            w.set_sensitive(has)
        for w in (self.spin_jh, self.spin_jtilt, self.btn_jstraight):
            w.set_sensitive(editable)
        self.chk_jprev.set_active(ctrl.show_joint_preview)
        if has:
            vals = [(self.spin_jflex, ctrl._jp["flex"])]
            if not hip:
                vals += [(self.spin_jh, ctrl.joint_height(name)), (self.spin_jtilt, ctrl.joint_plane_side_tilt(name))]
            for spin, val in vals:
                if abs(spin.get_value() - val) > 1e-9:
                    spin.set_value(val)
        if has:
            note = ("" if editable or hip else
                    (tr("window.articulacion_de_la_pieza_de_catalogo") + '\n'))
            self.lbl_jprev.set_text(note + ctrl.joint_preview_status())
        else:
            self.lbl_jprev.set_text(ctrl.no_joint_text() if ctrl.loaded and ctrl.session.catalog_only()
                                    else tr("window.agrega_la_rodilla_o_el_codo"))

    def _tab_page(self, title: str, header: Gtk.Widget | None = None) -> Gtk.Box:
        """Agrega una pestaña con scroll propio y devuelve la caja donde van sus secciones. `header` queda fijo sobre el scroll."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(10)
        # con scroll horizontal «cuando haga falta» la pestaña no impone el ancho de su contenido más ancho a toda la ventana
        # (con NEVER la ventana medía más de 1300 px y se salía de las pantallas chicas)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True, min_content_width=PAGE_MIN_W)
        scroller.set_child(box)
        page: Gtk.Widget = scroller
        if header is not None:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            page.append(header)
            page.append(scroller)
        self.tabs.append_page(page, Gtk.Label(label=title))
        return box

    def _tab_for_mode(self) -> int | None:
        """Pestaña donde están los controles del modo activo (None = no cambiar de pestaña)."""
        mode = self.ctrl.mode
        if mode == Mode.VIEW:
            return None
        if mode == Mode.POLYGON:
            if self.ctrl.trim_cfg:
                return TAB_RECORTES
            # Las siluetas también se empiezan desde la lista de planos («Dibujar silueta»): ahí se queda, no salta a Miembros.
            return None if self.tabs.get_current_page() == TAB_PLANOS else TAB_MIEMBROS
        return {Mode.CROWN: TAB_FIGURA, Mode.PIN: TAB_MIEMBROS, Mode.TRIM_PICK: TAB_RECORTES,
                Mode.FLAT_PLANE: TAB_GENERAR}.get(mode, TAB_PLANOS)

    @staticmethod
    def _button(label: str, cb) -> Gtk.Button:
        b = Gtk.Button(label=label)
        b.connect("clicked", cb)
        return b

    def _record_history(self) -> bool:
        self._hist_timer = 0
        self.ctrl.record_history()
        self._sync_undo_buttons()
        self._sync_title()                                 # el «*» de cambios sin guardar sigue al historial
        return False

    def _sync_title(self) -> None:
        ctrl = self.ctrl
        title = tr("window.action_figure_maker")
        if ctrl.session.stl_path:
            title += " — " + os.path.basename(ctrl.session.stl_path)
        if ctrl.dirty:
            title = "* " + title                           # cambios sin guardar en el proyecto
        if ctrl.mode == Mode.POLYGON and ctrl.trim_cfg:
            mode_title = "  " + tr("window.dibujando_recorte")
        else:
            mode_title = loc(_MODE_TITLES[ctrl.mode])
            mode_title = "  " + mode_title if mode_title else ""
        self.set_title(title + mode_title)
        mode_bar.update(self, mode_title.strip(" ·"))

    def _sync_undo_buttons(self) -> None:
        ctrl, h = self.ctrl, self.ctrl.history
        why = ctrl.undo_blocked() or (None if h.can_undo else tr("window.no_hay_nada_para_deshacer"))
        self.btn_undo.set_sensitive(why is None)
        self.btn_undo.set_tooltip_text(why or ((tr("window.deshacer") + ' ') + h.undo_label if h.undo_label else tr("window.deshacer_ctrl_z")))
        why = ctrl.undo_blocked() or (None if h.can_redo else tr("window.no_hay_nada_para_rehacer"))
        self.btn_redo.set_sensitive(why is None)
        self.btn_redo.set_tooltip_text(why or ((tr("window.rehacer") + ' ') + h.redo_label if h.redo_label else tr("window.rehacer_ctrl_mayus_z")))

    def _param_row(self, key: str, label: str, lo: float, hi: float, step: float, digits: int) -> Gtk.Box:
        """Fila de un parámetro: etiqueta corta (la explicación va al tooltip), spin o interruptor y «restaurar» si se modificó."""
        label = loc(label)
        short, hint = PM.split_label(label)
        if key in EXPORT_ONLY_PARAMS:
            hint = (hint + " " if hint else "") + tr("window.se_aplica_al_exportar_no_obliga")
        row = Gtk.Box(spacing=6)
        lbl = Gtk.Label(label=short, xalign=0, hexpand=True, wrap=True)
        param_tooltip.attach(lbl, key, short, hint, self.ctrl.get_param, self.ctrl.param_default, lo, hi, digits)   # cuadro flotante con la explicación y el dibujo
        click = Gtk.GestureClick()                                          # clic en la etiqueta: el diagrama anima el parámetro
        click.connect("pressed", lambda *_, k=key: self.param_diagram.animate(k))
        lbl.add_controller(click)
        lbl.set_cursor_from_name("pointer")
        row.append(lbl)
        reset = Gtk.Button(icon_name="document-revert-symbolic", visible=False, valign=Gtk.Align.CENTER)
        reset.add_css_class("flat")
        reset.connect("clicked", lambda *_, k=key: self.ctrl.reset_param(k))
        row.append(reset)
        if PM.is_boolean(key):
            sw = Gtk.Switch(valign=Gtk.Align.CENTER)
            self._diagram_on_focus(sw, key)
            sw.set_active(self.ctrl.get_param(key) >= 0.5)
            sw.connect("notify::active", lambda w, _p, k=key: None if self._updating else self.ctrl.set_param(k, 1.0 if w.get_active() else 0.0))
            row.append(sw)
            self.param_spins[key] = _SwitchValue(sw)
        else:
            spin = Gtk.SpinButton.new_with_range(lo, hi, step)
            spin.set_digits(digits)
            spin.set_width_chars(6)
            self.param_size_group.add_widget(spin)                          # todos los campos con el mismo ancho, como en un cuadro CAD
            self._diagram_on_focus(spin, key)
            spin.set_value(self.ctrl.get_param(key))
            spin.connect("value-changed", lambda b, k=key: None if self._updating else self.ctrl.set_param(k, b.get_value()))
            row.append(spin)
            self.param_spins[key] = spin
        self.param_rows[key] = {"row": row, "label": lbl, "reset": reset, "text": label}
        return row

    def _diagram_on_focus(self, widget: Gtk.Widget, key: str) -> None:
        """Al enfocar el control de un parámetro el diagrama pasa a su escena y lo resalta."""
        fc = Gtk.EventControllerFocus()
        fc.connect("enter", lambda *_: self.param_diagram.set_active(key))
        widget.add_controller(fc)

    def _sync_param_marks(self) -> None:
        """Marca en negrita los parámetros modificados, muestra su «restaurar» (con el valor por defecto) y el resumen."""
        ctrl = self.ctrl
        mods = 0
        for key, info in self.param_rows.items():
            mod = ctrl.param_modified(key)
            mods += mod
            info["reset"].set_visible(mod)
            if mod:
                d = ctrl.param_default(key)
                info["reset"].set_tooltip_text(tr("window.restaurar_el_valor_por_defecto") + (tr("common.si") if d >= 0.5 else tr("common.no")) + ")" if PM.is_boolean(key)
                                               else tr("window.restaurar_el_valor_por_defecto_d", d=f"{d:g}"))
                info["label"].add_css_class("afm-modified")
            else:
                info["label"].remove_css_class("afm-modified")
        self.lbl_param_modified.set_text(tr("window.mods_modificado_s_respecto_de_los", mods=mods) if mods else tr("window.todos_con_su_valor_por_defecto"))
        self.btn_param_reset_all.set_sensitive(bool(mods) and not ctrl.busy)
        if getattr(self, "param_diagram", None) is not None:
            self.param_diagram.refresh()

    def _on_param_search(self, text: str) -> None:
        """Filtra las filas por palabras (sin mayúsculas ni acentos); mientras se busca, los grupos con resultados se abren."""
        any_shown = False
        for key, info in self.param_rows.items():
            if PM.group_of(key) not in self.param_group_exp:       # la fila de «Sin soportes» (en Generar) no se filtra
                continue
            vis = PM.matches(text, key, info["text"])
            info["row"].set_visible(vis)
            any_shown = any_shown or vis
        searching = bool(text.strip())
        for name, (exp, default) in self.param_group_exp.items():
            has = any(PM.group_of(k) == name and i["row"].get_visible() for k, i in self.param_rows.items())
            exp.set_visible(has)
            exp.set_expanded(has if searching else default)
        self.lbl_param_none.set_visible(searching and not any_shown)

    def _gate(self, widgets, why: str | None) -> None:
        """Habilita los controles si `why` es None; si no, los apaga y deja el motivo en el tooltip.

        Al habilitarse vuelven a su tooltip original (el primero que tuvieron), así el motivo no queda pegado.
        """
        if not isinstance(widgets, (list, tuple)):
            widgets = (widgets,)
        for w in widgets:
            if w not in self._base_tips:
                self._base_tips[w] = w.get_tooltip_text()
            w.set_sensitive(why is None)
            w.set_tooltip_text(why if why is not None else self._base_tips[w])

    # --------------------------------------------------------------- refresco
    def _refresh(self) -> None:
        ctrl = self.ctrl
        self._updating = True
        try:
            for key, spin in self.param_spins.items():
                if abs(spin.get_value() - ctrl.get_param(key)) > 1e-9:
                    spin.set_value(ctrl.get_param(key))
            self._sync_param_marks()
            self._refresh_color()
            self._refresh_bambu()
            # la altura se sincroniza solo cuando cambia en el proyecto (abrir proyecto, aplicar): lo tipeado no se pisa
            ref = ctrl.session.project.params.ref_height
            if abs(ref - self._shown_height) > 1e-9:
                self._shown_height = ref
                self.spin_height.set_value(ref)
            probs = ctrl.problems()
            self._set_status(ctrl.message, (tr("window.pendiente") + ' ') + "; ".join(probs) if probs else tr("window.siluetas_completas"))
            if ctrl.mode != self._last_mode:                 # al empezar una tarea, mostrar la pestaña con sus controles
                self._last_mode = ctrl.mode
                # Desde Planos (p. ej. el botón «Pasador» de la lista) se salta a la pestaña de la herramienta y, al terminar, se vuelve.
                page, self._tab_return = mode_bar.follow_mode_tab(ctrl.mode == Mode.VIEW, self._tab_for_mode(), self.tabs.get_current_page(),
                                                                  TAB_PLANOS, getattr(self, "_tab_return", None))
                if page is not None:
                    self.tabs.set_current_page(page)
            self._sync_title()
            loaded = ctrl.loaded
            gate = self._gate
            self.stale_banner.set_reveal_child(ctrl.outcome_stale)
            self.btn_stale_gen.set_sensitive(ctrl.blocked("generate") is None)
            self._sync_undo_buttons()
            if not self._hist_timer:                       # registra el estado una vez que pasó la ráfaga de cambios
                self._hist_timer = GLib.timeout_add(300, self._record_history)
            gate((self.btn_crown, self.btn_sym, self.btn_sym_auto, self.dd_front, self.chk_side,
                  self.chk_over, self.spin_over), ctrl.blocked("stl"))
            gate(self.btn_new, ctrl.blocked("open"))
            gate((self.btn_save, self.btn_save_as), ctrl.blocked("save"))
            gate(self.btn_grip, ctrl.blocked("grip"))
            gate(self.btn_grip_hand, ctrl.blocked("grip_hand"))
            gate(self.btn_grip_catalog, ctrl.blocked("grip_catalog"))
            gate(self.btn_grip_plate, ctrl.blocked("grip_plate"))
            txt = ctrl.grip_summary()
            if self.lbl_grip.get_text() != txt:           # no pisar la selección del texto en cada refresco
                self.lbl_grip.set_text(txt)
            ws = ctrl.weapon
            has_w = ws is not None and ws.loaded
            free = has_w and not ctrl.busy
            gate((self.spin_weapon_len, self.spin_weapon_scale, self.btn_weapon_cut, self.chk_weapon_roll, self.ent_weapon_id,
                  self.chk_weapon_ver), ctrl.blocked("weapon"))
            self.btn_weapon_open.set_sensitive(not ctrl.busy)
            self.btn_weapon_flip.set_sensitive(bool(free and ws.spec.cut_points))
            self.spin_weapon_roll.set_sensitive(bool(free and not self.chk_weapon_roll.get_active()))
            self.btn_weapon_save.set_sensitive(bool(free and ws.build is not None))
            self.btn_weapon_close.set_sensitive(bool(ctrl.weapon_active))
            if has_w:
                if abs(self.spin_weapon_len.get_value() - ws.length_mm) > 0.05:
                    self.spin_weapon_len.set_value(ws.length_mm)
                if abs(self.spin_weapon_scale.get_value() - ws.scale) > 1e-4 * max(1.0, ws.scale):
                    self.spin_weapon_scale.set_value(ws.scale)
            if self.chk_weapon_hand.get_active() != ctrl.weapon_show_hand:
                self.chk_weapon_hand.set_active(ctrl.weapon_show_hand)
            txt = ctrl.weapon_summary()
            if self.lbl_weapon.get_text() != txt:
                self.lbl_weapon.set_text(txt)
            self._refill_project_accessories()
            if self.chk_grip_show.get_active() != ctrl.grip_show:
                self.chk_grip_show.set_active(ctrl.grip_show)
            for key, spin in self.grip_spins.items():
                if abs(spin.get_value() - getattr(ctrl.grip_spec, key)) > 1e-9:
                    spin.set_value(getattr(ctrl.grip_spec, key))
            can_pick = ctrl.grip_preview_on and not ctrl.busy
            gate(self.btn_grip_plane, None if can_pick else tr("controller.activa_previsualizar_el_agarre_para_elegir"))
            gate(self.btn_grip_center, None if can_pick and ctrl.grip_manual is not None else tr("controller.primero_elegi_el_plano_del_agarre"))
            gate(self.btn_grip_end, None if can_pick and ctrl.grip_manual_ready else tr("controller.primero_elegi_el_centro_del_agarre"))
            gate(self.btn_grip_end_clear, None if ctrl.grip_manual is not None and ctrl.grip_manual.end_center is not None else tr("planos.agarre_nada_que_quitar"))
            gate(self.btn_grip_clear, None if ctrl.grip_manual is not None else tr("planos.agarre_nada_que_quitar"))
            if self.chk_grip_preview.get_active() != ctrl.grip_preview_on:
                self.chk_grip_preview.set_active(ctrl.grip_preview_on)
            if ctrl.grip_preview_stale and not getattr(self, "_grip_pv_timer", 0):
                self._grip_preview_soon()                          # cambió el canal, la inclinación, el Ø o la mano
            gate(self.btn_open, ctrl.blocked("open"))      # no se cambia de archivo en medio de una tarea
            has_sym = ctrl.session.project.symmetry is not None
            gate((self.btn_arm, self.btn_leg, self.btn_arm_sym, self.btn_leg_sym, self.btn_neck, self.btn_waist, self.btn_hand, self.btn_hand_stl,
                  self.btn_foot, self.btn_foot_stl), ctrl.blocked("sym"))
            gate((self.btn_neck_floor, self.btn_waist_floor), ctrl.blocked("sym"))
            for place, spin in self.spin_floor.items():            # «Altura sobre el piso»: solo con el plano paralelo al piso puesto
                h = ctrl.session.floor_cut_height(place) if loaded else None
                gate(spin, ctrl.blocked(f"floor_cut_{place}"))
                if h is not None:
                    lo, hi = ctrl.session.floor_cut_range()
                    spin.set_range(lo, hi)
                    if abs(spin.get_value() - h) > 1e-9:
                        spin.set_value(h)
            gate((self.btn_hand_invert, self.btn_hand_save, self.btn_hand_drop), ctrl.blocked("hand_extract"))
            placed = ctrl.session.project.hand if loaded else None
            gate((self.btn_hand_flip, self.btn_hand_orig, self.spin_hand_yaw, self.chk_hand_swivel), ctrl.blocked("hand_placed"))
            self.chk_hand_swivel.set_active(placed is not None and placed.join == "giro")
            if placed is not None and abs(self.spin_hand_yaw.get_value() - placed.yaw) > 1e-9:
                self.spin_hand_yaw.set_value(placed.yaw)
            fit = ctrl.hand_fit() if placed is not None else None
            self.lbl_hand_fit.set_text("" if fit is None else
                                       tr("window.muneca_del_modelo_v_mm_de", v=f"{2 * fit['info']['radio_brazo_mm']:.1f}", v2=f"{2 * fit['info']['radio_mano_mm']:.1f}", escalon_mm=f"{fit['info']['escalon_mm']:.1f}"))
            gate((self.btn_foot_invert, self.btn_foot_save, self.btn_foot_drop), ctrl.blocked("foot_extract"))
            placed_foot = ctrl.session.project.foot if loaded else None
            gate((self.btn_foot_flip, self.btn_foot_orig, self.spin_foot_yaw, self.chk_foot_swivel), ctrl.blocked("foot_placed"))
            self.chk_foot_swivel.set_active(placed_foot is not None and placed_foot.join == "giro")
            if placed_foot is not None and abs(self.spin_foot_yaw.get_value() - placed_foot.yaw) > 1e-9:
                self.spin_foot_yaw.set_value(placed_foot.yaw)
            ffit = ctrl.foot_fit() if placed_foot is not None else None
            self.lbl_foot_fit.set_text("" if ffit is None else
                                       tr("window.tobillo_del_modelo_v_mm_de", v=f"{2 * ffit['info']['radio_brazo_mm']:.1f}", v2=f"{2 * ffit['info']['radio_mano_mm']:.1f}", escalon_mm=f"{ffit['info']['escalon_mm']:.1f}"))
            self._sync_catalog(loaded)
            gate((self.btn_knee, self.btn_elbow, self.btn_elbow_lines), ctrl.blocked("limbs"))
            head = ctrl.session.project.head
            gate((self.btn_head_stl, self.btn_head_pin), ctrl.blocked("head"))
            gate(self.btn_head_pin_reset, ctrl.blocked("head_pin_reset"))
            waist = ctrl.session.project.waist if loaded else None
            gate(self.btn_waist_pin, ctrl.blocked("waist"))
            gate(self.btn_waist_pin_reset, ctrl.blocked("waist_pin_reset"))
            joint_pin = ctrl.mode in (Mode.HEAD_PIN, Mode.WAIST_PIN)
            gate((self.btn_head_snap, self.btn_head_heat, self.btn_waist_snap, self.btn_waist_heat),
                 None if joint_pin else tr("window.se_activa_mientras_colocas_el_pasador"))
            self._sync_joint_aim_ui(loaded)
            rep = loaded and head is not None and head.replacement_path is not None
            gate((self.btn_head_orig, self.dd_head_up, self.btn_head_cut, *self.head_spins.values()), ctrl.blocked("head_replacement"))
            gate(self.btn_head_uncut, ctrl.blocked("head_replacement_cut"))
            if rep:
                self.dd_head_up.set_selected(REPLACEMENT_UPS.index(head.replacement_up))
                for key, spin in self.head_spins.items():
                    val = getattr(head, HEAD_ADJUST_ATTR[key])
                    if abs(spin.get_value() - val) > 1e-9:
                        spin.set_value(val)
                prev = ctrl.head_preview()
                self.lbl_head_fit.set_text("" if prev is None else
                                           tr("window.base_coincide_v_conviene_v2_alto", v=f"{100 * prev[1]['coincidencia_base']:.0f}", v2=f"{100 * MIN_BASE_IOU:.0f}", alto_mm=f"{prev[1]['alto_mm']:.1f}"))
            else:
                self.lbl_head_fit.set_text("")
            off_limb = ctrl.offset_limb() if loaded else None
            self.spin_cut.set_sensitive(off_limb is not None)
            if off_limb is not None:
                self.spin_cut.set_value(ctrl.session.limb_offset(off_limb))
            self.chk_cut_aim.set_sensitive(off_limb is not None)
            if self.chk_cut_aim.get_active() != ctrl.cut_aim_visible:
                self.chk_cut_aim.set_active(ctrl.cut_aim_visible)
            self.lbl_cut_aim.set_text(ctrl.cut_aim_text() if off_limb is not None else "")
            self._sync_cut_ref_widgets(off_limb)
            box = ctrl.cut_aim_box() if off_limb is not None else None
            self.cut_area.set_visible(box is not None)
            self.cut_area.queue_draw()
            self.btn_cut_snap.set_sensitive(box is not None and not ctrl.busy)
            why = ctrl.cut_seated_blocked() if box is not None else None        # el motivo va al tooltip en vez de avisar al apretar
            self.btn_cut_seated.set_sensitive(box is not None and not ctrl.busy and why is None)
            self.btn_cut_seated.set_tooltip_text(why or self._cut_seated_tip)
            self.chk_side.set_sensitive(loaded and has_sym)
            self.chk_side.set_active(ctrl.one_side)
            for group, chk in self.chk_show.items():
                chk.set_active(ctrl.group_visible(group))
            self.chk_over.set_active(ctrl.show_overhangs)
            self.chk_mirror.set_sensitive(loaded and has_sym)
            self.chk_mirror.set_active(ctrl.mirror_live)
            self.chk_pose.set_sensitive(ctrl.session.outcome is not None)
            self.chk_pose.set_active(ctrl.pose_active())
            self.chk_xray.set_active(ctrl.xray)
            self.spin_pose.set_sensitive(ctrl.pose_active())
            self.spin_pose.set_value(ctrl._pose_angle())
            gate(self.btn_trim_add, ctrl.blocked("sym"))
            self.sidebar_box.set_sensitive(not ctrl.busy)
            self.rail_box.set_sensitive(not ctrl.busy)
            rail.refresh(self)
            gate(self.btn_generate, ctrl.blocked("generate"))
            gate((self.btn_export, self.btn_flat_plane, self.btn_flat_click), ctrl.blocked("outcome"))
            gate((self.btn_close_poly, self.btn_propose, self.btn_outline, self.btn_clear_poly, self.btn_end_poly),
                 ctrl.blocked("drawing"))
            gate(self.btn_raise, ctrl.blocked("raise"))
            gate((self.btn_pin_reset, self.btn_pin_face), ctrl.blocked("pin"))
            gate((self.btn_pin_snap, self.btn_pin_heat, self.btn_pin_end), ctrl.blocked("pin_any"))     # también en el cuello / la cintura
            gate((self.btn_pin_widest, self.btn_pin_shrink), ctrl.blocked("pin"))
            self._sync_pin_size_rows()
            self.aim_area.set_visible(ctrl.aim_active())
            self.aim_area.queue_draw()
            self.spin_over.set_value(ctrl.overhang_angle)
            self.chk_fill_hip.set_active(ctrl.session.project.params.flat_fill_hip)
            self.chk_fill_hip.set_sensitive(self.chk_flat.get_active())
            self.chk_pose_color.set_active(ctrl.pose_color)
            self.chk_auto_tol.set_active(ctrl.session.project.params.auto_fix_tolerances)
            self.dd_front.set_selected(0 if ctrl.session.project.front == "+Y" else 1)
            self._sync_side_widgets()
            self._rebuild_plane_list()
            self._rebuild_trim_ui()
            self._refresh_joint_preview()
            if getattr(self, "joint_profile", None) is not None:      # el panel «Tipo de articulación por lugar» se arma con la pestaña Parámetros
                self.joint_profile.refresh()
        finally:
            self._updating = False
        self._joint_busy_sync()
        self.gl.queue_render()

    # ------------------------------------------- cálculo de la simulación (puntero en espera, avance y cancelar)
    def _joint_busy_sync(self) -> None:
        """Mientras se recalcula la simulación de la articulación: puntero en espera (reloj de arena), spinner, tiempo transcurrido y
        «Cancelar» en el panel Estado (el detalle de la etapa lo escribe el controlador en el estado). Esc también cancela."""
        if self._jb_timer or self._task is not None or not self.ctrl.joint_busy:
            return
        self.btn_task_cancel.set_label(tr("common.cancelar"))
        self.btn_task_cancel.set_sensitive(True)
        self.btn_task_cancel.set_visible(True)
        self.spinner.set_visible(True)
        self.spinner.start()
        self.set_cursor_from_name("wait")
        self.gl.set_cursor_from_name("wait")
        self._jb_timer = GLib.timeout_add(200, self._joint_busy_tick)
        self._joint_busy_tick()

    def _joint_busy_tick(self) -> bool:
        if self._task is not None:                       # una tarea larga tomó el panel: se le cede
            self._joint_busy_end(clear_text=False)
            return False
        if not self.ctrl.joint_busy:
            self._joint_busy_end()
            return False
        extra = (' ' + tr("window.cancelando_termina_el_paso_en_curso")) if self.ctrl.joint_cancelling() else ""
        self.lbl_task.set_text(f"{tr('simulacion.calculando')} · {self._fmt_elapsed(self.ctrl.joint_elapsed())}{extra}")
        if extra:
            self.btn_task_cancel.set_sensitive(False)
            self.btn_task_cancel.set_label(tr("window.cancelando"))
        return True

    def _joint_busy_end(self, clear_text: bool = True) -> None:
        self._jb_timer = 0
        self.set_cursor(None)
        self.gl.set_cursor(None)
        if self._task is not None:
            return
        self.spinner.stop()
        self.spinner.set_visible(False)
        self.btn_task_cancel.set_visible(False)
        if clear_text:
            self.lbl_task.set_text(tr("common.cancelado") if self.ctrl._jp.get("cancelled") else "")

    def _sync_side_widgets(self) -> None:
        """Casilla «Cortes distintos para cada lado» y selector de lado (solo con cortes asimétricos)."""
        sess = self.ctrl.session
        if self.chk_asym.get_active() != sess.asymmetric:
            self.chk_asym.set_active(sess.asymmetric)
        self.chk_asym.set_sensitive(self.ctrl.loaded and not sess.project.parts)
        self.side_box.set_visible(sess.asymmetric)
        if self.btn_side[sess.edit_side].get_active() is False:
            self.btn_side[sess.edit_side].set_active(True)

    def _rebuild_trim_ui(self) -> None:
        """Pieza elegible (torso + miembros) y lista de recortes con editar / cambiar operación / quitar."""
        names = self.ctrl.trim_targets() if self.ctrl.loaded else ["torso"]
        if names != self._trim_names:
            keep = self._trim_names[self.dd_trim_target.get_selected()] if self.dd_trim_target.get_selected() < len(self._trim_names) else None
            self._trim_names = names
            self.dd_trim_target.set_model(Gtk.StringList.new([n.capitalize() for n in names]))
            self.dd_trim_target.set_selected(names.index(keep) if keep in names else 0)
        while (child := self.trims_box.get_first_child()) is not None:
            self.trims_box.remove(child)
        for e in self.ctrl.trim_entries():
            row = Gtk.Box(spacing=6)
            for side in ("start", "end", "top", "bottom"):
                getattr(row, f"set_margin_{side}")(4)
            row.append(Gtk.Label(label=e["label"], xalign=0, hexpand=True, wrap=True))
            i = e["index"]
            if e["shape"] == "polygon":
                ed = Gtk.Button(icon_name="document-edit-symbolic", tooltip_text=tr("window.editar_los_vertices_del_poligono"))
                ed.add_css_class("flat")
                ed.connect("clicked", lambda _b, k=i: self.ctrl.start_trim(index=k))
                row.append(ed)
            other = "union" if e["op"] == "subtract" else "subtract"
            tg = Gtk.Button(label="→ " + loc(TRIM_OP_LABELS[other]), tooltip_text=tr("window.cambiar_entre_restar_y_unir"))
            tg.add_css_class("flat")
            tg.connect("clicked", lambda _b, k=i, o=other: self.ctrl.set_trim_op(k, o))
            row.append(tg)
            rm = Gtk.Button(icon_name="edit-delete-symbolic", tooltip_text=tr("window.quitar_el_recorte"))
            rm.add_css_class("flat")
            rm.connect("clicked", lambda _b, k=i: self.ctrl.remove_trim(k))
            row.append(rm)
            self.trims_box.append(row)

    def _on_trim_add(self) -> None:
        names = self.ctrl.trim_targets()
        sel = self.dd_trim_target.get_selected()
        target = names[sel] if sel < len(names) else "torso"
        shape = TRIM_SHAPES[self.dd_trim_shape.get_selected()]
        op = _TRIM_OPS[self.dd_trim_op.get_selected()]
        length = self.spin_trim_len.get_value()
        if shape == "polygon":
            self.ctrl.start_trim(target, op, length)
        else:
            self.ctrl.start_trim_pick(target, shape, self.spin_trim_size.get_value(), op, length)

    def _on_cut_ref_figure(self, dd, _pspec=None) -> None:
        if self._updating or not self._cut_ref_figs:
            return
        i = dd.get_selected()
        if 0 <= i < len(self._cut_ref_figs):
            self.ctrl.set_cut_ref_figure(self._cut_ref_figs[i])

    def _sync_cut_ref_widgets(self, off_limb) -> None:
        """Desplegable de figuras de referencia, casilla de la guía, lectura «tu corte / el de la referencia» y el botón de igualar."""
        ctrl = self.ctrl
        figs = ctrl.cut_ref_figures()
        if figs != self._cut_ref_figs:
            self._cut_ref_figs = figs
            self.dd_cut_ref.set_model(Gtk.StringList.new(figs or [tr("window.sin_referencia")]))
        cur = ctrl.cut_ref_figure()
        if cur in figs and self.dd_cut_ref.get_selected() != figs.index(cur):
            self.dd_cut_ref.set_selected(figs.index(cur))
        self.dd_cut_ref.set_sensitive(bool(figs))
        if self.chk_cut_ref.get_active() != ctrl.cut_ref_visible:
            self.chk_cut_ref.set_active(ctrl.cut_ref_visible)
        self.chk_cut_ref.set_sensitive(bool(figs))
        if self.chk_cut_ghost.get_active() != ctrl.cut_ghost_visible:
            self.chk_cut_ghost.set_active(ctrl.cut_ghost_visible)
        self.chk_cut_ghost.set_sensitive(bool(figs))
        self.lbl_cut_ref.set_text(ctrl.cut_ref_text())
        self.btn_cut_match.set_sensitive(off_limb is not None and bool(ctrl.cut_ref_rows()))

    def _on_floor_cut(self, place: str, spin) -> None:
        """«Altura sobre el piso»: traslada en paralelo el plano de corte de la cabeza o la cintura."""
        if self._updating:
            return
        cur = self.ctrl.session.floor_cut_height(place)
        if cur is not None and abs(spin.get_value() - cur) > 1e-9:
            self.ctrl.set_floor_cut_height(place, spin.get_value())

    def _on_cut_offset(self, spin) -> None:
        if self._updating:
            return
        name = self.ctrl.offset_limb()
        if name is not None and abs(spin.get_value() - (self.ctrl.session.limb_offset(name) or 0.0)) > 1e-9:
            self.ctrl.set_limb_offset(name, spin.get_value())

    @staticmethod
    def _icon_label_button(icon: str | None, text: str, tooltip: str) -> Gtk.Button:
        """Botón con ícono Y texto (un `Gtk.Button` con `icon_name` ignora su `label`). Sin ícono, solo texto: los de silueta
        no llevan porque `document-edit-symbolic` falta en varios temas y GTK lo reemplaza por una ✕ roja de «imagen faltante»."""
        b = Gtk.Button(tooltip_text=tooltip)
        box = Gtk.Box(spacing=6)
        if icon:
            box.append(Gtk.Image.new_from_icon_name(icon))
        box.append(Gtk.Label(label=text))
        b.set_child(box)
        return b

    def _plane_list_shape(self, entries: list) -> tuple:
        """Qué widgets lleva la lista (no sus valores): mientras no cambie, `_rebuild_plane_list` los actualiza en su lugar."""
        shape = []
        for e in entries:
            extra = None
            if e.kind in ("arm", "leg"):
                spec = self.ctrl.session.limb(e.id)
                if spec is not None:
                    extra = (len(spec.polygon) >= 3, spec.cross is not None, spec.cross2 is not None)
            elif e.kind == "joint":
                extra = e.id[len(JOINT_PREFIX):] in self.ctrl.joint_guides
            shape.append((e.id, e.kind, extra))
        return tuple(shape)

    @staticmethod
    def _spin_edited(spin: Gtk.SpinButton, current: float) -> bool:
        """¿El valor del selector es un cambio del usuario? Al perder el foco, GTK vuelve a leer el texto (redondeado a los
        decimales que muestra): sin este filtro, solo pasar por el selector cambiaba 9,46° a 9,5°."""
        return abs(spin.get_value() - current) > 0.5 * 10.0 ** -spin.get_digits() + 1e-9

    def _rebuild_plane_list(self) -> None:
        cuts = {r["id"]: r for r in self.ctrl.cut_rows()}
        entries = self.ctrl.plane_entries()
        shape = (self._plane_list_shape(entries), tuple(sorted(str(k) for k in cuts)))
        if shape == getattr(self, "_planes_shape", None):
            # Mismos widgets: solo se actualizan. Destruirlos mientras se usa uno (p. ej. el selector de inclinación del codo)
            # perdía el foco y la posición de la lista, y podía cerrar el programa.
            for e in entries:
                self._plane_updaters[e.id](e, cuts.get(e.id))
            return
        self._planes_shape, self._plane_updaters = shape, {}
        # Vaciar y rehacer la lista manda el scroll arriba (y si el botón tocado tenía el foco, GTK lo lleva al primer widget):
        # se guarda la posición y se repone al terminar, también tras el layout.
        adj = self.planes_scroller.get_vadjustment()
        keep = adj.get_value()
        while (child := self.planes_box.get_first_child()) is not None:
            self.planes_box.remove(child)
        self.lbl_planes_empty.set_visible(not entries)
        self.planes_scroller.set_visible(bool(entries))
        for e in entries:
            row = Gtk.Box(spacing=6)
            for side in ("start", "end", "top", "bottom"):
                getattr(row, f"set_margin_{side}")(4)
            vis = Gtk.CheckButton(active=e.visible, tooltip_text=tr("window.mostrar_ocultar"))
            vis.connect("toggled", lambda _b, pid=e.id: None if self._updating else self.ctrl.toggle_plane(pid))
            row.append(vis)
            cut = cuts.get(e.id)
            lab = Gtk.Label(label=self.ctrl.cut_row_text(cut) if cut else e.label, xalign=0, hexpand=True, wrap=True)
            row.append(lab)
            al = None
            if cut is not None:
                al = Gtk.Button(label=tr("window.alinear"), tooltip_text=tr("window.mover_este_corte_a_la_misma"))
                al.add_css_class("flat")
                al.connect("clicked", lambda _b, pid=e.id: self.ctrl.align_cut_to_line(pid))
                al.set_visible(cut["dif_mm"] is not None and abs(cut["dif_mm"]) >= 0.05)
                row.append(al)
            spins = []
            sub = None
            if e.kind in ("arm", "leg"):
                # segunda línea, con texto en cada botón: «Silueta» y «2.ª silueta» son grupos aparte, y la ✕ de cada grupo
                # quita SOLO esa silueta (el tacho de la derecha de la fila quita el plano entero)
                spec = self.ctrl.session.limb(e.id)
                sub = Gtk.Box(spacing=12, margin_start=30, margin_bottom=2)
                for kind, tip_draw, tip_rm in (
                        (0, tr("window.dibuja_o_edita_la_silueta_del_miembro"),
                         tr("window.quitar_la_silueta_de_name", name=e.id)),
                        (1, tr("window.dibuja_o_edita_la_2_a_silueta"),
                         tr("window.quitar_la_2_a_silueta_de_name", name=e.id)),
                        (2, tr("window.dibuja_o_edita_la_3_a_silueta"),
                         tr("window.quitar_la_3_a_silueta_de_name", name=e.id))):
                    has = spec is not None and ((len(spec.polygon) >= 3, spec.cross is not None, spec.cross2 is not None)[kind])
                    label = ((tr("window.editar_silueta") if has else tr("window.dibujar_silueta")),
                             (tr("window.editar_2_a_silueta") if has else tr("window.dibujar_2_a_silueta")),
                             (tr("window.editar_3_a_silueta") if has else tr("window.dibujar_3_a_silueta")))[kind]
                    grp = Gtk.Box()
                    grp.add_css_class("linked")
                    ed = self._icon_label_button(None, label, tip_draw)
                    ed.connect("clicked", lambda _b, pid=e.id, k=kind: self.ctrl.start_polygon(pid, cross=k == 1, cross2=k == 2))
                    grp.append(ed)
                    if has:
                        rx = Gtk.Button(icon_name="window-close-symbolic", tooltip_text=tip_rm)
                        rx.connect("clicked", lambda _b, pid=e.id, k=kind:
                                   (self.ctrl.remove_silhouette, self.ctrl.remove_cross, self.ctrl.remove_cross2)[k](pid))
                        grp.append(rx)
                    sub.append(grp)
                pn = self._icon_label_button("find-location-symbolic", tr("window.pasador"), tr("window.colocar_el_pasador_sobre_la_cara"))
                pn.connect("clicked", lambda _b, pid=e.id: self.ctrl.start_pin(pid))
                sub.append(pn)
            if e.kind == "joint":
                jn = e.id[len(JOINT_PREFIX):]
                ax = Gtk.Button(icon_name="find-location-symbolic", tooltip_text=tr("window.colocar_el_eje_de_la_bisagra"))
                ax.add_css_class("flat")
                ax.connect("clicked", lambda _b, n=jn: self.ctrl.start_joint_axis(n))
                row.append(ax)
                if jn in self.ctrl.joint_guides:
                    sd = Gtk.Button(icon_name="object-flip-horizontal-symbolic",
                                    tooltip_text=tr("window.ajustar_las_guias_de_las_2"))
                    sd.add_css_class("flat")
                    sd.connect("clicked", lambda _b, n=jn: self.ctrl.start_joint_side(n))
                    row.append(sd)
                for tip, lo_b, hi_b, digits, get, cb in (
                        (tr("window.flexion_minima_negativa_hiperextension"), -45.0, 149.0, 0,
                         lambda n=jn: self.ctrl.joint_limits(n)[0],
                         lambda v, n=jn: self.ctrl.set_joint_limit(n, "lo", v)),
                        (tr("window.flexion_maxima"), -44.0, 150.0, 0,
                         lambda n=jn: self.ctrl.joint_limits(n)[1],
                         lambda v, n=jn: self.ctrl.set_joint_limit(n, "hi", v)),
                        (tr("window.inclinacion_del_eje_vista_de_frente"), -45.0, 45.0, 1,
                         lambda n=jn: self.ctrl.joint_tilt(n),
                         lambda v, n=jn: self.ctrl.set_joint_tilt(n, v))):
                    sp = Gtk.SpinButton.new_with_range(lo_b, hi_b, 1.0)
                    sp.set_digits(digits)
                    sp.set_value(get())
                    sp.set_tooltip_text(tip)
                    sp.connect("value-changed", lambda b, get=get, cb=cb: None
                               if self._updating or not self._spin_edited(b, get()) else cb(b.get_value()))
                    row.append(sp)
                    spins.append((sp, get))
                row.append(self._joint_x_button(jn, spins))
            rm = Gtk.Button(icon_name="edit-delete-symbolic", tooltip_text=tr("window.quitar_el_plano_entero_con_sus_siluetas"))
            rm.add_css_class("flat")
            rm.connect("clicked", lambda _b, pid=e.id: self.ctrl.remove_plane(pid))
            row.append(rm)
            if sub is None:
                self.planes_box.append(row)
            else:
                item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                item.append(row)
                item.append(sub)
                self.planes_box.append(item)
            self._plane_updaters[e.id] = self._plane_row_updater(vis, lab, al, spins)
        self._restore_plane_scroll(keep)

    def _joint_x_button(self, name: str, spins: list) -> Gtk.MenuButton:
        """Icono de la fila de una articulación que despliega el selector de la posición del pasador en X."""
        tip = tr("window.mover_el_pasador_en_x")
        get = lambda: self.ctrl.joint_x(name)
        lo, hi = self.ctrl.session.work.bounds[:, 0]
        sp = Gtk.SpinButton.new_with_range(float(lo), float(hi), 0.5)
        sp.set_digits(1)
        sp.set_value(get())
        sp.connect("value-changed", lambda b: None if self._updating or not self._spin_edited(b, get())
                   else self.ctrl.set_joint_x(name, b.get_value()))
        spins.append((sp, get))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(Gtk.Label(label=tip, xalign=0, wrap=True, max_width_chars=34))
        box.append(sp)
        pop = Gtk.Popover()
        pop.set_child(box)
        btn = Gtk.MenuButton(label="⇔ X", popover=pop, tooltip_text=tip)
        btn.add_css_class("flat")
        return btn

    def _plane_row_updater(self, vis: Gtk.CheckButton, lab: Gtk.Label, al: Gtk.Button | None, spins: list):
        """Función que pone al día una fila ya armada de la lista de planos (se llama dentro de `_refresh`)."""
        def update(e, cut) -> None:
            if vis.get_active() != e.visible:
                vis.set_active(e.visible)
            text = self.ctrl.cut_row_text(cut) if cut else e.label
            if lab.get_label() != text:
                lab.set_label(text)
            if al is not None:
                al.set_visible(bool(cut) and cut["dif_mm"] is not None and abs(cut["dif_mm"]) >= 0.05)
            for spin, get in spins:
                value = get()
                if abs(spin.get_value() - value) > 1e-9:
                    spin.set_value(value)

        return update

    def _restore_plane_scroll(self, value: float) -> None:
        """Devuelve el scroll de la lista de planos a `value` (acotado al rango nuevo), ahora y cuando GTK termine el layout."""
        adj = self.planes_scroller.get_vadjustment()

        def apply() -> bool:
            top = max(adj.get_upper() - adj.get_page_size(), adj.get_lower())
            adj.set_value(min(value, top))
            return GLib.SOURCE_REMOVE

        apply()
        GLib.idle_add(apply)

    # --------------------------------------------------------------------- GL
    def _ensure_gl(self, area: Gtk.GLArea) -> bool:
        """Crea el contexto moderngl y la escena si todavía no existen (con el contexto del `GLArea` ya activo). Si falla
        no tira: devuelve False y se reintenta en el siguiente dibujo (al cambiar de idioma la ventana nueva puede
        no tener todavía el contexto activo en `realize`, y sin escena el visor mostraba memoria sin inicializar)."""
        if self.scene is not None:
            return True
        area.make_current()
        if area.get_error() is not None:
            GLib.idle_add(self._reintentar_en_modo_compatible, str(area.get_error().message))
            return False
        import moderngl

        try:
            self.mgl = moderngl.create_context()
            self.scene = SceneRenderer(self.mgl)
        except Exception as e:  # noqa: BLE001 — se reintenta en el próximo render
            self.mgl, self.scene = None, None
            if not self._gl_retry_logged:
                self._gl_retry_logged = True
                print(f"afm: no se pudo crear el contexto OpenGL todavía ({e}); se reintenta al dibujar.", file=sys.stderr)
            return False
        self.ctrl.scene_dirty = True
        return True

    @staticmethod
    def necesita_reintento_compatible(env, plataforma: str = sys.platform) -> bool:
        """En Windows, con el OpenGL del sistema elegido solo por la sonda (no forzado) y sin haber reintentado ya."""
        return (plataforma == "win32" and env.get("AFM_OPENGL_ACTIVO") == "sistema"
                and env.get("AFM_OPENGL", "").strip().lower() != "sistema" and not env.get("AFM_REINTENTO"))

    def _reintentar_en_modo_compatible(self, motivo: str) -> bool:
        """El visor no pudo crear su contexto con el OpenGL del sistema: se vuelve a abrir la app en modo compatible (Mesa)."""
        if not self.necesita_reintento_compatible(os.environ):
            return False
        import subprocess

        print(f"afm: el OpenGL del sistema no sirve para el visor ({motivo}); se reabre en modo compatible.", file=sys.stderr)
        env = dict(os.environ, AFM_OPENGL="software", AFM_REINTENTO="1")
        try:
            subprocess.Popen([sys.executable, *sys.argv[1:]], env=env)
        except OSError as e:
            print(f"afm: no se pudo reabrir la app: {e}", file=sys.stderr)
            return False
        app = self.get_application()
        if app is not None:
            app.quit()
        return False

    def _on_realize(self, area: Gtk.GLArea) -> None:
        self._ensure_gl(area)

    def _on_unrealize(self, area: Gtk.GLArea) -> None:
        area.make_current()
        try:
            if self.scene is not None:
                self.scene.clear()
        finally:
            # se libera con SU contexto activo: si lo recogiera el recolector más tarde podría tocar el de la ventana nueva
            if self.mgl is not None:
                try:
                    self.mgl.release()
                except Exception:  # noqa: BLE001
                    pass
            self.scene, self.mgl = None, None

    def _on_render(self, area: Gtk.GLArea, _gl_context) -> bool:
        if self.scene is None and not self._ensure_gl(area):
            return False
        scale = area.get_scale_factor()
        w, h = area.get_width() * scale, area.get_height() * scale
        if w <= 0 or h <= 0:
            return True
        if self.ctrl.scene_dirty:
            self.ctrl.sync(self.scene)
            self.ctrl.scene_dirty = False
        self.scene.set_xray(self.ctrl.xray)                  # radiografía: solo cambia cómo se dibuja la figura
        self.scene.set_xray_joint(self.ctrl.joint_xray)      # y la de la simulación de la articulación, aparte
        self.scene.draw(self.ctrl.camera, w, h, self.mgl.detect_framebuffer())
        self.cube_area.queue_draw()          # el cubo sigue a la cámara
        return True

    # ------------------------------------------------------------------ ratón
    def _on_drag_begin(self, g: Gtk.GestureDrag, x: float, y: float) -> None:
        self.gl.grab_focus()
        shift = bool(g.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK)
        button = g.get_current_button()
        grab = (button == 1 and not shift and
                self.ctrl.begin_vertex_drag(x, y, max(self.gl.get_width(), 1), max(self.gl.get_height(), 1)))   # sobre un vértice de la silueta: arrastrarlo
        self._drag = {"button": button, "last": (0.0, 0.0), "moved": False,
                      "start": (x, y), "pan": shift, "vertex": grab}

    def _on_drag_update(self, _g, dx: float, dy: float) -> None:
        d = self._drag
        if not d["moved"] and (dx * dx + dy * dy) ** 0.5 < DRAG_THRESHOLD_PX:
            return
        d["moved"] = True
        self.ctrl.clear_hover()
        if d["vertex"]:                                 # ajuste fino: el vértice sigue al puntero
            self.ctrl.drag_vertex(d["start"][0] + dx, d["start"][1] + dy, max(self.gl.get_width(), 1), max(self.gl.get_height(), 1))
            self.gl.queue_render()
            return
        ddx, ddy = dx - d["last"][0], dy - d["last"][1]
        d["last"] = (dx, dy)
        cam = self.ctrl.camera
        if d["button"] == 2 or d["pan"] or d["button"] == 3:
            cam.pan(ddx, ddy, max(self.gl.get_height(), 1))
        else:
            cam.orbit(ddx, ddy)
        self.gl.queue_render()

    def _build_joint_aim(self, sec: Gtk.Box, lugar: str) -> None:
        """Mira del plano del cuello / de la cintura: casilla, texto, botones para mirarlo, correrlo (±0,5 mm) y el imán, y el recuadro
        de la sección. La cinta se pinta en el visor mientras esta sección es la que se mira (`Controller.joint_focus`)."""
        w = {}
        name = tr("window.del_cuello") if lugar == "cuello" else tr("window.de_la_cintura")

        def focus(fn):
            def go(*_):
                self.ctrl.set_joint_focus(lugar)
                fn()
                self._refresh()
            return go

        w["chk"] = Gtk.CheckButton(label=tr("window.mira_del_plano_name_cinta_de", name=name))
        w["chk"].set_tooltip_text(tr("window.con_un_catalogo_abierto_pinta_la"))
        w["chk"].connect("toggled", lambda b: None if self._updating else self.ctrl.toggle_cut_aim())
        sec.append(w["chk"])
        w["lbl"] = Gtk.Label(label="", xalign=0, wrap=True, selectable=True)
        sec.append(w["lbl"])
        row = Gtk.Box(spacing=6)
        w["look"] = self._button(tr("window.mirar_este_plano"), focus(lambda: None))
        w["minus"] = self._button("−0,5 mm", focus(lambda: self.ctrl.shift_joint_plane(lugar, -0.5)))
        w["plus"] = self._button("+0,5 mm", focus(lambda: self.ctrl.shift_joint_plane(lugar, 0.5)))
        w["snap"] = self._button(tr("window.iman_del_plano"), focus(lambda: self.ctrl.snap_joint()))
        w["snap"].set_tooltip_text(tr("window.desliza_el_plano_a_la_mejor"))
        for b in (w["look"], w["minus"], w["plus"], w["snap"]):
            row.append(b)
        sec.append(row)
        w["area"] = Gtk.DrawingArea(content_width=300, content_height=220, visible=False)
        w["area"].set_draw_func(lambda _a, cr, wd, ht: self._draw_joint_aim(cr, wd, ht, lugar))
        sec.append(w["area"])
        exp = sec.get_parent()
        if isinstance(exp, Gtk.Expander):                      # abrir la sección elige el plano que se mira
            exp.connect("notify::expanded", lambda e, _p: (self.ctrl.set_joint_focus(lugar) if e.get_expanded()
                                                           else self.ctrl.joint_focus == lugar and self.ctrl.set_joint_focus(None),
                                                           self._refresh()))
        self.joint_aim_w = getattr(self, "joint_aim_w", {})
        self.joint_aim_w[lugar] = w

    def _sync_joint_aim_ui(self, loaded: bool) -> None:
        ctrl = self.ctrl
        for lugar, w in getattr(self, "joint_aim_w", {}).items():
            spec = (ctrl.session.project.head if lugar == "cuello" else ctrl.session.project.waist) if loaded else None
            ok = spec is not None and not ctrl.busy
            for k in ("look", "minus", "plus", "snap", "chk"):
                w[k].set_sensitive(ok)
            if w["chk"].get_active() != ctrl.cut_aim_visible:
                w["chk"].set_active(ctrl.cut_aim_visible)
            mine = ok and ctrl.joint_focus == lugar
            w["lbl"].set_text(ctrl.joint_aim_text() if mine else "")
            box = ctrl.joint_aim_box() if mine else None
            w["area"].set_visible(box is not None)
            w["area"].queue_draw()
            w["snap"].set_sensitive(box is not None and ok)

    def _draw_joint_aim(self, cr, w: int, h: int, lugar: str) -> None:
        from ..pin_aid_view import draw_aim_box

        if self.ctrl.joint_focus != lugar:
            return
        data = self.ctrl.joint_aim_box()
        if data is not None:
            draw_aim_box(cr, w, h, data)

    def _draw_cut_aim(self, _area, cr, w: int, h: int) -> None:
        """El recuadro de la sección del corte actual con las caras del catálogo encima."""
        from ..pin_aid_view import draw_aim_box

        data = self.ctrl.cut_aim_box()
        if data is not None:
            draw_aim_box(cr, w, h, data)

    def _on_cut_seated(self, *_) -> None:
        job = self.ctrl.cut_seated_job()
        if job is None:
            return
        key, run = job
        self._run_task(tr("window.midiendo_el_choque_en_pose_sentada"), run, lambda res, err: self.ctrl.finish_cut_seated(key, res, err))

    def _sync_pin_size_rows(self) -> None:
        """Tamaño del pasador y del hueco: solo mientras se coloca el pasador de un miembro, y solo las medidas de su clase
        (hombro para un brazo, cadera para una pierna) más la holgura. También la casilla de simular el giro."""
        ctrl = self.ctrl
        placing = ctrl.mode == Mode.PIN and ctrl.pin_limb is not None and ctrl.session.limb(ctrl.pin_limb) is not None
        self.pin_size_box.set_visible(placing)
        self.chk_pin_sim.set_sensitive(placing and not ctrl.busy)
        if not placing:
            self.chk_pin_sim.set_active(False)
            return
        kind = ctrl.session.limb(ctrl.pin_limb).kind
        mine = "hip_pin." if kind == "leg" else "shoulder_pin."
        for key, info in self.pin_size_rows.items():
            info["row"].set_visible(key == "clearance" or key.startswith(mine))
            if abs(info["spin"].get_value() - ctrl.get_param(key)) > 1e-9:
                info["spin"].set_value(ctrl.get_param(key))
        from ..joint_preview import pivot_preview_name
        on = bool(ctrl.show_joint_preview and ctrl._jp["name"] == pivot_preview_name(ctrl.session.limb(ctrl.pin_limb)))
        if self.chk_pin_sim.get_active() != on:
            self.chk_pin_sim.set_active(on)

    def _draw_aim(self, _area, cr, w: int, h: int) -> None:
        """El recuadro de la mira: lo que lee bajo el puntero o, si no hay lectura, en el centro actual del pasador."""
        from ..pin_aid_view import draw_aim_box

        ctrl = self.ctrl
        if not ctrl.aim_active():
            return
        data = ctrl.aim_box()
        if data is not None:
            draw_aim_box(cr, w, h, data)

    def _on_gl_motion(self, _c, x: float, y: float) -> None:
        """Marca el vértice cercano al puntero (modos de elegir puntos). Se agrupan los eventos: la búsqueda traza un rayo."""
        self._hover_pos = (x, y)
        if (self.ctrl.hover_active() or self.ctrl.aim_active() or self.ctrl.ghost_active() or self.ctrl.grip_aim_active()) and not self._hover_timer:
            self._hover_timer = GLib.timeout_add(30, self._hover_tick)

    def _hover_tick(self) -> bool:
        self._hover_timer = 0
        pos = self._hover_pos
        if pos is not None and not self._drag["moved"] and self.ctrl.update_hover(
                pos[0], pos[1], max(self.gl.get_width(), 1), max(self.gl.get_height(), 1)):
            self.gl.queue_render()
            if self.ctrl.aim_active() or self.ctrl.ghost_active():   # la mira / el fantasma: solo la barra de estado y el recuadro, no toda la interfaz
                probs = self.ctrl.problems()
                self._set_status(self.ctrl.message, (tr("window.pendiente") + ' ') + "; ".join(probs) if probs else tr("window.siluetas_completas"))
                self.aim_area.queue_draw()
        return False

    def _on_gl_leave(self, _c) -> None:
        self._hover_pos = None
        if self.ctrl.clear_hover():
            self.gl.queue_render()

    def _on_drag_end(self, _g, _dx: float, _dy: float) -> None:
        d = self._drag
        moved, d["moved"] = d["moved"], False          # el hover vuelve a andar al terminar el arrastre
        grabbed, d["vertex"] = d["vertex"], False
        if grabbed:
            if self.ctrl.end_vertex_drag() or moved:     # arrastró (o Esc lo canceló): no es un clic
                self.gl.queue_render()
                self._refresh()
                return
        if moved or d["button"] != 1:
            return
        x, y = d["start"]
        self.ctrl.click(x, y, max(self.gl.get_width(), 1), max(self.gl.get_height(), 1))

    def _on_scroll(self, _c, _dx: float, dy: float) -> bool:
        self.ctrl.camera.zoom(1.1 ** dy)
        self.gl.queue_render()
        return True

    def _on_key(self, _c, keyval: int, _code: int, state) -> bool:
        if state & Gdk.ModifierType.CONTROL_MASK:        # Ctrl+Z deshace; Ctrl+Mayús+Z o Ctrl+Y rehacen
            shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
            if keyval in (Gdk.KEY_z, Gdk.KEY_Z) and not shift:
                self.ctrl.undo()
                return True
            if keyval in (Gdk.KEY_y, Gdk.KEY_Y) or (keyval in (Gdk.KEY_z, Gdk.KEY_Z) and shift):
                self.ctrl.redo()
                return True
        if keyval == Gdk.KEY_Escape:
            if self.ctrl.cancel_joint_preview():         # recalculando la simulación de la articulación: Esc corta el cálculo
                return True
            if self.ctrl.cancel_vertex_drag():           # en pleno arrastre de un vértice: solo deshace el arrastre
                self.gl.queue_render()
                return True
            self.ctrl.cancel()
            return True
        if keyval in (Gdk.KEY_BackSpace, Gdk.KEY_Delete):
            self.ctrl.undo_point()
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.ctrl.mode == Mode.POLYGON:
            self.ctrl.close_polygon()
            return True
        if self.ctrl.mode == Mode.FLOOR_CUT and keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.ctrl.nudge_floor_cut(1 if keyval == Gdk.KEY_Up else -1, big=bool(state & Gdk.ModifierType.SHIFT_MASK))
            return True
        if self.ctrl.mode == Mode.FLAT_PLANE and keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.ctrl.nudge_flat(1 if keyval == Gdk.KEY_Up else -1, big=bool(state & Gdk.ModifierType.SHIFT_MASK))
            return True
        if self.ctrl.mode == Mode.WAIST_PIN and keyval in _ARROWS:
            du, dv = _ARROWS[keyval]
            self.ctrl.nudge_waist_pin(du, dv, big=bool(state & Gdk.ModifierType.SHIFT_MASK))
            return True
        if self.ctrl.mode == Mode.HEAD_PIN and keyval in _ARROWS:
            du, dv = _ARROWS[keyval]
            self.ctrl.nudge_head_pin(du, dv, big=bool(state & Gdk.ModifierType.SHIFT_MASK))
            return True
        pin_mode = self.ctrl.mode in (Mode.PIN, Mode.HEAD_PIN, Mode.WAIST_PIN)
        if pin_mode and keyval in (Gdk.KEY_m, Gdk.KEY_M):
            self.ctrl.snap_pin()
            return True
        if not pin_mode and keyval in (Gdk.KEY_m, Gdk.KEY_M) and self.ctrl.snap_cut(quiet=True):
            return True
        if pin_mode and keyval in (Gdk.KEY_h, Gdk.KEY_H):
            self.ctrl.toggle_heat()
            return True
        if self.ctrl.mode == Mode.PIN and keyval in _ARROWS:
            du, dv = _ARROWS[keyval]
            self.ctrl.nudge_pin(du, dv, big=bool(state & Gdk.ModifierType.SHIFT_MASK))
            return True
        return False

    # ------------------------------------------------------------------ acciones
    # ------------------------------------------------------------ cubo de vista
    def _cube_rot(self):
        return self.ctrl.camera.view()[:3, :3]

    def _draw_cube(self, _area, cr, _w, _h) -> None:
        hover = self.view_cube.hit(self._cube_rot(), *self._cube_pointer) if self._cube_pointer else None
        self.view_cube.draw(cr, self._cube_rot(), hover)

    def _on_cube_motion(self, _c, x: float, y: float) -> None:
        self._cube_pointer = (x, y)
        self.cube_area.queue_draw()

    def _on_cube_leave(self, _c) -> None:
        self._cube_pointer = None
        self.cube_area.queue_draw()

    def _on_cube_drag_begin(self, _g, x: float, y: float) -> None:
        self._cancel_view_anim()
        self._cube_drag = {"last": (0.0, 0.0), "moved": False, "start": (x, y)}

    def _on_cube_drag_update(self, _g, dx: float, dy: float) -> None:
        d = self._cube_drag
        if not d["moved"] and (dx * dx + dy * dy) ** 0.5 < DRAG_THRESHOLD_PX:
            return
        d["moved"] = True
        ddx, ddy = dx - d["last"][0], dy - d["last"][1]
        d["last"] = (dx, dy)
        self.ctrl.camera.orbit(ddx, ddy)
        self.gl.queue_render()
        self.cube_area.queue_draw()

    def _on_cube_drag_end(self, _g, _dx: float, _dy: float) -> None:
        if self._cube_drag["moved"]:
            return
        hit = self.view_cube.hit(self._cube_rot(), *self._cube_drag["start"])
        if hit is not None:
            self._animate_view(view_angles(hit.direction()))

    def _cancel_view_anim(self) -> None:
        if self._anim_id:
            self.cube_area.remove_tick_callback(self._anim_id)
            self._anim_id = 0

    def _animate_view(self, target: tuple[float, float]) -> None:
        """Lleva la cámara a (yaw, pitch) con una transición corta."""
        self._cancel_view_anim()
        cam = self.ctrl.camera
        start = (cam.yaw, cam.pitch)
        t0 = GLib.get_monotonic_time()

        def tick(widget, _clock) -> bool:
            t = (GLib.get_monotonic_time() - t0) / 1e6 / VIEW_ANIM_S
            cam.yaw, cam.pitch = interpolate_view(start, target, t)
            self.gl.queue_render()
            widget.queue_draw()
            if t >= 1.0:
                self._anim_id = 0
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE

        self._anim_id = self.cube_area.add_tick_callback(tick)

    # ------------------------------------------------------------------ acciones
    def _on_fill_hip_toggled(self, btn) -> None:
        """Con el clic de cadera encendido el relleno puede cortar las lengüetas: se pide confirmación antes de activarlo."""
        if not btn.get_active() or not self.ctrl.session.project.params.hip_detent:
            self.ctrl.set_flat_fill_hip(btn.get_active())
            return

        def answered(dlg, result) -> None:
            try:
                ok = dlg.choose_finish(result) == 1
            except Exception:                       # cerrado sin elegir
                ok = False
            if ok:
                self.ctrl.set_flat_fill_hip(True)
            else:
                self._updating = True
                try:
                    btn.set_active(False)
                finally:
                    self._updating = False

        dlg = Gtk.AlertDialog(message=tr("window.la_cadera_tiene_mecanismo_de_clic"),
                              detail=tr("window.rellenar_los_muslos_talla_la_pelvis"),
                              buttons=[tr("common.cancelar"), tr("window.rellenar_igual")], cancel_button=0, default_button=0)
        dlg.choose(self, None, answered)

    def _on_flat_toggled(self, on: bool) -> None:
        self.chk_fill_hip.set_sensitive(on)
        self.ctrl.set_flat_print(on)
        self.gl.queue_render()

    def _on_flat_click(self) -> None:
        self.ctrl.apply_flat_click_angle()
        self.gl.queue_render()

    def _on_flat_plane(self) -> None:
        self.ctrl.start_flat_plane()
        self.gl.queue_render()

    def _pin_face_view(self) -> None:
        self.ctrl.face_view()
        self.gl.queue_render()

    def _frame(self) -> None:
        if self.ctrl.loaded:
            self.ctrl.camera.frame(self.ctrl.session.work.bounds)
            self.gl.queue_render()

    def _on_head_up(self, dd: Gtk.DropDown, _p) -> None:
        head = self.ctrl.session.project.head
        if self._updating or head is None or not head.replacement_path:
            return
        up = REPLACEMENT_UPS[dd.get_selected()]
        if up != head.replacement_up:
            self.ctrl.set_head_orientation(up=up)

    def _on_head_adjust(self, key: str, spin: Gtk.SpinButton) -> None:
        head = self.ctrl.session.project.head
        if self._updating or head is None or not head.replacement_path:
            return
        if abs(spin.get_value() - getattr(head, HEAD_ADJUST_ATTR[key])) > 1e-9:
            self.ctrl.set_head_adjust(**{key: spin.get_value()})

    # ------------------------------------------------------- piezas de catálogo
    def _sync_catalog(self, loaded: bool) -> None:
        ctrl = self.ctrl
        root = ctrl.session.catalog_root
        self.btn_cat_add.set_sensitive(bool(loaded and root and not ctrl.busy))
        self.btn_cat_guide.set_sensitive(bool(loaded and not ctrl.busy))
        self.btn_cat_fitcm.set_sensitive(bool(loaded and root and not ctrl.busy))
        self.menu_cat_figure.set_sensitive(bool(loaded and not ctrl.busy))     # sin figura abierta no hay nada que elegir dentro
        self.btn_proportions.set_sensitive(bool(loaded and root and not ctrl.busy))
        self.btn_cat_manage.set_sensitive(not ctrl.busy)       # sin proyecto ni catálogo abierto: al apretar abre el recordado o pide la carpeta
        self.btn_cat_online.set_sensitive(not ctrl.busy)
        self.btn_build_cat.set_sensitive(not ctrl.busy)
        if self._catalog_win is not None:
            self._catalog_win.refresh_if_changed()
        self.lbl_catalog.set_text(tr("common.sin_catalogo_abierto") if not root else tr("window.catalogo_root", root=root))
        self._sync_catalog_location(root)
        self.btn_cat_review.set_sensitive(bool(loaded and (ctrl.session.project.parts or ctrl.session.project.part_scales) and not ctrl.busy))
        self.btn_divide_model.set_sensitive(bool(loaded and not ctrl.busy and not ctrl.session.catalog_only()))
        self.btn_reset_piece_scales.set_sensitive(bool(loaded and ctrl.session.project.part_scales and not ctrl.busy))
        self.btn_cat_scale.set_sensitive(bool(loaded and root and not ctrl.busy))
        self.btn_cat_align.set_sensitive(bool(loaded and root and ctrl.session.project.parts and not ctrl.busy))
        scale = ctrl.line_scale() if root else None
        self.btn_cat_scale.set_label(tr("common.escalar_la_figura_a_la_altura") if scale is None else
                                     tr("window.escalar_la_figura_a_la_altura", scale=f"{scale:.3f}").replace(".", ","))
        rows = ctrl.catalog_rows() if loaded else []
        choices = {r["lugar"]: [m.ref for m in ctrl.catalog_choices(r["lugar"])] if root else [] for r in rows}
        pieces = ctrl.catalog_pieces() if root else []
        shown = {m.ref: piece_label(m) for m in pieces}                    # «Nombre (id@n)» si la pieza tiene nombre
        row_labels = {r["pieza"]: piece_label(pc) for r in rows if r["pieza"] and (pc := find_piece(pieces, r["pieza"])) is not None}
        sig = (root, ctrl.busy, tuple(sorted(shown.items())), tuple(sorted(ctrl.session.project.part_scales.items())),
               tuple(ctrl.session.scale_places()), tuple((r["lugar"], r["pieza"], ctrl.catalog_row_text(r, row_labels), tuple(choices[r["lugar"]]), r.get("nivel"),
                           tuple(r.get("conflictos") or ()), tuple(r.get("avisos") or ())) for r in rows))
        if sig == self._parts_sig:
            return
        self._parts_sig = sig
        while (child := self.parts_box.get_first_child()) is not None:
            self.parts_box.remove(child)
        for r in rows:
            lugar, refs = r["lugar"], choices[r["lugar"]]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            line = Gtk.Box(spacing=6)
            state, glyph = ctrl.catalog_row_state(r)
            icon = Gtk.Label(label=glyph, tooltip_text={"modelo": tr("window.usa_la_pieza_del_modelo"), "pendiente": tr("window.pieza_elegida_sin_revisar"),
                                                         "ok": tr("window.acopla_bien"), "aviso": tr("window.acopla_con_avisos"), "no": tr("window.no_acopla")}[state])
            icon.add_css_class("afm-step-glyph")
            icon.add_css_class({"modelo": "afm-step-info", "pendiente": "afm-step-todo", "ok": "afm-step-ok",
                                "aviso": "afm-step-warn", "no": "afm-step-bad"}[state])
            line.append(icon)
            line.append(self._thumb_picture(root, r["pieza"]))
            line.append(Gtk.Label(label=lugar.capitalize(), xalign=0, hexpand=True))
            dd = Gtk.DropDown.new_from_strings([tr("window.la_del_modelo")] + [shown.get(ref, ref) for ref in refs])
            cur = r["pieza"]
            # la pieza guardada puede traer versión fija («id@2»): se muestra la fila de esa pieza si está en la lista
            idx = 0 if cur is None else next((i + 1 for i, ref in enumerate(refs) if ref == cur or ref.split("@")[0] == cur.split("@")[0]), 0)
            dd.set_selected(idx)
            _no_scroll_change(dd)
            dd.connect("notify::selected", self._on_part_selected, lugar, refs)
            dd.set_sensitive(bool(root and not ctrl.busy))
            line.append(dd)
            box.append(line)
            if lugar in ctrl.session.scale_places():
                box.append(self._scale_line(lugar))
            if r["pieza"] is not None:
                lbl = Gtk.Label(label=ctrl.catalog_row_text(r, row_labels), xalign=0, wrap=True)
                lbl.add_css_class("dim-label")
                box.append(lbl)
                if r.get("previa"):
                    box.append(self._part_actions(lugar, r))
                piece = find_piece(pieces, r["pieza"]) if lugar in ("brazo", "pierna") else None
                if piece is not None and can_retune_joint(piece)[0]:
                    btn = Gtk.Button(label=tr("window.reajustar_la_articulacion_de_esta_pieza"), halign=Gtk.Align.START,
                                     tooltip_text=tr("window.abre_administrar_catalogo_con_esta_pieza"))
                    btn.connect("clicked", self._on_retune_joint, piece.ref)
                    box.append(btn)
            self.parts_box.append(box)

    def _thumb_picture(self, root, ref) -> Gtk.Picture:
        """Miniatura de la pieza `ref` del catálogo: se dibuja en un hilo (con caché) y aparece cuando está lista.
        Sin pieza elegida («la del modelo») queda el hueco vacío para que las filas se alineen."""
        from .thumbnails import SIZE, get_thumbnail

        pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=False)
        pic.set_size_request(SIZE, SIZE)
        pic.add_css_class("afm-thumb")
        if not ref or not root:
            return pic
        pic.set_tooltip_text(tr("window.vista_de_frente_de_ref", ref=ref))
        session = self.ctrl.session

        def work():
            img = get_thumbnail(root, ref, lambda: session.catalog_load(ref)[1])
            if img is None:
                return
            data = img.convert("RGBA").tobytes()
            w, h = img.size

            def show():
                tex = Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.R8G8B8A8, GLib.Bytes.new(data), w * 4)
                pic.set_paintable(tex)
                return False

            GLib.idle_add(show)

        threading.Thread(target=work, daemon=True).start()
        return pic

    def _scale_line(self, lugar: str) -> Gtk.Box:
        """Fila de escala de la pieza de un lugar: X (ancho), Y (profundidad) y Z (alto), con «igual» para mantener la forma."""
        ctrl = self.ctrl
        k = ctrl.session.part_scale(lugar)
        line = Gtk.Box(spacing=6)
        line.append(Gtk.Label(label=tr("window.escala_de_la_pieza"), xalign=0))
        lock = Gtk.CheckButton(label=tr("common.igual"), tooltip_text=tr("window.los_tres_ejes_juntos_escala_uniforme"))
        lock.set_active(k[0] == k[1] == k[2])
        spins = []
        guard = {"on": False}

        def linked(src, *_):
            if guard["on"] or not lock.get_active():
                return
            guard["on"] = True
            for sp in spins:
                if sp is not src:
                    sp.set_value(src.get_value())
            guard["on"] = False

        for name, tip, val in (("X", tr("window.lateral_ancho_de_la_pieza"), k[0]), ("Y", tr("window.adelante_atras_profundidad"), k[1]),
                               ("Z", tr("window.vertical_alto"), k[2])):
            line.append(Gtk.Label(label=name, xalign=1, tooltip_text=tip))
            sp = Gtk.SpinButton.new_with_range(0.05, 10.0, 0.01)
            sp.set_digits(3)
            sp.set_value(val)
            sp.set_tooltip_text(tip)
            sp.connect("value-changed", linked)
            _no_scroll_change(sp)
            spins.append(sp)
            line.append(sp)
        line.append(lock)
        apply = Gtk.Button(label=tr("common.aplicar"))
        apply.connect("clicked", lambda *_: ctrl.set_part_scale(lugar, tuple(sp.get_value() for sp in spins)))
        line.append(apply)
        ok = bool(not ctrl.busy and not ctrl.session.catalog_only())
        for w in (*spins, lock, apply):
            w.set_sensitive(ok)
        return line

    def _on_part_selected(self, dd: Gtk.DropDown, _p, lugar: str, refs: list) -> None:
        if self._updating:
            return
        i = dd.get_selected()
        ref = None if i == 0 else refs[i - 1]
        cur = self.ctrl.session.project.parts.get(lugar)
        if (cur.ref if cur else None) == ref or (cur is not None and ref is not None and cur.id == ref.split("@")[0]
                                                  and cur.version == int(ref.split("@")[1])):
            return                                    # ya estaba (la lista se redibujó)
        self.ctrl.catalog_set_part(lugar, ref)

    def _part_actions(self, lugar: str, r: dict) -> Gtk.Box:
        """Botones de una fila revisada: «Ver por qué», escalar para este lugar y resolver el conflicto de rodilla/codo."""
        ctrl = self.ctrl
        bar = Gtk.Box(spacing=4)
        why = Gtk.Button(label=tr("window.ver_por_que"), tooltip_text=tr("window.superpone_la_cara_de_la_pieza"))
        why.connect("clicked", lambda *_: self._show_fit_diagnosis(lugar))
        bar.append(why)
        pv = ctrl.part_preview(lugar)
        if pv is not None and pv.scale_hint is not None and abs(pv.scale_hint - 1.0) > 0.03:
            sc = Gtk.Button(label=tr("window.escalar_la_figura_scale_hint", scale_hint=f"{pv.scale_hint:.3f}").replace(".", ","),
                            tooltip_text=tr("window.escala_toda_la_figura_para_que"))
            sc.connect("clicked", lambda *_: ctrl.scale_to_fit_part(lugar))
            bar.append(sc)
            if not ctrl.session.catalog_only():
                local = Gtk.Button(label=tr("window.ajustar_solo_torso_pelvis"), tooltip_text=tr("window.iguala_el_radio_de_las_caras"))
                local.connect("clicked", lambda *_: ctrl.scale_host_for_part(lugar))
                bar.append(local)
        if (pv is not None and pv.scale_xyz is not None and not ctrl.session.catalog_only()
                and max(abs(v - 1.0) for v in pv.scale_xyz) > 0.03):
            sx, sy, sz = pv.scale_xyz
            xyz = Gtk.Button(label=tr("window.ajustar_ejes_x_sx_y_sy", sx=f"{sx:.2f}", sy=f"{sy:.2f}", sz=f"{sz:.2f}").replace(".", ","),
                             tooltip_text=tr("window.escala_por_separado_ancho_profundidad_y"))
            xyz.connect("clicked", lambda *_: ctrl.fit_host_xyz(lugar))
            bar.append(xyz)
        if r.get("conflictos"):
            k1 = Gtk.Button(label=tr("window.usar_la_articulacion_de_la_pieza"),
                            tooltip_text=tr("window.quita_la_rodilla_codo_del_modelo"))
            k1.connect("clicked", lambda *_: ctrl.resolve_joint_conflict(lugar, "part"))
            k2 = Gtk.Button(label=tr("window.usar_la_del_modelo"), tooltip_text=tr("window.vuelve_a_la_pieza_del_modelo"))
            k2.connect("clicked", lambda *_: ctrl.resolve_joint_conflict(lugar, "model"))
            bar.append(k1)
            bar.append(k2)
        return bar

    def _show_fit_diagnosis(self, lugar: str) -> None:
        """Ventana con las dos caras superpuestas (u, v en mm) y el porqué, en lenguaje llano."""
        d = self.ctrl.fit_diagnosis(lugar)
        if d is None:
            self.ctrl.report_progress(tr("window.primero_revisa_las_piezas"))
            return
        win = Gtk.Window(title=tr("window.por_que_pieza_en_lugar", pieza=d['pieza'], lugar=lugar), transient_for=self, modal=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12,
                      margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=d["resumen"], xalign=0, wrap=True, max_width_chars=60))
        area = Gtk.DrawingArea(content_width=420, content_height=320)
        area.set_draw_func(lambda _a, cr, w, h: self._draw_faces(cr, w, h, d["caras"]))
        box.append(area)
        box.append(Gtk.Label(label=tr("window.verde_lo_que_se_toca_rojo"), xalign=0, wrap=True, max_width_chars=60))
        for t in d["lineas"] or [tr("window.todo_bien_las_caras_coinciden")]:
            box.append(Gtk.Label(label="• " + t, xalign=0, wrap=True, max_width_chars=60))
        close = Gtk.Button(label=tr("common.cerrar"), halign=Gtk.Align.END)
        close.connect("clicked", lambda *_: win.close())
        box.append(close)
        win.set_child(box)
        win.present()

    @staticmethod
    def _draw_faces(cr, w: int, h: int, caras: dict) -> None:
        pts = [pt for key in ("pieza", "modelo") for poly in caras.get(key, []) for pt in poly["exterior"]]
        if not pts:
            return
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        k = 0.9 * min(w / max(u1 - u0, 1e-6), h / max(v1 - v0, 1e-6))
        cu, cv = (u0 + u1) / 2, (v0 + v1) / 2

        def xy(p):
            return w / 2 + (p[0] - cu) * k, h / 2 - (p[1] - cv) * k

        def path(poly):
            for ring in [poly["exterior"]] + list(poly["interiors"]):
                if not ring:
                    continue
                cr.move_to(*xy(ring[0]))
                for q in ring[1:]:
                    cr.line_to(*xy(q))
                cr.close_path()

        for key, rgba in (("comun", (0.30, 0.78, 0.45, 0.55)), ("solo_pieza", (0.90, 0.30, 0.30, 0.60)),
                          ("solo_modelo", (0.95, 0.75, 0.20, 0.60))):
            for poly in caras.get(key, []):
                path(poly)
                cr.set_source_rgba(*rgba)
                cr.fill()
        cr.set_line_width(2.0)
        for key, rgb in (("modelo", (0.25, 0.50, 0.95)), ("pieza", (0.95, 0.50, 0.15))):
            for poly in caras.get(key, []):
                path(poly)
                cr.set_source_rgb(*rgb)
                cr.stroke()

    def _on_divide_model(self, *_):
        if self.ctrl.busy:
            return
        self.ctrl.busy = True
        self.ctrl._changed(tr("window.dividiendo_la_figura_en_piezas_crudas"), scene=False)
        self._run_task(tr("window.dividiendo_la_figura"), lambda progress: self.ctrl.session.divide_model(),
                       lambda res, err: self.ctrl.finish_preview_parts(res, err), tr("window.figura_dividida"))

    def _on_proportions(self, *_):
        """«Comparar proporciones con un patrón…»: ventana (no modal) con tu figura y el patrón del catálogo, en tres vistas."""
        if self._prop_win is not None:
            self._prop_win.present()
            return
        if not self.ctrl.proportion_figures():
            self.ctrl._changed(tr("window.abri_un_catalogo_con_una_figura"), scene=False)
            return
        from .proportions_window import ProportionsWindow

        win = ProportionsWindow(self, self.ctrl)
        self._prop_win = win
        win.connect("close-request", self._on_proportions_closed)
        win.present()
        win.reload()

    def _on_proportions_closed(self, *_) -> bool:
        self._prop_win = None
        return False

    def _on_cut_guide(self, *_):
        """«Guía de cortes»: ventana (no modal) con la medición de cada corte y su cobertura del catálogo."""
        lines = self.ctrl.cut_guide_lines()
        if lines is None:
            return
        win = Gtk.Window(title=tr("window.guia_de_cortes"), transient_for=self, modal=False, default_width=760, default_height=520)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        label = Gtk.Label(label="\n".join(lines), xalign=0, yalign=0, selectable=True, wrap=False)
        label.add_css_class("monospace")
        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scroller.set_child(label)
        box.append(Gtk.Label(label=tr("window.cada_corte_se_mide_sobre_la"),
                             xalign=0, wrap=True, max_width_chars=90))
        box.append(scroller)
        bar = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        again = Gtk.Button(label=tr("window.volver_a_medir"))
        close = Gtk.Button(label=tr("common.cerrar"))

        def refresh(*_):
            new = self.ctrl.cut_guide_lines()
            if new is not None:
                label.set_text("\n".join(new))

        again.connect("clicked", refresh)
        close.connect("clicked", lambda *_: win.close())
        bar.append(again)
        bar.append(close)
        box.append(bar)
        win.set_child(box)
        win.present()

    def _on_new_from_pattern(self, *_):
        """«Nuevo héroe desde el patrón»: asistente de tres pasos (héroe, patrón, resumen); crea el héroe en segundo plano,
        lo abre y muestra la imagen de revisión."""
        from .hero_wizard import open_hero_wizard

        open_hero_wizard(self)

    def _new_from_pattern_done(self, res, err, stl: str) -> None:
        image = self.ctrl.finish_new_from_pattern(res, err, stl)
        if image is None or not os.path.isfile(image):
            return
        self._review_on_open()
        win = Gtk.Window(title=tr("window.revision_de_los_planos_frente_y"), transient_for=self, modal=False, default_width=900, default_height=640)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        pic = Gtk.Picture.new_for_filename(image)
        pic.set_can_shrink(True)
        pic.set_vexpand(True)
        box.append(pic)
        box.append(Gtk.Label(label=tr("window.image_si_un_plano_no_cae", image=image), xalign=0, wrap=True))
        win.set_child(box)
        win.present()

    def _on_fit_waist_wrist(self, *_):
        """«Ajustar cintura y muñeca al patrón»: ventana con lo que se movería y botón para aplicarlo (con el catálogo abierto)."""
        opts = self.ctrl.waist_wrist_options()
        win = Gtk.Window(title=tr("window.ajustar_cintura_y_muneca_al_patron"), transient_for=self, modal=False, default_width=760, default_height=480)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=tr("window.compara_el_tamano_de_la_cara"), xalign=0, wrap=True, max_width_chars=90))
        drops = {}
        for key, title in (("pelvis", tr("window.pelvis_del_patron")), ("mano", tr("window.mano_del_patron"))):
            refs = opts.get(key) or []
            row = Gtk.Box(spacing=6)
            row.append(Gtk.Label(label=title + ":", xalign=0))
            dd = Gtk.DropDown.new_from_strings(refs or [tr("window.ninguna_en_el_catalogo")])
            dd.set_sensitive(len(refs) > 1)
            row.append(dd)
            box.append(row)
            drops[key] = (dd, refs)

        def chosen(key):
            dd, refs = drops[key]
            return refs[dd.get_selected()] if refs else None

        scale_chk = Gtk.CheckButton(label=tr("window.al_aplicar_escalar_tambien_la_pelvis"))
        scale_chk.set_tooltip_text(tr("window.escribe_la_escala_de_la_pieza"))
        box.append(scale_chk)
        label = Gtk.Label(label="", xalign=0, yalign=0, selectable=True, wrap=False)
        label.add_css_class("monospace")
        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scroller.set_child(label)
        box.append(scroller)
        bar = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        measure = Gtk.Button(label=tr("window.medir"))
        apply_btn = Gtk.Button(label=tr("common.aplicar"))
        close = Gtk.Button(label=tr("common.cerrar"))

        def refresh(*_):
            new = self.ctrl.waist_wrist_fit_lines(chosen("pelvis"), chosen("mano"))
            if new is not None:
                label.set_text("\n".join(new))

        def apply(*_):
            if self.ctrl.apply_waist_wrist_fit(chosen("pelvis"), chosen("mano"), scale_chk.get_active()):
                refresh()

        measure.connect("clicked", refresh)
        apply_btn.connect("clicked", apply)
        close.connect("clicked", lambda *_: win.close())
        for b in (measure, apply_btn, close):
            bar.append(b)
        box.append(bar)
        win.set_child(box)
        win.present()
        refresh()

    def _on_catalog_review(self, *_):
        job = self.ctrl.begin_preview_parts()
        if job is not None:
            self._run_task(tr("window.revisando_las_piezas"), job, lambda items, err: self.ctrl.finish_preview_parts(items, err),
                           tr("window.piezas_revisadas"))

    def _review_on_open(self) -> None:
        """Al abrir un proyecto (o su catálogo) con piezas de otra figura: las revisa en segundo plano para dibujarlas."""
        if self.ctrl.needs_review_on_open():
            self._on_catalog_review()

    def _open_project_path(self, path: str, catalog_root: str | None = None) -> None:
        try:
            self.ctrl.open_project(path, catalog_root=catalog_root)
        except CatalogNeeded as exc:
            if catalog_root is not None:            # la carpeta elegida tampoco es el catálogo: no insistir en bucle
                raise
            self._ask_catalog_for_project(path, exc)
            return
        self._review_on_open()

    def _ask_catalog_for_project(self, path: str, exc: "CatalogNeeded") -> None:
        """El proyecto es de una figura armada solo con piezas de catálogo (sin STL) y no está el catálogo de su línea:
        se pide la carpeta y se vuelve a abrir."""
        dlg = Gtk.FileDialog(title=tr("window.catalogo_de_la_linea_line_carpeta", line=exc.line))

        def finished(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                self._error(exc)                    # cancelado: se explica por qué no se abrió
                return
            try:
                self._open_project_path(path, f.get_path())
            except Exception as e:          # noqa: BLE001
                self._error(e)

        dlg.select_folder(self, None, finished)


    def _on_align_all(self, *_):
        self.ctrl.align_cuts_to_line()

    def _cat_parent(self) -> Gtk.Window:
        """Ventana de la que cuelgan los diálogos de catálogo: la de «Administrar catálogo» si está abierta (desde ahí se lanzan), si no esta."""
        return self._catalog_win if self._catalog_win is not None else self

    def _on_catalog_new(self, *_):
        """«Crear catálogo…»: elegir la carpeta nueva, después nombre de la línea y altura de figura."""
        name0, height0 = self.ctrl.default_catalog_line()
        dlg = Gtk.FileDialog(title=tr("window.carpeta_nueva_para_el_catalogo_de"), initial_name=name0)

        def picked(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return                      # cancelado
            self._catalog_line_dialog(f.get_path(), height0)

        dlg.save(self._cat_parent(), None, picked)

    def _catalog_line_dialog(self, path: str, height0: float) -> None:
        win = Gtk.Window(title=tr("window.crear_catalogo_de_la_linea"), transient_for=self._cat_parent(), modal=True, resizable=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12,
                      margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=tr("window.carpeta_path", path=path), xalign=0, wrap=True, max_width_chars=50))
        box.append(Gtk.Label(label=tr("window.nombre_de_la_linea_letras_numeros"), xalign=0))
        ent = Gtk.Entry(text=os.path.basename(path.rstrip(os.sep)), hexpand=True)
        box.append(ent)
        box.append(Gtk.Label(label=tr("window.altura_de_la_figura_de_la"), xalign=0))
        spin = Gtk.SpinButton.new_with_range(10.0, 500.0, 1.0)
        spin.set_value(height0)
        box.append(spin)
        row = Gtk.Box(spacing=6, halign=Gtk.Align.END, margin_top=6)
        cancel = Gtk.Button(label=tr("common.cancelar"))
        ok = Gtk.Button(label=tr("window.crear"))
        ok.add_css_class("suggested-action")
        row.append(cancel)
        row.append(ok)
        box.append(row)
        win.set_child(box)
        cancel.connect("clicked", lambda *_: win.close())

        def create(*_):
            if self.ctrl.create_catalog(path, ent.get_text(), spin.get_value()):
                win.close()
            else:
                self._error(ValueError(self.ctrl.message))   # deja abierto el diálogo para corregir nombre o altura

        ok.connect("clicked", create)
        win.present()

    def _on_catalog_open(self, *_):
        """«Abrir catálogo…»: busca la carpeta de un catálogo en el sistema de archivos."""
        dlg = Gtk.FileDialog(title=tr("window.catalogo_de_la_linea_carpeta"))

        def finished(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return                      # cancelado
            try:
                if self.ctrl.open_catalog(f.get_path()):
                    self._review_on_open()          # el proyecto ya traía piezas y faltaba el catálogo para verlas
            except Exception as e:          # noqa: BLE001
                self._error(e)

        dlg.select_folder(self._cat_parent(), None, finished)

    def _on_catalog_build(self, *_):
        """«Armar figura desde catálogo»: no hace falta un STL. Usa el catálogo abierto, el último que se usó o pide la carpeta."""
        if self._build_win is not None:
            self._build_win.present()
            return
        if not self.ctrl.session.catalog_root:
            from . import settings as GUI_SETTINGS

            last = GUI_SETTINGS.last_catalog()
            if last and self.ctrl.open_catalog(last):
                self._open_builder()
                return
            dlg = Gtk.FileDialog(title=tr("window.catalogo_de_la_linea_carpeta"))

            def finished(d, res):
                try:
                    f = d.select_folder_finish(res)
                except GLib.Error:
                    return                      # cancelado
                try:
                    if self.ctrl.open_catalog(f.get_path()):
                        self._open_builder()
                except Exception as e:          # noqa: BLE001
                    self._error(e)

            dlg.select_folder(self._cat_parent(), None, finished)
            return
        self._open_builder()

    def _open_builder(self) -> None:
        from .figure_window import FigureBuilderWindow

        try:
            win = FigureBuilderWindow(self, self.ctrl.session.catalog_root)
        except Exception as e:                  # noqa: BLE001
            self._error(e)
            return
        win.connect("close-request", self._on_builder_closed)
        self._build_win = win
        win.present()

    def _on_builder_closed(self, *_) -> bool:
        self._build_win = None
        return False

    def _sync_catalog_location(self, root: str | None) -> None:
        """Selector de catálogo + pista + carpeta donde se instalan (en un Flatpak es una ruta escondida bajo `~/.var/app/…`, por eso se
        muestra y se abre con un botón). El selector lista el abierto, los instalados desde internet y los que la aplicación recuerda."""
        base = _carpetas.catalogs_dir()
        self.lbl_cat_dir.set_text(tr("catalogo.carpeta_catalogos", ruta=_carpetas.short_path(base)))
        recorded = list(_settings.load()["catalogos"].values())
        choices = _carpetas.catalog_choices(root, recorded)
        self.lbl_cat_hint.set_label(tr("catalogo.sin_catalogo_elegi" if choices else "catalogo.sin_catalogo_pista"))
        self.lbl_cat_hint.set_visible(not root)
        cur = next((i for i, (_n, r) in enumerate(choices) if root and os.path.realpath(r) == os.path.realpath(root)), None)
        sig = (tuple(choices), cur)
        if sig != self._cat_dd_sig:                                  # la lista solo se redibuja si cambió: no se pisa la elección en curso
            self._cat_dd_sig = sig
            self._cat_choices = choices
            names = [n for n, _r in choices]
            labels = names if cur is not None else [tr("catalogo.elegir_catalogo"), *names]
            self._cat_dd_offset = 0 if cur is not None else 1
            prev, self._updating = self._updating, True               # el cambio de modelo avisa «selected»: que no cuente como una elección
            try:
                self.dd_catalog.set_model(Gtk.StringList.new(labels))
                self.dd_catalog.set_selected(cur if cur is not None else 0)
            finally:
                self._updating = prev
        self.dd_catalog.set_sensitive(bool(choices) and not self.ctrl.busy)

    def _on_catalog_selected(self, dd: Gtk.DropDown, _p) -> None:
        """Elegir un catálogo de la lista lo abre. Si no se pudo abrir, la lista vuelve al que estaba."""
        if self._updating:
            return
        i = dd.get_selected() - getattr(self, "_cat_dd_offset", 0)
        if i < 0 or i >= len(self._cat_choices):
            return                                                    # «Elegí un catálogo…»
        path = self._cat_choices[i][1]
        cur = self.ctrl.session.catalog_root
        if cur and os.path.realpath(cur) == os.path.realpath(path):
            return                                                    # ya estaba abierto (la lista se redibujó)
        try:
            ok = self.ctrl.open_catalog(path)
            if ok:
                self._review_on_open()
        except Exception as e:  # noqa: BLE001
            ok = False
            self._error(e)
        if not ok:
            self._cat_dd_sig = None                                   # fuerza redibujar la lista con el catálogo que sigue abierto
            self._sync_catalog_location(self.ctrl.session.catalog_root)

    def _on_catalog_folder(self, *_) -> None:
        """«Abrir carpeta»: la de los catálogos instalados desde internet (se crea si todavía no existe)."""
        base = _carpetas.catalogs_dir()
        _carpetas.open_folder(self, base, on_error=lambda why: self._error(Exception(tr("catalogo.error_abrir_carpeta", ruta=base, error=why))))

    def _on_catalog_manage(self, *_):
        """«Administrar catálogo…»: ventana con la lista de piezas, vista previa 3/4 y todo lo de catálogos (crear, abrir, armar
        figura, héroe desde el patrón, olvidar, eliminar). Abre aunque no haya catálogo: desde ahí se crea o se abre uno
        (una sola ventana)."""
        if self._catalog_win is not None:
            self._catalog_win.refresh_if_changed()
            self._catalog_win.present()
            return
        if not self.ctrl.session.catalog_root:
            from . import settings as GUI_SETTINGS

            last = GUI_SETTINGS.last_catalog()
            if last:
                self.ctrl.open_catalog(last)            # el último que se usó, si todavía existe; si no, la ventana abre vacía
        self._open_catalog_manager()

    def _on_vehicle(self) -> None:
        """«Vehículo…»: una ventana aparte; no toca la figura abierta."""
        if self._vehicle_win is None:
            from .vehicle_window import VehicleWindow

            self._vehicle_win = VehicleWindow(self)
            self._vehicle_win.connect("close-request", self._on_vehicle_closed)
        self._vehicle_win.present()

    def _on_vehicle_closed(self, *_) -> bool:
        self._vehicle_win = None
        return False

    def _on_catalog_online(self, *_) -> None:
        """«Explorar catálogos en línea…» (D18): una sola ventana; el catálogo abierto (si hay) es el destino de lo que se instale."""
        if self._online_win is not None:
            self._online_win.present()
            return
        from .catalog_online_window import OnlineCatalogWindow

        win = OnlineCatalogWindow(self, self.ctrl)
        win.connect("close-request", self._on_online_closed)
        self._online_win = win
        win.present()

    def _on_online_closed(self, *_) -> bool:
        self._online_win = None
        return False

    def _open_catalog_manager(self) -> None:
        from .catalog_window import CatalogManagerWindow

        win = CatalogManagerWindow(self, self.ctrl)
        win.connect("close-request", self._on_catalog_manager_closed)
        self._catalog_win = win
        win.present()

    def _on_retune_joint(self, _btn, ref: str) -> None:
        """«Reajustar la articulación de esta pieza…»: abre el gestor del catálogo con `ref` elegida y el modo de reajuste activo."""
        self._on_catalog_manage()
        if self._catalog_win is not None:
            self._catalog_win.edit_joint(ref)

    def _on_catalog_manager_closed(self, *_) -> bool:
        self._catalog_win = None
        return False                                  # deja que GTK cierre la ventana

    def _on_catalog_add(self, *_):
        """«Catalogar esta figura…»: diálogo para elegir qué lugares guardar y si va como versión nueva."""
        opts = self.ctrl.catalog_add_options()
        if opts is None:
            return
        win = Gtk.Window(title=tr("window.catalogar_esta_figura"), transient_for=self, modal=True, resizable=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=tr("window.piezas_que_se_guardan_en_el", prefijo=opts['prefijo']), xalign=0, wrap=True,
                             max_width_chars=60))
        checks: dict[str, Gtk.CheckButton] = {}
        for row in opts["lugares"]:
            lugar = row["lugar"]
            text = lugar.capitalize() + (f" — {row['nota']}" if row["nota"] else "")
            if row["existentes"]:
                text += ('  ' + tr("window.ya_esta_join", join=', '.join(row['existentes'])))
            chk = Gtk.CheckButton(label=text)
            chk.set_sensitive(row["disponible"])
            chk.set_active(bool(row["disponible"] and (not row["existentes"] or (lugar == "cabeza" and opts["cabeza_reemplazo"]))))
            checks[lugar] = chk
            box.append(chk)
        newv = Gtk.CheckButton(label=tr("window.guardar_como_version_nueva_si_la"))
        box.append(newv)

        def sync(*_):
            used = any(chk.get_active() and row["existentes"] for chk, row in zip(checks.values(), opts["lugares"]))
            if used:
                newv.set_active(True)

        for chk in checks.values():
            chk.connect("toggled", sync)
        sync()
        hint = ((tr("window.la_cabeza_que_se_guarda_es") + ' ')
                if opts["cabeza_reemplazo"] else "")
        hint += (tr("window.para_subir_solo_una_cabeza_nueva"))
        lab = Gtk.Label(label=hint, xalign=0, wrap=True, max_width_chars=60)
        lab.add_css_class("dim-label")
        box.append(lab)
        row = Gtk.Box(spacing=6, halign=Gtk.Align.END, margin_top=6)
        cancel, ok = Gtk.Button(label=tr("common.cancelar")), Gtk.Button(label=tr("window.catalogar"))
        ok.add_css_class("suggested-action")
        row.append(cancel)
        row.append(ok)
        box.append(row)
        win.set_child(box)
        cancel.connect("clicked", lambda *_: win.close())

        def go(*_):
            places = [lugar for lugar, chk in checks.items() if chk.get_active()]
            if not places:
                return
            nv, prefix = newv.get_active(), opts["prefijo"]
            win.close()
            self._run_task(tr("window.catalogando_la_figura"),
                           lambda progress: self.ctrl.session.catalog_add(prefix, places=places, new_version=nv),
                           lambda res, err: self.ctrl.catalog_add_done(res, err), tr("window.figura_catalogada"))

        ok.connect("clicked", go)
        win.present()

    def _on_hand_replacement(self, *_):
        self._pick_file(tr("window.mano_estandar_stl"), ["*.stl"], tr("window.archivos_stl"), self.ctrl.start_hand_place)

    def _on_foot_replacement(self, *_):
        self._pick_file(tr("window.pie_estandar_stl"), ["*.stl"], tr("window.archivos_stl"), self.ctrl.start_foot_place)

    def _on_foot_yaw(self, spin: Gtk.SpinButton) -> None:
        foot = self.ctrl.session.project.foot
        if self._updating or foot is None:
            return
        if abs(spin.get_value() - foot.yaw) > 1e-9:
            self.ctrl.set_foot_adjust(yaw=spin.get_value())

    def _on_hand_yaw(self, spin: Gtk.SpinButton) -> None:
        hand = self.ctrl.session.project.hand
        if self._updating or hand is None:
            return
        if abs(spin.get_value() - hand.yaw) > 1e-9:
            self.ctrl.set_hand_adjust(yaw=spin.get_value())

    def _on_front(self, dd: Gtk.DropDown, _p) -> None:
        if self._updating:
            return
        front = "+Y" if dd.get_selected() == 0 else "-Y"
        if front == self.ctrl.session.project.front:
            return
        loss = self.ctrl.front_change_loss()
        if not loss:
            self.ctrl.set_front(front)
            return
        dlg = Gtk.AlertDialog(
            message=tr("window.cambiar_hacia_donde_mira_la_figura"),
            detail=(tr("window.esto_borra") + ' ') + ", ".join(loss) + (' ' + tr("window.y_no_se_puede_deshacer_cambiar")),
            buttons=[tr("common.cancelar"), tr("window.cambiar_y_borrar")], cancel_button=0, default_button=0)

        def answered(d, res) -> None:
            try:
                ok = d.choose_finish(res) == 1
            except GLib.Error:
                ok = False
            if ok:
                self.ctrl.set_front(front)
            else:                                   # vuelve el desplegable al valor vigente
                self._updating = True
                try:
                    self.dd_front.set_selected(0 if self.ctrl.session.project.front == "+Y" else 1)
                finally:
                    self._updating = False

        dlg.choose(self, None, answered)

    # --------------------------------------------------------------- diálogos
    def _error(self, e: Exception) -> None:
        Gtk.AlertDialog(message=tr("window.no_se_pudo_completar_la_accion"), detail=str(e)).show(self)

    @staticmethod
    def _filters(name: str, patterns: list[str]) -> Gio.ListStore:
        f = Gtk.FileFilter()
        f.set_name(name)
        for p in patterns:
            f.add_pattern(p)
            f.add_pattern(p.upper())
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f)
        return store

    def _pick_file(self, title: str, patterns: list[str], label: str, done) -> None:
        dlg = Gtk.FileDialog(title=title, filters=self._filters(label, patterns))

        def finished(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return                      # cancelado
            try:
                done(f.get_path())
            except Exception as e:          # noqa: BLE001 — se informa al usuario
                self._error(e)

        dlg.open(self, None, finished)

    # ------------------------------------------------------- tareas largas
    @staticmethod
    def _fmt_elapsed(sec: float) -> str:
        sec = int(sec)
        h, rem = divmod(sec, 3600)
        m, sc = divmod(rem, 60)
        return f"{h}:{m:02d}:{sc:02d}" if h else f"{m}:{sc:02d}"

    def _run_task(self, label: str, job, done, done_label: str = "Terminado") -> None:
        """Corre `job(progress)` en un hilo (la interfaz sigue viva) y llama `done(resultado, error)` en el hilo principal.

        Mientras tanto el panel Estado muestra un spinner y un cronómetro con el tiempo transcurrido, para que se vea
        que el programa trabaja y no está colgado."""
        token = CancelToken()
        self._task = {"label": label, "done": done_label, "t0": time.monotonic(), "token": token}
        self._task_serial += 1
        stages, self.ctrl.progress_stages = self.ctrl.progress_stages, None      # el plan lo deja `begin_*` del controlador
        self.progress_panel.start(stages, label)
        self.spinner.set_visible(True)
        self.spinner.start()
        self.btn_task_cancel.set_label(tr("common.cancelar"))
        self.btn_task_cancel.set_sensitive(True)
        self.btn_task_cancel.set_visible(True)
        self._task_tick()
        GLib.timeout_add(200, self._task_tick)

        def work() -> None:
            try:
                result = job(token.wrap(lambda text: GLib.idle_add(self._progress_idle, text)))
            except Exception as e:          # noqa: BLE001 — se informa en el estado
                GLib.idle_add(self._task_done_idle, done, None, e)
            else:
                GLib.idle_add(self._task_done_idle, done, result, None)

        threading.Thread(target=work, daemon=True, name="afm-task").start()

    def _on_task_cancel(self) -> None:
        t = self._task
        if t is None:
            self.ctrl.cancel_joint_preview()             # sin tarea larga: es el cálculo de la simulación
            return
        t["token"].cancel()
        self.btn_task_cancel.set_sensitive(False)
        self.btn_task_cancel.set_label(tr("window.cancelando"))

    def _collapse_progress(self, serial: int) -> bool:
        if serial == self._task_serial and self._task is None:      # no si arrancó otra tarea en el medio
            self.progress_panel.hide_panel()
        return False

    def _task_tick(self) -> bool:
        t = self._task
        if t is None:
            return False                    # terminó: se corta el temporizador
        extra = (' ' + tr("window.cancelando_termina_el_paso_en_curso")) if t["token"].cancelled else ""
        self.lbl_task.set_text(f"{t['label']} · {self._fmt_elapsed(time.monotonic() - t['t0'])}{extra}")
        return True

    def _task_done_idle(self, done, result, error) -> bool:
        t, self._task = self._task, None
        self.spinner.stop()
        self.spinner.set_visible(False)
        self.btn_task_cancel.set_visible(False)
        cancelled = isinstance(error, TaskCancelled)
        took = self._fmt_elapsed(time.monotonic() - t["t0"]) if t else ""
        self.progress_panel.finish(error is None, (t or {}).get("done", ""))
        if cancelled and self.progress_panel.get_visible():
            self.progress_panel.bar.set_text(tr("common.cancelado"))
        self._task_serial += 1
        if error is None or cancelled:          # si salió bien (o se canceló) se pliega solo; si falló queda visible
            GLib.timeout_add_seconds(4, self._collapse_progress, self._task_serial)
        self.lbl_task.set_text((tr("common.cancelado") if cancelled else tr("window.fallo_a_los_took", took=took) if error else tr("window.done_en_took", done=t['done'], took=took)) if t else "")
        done(result, error)
        return False

    def _progress_idle(self, text: str) -> bool:
        self.progress_panel.feed(text)
        self.ctrl.report_progress(text)
        return False                        # no repetir

    def _on_generate(self) -> None:
        """«Generar figura»: si hay piezas de catálogo sin revisar las revisa primero (rápido) y avisa antes de generar."""
        ctrl = self.ctrl
        if ctrl.loaded and not ctrl.busy and ctrl.session.project.parts and not ctrl.session.part_preview_fresh():
            job = ctrl.begin_preview_parts()
            if job is not None:
                def reviewed(items, err) -> None:
                    ctrl.finish_preview_parts(items, err)
                    if err is None:
                        self._confirm_generate()

                self._run_task(tr("window.revisando_las_piezas"), job, reviewed, tr("window.piezas_revisadas"))
                return
        self._confirm_generate()

    def _confirm_generate(self) -> None:
        issues = self.ctrl.pregenerate_issues()
        bad, warn = issues["bloqueantes"], issues["avisos"]
        if not bad and not warn:
            self._start_generate()
            return
        lines = [("✗ " + t) for t in bad] + [("• " + t) for t in warn]
        detail = "\n".join(lines[:12]) + (('\n' + tr("common.y_v_mas", v=len(lines) - 12)) if len(lines) > 12 else "")
        if bad:
            detail += ('\n\n' + tr("window.generar_con_esto_probablemente_falle_o"))
        dlg = Gtk.AlertDialog(message=tr("window.antes_de_generar"), detail=detail, buttons=[tr("common.cancelar"), tr("window.generar_igual")],
                              cancel_button=0, default_button=0)

        def answered(d, res) -> None:
            try:
                i = d.choose_finish(res)
            except GLib.Error:
                return
            if i == 1:
                self._start_generate()

        dlg.choose(self, None, answered)

    def _start_generate(self) -> None:
        job = self.ctrl.begin_generate()
        if job is not None:
            self._run_task(tr("window.generando_la_figura"), job, lambda outcome, err: self.ctrl.finish_generate(outcome, err), tr("common.figura_generada"))

    def _start_pose_texture(self) -> bool:
        """Colorea la vista de pose en un hilo (pedido por el visor al repintar): panel de avance, cronómetro y cancelar, como al generar."""
        if self._task is not None:                  # otra tarea en curso: al terminar se repinta y el visor lo vuelve a pedir
            return False
        job = self.ctrl.begin_pose_texture()
        if job is not None:
            key, work = job
            self._run_task(tr("window.coloreando_la_pose"), work, lambda res, err: (self.ctrl.finish_pose_texture(key, res, err), self.gl.queue_render()),
                           tr("window.pose_coloreada"))
        return False

    def _on_export(self) -> None:
        dlg = Gtk.FileDialog(title=tr("window.carpeta_donde_exportar_las_piezas"))

        def finished(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            outdir = f.get_path()
            job = self.ctrl.begin_export(outdir, orient=self.chk_orient.get_active(), flat=self.chk_flat.get_active())
            if job is None:
                return

            def done(info, err) -> None:
                self.ctrl.finish_export(info, outdir, err)
                if err is not None:
                    self._error(err)

            self._run_task(tr("window.exportando_las_piezas"), job, done, tr("window.piezas_exportadas"))

        dlg.select_folder(self, None, finished)

    def _on_apply_height(self) -> None:
        self.spin_height.update()            # toma lo tipeado aunque no se haya confirmado
        if not self.ctrl.set_ref_height(self.spin_height.get_value()):
            self._shown_height = self.ctrl.session.project.params.ref_height
            self.spin_height.set_value(self._shown_height)

    def _on_load_profile(self) -> None:
        names = self.ctrl.profile_names()
        if not names:
            return
        if self.ctrl.load_profile(names[self.dd_profile.get_selected()]):
            self._updating = True
            try:
                for key, spin in self.param_spins.items():
                    spin.set_value(self.ctrl.get_param(key))
            finally:
                self._updating = False

    def _on_save_profile(self) -> None:
        name = self.ent_profile.get_text().strip()
        if self.ctrl.save_profile(name):
            names = self.ctrl.profile_names()
            self.dd_profile.set_model(Gtk.StringList.new(names))
            self.dd_profile.set_selected(names.index(name) if name in names else 0)

    _PROBE_KINDS = ("hip", "shoulder", "hinge", "grip", "swivel", "ball")      # mismo orden que `dd_probe`

    def _probe_clear_entry_refresh(self) -> None:
        """El campo de holguras muestra de fondo las de fábrica de la tirada elegida; no vale para las manos de agarre."""
        from .. import probes
        from ..params import Params

        which = self._PROBE_KINDS[self.dd_probe.get_selected()]
        defaults = {"hinge": probes.DEFAULT_HINGE_CLEARANCES, "ball": probes.BALL_CLEARANCES}.get(which, probes.DEFAULT_CLEARANCES)
        deltas = {"hinge": probes.DEFAULT_HINGE_PIN_DELTAS, "ball": probes.BALL_DIAMETER_DELTAS}.get(which, probes.DEFAULT_SHAFT_DELTAS)
        self.ent_probe_clear.set_placeholder_text(" ".join(f"{c:g}" for c in defaults))
        self.ent_probe_clear.set_sensitive(which != "grip")
        self.ent_probe_delta.set_placeholder_text(" ".join(f"{d:g}" for d in deltas))
        self.ent_probe_delta.set_sensitive(which != "grip")
        try:
            axial = self.ctrl.session.project.params.axial_clearance
        except AttributeError:                                        # la ventana todavía se está armando
            axial = Params().axial_clearance
        self.ent_probe_axial.set_placeholder_text(f"{axial:g}")
        self.ent_probe_axial.set_sensitive(which == "hinge")

    def _on_probes(self) -> None:
        from .. import probes

        which = self._PROBE_KINDS[self.dd_probe.get_selected()]
        try:
            clearances = probes.parse_clearances(self.ent_probe_clear.get_text()) if which != "grip" else None
            deltas = probes.parse_deltas(self.ent_probe_delta.get_text()) if which != "grip" else None
            axials = probes.parse_clearances(self.ent_probe_axial.get_text()) if which == "hinge" else None
        except ValueError as exc:
            self._error(exc)
            return
        dlg = Gtk.FileDialog(title=tr("window.carpeta_donde_guardar_las_probetas"))

        def finished(d, res):
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            outdir = f.get_path()
            job = self.ctrl.begin_export_probes(outdir, which=which, clearances=clearances, shaft_deltas=deltas, axial_clearances=axials)
            if job is None:
                return

            def done(info, err) -> None:
                self.ctrl.finish_export_probes(info, outdir, which, err)
                if err is not None:
                    self._error(err)
                else:
                    self._probe_refresh()

            self._run_task(tr("window.generando_las_probetas"), job, done, tr("window.probetas_generadas"))

        dlg.select_folder(self, None, finished)

    def _probe_refresh(self) -> None:
        """Pone la tabla y la lista de celdas de la tirada de probetas actual (generada o cargada)."""
        choices = self.ctrl.probe_choices() or [tr("parametros.sin_tirada_de_probetas")]
        self.dd_probe_cell.set_model(Gtk.StringList.new(choices))
        self.dd_probe_cell.set_selected(0)
        self.lbl_probe_table.set_text(self.ctrl.probe_table)
        self.btn_probe_use.set_sensitive(self.ctrl.probe_manifest is not None)

    def _on_probe_use(self) -> None:
        if self.ctrl.probe_manifest is not None and self.ctrl.apply_probe_choice(self.dd_probe_cell.get_selected()):
            self._probe_propagate_dialog()

    def _probe_propagate_dialog(self) -> None:
        """Después de «Usar esta celda»: ofrece llevar esos mismos valores a un perfil de línea, a la línea de uno o más catálogos
        (lo que usa «Armar figura desde catálogo») y a los valores por defecto de la aplicación. Cada destino es opcional."""
        from .. import profile as PF

        pend = self.ctrl.probe_applied
        if not pend:
            return
        win = Gtk.Window(title=tr("window.propagar_titulo", n=pend["n"]), transient_for=self, modal=True, resizable=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12,
                      margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=tr("window.propagar_resumen", detalle=pend["resumen"]), xalign=0, wrap=True, max_width_chars=60))
        vals = Gtk.Label(label="\n".join(PF.format_changes(pend["cambios"])), xalign=0, wrap=True, selectable=True, max_width_chars=60)
        vals.add_css_class("monospace")
        box.append(vals)
        box.append(Gtk.Label(label=tr("window.propagar_donde_mas"), xalign=0, wrap=True, max_width_chars=60))

        # perfil de línea
        names = self.ctrl.profile_names()
        sel = self.dd_profile.get_selected() if names else 0
        typed = self.ent_profile.get_text().strip()
        chk_prof = Gtk.CheckButton(label=tr("window.propagar_perfil"), active=True)
        box.append(chk_prof)
        ent_prof = Gtk.Entry(text=typed or (names[sel] if names and sel < len(names) else "mi_linea"), hexpand=True, margin_start=24)
        box.append(ent_prof)
        box.append(Gtk.Label(label=tr("window.propagar_perfil_ayuda"), xalign=0, wrap=True, max_width_chars=60, margin_start=24,
                             css_classes=["dim-label"]))

        # catálogos
        cats = self.ctrl.known_catalogs()
        box.append(Gtk.Label(label=tr("window.propagar_catalogos"), xalign=0, wrap=True, max_width_chars=60))
        cat_chks: list[tuple[Gtk.CheckButton, str]] = []
        for i, (name, root) in enumerate(cats):
            chk = Gtk.CheckButton(label=f"{name} — {root}", active=(i == 0 and root == self.ctrl.session.catalog_root), margin_start=24)
            box.append(chk)
            cat_chks.append((chk, root))
        if not cats:
            box.append(Gtk.Label(label=tr("window.propagar_sin_catalogos"), xalign=0, wrap=True, max_width_chars=60, margin_start=24,
                                 css_classes=["dim-label"]))

        # valores por defecto de la aplicación
        chk_def = Gtk.CheckButton(label=tr("window.propagar_por_defecto"))
        box.append(chk_def)
        box.append(Gtk.Label(label=tr("window.propagar_por_defecto_ayuda"), xalign=0, wrap=True, max_width_chars=60, margin_start=24,
                             css_classes=["dim-label"]))

        row = Gtk.Box(spacing=6, halign=Gtk.Align.END, margin_top=6)
        cancel = Gtk.Button(label=tr("window.propagar_ahora_no"))
        ok = Gtk.Button(label=tr("window.propagar_aplicar"))
        ok.add_css_class("suggested-action")
        row.append(cancel)
        row.append(ok)
        box.append(row)
        win.set_child(box)
        cancel.connect("clicked", lambda *_: win.close())

        def apply(*_):
            lines = self.ctrl.propagate_probe(profile_name=ent_prof.get_text() if chk_prof.get_active() else None,
                                              catalog_roots=[r for c, r in cat_chks if c.get_active()],
                                              as_default=chk_def.get_active())
            pnames = self.ctrl.profile_names()
            self.dd_profile.set_model(Gtk.StringList.new(pnames or [tr("parametros.sin_perfiles")]))
            win.close()
            Gtk.AlertDialog(message=tr("window.propagar_resultado"), detail="\n".join(lines)).show(self)

        ok.connect("clicked", apply)
        win.present()

    def _on_clear_app_defaults(self) -> None:
        self.ctrl.clear_app_defaults()

    def _on_probe_load(self) -> None:
        def loaded(path: str) -> None:
            self.ctrl.load_probe_manifest(path)
            self._probe_refresh()

        self._pick_file(tr("parametros.cargar_tirada_anterior"), ["*.json"], tr("window.tirada_de_probetas_json"), loaded)

    def _on_head_replacement(self, *_):
        self._pick_file(tr("window.cabeza_de_reemplazo_stl"), ["*.stl"], tr("window.archivos_stl"), self.ctrl.set_head_replacement)

    def _on_open_stl(self, *_):
        self._pick_file(tr("window.abrir_stl"), ["*.stl"], tr("window.archivos_stl"), self._open_stl_task)

    def _open_stl_task(self, path: str) -> None:
        """Abre el STL en un hilo: leer y reparar la malla puede tardar (y la interfaz no debe congelarse)."""
        job = self.ctrl.begin_open_stl(path)
        if job is None:
            return

        def done(session, err) -> None:
            self.ctrl.finish_open_stl(path, session, err)
            if err is not None:
                self._error(err)

        self._run_task(tr("window.abriendo_el_stl"), job, done, tr("window.stl_abierto"))

    def _on_open_project(self, *_):
        self._pick_file(tr("window.abrir_proyecto"), ["*.proyecto", "*.json"], tr("window.proyectos"), self._open_project_path)

    def _on_weapon_open(self, *_):
        self._pick_file(tr("window.arma_stl"), ["*.stl"], tr("window.archivos_stl"), lambda path: self.ctrl.open_weapon(path))

    def _on_weapon_roll(self) -> None:
        self.ctrl.set_weapon_roll(None if self.chk_weapon_roll.get_active() else self.spin_weapon_roll.get_value())

    def _on_weapon_save(self, *_):
        self.ctrl.save_weapon(self.ent_weapon_id.get_text().strip() or None, self.chk_weapon_ver.get_active())

    # ------------------------------------------------------- color (FBX con textura)
    def _color_spin(self, parent, label: str, rng, step: float, digits: int, field: str) -> Gtk.SpinButton:
        row = Gtk.Box(spacing=6)
        row.append(Gtk.Label(label=label, xalign=0, hexpand=True, wrap=True))
        spin = Gtk.SpinButton.new_with_range(rng[0], rng[1], step)
        spin.set_digits(digits)
        spin.connect("value-changed", lambda b: None if self._updating else self.ctrl.update_color(**{field: b.get_value()}))
        row.append(spin)
        parent.append(row)
        return spin

    def _on_color_pick(self) -> None:
        self._pick_file(tr("color.panel_titulo_dialogo"), ["*.fbx", "*.FBX"], tr("color.panel_filtro_fbx"), lambda path: self.ctrl.set_color(path))

    def _on_color_relocate(self) -> None:
        self._pick_file(tr("color.panel_titulo_dialogo"), ["*.fbx", "*.FBX"], tr("color.panel_filtro_fbx"), lambda path: self.ctrl.relocate_color(path))

    def _on_color_fill(self) -> None:
        if self._updating:
            return
        self.ctrl.update_color(fill="extend" if self.dd_color_fill.get_selected() == 0 else self.ent_color_fill.get_text().strip())

    def _refresh_color(self) -> None:
        """Sincroniza el bloque «Color» con `project.color` y el informe del último export (se llama dentro de `_refresh`)."""
        ctrl = self.ctrl
        spec = ctrl.color_spec()
        txt = ctrl.color_summary()
        problem = ctrl.color_source_problem()
        if problem:
            txt += "\n" + problem
        if self.lbl_color.get_text() != txt:
            self.lbl_color.set_text(txt)
        free = not ctrl.busy
        for w in (self.spin_color_texel, self.spin_color_eps, self.dd_color_fill, self.ent_color_fill, self.dd_color_side):
            w.set_sensitive(bool(spec is not None and free))
        self.btn_color_pick.set_sensitive(free)
        self.chk_color_tex.set_sensitive(bool(free and ctrl.session.texture_available()))
        if self.chk_color_tex.get_active() != ctrl.show_texture:
            self.chk_color_tex.set_active(ctrl.show_texture)
        self.btn_color_relocate.set_sensitive(bool(spec is not None and free))
        self.btn_color_remove.set_sensitive(bool(spec is not None and free))
        if spec is not None:
            if abs(self.spin_color_texel.get_value() - spec.texel_mm) > 1e-9:
                self.spin_color_texel.set_value(spec.texel_mm)
            if abs(self.spin_color_eps.get_value() - spec.eps) > 1e-9:
                self.spin_color_eps.set_value(spec.eps)
            want = 0 if spec.fill == "extend" else 1
            if self.dd_color_fill.get_selected() != want:
                self.dd_color_fill.set_selected(want)
            if spec.fill != "extend" and self.ent_color_fill.get_text() != spec.fill:
                self.ent_color_fill.set_text(spec.fill)
            if self.dd_color_side.get_selected() != int(spec.symmetric):
                self.dd_color_side.set_selected(int(spec.symmetric))
        rows = "\n".join(tr("color.panel_fila", pieza=n, pct=f"{p:.0f}", estado=e) for n, p, e in ctrl.color_report_rows())
        if self.lbl_color_report.get_text() != rows:
            self.lbl_color_report.set_text(rows)

    # ------------------------------------------------------------------ salida para Bambu Studio (3MF / OBJ de color plano; sin catálogo)
    def _refresh_bambu(self) -> None:
        """Sincroniza la sección «Salida para Bambu Studio» con `ctrl.bambu` (se llama dentro de `_refresh`). Las filas del selector solo se rehacen
        si cambian los colores de la figura; lo demás (marcas, color de salida, textos) se actualiza en su lugar, para no cerrar el selector de color."""
        ctrl = self.ctrl
        b = ctrl.bambu
        free = not ctrl.busy
        if self.chk_bambu.get_active() != b.enabled:
            self.chk_bambu.set_active(b.enabled)
        if int(self.sp_bambu_n.get_value()) != int(b.colors):
            self.sp_bambu_n.set_value(int(b.colors))
        if abs(self.sp_bambu_min.get_value() - float(b.min_pct)) > 1e-9:
            self.sp_bambu_min.set_value(float(b.min_pct))
        for w in (self.chk_bambu, self.sp_bambu_n, self.sp_bambu_min):
            w.set_sensitive(free)
        try:
            cands = b.candidates() if b.has_colors() else []
        except Exception as exc:                              # noqa: BLE001 — el selector queda vacío y se dice por qué
            cands = []
            self.lbl_bambu_info.set_text(tr("figure_window.bambu_vista_error", exc=exc))
        sig = tuple((c["hex"], tuple(c["nombres"])) for c in cands)
        if sig != self._bambu_sig:
            self._bambu_sig = sig
            self._rebuild_bambu_rows(cands)
        else:
            self._bambu_guard_set(cands)
        have = bool(cands)
        self.btn_bambu_auto.set_sensitive(have and b.is_custom() and free)
        self.btn_bambu_export.set_sensitive(have and free)
        self.chk_bambu_view.set_sensitive(have and free)
        if self.chk_bambu_view.get_active() != (ctrl.show_bambu and have):
            self.chk_bambu_view.set_active(ctrl.show_bambu and have)

    @staticmethod
    def _bambu_row_text(c: dict) -> str:
        return tr("figure_window.bambu_sel_fila", nombre=", ".join(c["nombres"]) if c["nombres"] else c["hex"], hex=c["out_hex"], pct=f"{c['area_pct']:.1f}")

    def _rebuild_bambu_rows(self, cands: list) -> None:
        box = self.box_bambu_rows
        while (child := box.get_first_child()) is not None:
            box.remove(child)
        self._bambu_w = {}
        if not cands:
            note = Gtk.Label(label=tr("generar.bambu_sel_sin_figura"), xalign=0, wrap=True)
            note.add_css_class("dim-label")
            box.append(note)
            return
        for c in cands:
            line = Gtk.Box(spacing=6)
            chk = Gtk.CheckButton(active=c["enabled"])
            chk.set_tooltip_text(tr("figure_window.bambu_sel_usar_tip"))
            chk.connect("toggled", lambda w, h=c["hex"]: None if self._updating else self._on_bambu_enabled(w, h))
            line.append(chk)
            btn = None
            if hasattr(Gtk, "ColorDialogButton"):             # GTK ≥ 4.10; en una versión anterior solo queda la fila de texto
                btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog())
                btn.set_rgba(_rgba(c["out_hex"]))
                btn.set_tooltip_text(tr("figure_window.bambu_sel_color_tip"))
                btn.connect("notify::rgba", lambda w, _p, h=c["hex"]: None if self._updating else self._on_bambu_color(w, h))
                line.append(btn)
            lbl = Gtk.Label(label=self._bambu_row_text(c), xalign=0, hexpand=True)
            line.append(lbl)
            reset = Gtk.Button(label="↺", visible=c["cambiado"])
            reset.set_tooltip_text(tr("figure_window.bambu_sel_color_restablecer"))
            reset.connect("clicked", lambda _w, h=c["hex"]: self._on_bambu_color_reset(h))
            line.append(reset)
            box.append(line)
            self._bambu_w[c["hex"]] = {"chk": chk, "btn": btn, "lbl": lbl, "reset": reset}

    def _bambu_guard_set(self, cands: list) -> None:
        """Pone las filas existentes al día (marca, color de salida, texto, ↺) sin rehacerlas."""
        for c in cands:
            w = self._bambu_w.get(c["hex"])
            if w is None:
                continue
            if w["chk"].get_active() != c["enabled"]:
                w["chk"].set_active(c["enabled"])
            if w["btn"] is not None and _hex_of(w["btn"].get_rgba()) != c["out_hex"]:
                w["btn"].set_rgba(_rgba(c["out_hex"]))
            text = self._bambu_row_text(c)
            if w["lbl"].get_text() != text:
                w["lbl"].set_text(text)
            w["reset"].set_visible(c["cambiado"])

    def _on_bambu_settings(self) -> None:
        self.ctrl.set_bambu(enabled=self.chk_bambu.get_active(), colors=int(self.sp_bambu_n.get_value()),
                            min_pct=round(self.sp_bambu_min.get_value(), 1))
        if self.ctrl.show_bambu:                                  # en modo automático el tope y el % mueven las casillas del selector
            self._schedule_bambu_preview()

    def _bambu_changed(self) -> None:
        """Cambió el selector: la vista (si está prendida) se recalcula tras una pausa corta; si no, se calcula al prenderla."""
        self.ctrl.bambu_changed()
        if self.ctrl.show_bambu:
            self._schedule_bambu_preview()

    def _on_bambu_enabled(self, chk, hex_color: str) -> None:
        try:
            self.ctrl.bambu.set_enabled(hex_color, chk.get_active())
        except ValueError as exc:                                 # p. ej. no puede quedar sin colores: se vuelve a marcar
            self.ctrl._changed(str(exc), scene=False)
        self._bambu_changed()

    def _on_bambu_color(self, btn, hex_color: str) -> None:
        try:
            self.ctrl.bambu.set_output_color(hex_color, _hex_of(btn.get_rgba()))
        except ValueError as exc:
            self.ctrl._changed(str(exc), scene=False)
        self._bambu_changed()

    def _on_bambu_color_reset(self, hex_color: str) -> None:
        try:
            self.ctrl.bambu.set_output_color(hex_color, hex_color)
        except ValueError as exc:
            self.ctrl._changed(str(exc), scene=False)
        self._bambu_changed()

    def _on_bambu_auto(self) -> None:
        self.ctrl.bambu.reset()
        self._bambu_changed()

    def _on_bambu_view(self, on: bool) -> None:
        ctrl = self.ctrl
        if not on:
            ctrl.set_show_bambu(False)
            return
        ctrl.show_bambu = True
        if ctrl.bambu_view_parts() is None:
            self._run_bambu_preview()                             # al prender se calcula con lo de ese momento
        else:
            ctrl._changed()

    def _schedule_bambu_preview(self) -> None:
        if self._bambu_timer:
            GLib.source_remove(self._bambu_timer)
        self._bambu_timer = GLib.timeout_add(250, self._run_bambu_preview)

    def _run_bambu_preview(self) -> bool:
        """Calcula en un hilo la vista previa del 3MF (en una figura grande tarda); el último pedido es el que vale."""
        self._bambu_timer = 0
        ctrl = self.ctrl
        job = ctrl.begin_bambu_preview()
        if job is None:
            ctrl.show_bambu = False
            ctrl._changed()                                       # el motivo ya quedó en el estado; la casilla «Vista Bambu» se desmarca
            return False
        token, work = job
        self.lbl_bambu_info.set_text(tr("figure_window.bambu_vista_calculando"))

        def run() -> None:
            try:
                parts, summary = work()
            except Exception as exc:                              # noqa: BLE001 — se informa en el estado
                GLib.idle_add(self._bambu_preview_done, token, None, None, exc)
            else:
                GLib.idle_add(self._bambu_preview_done, token, parts, summary, None)

        threading.Thread(target=run, daemon=True, name="afm-vista-bambu").start()
        return False

    def _bambu_preview_done(self, token: int, parts, summary, error) -> bool:
        self.ctrl.finish_bambu_preview(token, parts, summary, error)
        return False

    def _on_bambu_export(self) -> None:
        """«Exportar 3MF ahora»: reescribe solo los archivos de Bambu del último export con los colores del selector."""
        job = self.ctrl.begin_export_bambu()
        if job is None:
            return

        def done(rep, err) -> None:
            self.ctrl.finish_export_bambu(rep, err)
            if err is not None:
                self._error(err)

        self._run_task(tr("figure_window.bambu_exportando"), job, done, tr("generar.bambu_exportado_listo"))

    def _refill_project_accessories(self) -> None:
        """Una casilla por accesorio del catálogo, marcada con cómo se lleva con la mano pegada; solo se rehace si algo cambió."""
        ctrl = self.ctrl
        metas = ctrl.accessory_pieces()
        labels = ctrl.project_accessory_labels() if metas else {}
        chosen = {a.pieza for a in ctrl.session.project.accesorios}
        sig = (tuple((m.ref, labels.get(m.ref, ""), m.ref in chosen) for m in metas), bool(ctrl.busy))
        if sig == self._acc_sig:
            return
        self._acc_sig = sig
        while (child := self.box_proj_acc.get_first_child()) is not None:
            self.box_proj_acc.remove(child)
        if not metas:
            lbl = Gtk.Label(label=tr("window.el_catalogo_abierto_no_tiene_accesorios"), xalign=0, wrap=True)
            lbl.add_css_class("dim-label")
            self.box_proj_acc.append(lbl)
        for m in metas:
            text = m.ref + (f" — {labels[m.ref]}" if labels.get(m.ref) else "")
            chk = Gtk.CheckButton(label=text)
            chk.set_active(m.ref in chosen)
            chk.set_sensitive(not ctrl.busy)
            chk.connect("toggled", lambda b, r=m.ref: None if self._updating else self.ctrl.set_project_accessory(r, b.get_active()))
            self.box_proj_acc.append(chk)

    def _on_grip_plane(self, *_):
        self.ctrl.start_grip_plane()

    def _on_grip_center(self, *_):
        self.ctrl.start_grip_center()

    def _on_grip_end(self, *_):
        self.ctrl.start_grip_end()

    def _on_grip_end_clear(self, *_):
        self.ctrl.clear_grip_end()

    def _on_grip_clear(self, *_):
        self.ctrl.clear_grip_manual()

    def _on_grip_pick(self, *_):
        cat_stl = self.ctrl.grip_catalog_stl_path()
        if cat_stl is not None:                      # previsualizando la mano del catálogo: se taladra esa, sin pedir archivo
            self._grip_task(cat_stl)
            return
        self._pick_file(tr("window.mano_estandar_stl"), ["*.stl"], tr("window.archivos_stl"), self._grip_task)

    def _on_grip_preview_toggled(self, btn) -> None:
        if self._updating:
            return
        ctrl = self.ctrl
        if not btn.get_active():
            ctrl.set_grip_preview(False)
            return
        if ctrl.loaded and ctrl.session.project.hand is not None:      # hay mano pegada: se previsualiza en ella
            ctrl.set_grip_preview(True)
            self._grip_preview_soon()
            return
        cat = ctrl.grip_preview_catalog_hand()                          # sin mano pegada: ofrecer la del catálogo
        if cat is None:
            self._updating = True
            btn.set_active(False)
            self._updating = False
            ctrl.set_grip_preview(True)                                 # deja el aviso de qué falta en el estado
            return
        dlg = Gtk.AlertDialog(message=tr("window.no_hay_una_mano_pegada_a_la_figura"),
                              detail=tr("window.tomo_la_mano_del_catalogo_ref_para", ref=cat[1]),
                              buttons=[tr("common.cancelar"), tr("window.usar_la_del_catalogo")], cancel_button=0, default_button=1)

        def answered(d, res) -> None:
            try:
                ok = d.choose_finish(res) == 1
            except GLib.Error:
                ok = False
            if ok and ctrl.set_grip_preview(True, catalog_hand=cat):
                self._grip_preview_soon()
            else:
                self._updating = True
                btn.set_active(False)
                self._updating = False

        dlg.choose(self, None, answered)

    def _grip_preview_soon(self) -> None:
        """Recalcula la previsualización poco después del último cambio (los controles se mueven en ráfaga)."""
        if getattr(self, "_grip_pv_timer", 0):
            GLib.source_remove(self._grip_pv_timer)
        self._grip_pv_timer = GLib.timeout_add(500, self._grip_preview_run)

    def _grip_preview_run(self) -> bool:
        self._grip_pv_timer = 0
        ctrl = self.ctrl
        if not ctrl.grip_preview_stale:
            return False
        if ctrl.busy or self._task is not None:                  # otra tarea en curso: se reintenta cuando termine
            self._grip_pv_timer = GLib.timeout_add(700, self._grip_preview_run)
            return False
        job = ctrl.begin_grip_preview()
        if job is None:
            return False

        def done(res, err) -> None:
            ctrl.finish_grip_preview(res, err)
            if err is not None:
                self._error(err)
            else:
                self._show_grip_warning()
                if ctrl.grip_preview_stale:                        # se cambió la elección mientras se calculaba
                    self._grip_preview_soon()

        self._run_task(tr("window.previsualizando_el_agarre"), job, done, tr("window.agarre_previsualizado"))
        return False

    def _show_grip_warning(self) -> None:
        """Elección manual que rompe el anillo o deja la pared fina: se avisa y se sigue igual (lo que el usuario ve manda)."""
        txt = self.ctrl.pop_grip_warning()
        if txt:
            Gtk.AlertDialog(message=tr("window.agarre_aviso_titulo"), detail=txt + "\n\n" + tr("window.agarre_aviso_sigue"),
                            buttons=[tr("common.cerrar")], default_button=0).show(self)

    def _grip_task(self, path: str) -> None:
        """Busca el canal y taladra la mano en un hilo (tarda hasta un minuto y la interfaz no debe congelarse)."""
        job = self.ctrl.begin_grip(path)
        if job is None:
            return

        def done(res, err) -> None:
            self.ctrl.finish_grip(res, err)
            if err is not None:
                self._error(err)
            else:
                self._show_grip_warning()

        self._run_task(tr("window.taladrando_la_mano_estandar"), job, done, tr("window.mano_taladrada"))

    def _save_as(self, title: str, name: str, done) -> None:
        dlg = Gtk.FileDialog(title=title)
        dlg.set_initial_name(name)

        def finished(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return                      # cancelado
            try:
                done(f.get_path())
            except Exception as e:          # noqa: BLE001 — se informa al usuario
                self._error(e)

        dlg.save(self, None, finished)

    def _grip_stem(self) -> str:
        g = self.ctrl.grip
        return os.path.splitext(os.path.basename(g.source))[0] if g is not None else "mano"

    def _on_grip_save_hand(self, *_):
        self._save_as(tr("window.guardar_mano_con_agarre"), f"{self._grip_stem()}_agarre.stl", self.ctrl.save_grip_hand)

    def _on_grip_save_catalog(self, *_):
        self.ctrl.save_grip_catalog()

    def _on_grip_save_plate(self, *_):
        self._save_as(tr("window.guardar_placa_de_espadas_de_prueba"), f"{self._grip_stem()}_espadas_prueba.stl", self.ctrl.save_grip_plate)

    def _on_save_foot(self, *_):
        dlg = Gtk.FileDialog(title=tr("window.guardar_pie_estandar"))
        dlg.set_initial_name("pie_estandar.stl")

        def finished(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            try:
                self.ctrl.save_foot_extract(f.get_path())
            except Exception as e:          # noqa: BLE001
                self._error(e)

        dlg.save(self, None, finished)

    def _on_save_hand(self, *_):
        dlg = Gtk.FileDialog(title=tr("window.guardar_mano_estandar"))
        dlg.set_initial_name("mano_estandar.stl")

        def finished(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            try:
                self.ctrl.save_hand_extract(f.get_path())
            except Exception as e:          # noqa: BLE001
                self._error(e)

        dlg.save(self, None, finished)

    def _on_new(self) -> None:
        """«Nuevo»: avisa que se pierden los cambios y, si se acepta, borra la figura y vuelve a los valores de inicio."""
        ctrl = self.ctrl
        if not ctrl.loaded:
            ctrl.new_project()                       # nada que perder: solo deja todo en el estado de inicio
            return
        detail = (tr("window.se_va_a_descartar_la_figura"))
        if ctrl.dirty:
            detail += (' ' + tr("window.hay_cambios_sin_guardar_se_van"))
        else:
            detail += (' ' + tr("window.lo_que_no_este_guardado_se"))
        dlg = Gtk.AlertDialog(message=tr("window.empezar_un_proyecto_nuevo"), detail=detail,
                              buttons=[tr("common.cancelar"), tr("window.descartar_y_empezar_de_nuevo")], cancel_button=0, default_button=0)

        def answered(d, res):
            try:
                choice = d.choose_finish(res)
            except GLib.Error:
                return
            if choice == 1:
                ctrl.new_project()
                self.gl.queue_render()

        dlg.choose(self, None, answered)

    def _on_save_project(self, *_):
        """«Guardar»: si el proyecto ya tiene archivo (abierto o guardado antes) lo sobrescribe sin preguntar; si no, pide dónde."""
        path = self.ctrl.session.project_path
        if path and os.path.isdir(os.path.dirname(path)):
            try:
                self.ctrl.save_project(path)
            except Exception as e:          # noqa: BLE001
                self._error(e)
            return
        self._on_save_project_as()

    def _on_save_project_as(self, *_):
        dlg = Gtk.FileDialog(title=tr("window.guardar_proyecto_como"))
        sess = self.ctrl.session
        stl = sess.stl_path
        if sess.project_path:
            dlg.set_initial_file(Gio.File.new_for_path(sess.project_path))
        else:
            dlg.set_initial_name((os.path.splitext(os.path.basename(stl))[0] if stl else "figura") + ".proyecto")
            if stl:
                dlg.set_initial_folder(Gio.File.new_for_path(os.path.dirname(os.path.abspath(stl))))

        def finished(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            try:
                self.ctrl.save_project(f.get_path())
            except Exception as e:          # noqa: BLE001
                self._error(e)

        dlg.save(self, None, finished)


class Application(Gtk.Application):
    def __init__(self, stl_path: str | None = None, project_path: str | None = None):
        super().__init__(application_id="ar.afm.ActionFigureMaker", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self._stl, self._project = stl_path, project_path
        self.win: MainWindow | None = None

    def switch_language(self, code: str) -> None:
        """Pasa la interfaz a `code`: arma una ventana nueva con el MISMO controlador (la figura, el historial y los
        cambios sin guardar siguen ahí) y cierra la anterior. Las ventanas auxiliares se cierran (se reabren en el idioma nuevo)."""
        old = self.win
        if old is None or old.ctrl.busy:
            return
        if old._hist_timer:                              # que no se pierda el último cambio por la pausa del historial
            GLib.source_remove(old._hist_timer)
            old._record_history()
        _settings.remember_language(set_language(code))
        for attr in ("_catalog_win", "_prop_win", "_build_win"):
            aux = getattr(old, attr, None)
            if aux is not None:
                setattr(old, attr, None)
                aux.destroy()
        w, h = old.get_default_size()
        was_max = old.is_maximized()
        new = MainWindow(self, old.ctrl)
        new.set_default_size(w, h)
        if was_max:
            new.maximize()
        self.win = new
        # primero se destruye la ventana vieja (libera SU contexto GL) y recién después se muestra la nueva: así nunca
        # conviven dos contextos y el de la ventana nueva queda como el activo al crearse (`new` ya está registrada
        # en la aplicación, por eso destruir la anterior no cierra el programa)
        old.destroy()
        new.present()
        GLib.idle_add(lambda: (new.gl.queue_render(), False)[1])

    def do_activate(self) -> None:
        ctrl = Controller()
        self.win = MainWindow(self, ctrl)
        self.win.present()
        try:
            if self._project:
                try:
                    ctrl.open_project(self._project, self._stl)
                except CatalogNeeded as exc:                      # figura de catálogo sin STL: pedir la carpeta del catálogo
                    self.win._ask_catalog_for_project(self._project, exc)
                else:
                    self.win._review_on_open()
            elif self._stl:
                ctrl.open_stl(self._stl)
        except Exception as e:              # noqa: BLE001
            self.win._error(e)
