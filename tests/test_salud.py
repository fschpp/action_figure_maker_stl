"""D31 · salud del índice (strikes), puerta de releases y descargas (PLAN_catalogos_online.md §5.5). Sin red real: dobles y un servidor local."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from afm import salud as S
from afm.cli import main

T0 = "2026-11-01T00:00:00Z"


def hora(dias=0, horas=0):
    from datetime import datetime, timedelta, timezone
    return datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=dias, hours=horas)


def entrada(folder="owner@pk", github="owner/repo", tag="v1.0.0", nombre="pk-1.0.0.zip", url="https://github.com/owner/repo/releases/download/v1.0.0/pk-1.0.0.zip", **extra):
    e = {"folder": folder, "id": folder.split("@")[1], "github": github, "update_check": "ok",
         "latest": {"version": "1.0.0", "tag": tag, "zip": {"nombre": nombre, "url": url, "tamano": 10, "sha256": "0" * 64}}}
    if github is None:
        del e["github"]
    e.update(extra)
    return e


def release(tag="v1.0.0", descargas=5, nombre="pk-1.0.0.zip", draft=False):
    return {"tag_name": tag, "draft": draft, "assets": [{"name": nombre, "download_count": descargas}] if nombre else []}


def indice(*entradas):
    return {"schema_version": 1, "generado": T0, "cantidad": len(entradas), "categorias": [], "paquetes": list(entradas)}


class Red:
    """`api` y `head` de juguete: lo que cada repo devuelve, o `OSError`, y el estado de cada zip."""

    def __init__(self):
        self.releases = {}
        self.zips = {}
        self.caidos = set()

    def api(self, github):
        if github in self.caidos:
            raise OSError("HTTP 500")
        return self.releases[github]

    def head(self, url):
        if url in self.caidos:
            raise OSError("sin conexión")
        return self.zips.get(url, 200)


# ------------------------------------------------------------------------------------------------------------------------------- strikes

def test_un_control_bueno_limpia_y_uno_malo_suma():
    est = {"entradas": {}}
    assert S.registrar(est, "a@b", False, "cae", ahora=hora(0), umbral=3) == "strike"
    assert S.registrar(est, "a@b", False, "cae", ahora=hora(0, 6), umbral=3) == "strike"
    assert est["entradas"]["a@b"]["strikes"] == 2 and not est["entradas"]["a@b"]["inaccesible"]
    assert S.registrar(est, "a@b", True, ahora=hora(0, 12), umbral=3) == "ok"
    assert est["entradas"]["a@b"]["strikes"] == 0, "un control bueno borra los strikes: tienen que ser SEGUIDOS"
    assert est["entradas"]["a@b"]["ultimo_error"] == ""


def test_n_seguidos_pasan_a_inaccesible_y_uno_bueno_lo_recupera():
    est = {"entradas": {}}
    res = [S.registrar(est, "a@b", False, "cae", ahora=hora(0, 6 * i), umbral=4) for i in range(4)]
    assert res == ["strike", "strike", "strike", "inaccesible"]
    assert S.update_check_de(est, "a@b") == "inaccesible"
    assert S.registrar(est, "a@b", False, "cae", ahora=hora(1, 6), umbral=4) == "inaccesible", "sigue así mientras falle"
    assert S.registrar(est, "a@b", True, ahora=hora(2), umbral=4) == "ok"
    assert S.update_check_de(est, "a@b", "inaccesible") == "ok", "vuelve solo"


def test_el_umbral_tiene_que_ser_positivo():
    with pytest.raises(S.SaludError):
        S.registrar({"entradas": {}}, "a@b", False, umbral=0)


def test_update_check_de_respeta_el_error_de_la_puerta():
    est = {"entradas": {"a@b": {"strikes": 0, "inaccesible": False}}}
    assert S.update_check_de(est, "a@b", "error: CK105 falta la portada") == "error: CK105 falta la portada"
    assert S.update_check_de(est, "no-esta@x", "off") == "off"


# ---------------------------------------------------------------------------------------------------------------------- chequear_entrada

def test_chequeo_bueno_y_cada_forma_de_fallar():
    red = Red()
    e = entrada()
    red.releases["owner/repo"] = [release()]
    chk = S.chequear_entrada(e, api=red.api, head=red.head)
    assert chk.ok and chk.releases == red.releases["owner/repo"], "devuelve los Releases para contar descargas sin otra petición"

    red.caidos.add("owner/repo")
    chk = S.chequear_entrada(e, api=red.api, head=red.head)
    assert not chk.ok and "repo owner/repo no responde" in chk.motivo and chk.releases is None
    red.caidos.clear()

    red.releases["owner/repo"] = [release(tag="v0.9.0")]
    assert "ya no existe" in S.chequear_entrada(e, api=red.api, head=red.head).motivo
    red.releases["owner/repo"] = [release(draft=True)]
    assert "ya no existe" in S.chequear_entrada(e, api=red.api, head=red.head).motivo, "un borrador no cuenta"
    red.releases["owner/repo"] = [release(nombre="otro.zip")]
    assert "ya no tiene «pk-1.0.0.zip»" in S.chequear_entrada(e, api=red.api, head=red.head).motivo

    red.releases["owner/repo"] = [release()]
    red.zips[e["latest"]["zip"]["url"]] = 404
    assert "HTTP 404" in S.chequear_entrada(e, api=red.api, head=red.head).motivo
    red.caidos.add(e["latest"]["zip"]["url"])
    assert "el zip no responde" in S.chequear_entrada(e, api=red.api, head=red.head).motivo


def test_fuente_fija_solo_mira_el_zip_y_sin_github_ni_fuente_falla():
    red = Red()
    fija = entrada(github=None, fuente={"tipo": "url", "url": "https://ejemplo.org/pk.zip", "sha256": "0" * 64})
    assert S.chequear_entrada(fija, api=red.api, head=red.head).ok
    red.zips["https://ejemplo.org/pk.zip"] = 410
    assert "HTTP 410" in S.chequear_entrada(fija, api=red.api, head=red.head).motivo
    assert not S.chequear_entrada(entrada(github=None), api=red.api, head=red.head).ok


# -------------------------------------------------------------------------------------------------------------------------------- aplicar

def test_aplicar_nunca_quita_entradas_ni_cambia_el_original():
    idx = indice(entrada("a@uno"), entrada("b@dos"))
    est = {"entradas": {"a@uno": {"strikes": 4, "inaccesible": True}}}
    out = S.aplicar(idx, est)
    assert [e["folder"] for e in out["paquetes"]] == ["a@uno", "b@dos"] and out["cantidad"] == 2
    assert out["paquetes"][0]["update_check"] == "inaccesible" and out["paquetes"][1]["update_check"] == "ok"
    assert idx["paquetes"][0]["update_check"] == "ok", "no modifica el de entrada"
    with pytest.raises(S.SaludError):
        S.aplicar({}, est)


# ------------------------------------------------------------------------------------------------------------------------------ descargas

def test_primera_muestra_y_ventana_corta():
    h = {"entradas": {}}
    d = S.contar_descargas(h, "a@b", [release(descargas=7)], ahora=hora(0))
    assert d == {"total": 7, "reciente": 0, "ventana_dias": 0, "as_of": "2026-11-01T00:00:00+00:00"}
    d = S.contar_descargas(h, "a@b", [release(descargas=10)], ahora=hora(3))
    assert d["total"] == 10 and d["reciente"] == 3 and d["ventana_dias"] == 3, "al principio la ventana es la que hay, y lo dice"


def test_reciente_usa_la_muestra_de_al_menos_30_dias():
    h = {"entradas": {}}
    for dia, n in ((0, 10), (10, 20), (20, 25), (31, 40)):
        d = S.contar_descargas(h, "a@b", [release(descargas=n)], ahora=hora(dia))
    assert d["total"] == 40 and d["reciente"] == 30 and d["ventana_dias"] == 31       # desde la muestra del día 0 (10)
    d = S.contar_descargas(h, "a@b", [release(descargas=60)], ahora=hora(45))
    assert d["reciente"] == 40 and d["ventana_dias"] == 35, "el corte cae en el día 15: la base es la del día 10 (20) y la del día 0 ya no sirve"
    assert all(m["as_of"] >= "2026-11-11" for m in h["entradas"]["a@b"]["muestras"]), "el historial no crece sin tope"


def test_ningun_total_retrocede():
    h = {"entradas": {}}
    S.contar_descargas(h, "a@b", [release("v1.0.0", 100), release("v1.1.0", 50, "pk-1.1.0.zip")], ahora=hora(0))
    # un asset borrado y vuelto a subir: el contador arranca de cero
    d = S.contar_descargas(h, "a@b", [release("v1.0.0", 3), release("v1.1.0", 50, "pk-1.1.0.zip")], ahora=hora(1))
    assert d["total"] == 150
    # un tag que sale de la página de la API
    d = S.contar_descargas(h, "a@b", [release("v1.1.0", 60, "pk-1.1.0.zip")], ahora=hora(2))
    assert d["total"] == 160, "v1.0.0 sale de la página pero se acuerda: 100 + 60"
    # la API no contestó: sin muestra nueva y sin tocar nada
    antes = json.dumps(h, sort_keys=True)
    d = S.contar_descargas(h, "a@b", None, ahora=hora(3))
    assert d["total"] == 160 and json.dumps(h, sort_keys=True) == antes


def test_sin_contador_es_none_y_no_cero():
    h = {"entradas": {}}
    assert S.contar_descargas(h, "a@b", [release(nombre=None)], ahora=hora(0)) is None, "Release sin .zip subido (solo el código autogenerado)"
    assert S.contar_descargas(h, "a@b", [], ahora=hora(0)) is None
    assert S.contar_descargas(h, "a@b", None, ahora=hora(0)) is None
    assert S.contar_descargas(h, "a@b", [release(descargas=0)], ahora=hora(1))["total"] == 0, "un contador en cero ES un contador"


def test_datos_raros_de_la_api_no_rompen_nada():
    h = {"entradas": {}}
    rels = [None, "x", {"tag_name": ""}, release(draft=True), {"tag_name": "v1", "assets": [None, {"name": "a.zip", "download_count": "9"}, {"name": "b.ZIP", "download_count": -4}]}]
    assert S.contar_descargas(h, "a@b", rels, ahora=hora(0))["total"] == 0


# -------------------------------------------------------------------------------------------------------------------------------- puerta

def test_la_puerta_anota_la_ultima_buena_y_no_la_pierde_si_la_siguiente_falla(tmp_path):
    z = tmp_path / "pk.zip"
    z.write_bytes(b"zip de prueba")
    est = {"entradas": {}}
    p = S.puerta(est, "a@b", str(z), version="1.0.0", validar=lambda _z: (True, []), ahora=hora(0))
    assert p.adopta and p.version == "1.0.0" and p.update_check == "ok"
    assert S.ultima_buena(est, "a@b") == "1.0.0" and len(est["entradas"]["a@b"]["puerta"]["sha256"]) == 64
    p = S.puerta(est, "a@b", str(z), version="1.1.0", validar=lambda _z: (False, ["ERROR CK105 portada: falta"]), ahora=hora(1))
    assert not p.adopta and p.version == "1.0.0" and p.update_check == "error: ERROR CK105 portada: falta"
    assert S.ultima_buena(est, "a@b") == "1.0.0", "la última buena no se toca"
    p = S.puerta(est, "x@y", str(z), version="0.1.0", validar=lambda _z: (False, []), ahora=hora(1))
    assert p.version == "" and p.update_check.startswith("error: ")


def test_la_puerta_por_defecto_es_la_validacion_estricta(tmp_path):
    z = tmp_path / "no-es-zip.zip"
    z.write_bytes(b"esto no es un zip")
    p = S.puerta({"entradas": {}}, "a@b", str(z), version="1.0.0", ahora=hora(0))
    assert not p.adopta and p.update_check.startswith("error: ")


# ----------------------------------------------------------------------------------------------------- una corrida entera (repo caído)

def test_repo_caido_una_vez_n_veces_y_recuperado():
    red = Red()
    red.releases["owner/repo"] = [release(descargas=5)]
    red.releases["otro/repo"] = [release(descargas=1)]
    idx = indice(entrada(), entrada("otro@pk2", "otro/repo", url="https://github.com/otro/repo/releases/download/v1.0.0/pk-1.0.0.zip"))
    est, hist = {"entradas": {}}, {"entradas": {}}

    nuevo, r = S.chequear_indice(idx, est, hist, api=red.api, head=red.head, ahora=hora(0), umbral=3)
    assert r.limpio and nuevo["paquetes"][0]["descargas"]["total"] == 5

    red.caidos.add("owner/repo")
    nuevo, r = S.chequear_indice(nuevo, est, hist, api=red.api, head=red.head, ahora=hora(0, 6), umbral=3)
    assert list(r.strikes) == ["owner@pk"] and nuevo["paquetes"][0]["update_check"] == "ok", "un solo fallo no oculta nada"
    assert nuevo["paquetes"][0]["descargas"]["total"] == 5, "con la API caída se conserva lo último que se sabía"
    nuevo, r = S.chequear_indice(nuevo, est, hist, api=red.api, head=red.head, ahora=hora(0, 12), umbral=3)
    nuevo, r = S.chequear_indice(nuevo, est, hist, api=red.api, head=red.head, ahora=hora(0, 18), umbral=3)
    assert list(r.inaccesibles) == ["owner@pk"] and nuevo["paquetes"][0]["update_check"] == "inaccesible"
    assert nuevo["cantidad"] == 2 and len(nuevo["paquetes"]) == 2, "inaccesible se oculta en Explorar, nunca se borra del índice"
    assert nuevo["paquetes"][1]["update_check"] == "ok", "las demás no se arrastran"

    red.caidos.clear()
    nuevo, r = S.chequear_indice(nuevo, est, hist, api=red.api, head=red.head, ahora=hora(1), umbral=3)
    assert r.limpio and r.recuperadas == ["owner@pk"] and nuevo["paquetes"][0]["update_check"] == "ok"


def test_fuente_fija_sale_con_descargas_none_en_la_corrida():
    red = Red()
    fija = entrada("a@fija", github=None, fuente={"tipo": "url", "url": "https://ejemplo.org/pk.zip", "sha256": "0" * 64})
    nuevo, r = S.chequear_indice(indice(fija), {"entradas": {}}, {"entradas": {}}, api=red.api, head=red.head, ahora=hora(0))
    assert r.limpio and nuevo["paquetes"][0]["descargas"] is None


# ------------------------------------------------------------------------------------------------------------------------ archivos de estado

def test_estado_ausente_es_vacio_y_corrupto_no_se_pisa(tmp_path):
    p = tmp_path / ".salud" / "estado.json"
    assert S.leer_estado(str(p)) == {"format": S.STATE_FORMAT, "entradas": {}}
    est = S.leer_estado(str(p))
    S.registrar(est, "a@b", False, "cae", ahora=hora(0))
    S.guardar_estado(str(p), est)
    assert S.leer_estado(str(p))["entradas"]["a@b"]["strikes"] == 1
    p.write_text("{ esto no es json", encoding="utf-8")
    with pytest.raises(S.SaludError, match="no se pudo leer"):
        S.leer_estado(str(p))
    p.write_text(json.dumps({"format": "otro", "entradas": {}}), encoding="utf-8")
    with pytest.raises(S.SaludError, match="afm-salud-1"):
        S.leer_estado(str(p))
    with pytest.raises(S.SaludError, match="fecha inválida"):
        S.registrar({"entradas": {}}, "a@b", True, ahora="ayer")


# ------------------------------------------------------------------------------------------------------ CLI contra un servidor local

class Fake:
    """GitHub de juguete en 127.0.0.1: `/repos/<o>/<r>/releases` (con páginas), los zips y fallos a pedido."""
    modo = {}          # repo -> "ok" | "500" | "404" | "limite"
    zips = {}          # path -> status

    @classmethod
    def reset(cls):
        cls.modo = {}
        cls.zips = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/repos/"):
            repo = "/".join(path.split("/")[2:4])
            modo = Fake.modo.get(repo, "ok")
            if modo == "limite":
                return self._send(403, b"{}", {"X-RateLimit-Remaining": "0"})
            if modo != "ok":
                return self._send(int(modo), b"{}")
            pagina2 = "page=2" in self.path
            rels = [release("v0.5.0", 2, "pk-0.5.0.zip")] if pagina2 else [release("v1.0.0", 9)]
            hdr = {} if pagina2 else {"Link": f'<http://127.0.0.1:{self.server.server_port}{path}?per_page=100&page=2>; rel="next"'}
            return self._send(200, json.dumps(rels).encode(), hdr)
        return self._send(Fake.zips.get(path, 200), b"z")


@pytest.fixture
def servidor():
    Fake.reset()
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def escribir_indice(tmp_path, base):
    e = entrada(url=f"{base}/descarga/pk-1.0.0.zip")
    p = tmp_path / "index.json"
    p.write_text(json.dumps(indice(e)), encoding="utf-8")
    return p


def correr(tmp_path, base, *extra):
    return main(["catalogo", "salud", "chequear", str(tmp_path / "index.json"), "--api", base, "--estado", str(tmp_path / ".salud" / "estado.json"),
                 "--historial", str(tmp_path / ".salud" / "descargas.json"), "--umbral", "2", *extra])


def test_cli_chequear_de_punta_a_punta(servidor, tmp_path, capsys):
    escribir_indice(tmp_path, servidor)
    salida = tmp_path / "salida.json"
    assert correr(tmp_path, servidor, "--salida", str(salida), "--ahora", T0) == 0
    e = json.loads(salida.read_text(encoding="utf-8"))["paquetes"][0]
    assert e["update_check"] == "ok" and e["descargas"]["total"] == 11, "sigue la paginación: v1.0.0 (9) + v0.5.0 (2)"

    Fake.modo["owner/repo"] = "500"
    assert correr(tmp_path, servidor, "--salida", str(salida), "--ahora", "2026-11-01T06:00:00Z") == 1
    assert "STRIKE 1/2" in capsys.readouterr().out
    assert json.loads(salida.read_text(encoding="utf-8"))["paquetes"][0]["update_check"] == "ok"
    assert correr(tmp_path, servidor, "--salida", str(salida), "--ahora", "2026-11-01T12:00:00Z") == 1
    sal = json.loads(salida.read_text(encoding="utf-8"))
    assert sal["paquetes"][0]["update_check"] == "inaccesible" and sal["cantidad"] == 1
    assert "INACCESIBLE owner@pk" in capsys.readouterr().out
    assert sal["paquetes"][0]["descargas"]["total"] == 11, "el total no se pierde por estar caído"

    Fake.modo.clear()
    assert correr(tmp_path, servidor, "--salida", str(salida), "--ahora", "2026-11-02T00:00:00Z") == 0
    assert "RECUPERADA owner@pk" in capsys.readouterr().out
    assert json.loads(salida.read_text(encoding="utf-8"))["paquetes"][0]["update_check"] == "ok"

    assert main(["catalogo", "salud", "estado", "--estado", str(tmp_path / ".salud" / "estado.json")]) == 0
    assert "owner@pk: ok" in capsys.readouterr().out


def test_cli_zip_caido_cuenta_como_strike(servidor, tmp_path, capsys):
    escribir_indice(tmp_path, servidor)
    Fake.zips["/descarga/pk-1.0.0.zip"] = 404
    assert correr(tmp_path, servidor) == 1
    assert "HTTP 404" in capsys.readouterr().out


def test_cli_tope_de_la_api_no_es_culpa_del_paquete_y_no_guarda_estado(servidor, tmp_path, capsys):
    escribir_indice(tmp_path, servidor)
    Fake.modo["owner/repo"] = "limite"
    assert correr(tmp_path, servidor) == 2
    assert "GITHUB_TOKEN" in capsys.readouterr().err
    assert not (tmp_path / ".salud").exists(), "ni strikes ni historial: la corrida murió antes de guardar"


def test_cli_rechaza_api_http_ajena_y_host_de_zip_no_permitido(tmp_path, capsys):
    (tmp_path / "index.json").write_text(json.dumps(indice(entrada())), encoding="utf-8")
    assert main(["catalogo", "salud", "chequear", str(tmp_path / "index.json"), "--api", "http://ejemplo.org", "--estado", str(tmp_path / "e.json")]) == 2
    assert "https" in capsys.readouterr().err
    from afm.salud_cli import make_head
    with pytest.raises(OSError, match="no está permitido"):
        make_head()("https://malo.example/pk.zip")
    with pytest.raises(OSError):
        make_head()("http://ejemplo.org/pk.zip")


def test_cli_descargas_puerta_y_archivos_malos(tmp_path, capsys):
    rel = tmp_path / "releases.json"
    rel.write_text(json.dumps([release(descargas=4)]), encoding="utf-8")
    hist = tmp_path / "h.json"
    assert main(["catalogo", "salud", "descargas", "a@b", "--releases", str(rel), "--historial", str(hist), "--ahora", T0]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == 4

    z = tmp_path / "no-zip.zip"
    z.write_bytes(b"basura")
    est = tmp_path / "e.json"
    assert main(["catalogo", "salud", "puerta", str(z), "--folder", "a@b", "--version", "1.0.0", "--estado", str(est)]) == 1
    assert "no entra al índice" in capsys.readouterr().out

    assert main(["catalogo", "salud", "chequear", str(tmp_path / "no-existe.json")]) == 2
    est.write_text("no json", encoding="utf-8")
    assert main(["catalogo", "salud", "estado", "--estado", str(est)]) == 2
