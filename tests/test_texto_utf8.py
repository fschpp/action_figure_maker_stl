"""La app lee y escribe texto en UTF-8 y con finales de línea LF en cualquier sistema (plan de Windows, H3 y H4)."""
import ast
import pathlib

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
