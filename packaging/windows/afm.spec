# PyInstaller (modo carpeta). Correr desde la raíz del repo, con la app ya instalada en el entorno:
#   python -m PyInstaller --noconfirm packaging/windows/afm.spec
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

AQUI = SPECPATH
datos = collect_data_files("afm") + collect_data_files("trimesh") + collect_data_files("skimage")
datos.append((os.path.join(AQUI, "..", "..", "LICENSE"), "."))
ocultos = ["mapbox_earcut", "manifold3d", "fast_simplification", "cairo"]
for paquete in ("afm", "glcontext", "moderngl", "pymeshfix", "fast_simplification", "i18n", "skimage", "scipy"):
    ocultos += collect_submodules(paquete, filter=lambda n: ".tests" not in n)

gtk = {"gi": {"module-versions": {"Gtk": "4.0", "Gdk": "4.0"}, "icons": ["Adwaita", "hicolor"], "themes": [],
              "languages": ["es", "en", "pt"]}}


def analizar(guion):
    return Analysis([os.path.join(AQUI, guion)], pathex=[AQUI], datas=datos, hiddenimports=ocultos + ["diagnostico"],
                    hooksconfig=gtk, runtime_hooks=[os.path.join(AQUI, "arranque.py")], excludes=["tkinter", "matplotlib", "pytest"])


def ejecutable(a, nombre, consola):
    return EXE(PYZ(a.pure), a.scripts, [("X utf8", None, "OPTION")], exclude_binaries=True, name=nombre, console=consola, upx=False, icon=os.path.join(AQUI, "afm.ico"))


gui, cli = analizar("afm_gui.py"), analizar("afm_cli.py")
COLLECT(ejecutable(gui, "ActionFigureMaker", False), gui.binaries, gui.datas,
        ejecutable(cli, "afm", True), cli.binaries, cli.datas, upx=False, name="ActionFigureMaker")
