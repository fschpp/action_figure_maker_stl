"""Dónde viven los catálogos y cómo mostrárselo a la persona (sobre todo dentro de un Flatpak).

Los catálogos que se instalan desde internet van a `$XDG_DATA_HOME/afm/catalogos/<línea>`. En un Flatpak `XDG_DATA_HOME` es
`~/.var/app/io.github.fschpp.ActionFigureMaker/data`, una ruta que nadie adivina: por eso la interfaz la muestra, la abre con un
botón y abre sola el catálogo recién instalado. La parte sin GTK (rutas y listados) se puede probar sin pantalla.
"""
from __future__ import annotations

import json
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


def line_name(root: str) -> str:
    """Nombre de la línea de un catálogo (`nombre` de su `linea.json`); si no se puede leer, el de la carpeta."""
    try:
        with open(os.path.join(root, "linea.json"), encoding="utf-8") as f:
            name = json.load(f).get("nombre")
        if isinstance(name, str) and name.strip():
            return name.strip()
    except (OSError, ValueError, AttributeError):
        pass
    return os.path.basename(os.path.normpath(root))


def catalog_choices(open_root: str | None = None, recorded=()) -> list[tuple[str, str]]:
    """Catálogos entre los que se puede elegir: `[(nombre para mostrar, carpeta)]`, sin repetir, ordenados por nombre.

    Son los instalados desde internet (`installed_catalogs`), los que la aplicación recuerda (`recorded`, carpetas) y el abierto, si hay;
    solo cuentan las carpetas que tienen `linea.json`. Si dos comparten nombre se les agrega la carpeta para distinguirlos.
    """
    roots: dict[str, str] = {}
    for r in [*installed_catalogs(), *recorded, *([open_root] if open_root else [])]:
        if r and os.path.isfile(os.path.join(r, "linea.json")):
            roots.setdefault(os.path.realpath(r), os.path.abspath(r))
    rows = sorted(((line_name(r), r) for r in roots.values()), key=lambda t: (t[0].lower(), t[1]))
    count: dict[str, int] = {}
    for name, _ in rows:
        count[name] = count.get(name, 0) + 1
    return [(f"{name} — {short_path(r)}" if count[name] > 1 else name, r) for name, r in rows]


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


__all__ = ["catalog_choices", "catalogs_dir", "ensure_dir", "in_flatpak", "installed_catalogs", "line_name", "open_folder", "short_path"]
