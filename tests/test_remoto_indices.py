"""D33 · índices propios (PLAN_catalogos_online.md §5.5): `owner/repo` o URL, agregar / quitar / listar, varios índices a la vez."""
import json
import os

import pytest

from afm import instalar as I
from afm import remoto as R
from afm.cli import main
from test_exportar import add_arm, cat  # noqa: F401  (cat es una fixture)
from test_remoto import POLICY, Server, entry_dict, index_body, release, sha, srv  # noqa: F401  (srv es una fixture)
from test_remoto_cli import publish, real  # noqa: F401


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("AFM_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("AFM_REMOTO", str(tmp_path / "remoto.json"))
    R.save_config([])                      # sin archivo la app usa el índice oficial (D00): estas pruebas parten de una lista vacía
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("AFM_CATALOGO", raising=False)
    monkeypatch.setattr(R, "policy_for", lambda url, **kw: POLICY)


def run(*a):
    return main(["catalogo", "remoto", "indice", *a])


def config():
    return R.load_config()


# ---------------------------------------------------------------- resolver owner/repo y URL


@pytest.mark.parametrize("ref, esperado", [
    ("ana/mis-heroes", "https://ana.github.io/mis-heroes/data/index.json"),
    ("Ana/Mis-Heroes", "https://ana.github.io/Mis-Heroes/data/index.json"),                 # el dueño va en minúscula (los hosts no distinguen); el repo, tal cual
    ("ana/mis-heroes.git", "https://ana.github.io/mis-heroes/data/index.json"),
    ("ana/ana.github.io", "https://ana.github.io/data/index.json"),                          # el repo de usuario cuelga de la raíz
    ("  ana/x  ", "https://ana.github.io/x/data/index.json"),
    ("https://ana.github.io/mis-heroes/", "https://ana.github.io/mis-heroes/data/index.json"),
    ("https://ana.github.io/mis-heroes", "https://ana.github.io/mis-heroes/data/index.json"),
    ("https://ANA.github.io/x/data/index.json", "https://ana.github.io/x/data/index.json"),
    ("https://indice.escuela.org/", "https://indice.escuela.org/data/index.json"),
    ("http://127.0.0.1:8000/", "http://127.0.0.1:8000/data/index.json"),                    # solo localhost, para desarrollo
])
def test_resolver_referencias_validas(ref, esperado):
    assert R.resolve_index_ref(ref) == esperado


@pytest.mark.parametrize("ref", [
    "", "   ", "solo-un-nombre", "a/b/c", "-ana/x", "ana/", "/x", "ana/..", "ana/x y",
    "http://ana.github.io/x/", "ftp://ana.github.io/x/", "https://", "https://sinpunto/x/",
    "https://user:pw@ana.github.io/x/", "https://ana.github.io/x/?token=1", "https://ana.github.io/x/#frag", "http://evil.example.com/",
    "javascript:alert(1)",
])
def test_resolver_rechaza_lo_que_no_sirve(ref):
    with pytest.raises(R.IndexInvalid):
        R.resolve_index_ref(ref)


# ---------------------------------------------------------------- agregar


def test_agregar_lee_el_indice_pide_confirmacion_y_lo_guarda(srv, capsys, monkeypatch):
    publish(srv, entry_dict(srv.base, pid="uno", folder="a@uno"))
    monkeypatch.setattr("builtins.input", lambda _="": "n")
    assert run("agregar", srv.base) == 1                                 # dijo que no
    out = capsys.readouterr().out
    assert "Se leyó bien: 1 paquete(s)" in out and "Listar no es verificar" in out and "No se agregó" in out
    assert config() == []
    monkeypatch.setattr("builtins.input", lambda _="": "s")
    assert run("agregar", srv.base) == 0 and config() == [srv.base + "/data/index.json"]
    assert "Índice agregado" in capsys.readouterr().out


def test_agregar_dos_veces_no_duplica(srv, capsys):
    publish(srv)
    assert run("agregar", srv.base, "--si") == 0
    assert run("agregar", srv.base + "/data/index.json", "--si") == 0        # la misma, escrita de otra forma
    assert len(config()) == 1 and "ya estaba configurado" in capsys.readouterr().out


def test_agregar_un_indice_ilegible_no_cambia_la_configuracion(srv, capsys):
    srv.routes["/data/index.json"] = (404, {}, b"")
    assert run("agregar", srv.base, "--si") == 2
    assert "no se pudo leer el índice" in capsys.readouterr().err and config() == []
    srv.routes["/data/index.json"] = (200, {}, b"no es json")
    assert run("agregar", srv.base, "--si") == 2 and config() == []
    srv.routes["/data/index.json"] = (200, {}, json.dumps({"schema_version": 99, "paquetes": []}).encode())
    assert run("agregar", srv.base, "--si") == 2 and config() == []          # formato futuro: se rechaza, no se agrega


def test_agregar_sin_verificar_funciona_sin_red(capsys):
    assert run("agregar", "ana/mis-heroes", "--si", "--sin-verificar") == 0
    assert config() == ["https://ana.github.io/mis-heroes/data/index.json"]
    assert "Se leyó bien" not in capsys.readouterr().out


def test_agregar_una_referencia_invalida_es_error_claro(capsys):
    assert run("agregar", "no es nada", "--si") == 2
    assert "ERROR" in capsys.readouterr().err and config() == []


# ---------------------------------------------------------------- listar y quitar


def test_listar_sin_indices_y_con_copia_guardada(srv, capsys):
    assert run("listar") == 0 and "No hay índices configurados" in capsys.readouterr().out
    publish(srv, entry_dict(srv.base, pid="uno", folder="a@uno"), entry_dict(srv.base, pid="dos", folder="b@dos"))
    assert run("agregar", "ana/sin-copia", "--si", "--sin-verificar") == 0
    assert run("agregar", srv.base, "--si") == 0
    capsys.readouterr()
    srv.close()                                                              # listar no usa la red: tiene que andar con el servidor caído
    assert run("listar") == 0
    out = capsys.readouterr().out
    assert "https://ana.github.io/sin-copia/data/index.json" in out and "sin copia guardada" in out
    assert "2 paquete(s); copia guardada el" in out


def test_quitar_borra_la_copia_y_la_configuracion(srv, tmp_path, capsys):
    publish(srv)
    assert run("agregar", srv.base, "--si") == 0
    idx_dir = os.path.join(str(tmp_path / "cache"), "indices")
    assert os.listdir(idx_dir)
    assert run("quitar", srv.base) == 0
    assert config() == [] and os.listdir(idx_dir) == []                      # sin rastros
    assert run("quitar", srv.base) == 2                                      # ya no está
    assert "no está configurado" in capsys.readouterr().err


def test_quitar_no_toca_lo_instalado_y_avisa(srv, cat, tmp_path, capsys):
    add_arm(cat)
    d, pid = real(srv, cat, tmp_path)
    publish(srv, d)
    assert run("agregar", srv.base, "--si") == 0
    assert main(["catalogo", "remoto", "instalar", pid, "--si"]) == 0        # sin --indice: sale de remoto.json
    root = os.path.join(str(tmp_path / "data"), "afm", "catalogos", "proceres-130")
    before = I.tree_digest(root)
    assert R.installed_from(srv.base + "/data/index.json", [root]) == [pid]
    capsys.readouterr()
    assert run("listar") == 0 and "1 instalado(s) de acá" in capsys.readouterr().out
    assert run("quitar", srv.base) == 0
    out = capsys.readouterr().out
    assert "Lo ya instalado no se tocó" in out and pid in out
    assert I.tree_digest(root) == before and I.load_registry(root)["paquetes"][pid]["version"] == "1.0.0"
    assert config() == []


# ---------------------------------------------------------------- dos índices a la vez


def test_el_oficial_y_uno_propio_se_exploran_juntos(srv, capsys):
    otro = Server()
    try:
        publish(srv, entry_dict(srv.base, pid="oficial", folder="a@oficial", nombre="Del oficial"))
        publish(otro, entry_dict(otro.base, pid="propio", folder="b@propio", nombre="Del propio"))
        assert run("agregar", srv.base, "--si") == 0 and run("agregar", otro.base, "--si") == 0
        capsys.readouterr()
        assert main(["catalogo", "remoto", "buscar"]) == 0
        out = capsys.readouterr().out
        assert "a@oficial" in out and "b@propio" in out and "2 paquete(s)" in out
        assert run("quitar", otro.base) == 0
        capsys.readouterr()
        assert main(["catalogo", "remoto", "buscar"]) == 0
        out = capsys.readouterr().out
        assert "a@oficial" in out and "b@propio" not in out
    finally:
        otro.close()


def test_un_indice_propio_no_puede_mandar_descargas_a_otro_host(srv, cat, tmp_path, capsys):
    """La política de hosts de cada índice es su propio host + GitHub (§5.7): un índice de terceros no abre otros."""
    import urllib.parse

    pol = R.Policy(hosts=("indice.escuela.org",))
    with pytest.raises(R.HostNotAllowed):
        pol.check("https://evil.example.com/z.zip")
    pol.check("https://indice.escuela.org/z.zip")
    pol.check("https://github.com/o/r/releases/download/v1/z.zip")
    assert urllib.parse.urlsplit(R.resolve_index_ref("https://indice.escuela.org/")).hostname == "indice.escuela.org"
