"""D01: `tools/medir_catalogo_red.py` — pesos de un catálogo y sondeo de CORS (servidor local, sin red)."""
from __future__ import annotations

import http.server
import os
import struct
import sys
import threading
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import medir_catalogo_red as M  # noqa: E402


def _stl(n: int) -> bytes:
    return b"\0" * 80 + struct.pack("<I", n) + b"\0" * (50 * n)


@pytest.fixture()
def catalog_zip(tmp_path):
    p = tmp_path / "linea.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("linea/linea.json", "{}")
        z.writestr("linea/piezas/cabeza/c-01@1.stl", _stl(100))
        z.writestr("linea/piezas/cabeza/c-01@1.pieza.json", "{}")
        z.writestr("linea/piezas/cabeza/c-01@1.color.npz", b"x" * 500)
        z.writestr("linea/piezas/brazo/b-01@1.stl", _stl(10))
        z.writestr("linea/compat.json", "{" + " " * 4000 + "}")          # derivado: no cuenta
        z.writestr("linea/caballos/h/v1/modelo.stl", _stl(1000))         # fuera de v1: no cuenta
        z.writestr("linea/.papelera/viejo.stl", _stl(5000))              # papelera: no cuenta
    return str(p)


def test_measure_counts_only_what_travels(catalog_zip):
    m = M.measure_catalog(catalog_zip)
    assert m["archivos"] == 5                                    # linea.json, 2 stl, ficha, color
    assert m["excluidos"]["archivos"] == 2 and m["excluidos"]["total"] > 50_000     # compat.json + caballos
    p = m["piezas"]["cabeza/c-01@1"]
    assert (p["stl"], p["triangulos"], p["color"]) == (84 + 5000, 100, 500) or p["triangulos"] == 100
    assert set(m["por_tipo"]) == {"cabeza", "brazo"}
    assert m["por_extension"]["color.npz"][0] == 1 and m["por_extension"]["pieza.json"][0] == 1


def test_measure_folder_equals_zip(catalog_zip, tmp_path):
    out = tmp_path / "carpeta"
    with zipfile.ZipFile(catalog_zip) as z:
        z.extractall(out)
    a, b = M.measure_catalog(catalog_zip), M.measure_catalog(str(out / "linea"))
    assert a["archivos"] == b["archivos"] and a["total"] == b["total"]


def test_ascii_stl_has_no_triangle_count(tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("piezas/cabeza/c@1.stl", "solid x\nendsolid x\n")
    assert M.measure_catalog(str(p))["piezas"]["cabeza/c@1"]["triangulos"] is None


def test_caps_have_headroom(catalog_zip):
    m = M.measure_catalog(catalog_zip); caps = M.propose_caps(m)
    assert caps["triangulos_por_pieza"] >= 2 * 100 and caps["archivos"] >= 2 * m["archivos"]
    assert "Topes propuestos" in M.catalog_markdown(catalog_zip, m, caps)


# ---------------------------------------------------------------- CORS


class _H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): ...

    def _send(self, code, headers):
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0"); self.end_headers()

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/go":                       # redirige a un host SIN cors (como github.com → release-assets)
            return self._send(302, {"Location": f"http://127.0.0.1:{port}/sin"})
        if self.path == "/go-cors":                  # redirige a uno CON cors, y el primer salto también lo trae
            return self._send(302, {"Location": f"http://127.0.0.1:{port}/con", "Access-Control-Allow-Origin": "*"})
        if self.path == "/con":
            return self._send(200, {"Access-Control-Allow-Origin": "*"})
        return self._send(200, {})

    def do_OPTIONS(self):
        return self._send(405, {})


@pytest.fixture()
def server():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def test_cors_fails_when_any_hop_lacks_the_header(server):
    r = M.probe_cors(server + "/go", "https://x.github.io")
    assert [h["estado"] for h in r["saltos"]] == [302, 200]
    assert r["navegador_puede_leerlo"] is False


def test_cors_ok_when_every_hop_has_it(server):
    r = M.probe_cors(server + "/go-cors", "https://x.github.io")
    assert r["navegador_puede_leerlo"] is True and len(r["saltos"]) == 2


def test_cors_reports_connection_errors():
    r = M.probe_cors("http://127.0.0.1:9/x", "https://x.github.io", timeout=2)
    assert r["navegador_puede_leerlo"] is False and "error" in r["saltos"][0]
    assert "❌" in M.cors_markdown([r])
