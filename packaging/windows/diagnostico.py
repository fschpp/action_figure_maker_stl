"""Informe para pruebas en equipos reales: qué importa, qué OpenGL hay y si dibujan el visor y las vistas previas."""
import importlib
import locale
import os
import platform
import sys
import traceback

from afm import __version__

MODULOS = ("numpy", "scipy", "PIL", "trimesh", "shapely", "networkx", "skimage.measure", "manifold3d", "mapbox_earcut",
           "fast_simplification", "pymeshfix", "i18n", "moderngl", "glcontext", "cairo", "gi")


def _vista_previa() -> str:
    import trimesh

    from afm.gui.camera import OrbitCamera
    from afm.gui.render import OffscreenRenderer

    off = OffscreenRenderer(160, 120)
    off.scene.set_mesh("cubo", trimesh.creation.box((10, 10, 10)), (0.8, 0.2, 0.2, 1.0))
    img = off.render(OrbitCamera())
    colores = len({tuple(p) for p in img.reshape(-1, 4)})
    return f"{off.ctx.info['GL_RENDERER']} · OpenGL {off.ctx.info['GL_VERSION']} · {colores} colores en la imagen"


def _visor() -> str:
    """Abre un `GLArea` como el de la ventana principal y dibuja un cuadro."""
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib, Gtk

    if not Gtk.init_check():
        return "FALLA: GTK no pudo abrir la pantalla"
    res, loop = [], GLib.MainLoop()
    area = Gtk.GLArea()
    area.set_required_version(3, 3)
    area.set_allowed_apis(Gdk.GLAPI.GL)
    area.set_size_request(200, 150)

    def dibujar(a, _ctx):
        if not res:
            try:
                import moderngl

                c = moderngl.create_context()
                res.append(f"{c.info['GL_RENDERER']} · OpenGL {c.info['GL_VERSION']}")
            except Exception as e:  # noqa: BLE001
                res.append(f"FALLA: {e}")
            GLib.idle_add(loop.quit)
        return True

    area.connect("render", dibujar)
    win = Gtk.Window(child=area, title="diagnóstico")
    win.present()
    GLib.timeout_add_seconds(15, loop.quit)
    loop.run()
    error = area.get_error()
    win.destroy()
    if res:
        return res[0]
    return f"FALLA: el visor no dibujó ({error.message if error else 'sin motivo informado'})"


def _con_coma_decimal() -> str:
    """Con configuración regional de coma decimal: cuánto lee el compilador de GLSL en «0.5» y si la app igual dibuja."""
    import moderngl

    from afm.gui.render import OffscreenRenderer

    off = OffscreenRenderer(16, 16)
    previo = locale.setlocale(locale.LC_NUMERIC)
    try:
        locale.setlocale(locale.LC_NUMERIC, "es-AR")
    except locale.Error:
        return "no se probó: este sistema no tiene la configuración «es-AR»"
    try:
        with off.activo():
            prog = off.ctx.program(vertex_shader="#version 330\nout float v;\nvoid main() { v = 0.5; }", varyings=["v"])
            buf = off.ctx.buffer(reserve=4)
            off.ctx.vertex_array(prog, []).transform(buf, mode=moderngl.POINTS, vertices=1)
            crudo = float(np_leer(buf))
        return f"sin protección 0.5 se lee {crudo} · con la app: {_vista_previa()}"
    finally:
        locale.setlocale(locale.LC_NUMERIC, previo)


def np_leer(buf) -> float:
    import numpy as np

    return np.frombuffer(buf.read(), np.float32)[0]


def main(argv) -> int:
    lineas, mal = [f"Action Figure Maker {__version__}", f"{platform.platform()} · Python {platform.python_version()}"], 0
    for nombre in MODULOS:
        try:
            m = importlib.import_module(nombre)
            lineas.append(f"importa {nombre} {getattr(m, '__version__', '')}")
        except Exception as e:  # noqa: BLE001
            mal += 1
            lineas.append(f"FALLA al importar {nombre}: {e}")
    lineas.append(f"modo OpenGL: {os.environ.get('AFM_OPENGL_ACTIVO') or 'sin elegir'}")
    for titulo, prueba in (("visor 3D", _visor), ("vista previa fuera de pantalla", _vista_previa),
                         ("con coma decimal", _con_coma_decimal)):
        try:
            r = prueba()
        except Exception:  # noqa: BLE001
            r = "FALLA: " + traceback.format_exc().strip().replace("\n", " | ")
        lineas.append(f"{titulo}: {r}")
    texto = "\n".join(lineas) + "\n"
    print(texto)
    if argv:
        with open(argv[0], "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
    return 1 if mal else 0
