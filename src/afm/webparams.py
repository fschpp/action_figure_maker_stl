"""Lista de parámetros del formulario «Parámetros» de la página (`web/param_fields.json`).

Sale de los mismos metadatos que usa el escritorio (`gui.controller.PARAM_FIELDS` y `gui.param_meta`), en español y con los
valores por defecto de `Params()`. La página lo lee como un archivo estático (sin cargar Pyodide). Se regenera con
`python -m afm.webparams` y `tests/test_webparams.py` falla si el archivo quedó desactualizado.
"""
from __future__ import annotations

import json
import os
import sys

from . import i18n
from .params import Params

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "web", "param_fields.json")


def param_fields() -> list[dict]:
    from .gui import param_meta as PM
    from .gui.controller import PARAM_FIELDS
    i18n.set_language("es")
    import dataclasses
    full = dataclasses.asdict(Params())
    out = []
    for key, label, lo, hi, step, dec in PARAM_FIELDS:
        v = full
        for k in key.split("."):
            v = v[k]
        short, hint = PM.split_label(i18n.loc(label))
        out.append({
            "key": key, "label": short, "help": PM.help_text(key) or hint, "group": i18n.loc(PM.group_of(key)),
            "min": lo, "max": hi, "step": step, "dec": dec, "bool": PM.is_boolean(key),
            "default": bool(v) if PM.is_boolean(key) else v,
        })
    return out


def render() -> str:
    from .gui import param_meta as PM
    i18n.set_language("es")
    groups = [i18n.loc(g) for g in (*PM.PARAM_GROUPS, PM.GENERATE_GROUP)]       # en el orden del escritorio
    return json.dumps({"format": "afm-param-fields", "version": 1, "groups": groups, "fields": param_fields()}, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    path = os.path.normpath(sys.argv[1] if len(sys.argv) > 1 else OUT)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(render())
    print(f"{path}: {len(param_fields())} parámetros")
