"""Tipos de articulación de terceros (plan de plugins §3.4, nivel N2): descubrimiento, consentimiento y carga.

Un plugin es código arbitrario: **no se importa nunca sin que la persona lo haya aprobado**, y la aprobación vale solo para la huella
(sha256) que tenía el código cuando se aprobó. Si el código cambia, el plugin vuelve a pedir consentimiento.

Dónde se buscan (sin importar nada):
- entry points del grupo `afm.joint_types` de los paquetes instalados con pip (clave `ep:<nombre>`); la huella es la de los `.py` del paquete;
- una carpeta de plugins: `$AFM_PLUGINS`, o `$XDG_CONFIG_HOME/afm/plugins/` (`~/.config/afm/plugins/`), con archivos `<x>.py` o paquetes
  `<x>/__init__.py` (clave `dir:<x>`).

Qué tiene que exponer: el objeto del entry point, o el atributo `JOINT_TYPES` del módulo de la carpeta, es una clase de tipo, una instancia
o una lista de ellas (ver `docs/GUIA_tipos_de_articulacion.md`).

Aprobaciones: `$AFM_PLUGINS_CONFIG` o `$XDG_CONFIG_HOME/afm/plugins.json`. Se manejan con `afm joint-type plugins`.
No se cargan en la versión web (Pyodide) ni con `$AFM_SIN_PLUGINS=1` / `afm --sin-plugins`.

Límite honesto: la huella se calcula justo antes de importar, pero no hay aislamiento. Un plugin aprobado corre con los permisos de quien
lo ejecuta; el kit de conformidad y el control del motor sobre las piezas protegen de errores, no de código malicioso.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata as md
import importlib.util
import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass, field

GROUP = "afm.joint_types"
CONFIG_VERSION = 1


@dataclass(frozen=True)
class Source:
    """Un plugin encontrado, todavía sin importar."""
    key: str                  # `ep:<nombre>` o `dir:<archivo|carpeta>`
    origin: str               # «entrypoint» | «carpeta»
    where: str                # entry point «modulo:objeto» o ruta
    sha256: str
    files: tuple = ()
    dist: str = ""            # distribución de pip (solo entry points)


@dataclass
class LoadResult:
    key: str
    status: str               # «cargado» | «sin_aprobar» | «cambiado» | «error» | «ya_cargado»
    ids: list = field(default_factory=list)
    error: str = ""


PLUGIN_INFO: dict[str, Source] = {}        # id de tipo → de qué plugin salió (para el informe de armado)
_LOADED: dict[str, list] = {}              # clave → ids que registró


def disabled() -> bool:
    return sys.platform == "emscripten" or os.environ.get("AFM_SIN_PLUGINS", "") not in ("", "0")


def config_path() -> str:
    if os.environ.get("AFM_PLUGINS_CONFIG"):
        return os.environ["AFM_PLUGINS_CONFIG"]
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "afm", "plugins.json")


def plugins_dir() -> str:
    if os.environ.get("AFM_PLUGINS"):
        return os.environ["AFM_PLUGINS"]
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "afm", "plugins")


# ───────────────────────── aprobaciones ─────────────────────────

def load_approvals(path: str | None = None) -> dict:
    """`{clave: {"sha256", "fecha"}}`. Sin archivo: vacío. Un archivo ilegible o de otro formato es un error (no se descarta en
    silencio: se perderían las aprobaciones)."""
    p = path or config_path()
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("version") != CONFIG_VERSION or not isinstance(d.get("aprobados"), dict):
            raise ValueError("formato desconocido")
    except (OSError, ValueError) as exc:
        raise ValueError(f"no se pudo leer {p}: {exc}") from exc
    return d["aprobados"]


def _save(approved: dict, path: str | None = None) -> None:
    p = path or config_path()
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"version": CONFIG_VERSION, "aprobados": approved}, f, indent=2, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def approve(source: Source, path: str | None = None) -> None:
    ap = load_approvals(path)
    ap[source.key] = {"sha256": source.sha256, "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    _save(ap, path)


def revoke(key: str, path: str | None = None) -> bool:
    ap = load_approvals(path)
    if key not in ap:
        return False
    del ap[key]
    _save(ap, path)
    return True


# ───────────────────────── descubrimiento (sin importar) ─────────────────────────

def _hash_files(root: str, files: list[str]) -> str:
    """Huella de un conjunto de archivos: sha256 de `ruta relativa + contenido`, en orden de ruta."""
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(rel.replace(os.sep, "/").encode() + b"\0")
        with open(os.path.join(root, rel), "rb") as f:
            h.update(f.read())
        h.update(b"\0")
    return h.hexdigest()


def _py_under(path: str) -> list[str]:
    out = []
    for dp, dn, fn in os.walk(path):
        dn[:] = sorted(d for d in dn if d != "__pycache__")
        out += [os.path.relpath(os.path.join(dp, f), path) for f in fn if f.endswith(".py")]
    return out


def _entry_source(ep) -> Source:
    top = ep.module.split(".")[0]
    files: list[str] = []
    root = ""
    dist = getattr(ep, "dist", None)
    if dist is not None and dist.files:                  # instalación normal: lo que declara el RECORD, sin importar nada
        root = str(dist.locate_file(""))
        files = [str(f) for f in dist.files if str(f).endswith(".py") and str(f).split("/")[0] == top]
        files += [str(f) for f in dist.files if str(f) == top + ".py"]
    if not files or not all(os.path.exists(os.path.join(root, f)) for f in files):   # instalación editable: se busca el paquete en disco
        spec = importlib.util.find_spec(top)             # el nombre de nivel superior no ejecuta código
        if spec is None:
            raise ValueError(f"no se encuentra el paquete «{top}»")
        if spec.submodule_search_locations:
            root = list(spec.submodule_search_locations)[0]
            files = _py_under(root)
        else:
            root, files = os.path.dirname(spec.origin), [os.path.basename(spec.origin)]
    return Source(key=f"ep:{ep.name}", origin="entrypoint", where=ep.value, sha256=_hash_files(root, files),
                  files=tuple(sorted(files)), dist=getattr(getattr(ep, "dist", None), "name", "") or "")


def _dir_sources(directory: str) -> list[Source]:
    out = []
    if not os.path.isdir(directory):
        return out
    for name in sorted(os.listdir(directory)):
        p = os.path.join(directory, name)
        if name.startswith((".", "_")):
            continue
        if os.path.isfile(p) and name.endswith(".py"):
            out.append(Source(f"dir:{name}", "carpeta", p, _hash_files(directory, [name]), (name,)))
        elif os.path.isdir(p) and os.path.isfile(os.path.join(p, "__init__.py")):
            files = _py_under(p)
            out.append(Source(f"dir:{name}", "carpeta", p, _hash_files(p, files), tuple(sorted(files))))
    return out


def discover() -> list[Source]:
    """Todos los plugins instalados o en la carpeta, sin importar ninguno. Un entry point roto no corta el resto."""
    out: list[Source] = []
    for ep in md.entry_points(group=GROUP):
        try:
            out.append(_entry_source(ep))
        except Exception as exc:
            out.append(Source(f"ep:{ep.name}", "entrypoint", ep.value, f"error: {exc}"))
    out += _dir_sources(plugins_dir())
    return out


def status_of(source: Source, approved: dict) -> str:
    if source.sha256.startswith("error"):
        return "error"
    a = approved.get(source.key)
    if a is None:
        return "sin_aprobar"
    return "aprobado" if a.get("sha256") == source.sha256 else "cambiado"


# ───────────────────────── carga ─────────────────────────

def _import(source: Source):
    if source.origin == "entrypoint":
        ep = next(e for e in md.entry_points(group=GROUP) if f"ep:{e.name}" == source.key)
        return ep.load()
    p = source.where
    if os.path.isdir(p):
        spec = importlib.util.spec_from_file_location(f"afm_plugin_{os.path.basename(p)}", os.path.join(p, "__init__.py"),
                                                      submodule_search_locations=[p])
    else:
        spec = importlib.util.spec_from_file_location(f"afm_plugin_{os.path.basename(p)[:-3]}", p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    types = getattr(mod, "JOINT_TYPES", None)
    if types is None:
        raise ValueError("el módulo no define JOINT_TYPES (una clase de tipo, una instancia o una lista)")
    return types


def _instances(obj) -> list:
    items = obj if isinstance(obj, (list, tuple)) else [obj]
    out = []
    for it in items:
        out.append(it() if isinstance(it, type) else it)
    return out


def load_source(source: Source) -> LoadResult:
    """Importa un plugin YA aprobado y registra sus tipos. Cualquier fallo queda en el resultado: nunca tira el motor."""
    from . import BUILTIN, REGISTRY, register
    ids: list[str] = []
    try:
        for t in _instances(_import(source)):
            if getattr(t, "id", None) in BUILTIN:
                raise ValueError(f"«{t.id}» es un tipo interno: un plugin no puede reemplazarlo")
            register(t)
            ids.append(t.id)
            PLUGIN_INFO[t.id] = source
    except Exception as exc:
        for i in ids:                                    # un plugin entra entero o no entra
            REGISTRY.pop(i, None)
            PLUGIN_INFO.pop(i, None)
        return LoadResult(source.key, "error", [], f"{type(exc).__name__}: {exc}")
    _LOADED[source.key] = ids
    return LoadResult(source.key, "cargado", ids)


def load_approved(sources: list[Source] | None = None, approvals_path: str | None = None) -> list[LoadResult]:
    """Carga los plugins aprobados cuya huella sigue siendo la aprobada. Idempotente. Los no aprobados o cambiados NO se importan."""
    if disabled():
        return []
    try:
        approved = load_approvals(approvals_path)
    except ValueError as exc:
        return [LoadResult("plugins.json", "error", [], str(exc))]
    out = []
    for s in (sources if sources is not None else discover()):
        if s.key in _LOADED:
            out.append(LoadResult(s.key, "ya_cargado", list(_LOADED[s.key])))
            continue
        st = status_of(s, approved)
        if st == "aprobado":
            out.append(load_source(s))
        elif st == "error":
            out.append(LoadResult(s.key, "error", [], s.sha256))
        else:
            out.append(LoadResult(s.key, st))
    return out


def used_plugins(type_ids) -> list[dict]:
    """Para el informe de armado: de qué plugin salió cada tipo de terceros usado (`[]` con solo tipos internos)."""
    out = []
    for tid in sorted(t for t in set(type_ids) if t):
        s = PLUGIN_INFO.get(tid)
        if s is not None:
            out.append({"tipo": tid, "plugin": s.key, "origen": s.origin, "sha256": s.sha256})
    return out
