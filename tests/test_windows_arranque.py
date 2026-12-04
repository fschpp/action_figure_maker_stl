"""packaging/windows/arranque.py: rutas del usuario en Windows (H7)."""
import importlib.util
import os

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
