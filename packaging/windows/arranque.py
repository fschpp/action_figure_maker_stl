"""Preparación del entorno en Windows antes de importar la app (será el *runtime hook* de PyInstaller, plan §4.2).

La app ya respeta las variables `XDG_*`: acá solo se las apunta a `%LOCALAPPDATA%\\ActionFigureMaker\\`."""
import os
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


_registro_sin_consola(preparar(recursos=getattr(sys, "_MEIPASS", "")))
