"""`afm catalogo salud …` (plan de catálogos en línea, §5.5 y D31): lo que el bot del repo del índice llama cada 6 horas y en cada push. La lógica
está en `salud.py`; acá se leen argumentos, se habla con GitHub y se imprime.

Códigos de salida: 0 todo bien · 1 hay entradas con strikes o inaccesibles (informativo: el índice igual se escribe) · 2 un archivo no se puede
leer o la API no se pudo usar (p. ej. tope de consultas agotado: **no** se anota como strike del paquete y no se guarda nada).

Solo el bot usa la API de GitHub; la app lee archivos estáticos (§5.5). Sin `GITHUB_TOKEN` la API tiene un tope bajo de consultas por hora."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import remoto as R
from . import salud as S
from .catalog import CatalogError

API = "https://api.github.com"
TIMEOUT_S = 20.0
MAX_PAGES = 10                       # 10 × 100 Releases: de sobra; más páginas serían un repo que no es un paquete


def add_parsers(cs) -> None:
    s = cs.add_parser("salud", help="salud del índice: controles con strikes, puerta de releases y descargas (lo que usa el bot del índice)")
    ss = s.add_subparsers(dest="saludcmd", required=True)

    c = ss.add_parser("chequear", help="un control de todo el índice (repo, Release y zip de cada entrada); anota strikes y cuenta descargas")
    c.add_argument("indice", metavar="index.json")
    c.add_argument("--estado", default=S.STATE_FILE, metavar="FILE", help=f"strikes y puerta (por defecto {S.STATE_FILE})")
    c.add_argument("--historial", default=S.DOWNLOADS_FILE, metavar="FILE", help=f"máximo de descargas visto por tag (por defecto {S.DOWNLOADS_FILE})")
    c.add_argument("--sin-descargas", action="store_true", help="no contar descargas ni tocar el historial")
    c.add_argument("--salida", metavar="index.json", help="escribir el índice con `update_check` y `descargas` al día (no se escribe si no se pide)")
    c.add_argument("--umbral", type=int, default=S.DEFAULT_STRIKES, help=f"controles fallidos seguidos antes de `inaccesible` (por defecto {S.DEFAULT_STRIKES})")
    c.add_argument("--ahora", metavar="ISO", help="la hora del control (para repetir una corrida; por defecto, la actual)")
    c.add_argument("--host", action="append", default=[], metavar="HOST", help="host extra permitido para los zips (fuentes por URL aprobadas; repetible)")
    c.add_argument("--api", default=API, metavar="URL", help="base de la API (por defecto la de GitHub; solo https, o http a localhost para pruebas)")

    d = ss.add_parser("descargas", help="contar las descargas de UNA entrada desde la respuesta de Releases que el bot ya leyó (JSON de la API)")
    d.add_argument("folder", metavar="Autor@id")
    d.add_argument("--releases", required=True, metavar="releases.json")
    d.add_argument("--historial", default=S.DOWNLOADS_FILE, metavar="FILE")
    d.add_argument("--ahora", metavar="ISO")

    g = ss.add_parser("puerta", help="validar en estricto el zip de un Release nuevo antes de adoptarlo sin Pull Request; anota la última versión buena")
    g.add_argument("zip", metavar="PAQUETE.zip")
    g.add_argument("--folder", required=True, metavar="Autor@id")
    g.add_argument("--version", required=True)
    g.add_argument("--estado", default=S.STATE_FILE, metavar="FILE")
    g.add_argument("--ahora", metavar="ISO")

    e = ss.add_parser("estado", help="mostrar strikes, inaccesibles y última versión buena de cada entrada (no usa la red)")
    e.add_argument("--estado", default=S.STATE_FILE, metavar="FILE")


def run_salud(args) -> int:
    try:
        return _run(args)
    except (S.SaludError, CatalogError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


# ------------------------------------------------------------------------------------------------------------------------------- red

def _url_ok(url: str, hosts) -> None:
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    if u.scheme == "https" and host in {h.lower() for h in (*R.BASE_ALLOWED_HOSTS, *hosts)}:
        return
    if u.scheme == "http" and host in R.LOOPBACK:
        return
    raise OSError(f"el host «{host}» no está permitido para zips")


def _get(url: str, token: str = "", headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "afm-salud", "Accept": "application/vnd.github+json", **(headers or {})})
    if token and urllib.parse.urlsplit(url).hostname in ("api.github.com", *R.LOOPBACK):    # el token no sale a otros hosts
        req.add_header("Authorization", f"Bearer {token}")
    return urllib.request.urlopen(req, timeout=TIMEOUT_S)


def make_api(base: str = API, token: str = ""):
    """`api(github) -> [Release]`: todas las páginas de `GET /repos/<owner>/<repo>/releases`. Un 404 o un 5xx es `OSError` (cuenta como strike); el
    tope de consultas agotado es `SaludError` (no es culpa del paquete: no se anota nada)."""
    if not (base.startswith("https://") or urllib.parse.urlsplit(base).hostname in R.LOOPBACK):
        raise S.SaludError("la API debe ser https (o http a localhost para pruebas)")

    def api(github: str) -> list:
        url = f"{base.rstrip('/')}/repos/{github}/releases?per_page=100"
        out: list = []
        for _ in range(MAX_PAGES):
            try:
                with _get(url, token) as r:
                    page = json.loads(r.read().decode("utf-8"))
                    link = r.headers.get("Link", "")
            except urllib.error.HTTPError as exc:
                if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
                    raise S.SaludError("se agotó el tope de consultas de la API de GitHub: definí GITHUB_TOKEN y repetí el control") from exc
                raise OSError(f"HTTP {exc.code}") from exc
            except ValueError as exc:
                raise OSError("respuesta que no es JSON") from exc
            if not isinstance(page, list):
                raise OSError("la API no devolvió una lista de Releases")
            out += page
            url = _next_link(link)
            if not url:
                break
        return out
    return api


def _next_link(header: str) -> str:
    for part in header.split(","):
        seg = part.split(";")
        if len(seg) > 1 and 'rel="next"' in seg[1]:
            return seg[0].strip().strip("<>")
    return ""


def make_head(hosts=()):
    """`head(url) -> int`: estado HTTP final de un zip. HEAD y, si el host no lo admite (403/405), un GET de un solo byte."""
    def head(url: str) -> int:
        _url_ok(url, hosts)
        for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "afm-salud", **extra})
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                    return r.status
            except urllib.error.HTTPError as exc:
                if method == "HEAD" and exc.code in (403, 405):
                    continue
                return exc.code
            except urllib.error.URLError as exc:
                raise OSError(str(exc.reason)) from exc
        return 405
    return head


# ----------------------------------------------------------------------------------------------------------------------------- comandos

def _json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise S.SaludError(f"no se pudo leer {path}: {exc}") from exc


def _run(args) -> int:
    cmd = args.saludcmd
    if cmd == "estado":
        est = S.leer_estado(args.estado)
        if not est["entradas"]:
            print("(sin estado todavía)")
        for folder, e in sorted(est["entradas"].items()):
            marca = "INACCESIBLE" if e.get("inaccesible") else ("strikes " + str(e.get("strikes", 0)) if e.get("strikes") else "ok")
            buena = (e.get("puerta") or {}).get("version")
            print(f"{folder}: {marca}" + (f" · última versión buena {buena}" if buena else "") + (f" · {e['ultimo_error']}" if e.get("ultimo_error") else ""))
        return 0
    if cmd == "descargas":
        rel = _json(args.releases)
        hist = S.leer_historial(args.historial)
        d = S.contar_descargas(hist, args.folder, rel if isinstance(rel, list) else None, ahora=args.ahora)
        S.guardar_historial(args.historial, hist)
        print(json.dumps(d, ensure_ascii=False))
        return 0
    if cmd == "puerta":
        est = S.leer_estado(args.estado)
        res = S.puerta(est, args.folder, args.zip, version=args.version, ahora=args.ahora)
        S.guardar_estado(args.estado, est)
        for h in res.hallazgos:
            print(h)
        if res.adopta:
            print(f"OK: «{args.folder}» {args.version} pasa la puerta: queda como última versión buena.")
            return 0
        previa = res.version or "ninguna"
        print(f"FALLA: «{args.folder}» {args.version} no entra al índice ({res.update_check}). Última versión buena: {previa}.")
        return 1
    # chequear
    indice = _json(args.indice)
    if not isinstance(indice, dict) or not isinstance(indice.get("paquetes"), list):
        raise S.SaludError(f"{args.indice} no es un index.json (falta «paquetes»)")
    est = S.leer_estado(args.estado)
    hist = None if args.sin_descargas else S.leer_historial(args.historial)
    api = make_api(args.api, os.environ.get("GITHUB_TOKEN", ""))
    nuevo, resumen = S.chequear_indice(indice, est, hist, api=api, head=make_head(args.host), ahora=args.ahora, umbral=args.umbral)
    S.guardar_estado(args.estado, est)                 # recién acá: una corrida que murió por SaludError no deja estado a medias
    if hist is not None:
        S.guardar_historial(args.historial, hist)
    if args.salida:
        with open(args.salida, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(nuevo, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(resumen.ok)} entrada(s) responden, {len(resumen.strikes)} con strike, {len(resumen.inaccesibles)} inaccesible(s).")
    for folder in resumen.recuperadas:
        print(f"  RECUPERADA {folder}")
    for folder, (n, motivo) in sorted(resumen.strikes.items()):
        print(f"  STRIKE {n}/{args.umbral} {folder}: {motivo}")
    for folder, motivo in sorted(resumen.inaccesibles.items()):
        print(f"  INACCESIBLE {folder}: {motivo}")
    return 0 if resumen.limpio else 1
