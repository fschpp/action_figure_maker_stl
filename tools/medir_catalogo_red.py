"""D01 del plan de catálogos en línea: mide (1) el peso real de un catálogo y (2) si un navegador puede bajar cada URL (CORS).

Peso:   python tools/medir_catalogo_red.py --catalogo proceres-127.zip            (o la carpeta de la línea)
        Por tipo de archivo, por tipo de pieza y por pieza (STL + ficha + color), triángulos por STL y los topes que se proponen.
CORS:   python tools/medir_catalogo_red.py --cors URL [URL …] [--origen https://usuario.github.io]
        Sigue las redirecciones a mano y, en cada salto, dice si la respuesta trae `Access-Control-Allow-Origin` y si el preflight
        (OPTIONS) pasa. Un `fetch()` desde Pages solo puede leer el archivo si TODOS los saltos lo permiten.
        Se pasan: un asset de Release (`https://github.com/<o>/<r>/releases/download/<tag>/<zip>`), un archivo de Pages, y lo que se quiera.
Salida: --out docs/MEDIDAS_catalogo_red.md  (informe en markdown; sin --out solo imprime).

Solo usa la biblioteca estándar (como `afm.remoto`). Con proxy: HTTPS_PROXY y SSL_CERT_FILE se respetan.
"""
from __future__ import annotations

import argparse
import collections
import http.client
import json
import os
import re
import struct
import sys
import urllib.parse
import urllib.request
import zipfile

MB = 1_000_000
# Lo que NUNCA viaja en un paquete (plan §3): derivados que se regeneran, papelera y la biblioteca de caballos (fuera de v1, D-10).
RAICES = {"piezas", "figuras", "previews", "caballos"}          # carpetas propias del formato (no son un contenedor)
DERIVADOS = ("compat.json", "COMPATIBILIDAD.md", "calibracion.json", "CATALOGO.md")


# ---------------------------------------------------------------- peso


def _entries(path: str):
    """(ruta relativa a la línea, tamaño sin comprimir, tamaño comprimido, abrir()) de cada archivo de un catálogo (carpeta o .zip)."""
    if os.path.isdir(path):
        for dp, _dn, fns in os.walk(path):
            for fn in fns:
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, path).replace(os.sep, "/")
                if rel.startswith((".papelera/", ".git/")):
                    continue
                sz = os.path.getsize(full)
                yield rel, sz, sz, (lambda f=full: open(f, "rb"))
        return
    z = zipfile.ZipFile(path)
    names = [i.filename for i in z.infolist() if not i.is_dir()]
    prefix = ""
    first = {n.split("/", 1)[0] for n in names if "/" in n}
    if len(first) == 1 and not any("/" not in n for n in names) and first.isdisjoint(RAICES):   # `piezas/` suelto no es una carpeta contenedora
        prefix = first.pop() + "/"
    for i in z.infolist():
        if i.is_dir():
            continue
        rel = i.filename[len(prefix):] if i.filename.startswith(prefix) else i.filename
        if rel.startswith(".papelera/"):
            continue
        yield rel, i.file_size, i.compress_size, (lambda n=i.filename: z.open(n))


def _kind(rel: str) -> str:
    for suf in (".color.npz", ".pieza.json", ".receta.json"):
        if rel.endswith(suf):
            return suf[1:]
    return os.path.splitext(rel)[1][1:] or "(sin extensión)"


def _stl_triangles(opener, size: int) -> int | None:
    """Triángulos de un STL binario (cabecera de 84 bytes + 50 por triángulo); None si es ASCII u otro formato."""
    with opener() as f:
        head = f.read(84)
    if len(head) < 84:
        return None
    n = struct.unpack("<I", head[80:84])[0]
    return n if 84 + 50 * n == size else None


def measure_catalog(path: str) -> dict:
    allfiles = list(_entries(path))
    excl = [f for f in allfiles if f[0] in DERIVADOS or f[0].startswith(("caballos/", "certificaciones/"))]
    files = [f for f in allfiles if f not in excl]
    by_kind: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0, 0])
    by_type: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    pieces: dict[str, dict] = {}
    biggest = ("", 0)
    for rel, size, csize, opener in files:
        k = _kind(rel)
        by_kind[k][0] += 1; by_kind[k][1] += size; by_kind[k][2] += csize
        if size > biggest[1]:
            biggest = (rel, size)
        m = re.match(r"piezas/([^/]+)/(.+?)(\.color\.npz|\.pieza\.json|\.[a-z0-9]+)$", rel)
        if m:
            tipo, stem = m.group(1), m.group(2)
            p = pieces.setdefault(f"{tipo}/{stem}", {"tipo": tipo, "stl": 0, "color": 0, "ficha": 0, "fbx": 0, "triangulos": None, "csize": 0})
            p["csize"] += csize
            ext = m.group(3)
            if ext == ".stl":
                p["stl"] = size; p["triangulos"] = _stl_triangles(opener, size)
            elif ext == ".color.npz":
                p["color"] = size
            elif ext == ".pieza.json":
                p["ficha"] = size
            elif ext == ".fbx":
                p["fbx"] = size
            by_type[tipo][0] += 1; by_type[tipo][1] += size
    # `by_type` contó archivos; lo que interesa son piezas por tipo
    type_pieces: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for key, p in pieces.items():
        t = type_pieces[p["tipo"]]; t[0] += 1; t[1] += p["stl"] + p["color"] + p["ficha"] + p["fbx"]
    return {"archivos": len(files), "total": sum(f[1] for f in files), "total_zip": sum(f[2] for f in files),
            "por_extension": {k: v for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1][1])},
            "por_tipo": {k: v for k, v in sorted(type_pieces.items(), key=lambda kv: -kv[1][1])},
            "piezas": pieces, "mayor_archivo": biggest,
            "excluidos": {"archivos": len(excl), "total": sum(f[1] for f in excl), "detalle": sorted(((f[0], f[1]) for f in excl), key=lambda x: -x[1])[:5]}}


def propose_caps(m: dict) -> dict:
    """Topes con holgura (≈ 2× lo medido, redondeado): que un catálogo real quepa y una bomba no."""
    rnd = lambda v, step: int(-(-v // step) * step)  # noqa: E731
    piece = max((p["stl"] + p["color"] + p["ficha"] for p in m["piezas"].values()), default=0)
    stl = max((p["stl"] for p in m["piezas"].values()), default=0)
    tri = max((p["triangulos"] or 0 for p in m["piezas"].values()), default=0)
    return {"por_archivo_mb": rnd(2 * max(m["mayor_archivo"][1], 1) / MB, 5), "por_pieza_mb": rnd(2 * piece / MB, 5),
            "por_stl_mb": rnd(2 * stl / MB, 5), "triangulos_por_pieza": rnd(2 * tri, 50_000),
            "zip_total_mb": rnd(2 * m["total_zip"] / MB, 25), "descomprimido_total_mb": rnd(2 * m["total"] / MB, 50),
            "archivos": rnd(2 * m["archivos"], 100)}


def catalog_markdown(path: str, m: dict, caps: dict) -> str:
    out = [f"## Peso del catálogo `{os.path.basename(path.rstrip('/'))}`", "",
           f"**{m['archivos']} archivos**, {m['total'] / MB:.1f} MB sin comprimir, {m['total_zip'] / MB:.1f} MB en el zip. "
           f"Archivo más grande: `{m['mayor_archivo'][0]}` ({m['mayor_archivo'][1] / MB:.2f} MB).",
           f"No cuentan (no viajan en un paquete): {m['excluidos']['archivos']} archivos, {m['excluidos']['total'] / MB:.1f} MB "
           f"(derivados que se regeneran, `caballos/` —fuera de v1— y la papelera); los mayores: "
           + ", ".join(f"`{n}` {sz / MB:.2f} MB" for n, sz in m['excluidos']['detalle'][:3]) + ".", "",
           "### Por tipo de archivo", "", "| Tipo | Archivos | MB | MB comprimidos |", "|---|---:|---:|---:|"]
    out += [f"| `{k}` | {v[0]} | {v[1] / MB:.2f} | {v[2] / MB:.2f} |" for k, v in m["por_extension"].items()]
    out += ["", "### Por tipo de pieza (STL + ficha + color)", "", "| Tipo | Piezas | MB | MB por pieza |", "|---|---:|---:|---:|"]
    out += [f"| {k} | {v[0]} | {v[1] / MB:.2f} | {v[1] / v[0] / MB:.2f} |" for k, v in m["por_tipo"].items()]
    top = sorted(m["piezas"].items(), key=lambda kv: -(kv[1]["stl"] + kv[1]["color"] + kv[1]["ficha"]))[:10]
    out += ["", "### Las 10 piezas más pesadas", "", "| Pieza | STL MB | Triángulos | Color MB | Total MB |", "|---|---:|---:|---:|---:|"]
    out += [f"| `{k}` | {p['stl'] / MB:.2f} | {p['triangulos'] if p['triangulos'] is not None else '—'} | {p['color'] / MB:.2f} | "
            f"{(p['stl'] + p['color'] + p['ficha']) / MB:.2f} |" for k, p in top]
    withc = sum(p["color"] for p in m["piezas"].values()); stl = sum(p["stl"] for p in m["piezas"].values())
    out += ["", f"Sin los `.color.npz` el paquete pesa {(m['total'] - withc) / MB:.1f} MB sin comprimir; solo los STL, {stl / MB:.1f} MB. "
            "El color es casi incompresible (se ve en la columna «comprimidos»).", "",
            "### Topes propuestos (≈ 2× lo medido)", "", "| Tope | Valor |", "|---|---:|",
            f"| Por archivo | {caps['por_archivo_mb']} MB |", f"| Por pieza (STL + ficha + color) | {caps['por_pieza_mb']} MB |",
            f"| Por STL | {caps['por_stl_mb']} MB |", f"| Triángulos por pieza | {caps['triangulos_por_pieza']:,} |",
            f"| Zip descargado | {caps['zip_total_mb']} MB |", f"| Descomprimido total | {caps['descomprimido_total_mb']} MB |",
            f"| Archivos por zip | {caps['archivos']} |", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- CORS


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # noqa: D401
        return None


def _request(url: str, method: str, headers: dict, timeout: float):
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        r = opener.open(req, timeout=timeout)
        status, hdrs = r.status, r.headers
        r.close()
    except urllib.error.HTTPError as e:
        status, hdrs = e.code, e.headers
    return status, hdrs


def probe_cors(url: str, origin: str, timeout: float = 30.0, max_hops: int = 6) -> dict:
    """Sigue las redirecciones salto a salto. Por cada uno: estado, `Access-Control-Allow-Origin` del GET y resultado del preflight."""
    hops, cur = [], url
    for _ in range(max_hops):
        try:
            status, hdrs = _request(cur, "GET", {"Origin": origin, "Range": "bytes=0-0", "User-Agent": "afm-medir-red"}, timeout)
        except (OSError, http.client.HTTPException) as exc:
            hops.append({"url": cur, "error": str(exc)}); break
        acao = hdrs.get("Access-Control-Allow-Origin")
        try:
            pstatus, phdrs = _request(cur, "OPTIONS", {"Origin": origin, "Access-Control-Request-Method": "GET", "User-Agent": "afm-medir-red"}, timeout)
            pre = {"estado": pstatus, "acao": phdrs.get("Access-Control-Allow-Origin")}
        except (OSError, http.client.HTTPException) as exc:
            pre = {"error": str(exc)}
        hops.append({"url": cur, "estado": status, "acao": acao, "preflight": pre, "location": hdrs.get("Location")})
        loc = hdrs.get("Location")
        if status in (301, 302, 303, 307, 308) and loc:
            cur = urllib.parse.urljoin(cur, loc)
            continue
        break
    # Una petición simple (GET sin cabeceras raras) no hace preflight: lo que cuenta es el ACAO de CADA respuesta de la cadena.
    ok = bool(hops) and all("error" not in h and h.get("acao") in ("*", origin) for h in hops)
    return {"url": url, "origen": origin, "saltos": hops, "navegador_puede_leerlo": ok}


def _short(u: str) -> str:
    p = urllib.parse.urlsplit(u)
    return f"{p.scheme}://{p.netloc}{p.path[:60]}{'…' if len(p.path) > 60 else ''}"


def cors_markdown(results: list[dict]) -> str:
    out = ["## CORS: ¿puede un `fetch()` del navegador leer esta URL?", "",
           "Se mide con `Origin` = el del sitio. Solo se puede leer si **todos** los saltos de la cadena traen `Access-Control-Allow-Origin`. "
           "Un enlace (`<a href>`) o una navegación **no** necesitan CORS.", ""]
    for r in results:
        out += [f"### {'✅' if r['navegador_puede_leerlo'] else '❌'} `{_short(r['url'])}`", "", "| Salto | Estado | `Access-Control-Allow-Origin` | Preflight |", "|---|---:|---|---|"]
        for h in r["saltos"]:
            if "error" in h:
                out.append(f"| `{_short(h['url'])}` | error | {h['error']} | — |"); continue
            pre = h["preflight"]; pt = pre.get("error") or f"{pre['estado']}" + (f" (ACAO {pre['acao']})" if pre.get("acao") else "")
            out.append(f"| `{_short(h['url'])}` | {h['estado']} | {h['acao'] or '— (ausente)'} | {pt} |")
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--catalogo", help="carpeta de una línea o .zip de catálogo (peso por tipo, por pieza y topes propuestos)")
    ap.add_argument("--cors", nargs="+", metavar="URL", help="URLs a sondear (asset de Release, archivo de Pages, …)")
    ap.add_argument("--origen", default="https://fschpp.github.io", help="Origin con el que se sondea (el de la página que haría el fetch)")
    ap.add_argument("--out", help="escribe el informe en markdown acá")
    ap.add_argument("--json", action="store_true", help="imprime el resultado como JSON en vez de markdown")
    a = ap.parse_args(argv)
    if not (a.catalogo or a.cors):
        ap.error("pasá --catalogo y/o --cors")
    parts, data = [], {}
    if a.catalogo:
        m = measure_catalog(a.catalogo); caps = propose_caps(m)
        data["catalogo"] = {**{k: v for k, v in m.items() if k != "piezas"}, "topes": caps}
        parts.append(catalog_markdown(a.catalogo, m, caps))
    if a.cors:
        res = [probe_cors(u, a.origen) for u in a.cors]
        data["cors"] = res; parts.append(cors_markdown(res))
    text = "\n".join(parts)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(json.dumps(data, indent=2, ensure_ascii=False) if a.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
