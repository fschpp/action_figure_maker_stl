"""La app lee y escribe texto en UTF-8 y con finales de línea LF en cualquier sistema (plan de Windows, H3 y H4)."""
import ast
import io
import pathlib

from afm.cli import _salida_en_utf8

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "afm"


def _faltantes(nodo):
    f = nodo.func
    nombre = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
    claves = {k.arg for k in nodo.keywords}
    escribe = False
    if (nombre == "open" and isinstance(f, ast.Name)) or nombre == "fdopen":
        modo = nodo.args[1] if len(nodo.args) > 1 else next((k.value for k in nodo.keywords if k.arg == "mode"), None)
        modo = "r" if modo is None else getattr(modo, "value", "r")
        if "b" in modo:
            return []
        escribe = bool(set(modo) & set("wax"))
    elif nombre in ("read_text", "write_text") and isinstance(f, ast.Attribute):
        if nombre == "read_text" and nodo.args:
            return []
        escribe = nombre == "write_text"
    elif not (nombre in ("run", "Popen", "check_output") and claves & {"text", "universal_newlines"}):
        return []
    return [k for k, pide in (("encoding", True), ("newline", escribe)) if pide and k not in claves]


def test_toda_lectura_y_escritura_de_texto_fija_codificacion_y_finales_de_linea():
    malas = []
    for ruta in sorted(SRC.rglob("*.py")):
        for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Call) and _faltantes(nodo):
                malas.append(f"{ruta.relative_to(SRC).as_posix()}:{nodo.lineno} sin {', '.join(_faltantes(nodo))}")
    assert malas == []


def _consola_cp1252():
    crudo = io.BytesIO()
    return crudo, io.TextIOWrapper(crudo, encoding="cp1252")


def test_en_windows_la_salida_redirigida_acepta_simbolos():
    crudo, s = _consola_cp1252()
    _salida_en_utf8((s, None), "win32", {})
    s.write("paquete → José −1")
    s.flush()
    assert crudo.getvalue() == "paquete → José −1".encode("utf-8")


def test_la_salida_no_se_toca_fuera_de_windows_ni_si_el_usuario_eligio():
    for plataforma, env in (("linux", {}), ("win32", {"PYTHONIOENCODING": "cp1252"})):
        _, s = _consola_cp1252()
        _salida_en_utf8((s,), plataforma, env)
        assert s.encoding == "cp1252"
