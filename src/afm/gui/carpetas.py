"""Dónde viven los catálogos y cómo mostrárselo a la persona (sobre todo dentro de un Flatpak).

Los catálogos que se instalan desde internet van a `$XDG_DATA_HOME/afm/catalogos/<línea>`. En un Flatpak `XDG_DATA_HOME` es
`~/.var/app/io.github.fschpp.ActionFigureMaker/data`, una ruta que nadie adivina: por eso la interfaz la muestra, la abre con un
botón y abre sola el catálogo recién instalado. La parte sin GTK (rutas y listados) se puede probar sin pantalla.
"""
from __future__ import annotations

import os

from .. import instalar as I


def in_flatpak() -> bool:
    """True si el programa corre dentro de un sandbox de Flatpak (el runtime deja `/.flatpak-info`)."""
    return os.path.exists("/.flatpak-info") or bool(os.environ.get("FLATPAK_ID"))


def catalogs_dir() -> str:
    """Carpeta que contiene un catálogo por línea (la misma que usan `afm remoto instalar` y la ventana de catálogos en línea)."""
    return os.path.dirname(I.explicit_root("x"))


def installed_catalogs() -> list[str]:
    """Carpetas de `catalogs_dir()` que son un catálogo (tienen `linea.json`), ordenadas por nombre."""
    base = catalogs_dir()
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    return [os.path.join(base, n) for n in names if os.path.isfile(os.path.join(base, n, "linea.json"))]


def short_path(path: str) -> str:
    """`/home/ana/.var/app/…` → `~/.var/app/…` para que la ruta entre en una etiqueta."""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def ensure_dir(path: str) -> bool:
    """Crea la carpeta si no existe (abrirla antes de la primera instalación no debe fallar). False si no se pudo."""
    try:
        os.makedirs(path, exist_ok=True)
        return True
    except OSError:
        return False


def open_folder(parent, path: str, on_error=None) -> None:
    """Abre `path` en el administrador de archivos. Dentro del Flatpak pasa por el portal, sin permisos extra.

    `Gtk.FileLauncher` (GTK ≥ 4.10) y, si falla, `Gio.AppInfo.launch_default_for_uri`. `on_error(texto)` recibe el motivo si ninguno anduvo.
    """
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, GLib, Gtk

    ensure_dir(path)
    gfile = Gio.File.new_for_path(path)

    def fallback(reason: str) -> None:
        try:
            Gio.AppInfo.launch_default_for_uri(gfile.get_uri(), None)
        except GLib.Error as exc:                                   # noqa: BLE001
            if on_error is not None:
                on_error(f"{reason}; {exc.message}")

    if not hasattr(Gtk, "FileLauncher"):
        fallback("sin Gtk.FileLauncher")
        return
    launcher = Gtk.FileLauncher(file=gfile)

    def done(obj, res) -> None:
        try:
            obj.launch_finish(res)
        except GLib.Error as exc:
            fallback(exc.message)

    launcher.launch(parent, None, done)


__all__ = ["catalogs_dir", "ensure_dir", "in_flatpak", "installed_catalogs", "open_folder", "short_path"]
