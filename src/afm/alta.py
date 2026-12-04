"""Alta de un paquete en el índice (plan de catálogos en línea, D10): `afm catalogo paquete enviar`.

El autor trabaja en la carpeta de su paquete (D09). Para listarlo en un índice hace falta **una sola vez** una carpeta
`paquetes/<Autor>@<id>/` dentro del repo del índice (§5.5):

    meta.json        copiado de `paquete.json` (los campos de listado y los que avisan antes de bajar nada)
    descripcion.md   el README del paquete
    portada.png      `previews/portada.png` tal cual (tope de 2 MB; el índice la reencoda)

Las versiones nuevas no vuelven a pasar por acá: el índice toma el último Release del repo `github` solo. Este módulo arma esa carpeta,
valida el paquete en modo estricto (como lo hace el workflow y como lo hará el bot del índice) y, si hay `gh` y se indica el índice,
abre el Pull Request. No toca la red salvo en `abrir_pr`, que solo corre si la persona lo pidió y lo confirmó.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from . import autor as A
from . import indice as IX
from . import paquete as Q
from .catalog import CatalogError

ALTA_SUBDIR = os.path.join(A.DIST_DIR, "alta")      # salida por defecto: dentro de `dist/`, que nunca entra al zip
COVER_SRC = "previews/portada.png"
COVER_DST = "portada.png"
COVER_MAX_BYTES = 2 * 1024 * 1024                   # tope de la portada que se manda (§5.5)
_REPO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")


class AltaError(CatalogError):
    """No se puede armar el alta o abrir el Pull Request; el mensaje dice qué corregir."""


@dataclass
class AltaResult:
    folder: str                                      # `<Autor>@<id>`
    path: str                                        # carpeta escrita
    archivos: list                                   # nombres escritos, en orden
    meta: dict
    avisos: list = field(default_factory=list)


def _description(dir: str, pkg: Q.Paquete) -> str:
    path = os.path.join(dir, A.README_FILE)
    text = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    text = text.strip() or f"# {pkg.nombre or pkg.id}\n\n{pkg.descripcion}".strip()
    return text + "\n"


def _check_meta_schema(meta: dict) -> None:
    """Contra el esquema `afm-meta-1` si `jsonschema` está instalado (el bot del índice lo usa siempre); sin él se omite."""
    try:
        import jsonschema
    except ImportError:
        return
    errs = sorted(jsonschema.Draft202012Validator(IX.schema("meta")).iter_errors(meta), key=lambda e: list(e.path))
    if errs:
        e = errs[0]
        where = "/".join(str(x) for x in e.path) or "meta.json"
        raise AltaError(f"el alta no pasaría el esquema del índice: {where}: {e.message}")


def _validate_strict(dir: str) -> list:
    """Arma el zip en una carpeta temporal y lo valida en estricto, como el workflow del paquete. Devuelve los avisos (no hay: estricto los cuenta como errores)."""
    from .validar import validate_package

    with tempfile.TemporaryDirectory(prefix="afm-alta-") as tmp:
        try:
            res = A.pack_dir(dir, os.path.join(tmp, "p.zip"))
            rep = validate_package(res.path, estricto=True)
        except (A.AutorError, CatalogError) as exc:
            raise AltaError(f"el paquete no se puede armar: {exc}") from None
        if not rep.ok:
            lines = "\n".join(f"  {f}" for f in rep.errors[:10])
            more = f"\n  … y {len(rep.errors) - 10} más" if len(rep.errors) > 10 else ""
            raise AltaError(f"el paquete no pasa la validación estricta (la misma que corre el índice): corregilo y volvé a intentar\n{lines}{more}")
    return []


def prepare_alta(dir: str, dest: str = "", *, autor: str = "", seguimiento: str = "ultimo", release_fijo: str = "",
                 overwrite: bool = False, validar: bool = True) -> AltaResult:
    """Escribe `dest/<Autor>@<id>/` (por defecto `DIR/dist/alta/`) con `meta.json`, `descripcion.md` y `portada.png`.

    `AltaError` si el paquete no tiene `github`, no pasa la validación estricta (salvo `validar=False`), la portada pesa más de 2 MB
    o la carpeta de destino ya tiene contenido (salvo `overwrite`, que reemplaza solo esos tres archivos y no borra nada más).
    """
    dir = os.path.abspath(dir)
    path, _raw = A._read_manifest_raw(dir)
    try:
        pkg = Q.Paquete.load(path)
    except Q.PaqueteError as exc:
        raise AltaError(f"{path}: {exc}") from None
    try:
        meta = IX.meta_from_paquete(pkg, autor=autor, seguimiento=seguimiento, release_fijo=release_fijo)
        folder = IX.folder_name(pkg, autor)
    except IX.IndiceError as exc:
        raise AltaError(str(exc)) from None
    _check_meta_schema(meta)

    avisos: list = []
    cover = os.path.join(dir, *COVER_SRC.split("/"))
    has_cover = os.path.isfile(cover)
    if has_cover and os.path.getsize(cover) > COVER_MAX_BYTES:
        raise AltaError(f"{COVER_SRC} pesa {os.path.getsize(cover) / 1e6:.1f} MB y el tope es {COVER_MAX_BYTES // (1024 * 1024)} MB: reducila (1280×720 alcanza)")
    if not has_cover:
        avisos.append(f"el paquete no tiene {COVER_SRC}: el alta sale sin portada (el índice la muestra sin imagen)")
    if validar:
        _validate_strict(dir)

    target = os.path.join(os.path.abspath(dest) if dest else os.path.join(dir, ALTA_SUBDIR), folder)
    mine = ["meta.json", "descripcion.md", COVER_DST]
    if os.path.isdir(target) and os.listdir(target) and not overwrite:
        raise AltaError(f"«{target}» ya tiene contenido: usá --sobrescribir para reemplazar meta.json, descripcion.md y portada.png (no borra nada más)")
    os.makedirs(target, exist_ok=True)
    for name in mine:                                 # nunca queda una portada vieja si ahora no hay
        old = os.path.join(target, name)
        if os.path.isfile(old):
            os.remove(old)
    written = []
    with open(os.path.join(target, "meta.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(IX.dump_json(meta))
    written.append("meta.json")
    with open(os.path.join(target, "descripcion.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(_description(dir, pkg))
    written.append("descripcion.md")
    if has_cover:
        shutil.copyfile(cover, os.path.join(target, COVER_DST))
        written.append(COVER_DST)
    return AltaResult(folder=folder, path=target, archivos=written, meta=meta, avisos=avisos)


# ---------------------------------------------------------------------------------------------------------------- Pull Request

def gh_available(which=shutil.which) -> bool:
    return which("gh") is not None


def check_index_repo(repo: str) -> str:
    repo = (repo or "").strip()
    if not _REPO.match(repo):
        raise AltaError(f"«{repo}» no es un repositorio owner/repo (el índice donde se manda el alta)")
    return repo


def pr_text(res: AltaResult) -> tuple[str, str]:
    """Título y cuerpo del Pull Request de alta."""
    m = res.meta
    title = f"Alta: {res.folder} {m['version']}"
    body = (f"Alta de **{m['nombre'] or m['id']}** (`{res.folder}`), versión {m['version']}.\n\n"
            f"- Repo: https://github.com/{m['github']}\n- Licencia: {m['licencia']} · Origen: {m['origen']} · Tipo: {m['tipo']}\n\n"
            "Preparado con `afm catalogo paquete enviar`; el paquete pasó la validación estricta antes de mandarlo. "
            "Las versiones nuevas las toma el índice del último Release.\n")
    return title, body


def _gh_login(run, cwd: str) -> str:
    """Usuario con el que `gh` está autenticado ("" si no se pudo saber: entonces se bifurca como siempre)."""
    try:
        out = run(["gh", "api", "user", "--jq", ".login"], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except (subprocess.CalledProcessError, OSError):
        return ""
    return (out.stdout or "").strip()


def open_pr(res: AltaResult, index_repo: str, *, run=subprocess.run, which=shutil.which) -> str:
    """Bifurca el índice con `gh`, copia `paquetes/<Autor>@<id>/`, empuja una rama y abre el PR. Devuelve la URL del PR.

    Si el índice es del mismo usuario con el que está autenticado `gh`, GitHub no deja bifurcarlo (una cuenta no puede tener un repo y su fork): en
    ese caso se clona el índice, se empuja la rama ahí mismo y el PR va de esa rama a `main`.

    `run` y `which` se inyectan para probar sin red. Cualquier fallo de `gh` o `git` sale como `AltaError` con lo que dijo el programa.
    """
    index_repo = check_index_repo(index_repo)
    if which("gh") is None:
        raise AltaError("`gh` no está instalado: copiá la carpeta a paquetes/ del índice y abrí el Pull Request a mano")
    title, body = pr_text(res)
    branch = f"alta/{res.folder}-{res.meta['version']}".replace("@", "-")

    def call(cmd, cwd):
        try:
            return run(cmd, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as exc:
            msg = (exc.stderr or exc.stdout or "").strip().splitlines()
            raise AltaError(f"falló `{' '.join(cmd[:3])}`: {' / '.join(msg[-3:]) if msg else 'sin detalle'}") from None
        except OSError as exc:
            raise AltaError(f"no se pudo ejecutar `{cmd[0]}`: {exc}") from None

    with tempfile.TemporaryDirectory(prefix="afm-alta-pr-") as tmp:
        owner, name = index_repo.split("/")
        own_index = _gh_login(run, tmp).lower() == owner.lower()
        if own_index:
            call(["gh", "repo", "clone", index_repo], tmp)
        else:
            call(["gh", "repo", "fork", index_repo, "--clone", "--default-branch-only"], tmp)
        repo_dir = os.path.join(tmp, name)
        if not os.path.isdir(repo_dir):
            raise AltaError(f"`gh repo {'clone' if own_index else 'fork'}` no dejó la copia del índice donde se esperaba")
        dst = os.path.join(repo_dir, "paquetes", res.folder)
        if os.path.exists(dst):
            raise AltaError(f"el índice ya tiene paquetes/{res.folder}: el alta es una sola vez; las versiones nuevas las toma el Release")
        call(["git", "checkout", "-b", branch], repo_dir)
        os.makedirs(dst)
        for name in res.archivos:
            shutil.copyfile(os.path.join(res.path, name), os.path.join(dst, name))
        call(["git", "add", "paquetes"], repo_dir)
        call(["git", "commit", "-m", title], repo_dir)
        call(["git", "push", "-u", "origin", branch], repo_dir)
        head = ["--head", branch] if own_index else []
        out = call(["gh", "pr", "create", "--repo", index_repo, *head, "--title", title, "--body", body], repo_dir)
    urls = [ln.strip() for ln in (out.stdout or "").splitlines() if ln.strip().startswith("http")]
    return urls[-1] if urls else ""


__all__ = ["AltaError", "AltaResult", "prepare_alta", "open_pr", "gh_available", "check_index_repo", "pr_text", "ALTA_SUBDIR"]
