"""packaging/windows/arranque.py: rutas del usuario en Windows (H7)."""
import importlib.util
import os
import pytest

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packaging", "windows", "arranque.py")


def _modulo(monkeypatch):
    # al importarlo prepara el entorno real: en Windows se aísla para no ensuciar el resto de la suite
    monkeypatch.setattr(os, "environ", dict(os.environ))
    spec = importlib.util.spec_from_file_location("afm_arranque", RUTA)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_en_windows_las_rutas_quedan_bajo_localappdata(monkeypatch, tmp_path):
    A = _modulo(monkeypatch)
    env = {"LOCALAPPDATA": str(tmp_path), "XDG_CACHE_HOME": "ya-definida"}
    base = A.preparar(env, "win32")
    assert base == os.path.join(str(tmp_path), "ActionFigureMaker")
    assert env["XDG_DATA_HOME"] == os.path.join(base, "datos") and env["XDG_CONFIG_HOME"] == os.path.join(base, "config")
    assert env["XDG_CACHE_HOME"] == "ya-definida" and "SSL_CERT_FILE" not in env


def test_fuera_de_windows_no_toca_nada(monkeypatch):
    A = _modulo(monkeypatch)
    env = {}
    assert A.preparar(env, "linux") == "" and env == {}


def test_usa_los_certificados_del_paquete_si_estan(monkeypatch, tmp_path):
    A = _modulo(monkeypatch)
    (tmp_path / "certs").mkdir()
    (tmp_path / "certs" / "ca-bundle.crt").write_bytes(b"x")
    env = {"LOCALAPPDATA": str(tmp_path)}
    A.preparar(env, "win32", str(tmp_path))
    assert env["SSL_CERT_FILE"] == os.path.join(str(tmp_path), "certs", "ca-bundle.crt")


def test_modo_compatible_solo_si_el_opengl_del_sistema_no_alcanza(monkeypatch, tmp_path):
    A = _modulo(monkeypatch)
    (tmp_path / "mesa").mkdir()
    (tmp_path / "mesa" / "opengl32.dll").write_bytes(b"x")
    gui, cargadas = ["C:/afm/ActionFigureMaker.exe"], []
    for alcanza, modo in ((True, "sistema"), (False, "software")):
        env = {}
        assert A.elegir_opengl(str(tmp_path), gui, env, lambda _r: alcanza, lambda c, _e: cargadas.append(c)) == modo
        assert env["AFM_OPENGL_ACTIVO"] == modo
    assert cargadas == [str(tmp_path / "mesa")]


def test_modo_compatible_forzado_o_no_aplicable(monkeypatch, tmp_path):
    A = _modulo(monkeypatch)

    def no(*_a):
        raise AssertionError("no tenía que llamarse")

    assert A.elegir_opengl(str(tmp_path), ["ActionFigureMaker.exe"], {}, no, no) == ""             # sin Mesa en el paquete
    (tmp_path / "mesa").mkdir()
    (tmp_path / "mesa" / "opengl32.dll").write_bytes(b"x")
    assert A.elegir_opengl(str(tmp_path), ["afm.exe", "demo"], {}, no, no) == ""                    # no dibuja
    assert A.elegir_opengl(str(tmp_path), ["afm.exe", "sonda-gl"], {"AFM_OPENGL": "sistema"}, no, no) == "sistema"
    assert A.elegir_opengl(str(tmp_path), ["afm.exe", "demo"], {"AFM_OPENGL": "software"}, no, lambda *_a: None) == "software"


def test_si_mesa_no_carga_se_sigue_con_el_del_sistema(monkeypatch, tmp_path):
    A = _modulo(monkeypatch)
    (tmp_path / "mesa").mkdir()
    (tmp_path / "mesa" / "opengl32.dll").write_bytes(b"x")

    def falla(*_a):
        raise OSError("falta una DLL")

    assert A.elegir_opengl(str(tmp_path), ["afm.exe", "diagnostico"], {}, lambda _r: False, falla) == "sistema"



def test_reintento_en_modo_compatible_solo_si_la_sonda_eligio_el_sistema():
    pytest.importorskip("gi")
    from afm.gui.window import MainWindow
    f = MainWindow.necesita_reintento_compatible
    assert f({"AFM_OPENGL_ACTIVO": "sistema"}, "win32")
    assert not f({"AFM_OPENGL_ACTIVO": "sistema"}, "linux")
    assert not f({"AFM_OPENGL_ACTIVO": "software"}, "win32")
    assert not f({"AFM_OPENGL_ACTIVO": "sistema", "AFM_OPENGL": "sistema"}, "win32")       # lo forzó el usuario
    assert not f({"AFM_OPENGL_ACTIVO": "sistema", "AFM_REINTENTO": "1"}, "win32")          # no en bucle
