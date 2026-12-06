"""Preparación del entorno en Windows antes de importar la app (será el *runtime hook* de PyInstaller, plan §4.2).

La app ya respeta las variables `XDG_*`: acá solo se las apunta a `%LOCALAPPDATA%\\ActionFigureMaker\\`."""
import os
import subprocess
import sys


def preparar(env=os.environ, plataforma: str = sys.platform, recursos: str = "") -> str:
    """Completa `env` sin pisar lo que ya esté definido; devuelve la carpeta base ("" fuera de Windows)."""
    if plataforma != "win32":
        return ""
    base = os.path.join(env.get("LOCALAPPDATA") or os.path.expanduser("~"), "ActionFigureMaker")
    for var, sub in (("XDG_DATA_HOME", "datos"), ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache")):
        env.setdefault(var, os.path.join(base, sub))
    env.setdefault("GDK_DISABLE", "egl,gles-api")          # visor 3D por WGL (H2): falta validarlo en una PC real
    ca = os.path.join(recursos, "certs", "ca-bundle.crt")
    if recursos and os.path.isfile(ca):
        env.setdefault("SSL_CERT_FILE", ca)
    return base


def _registro_sin_consola(base: str) -> None:
    """El ejecutable sin consola no tiene `stdout`/`stderr`: se mandan a un archivo."""
    if base and (sys.stdout is None or sys.stderr is None):
        os.makedirs(base, exist_ok=True)
        log = open(os.path.join(base, "afm.log"), "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def necesita_opengl(argv) -> bool:
    """La ventana (`ActionFigureMaker.exe`) y `afm diagnostico`; el resto de la línea de comandos no dibuja."""
    nombre = os.path.basename(argv[0]).lower() if argv else ""
    return nombre.startswith("actionfiguremaker") or argv[1:2] == ["diagnostico"]


def sondear_opengl(recursos: str) -> bool:
    """¿El OpenGL de Windows llega a 3.3? Se prueba en otro proceso: una vez cargado `opengl32.dll` ya no se puede cambiar."""
    try:
        p = subprocess.run([os.path.join(os.path.dirname(recursos), "afm.exe"), "sonda-gl"], timeout=60,
                           env=dict(os.environ, AFM_OPENGL="sistema"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0


def cargar_mesa(carpeta: str, env=os.environ) -> None:
    """Carga el `opengl32.dll` de Mesa antes que nadie: los pedidos posteriores por nombre reciben ese."""
    import ctypes

    env["PATH"] = carpeta + os.pathsep + env.get("PATH", "")
    env.setdefault("GALLIUM_DRIVER", "llvmpipe")
    ctypes.WinDLL(os.path.join(carpeta, "opengl32.dll"), winmode=0x00000008)     # LOAD_WITH_ALTERED_SEARCH_PATH


def elegir_opengl(recursos: str, argv, env=os.environ, sonda=sondear_opengl, cargar=cargar_mesa) -> str:
    """"software" (Mesa, el modo compatible) o "sistema". `AFM_OPENGL=software|sistema` lo fuerza. "" si no aplica."""
    carpeta = os.path.join(recursos, "mesa")
    if not recursos or not os.path.isfile(os.path.join(carpeta, "opengl32.dll")):
        return ""
    modo = env.get("AFM_OPENGL", "").strip().lower()
    if modo not in ("software", "sistema"):
        if not necesita_opengl(argv):
            return ""
        modo = "sistema" if sonda(recursos) else "software"
    if modo == "software":
        try:
            cargar(carpeta, env)
        except OSError as e:
            print(f"afm: no se pudo cargar Mesa ({e}); se usa el OpenGL del sistema.", file=sys.stderr)
            modo = "sistema"
    env["AFM_OPENGL_ACTIVO"] = modo
    print(f"afm: OpenGL: {'Mesa por software (modo compatible)' if modo == 'software' else 'del sistema'}", file=sys.stderr)
    return modo


_recursos = getattr(sys, "_MEIPASS", "")
_registro_sin_consola(preparar(recursos=_recursos))
if sys.platform == "win32":
    elegir_opengl(_recursos, sys.argv)
