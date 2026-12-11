"""Puerta G2b del port a Pyodide: cinco figuras reales, mismo veredicto en Pyodide y en nativo.

Criterios (plan §5): mismo `ok` y mismos `problems`, mismas piezas y componentes, Δ volumen ≤ 0,2 % por pieza y Δ holgura ≤ 0,015 mm.
El 0,2 % es el margen de reducción de triángulos del propio motor (`solids.compact` y `pipeline.cap_export_triangles` aceptan hasta 0,2 % de
cambio de volumen) y cada plataforma puede decidir distinto en las piezas grandes: el torso de Egon queda con 103 778 triángulos en nativo
y 42 374 en Pyodide (Δ 0,14 %); las otras cuatro figuras difieren ≤ 0,03 %.

Uso (tres pasos; el segundo bajo Pyodide en Node, una figura por proceso porque la memoria de WASM no se devuelve):
    python tools/g2b_figuras.py preparar OUT              # escribe OUT/manifest.json, OUT/<fig>.proyecto y OUT/<fig>_nativo.json
    node --max-old-space-size=4096 tools/g2b_figuras.mjs <carpeta-pyodide> OUT <fig>      # escribe OUT/<fig>_wasm.json (uno por figura)
    python tools/g2b_figuras.py comparar OUT              # tabla y código de salida 1 si alguna figura no coincide
Figuras: guemes, belgrano, mickey, azurduy (examples/*.py con su STL) y egon (.proyecto real de examples/).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import golden  # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples")
VOL_TOL = 2e-3           # 0,2 % (ver el docstring)
GAP_TOL = 0.015          # mm (la tolerancia ya aceptada para Windows)
FIGURAS = ["guemes", "belgrano", "mickey", "azurduy", "egon"]


def _proyecto(fig: str):
    """(STL, dict del proyecto) de la figura."""
    if fig == "egon":
        with open(os.path.join(EXAMPLES, "kenner-real_ghostbusters-egon.proyecto"), encoding="utf-8") as f:
            return os.path.join(EXAMPLES, "egon_fixed.stl"), json.load(f)
    script, stl, *_ = golden.FIGURES[fig]
    return os.path.join(EXAMPLES, stl), golden._load_example(script).to_dict()


def _resumen(val: dict) -> dict:
    """Lo que se compara de un `validacion` (el mismo para nativo y Pyodide)."""
    return {"ok": bool(val["ok"]), "problems": list(val["problems"]),
            "piezas": {k: {"volumen": float(v["volumen"]), "componentes": int(v["componentes"])} for k, v in sorted(val["pieces"].items())},
            "gaps": {k: float(v) for k, v in sorted(val["gaps"].items())}}


def preparar(out: str) -> None:
    from afm.cli import run
    from afm.project import Project
    os.makedirs(out, exist_ok=True)
    manifest = {}
    for fig in FIGURAS:
        stl, data = _proyecto(fig)
        with open(os.path.join(out, fig + ".proyecto"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        manifest[fig] = {"stl": stl, "proyecto": os.path.join(out, fig + ".proyecto")}
        with tempfile.TemporaryDirectory() as d:
            info = run(stl, Project.from_dict(data), d, fig, progress=lambda *a: None)
        with open(os.path.join(out, fig + "_nativo.json"), "w") as f:
            json.dump(_resumen(info["validacion"]), f, indent=1, sort_keys=True)
        print(f"nativo {fig}: ok={info['validacion']['ok']}", flush=True)
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)


def comparar(out: str) -> int:
    malas = 0
    for fig in FIGURAS:
        pn, pw = os.path.join(out, fig + "_nativo.json"), os.path.join(out, fig + "_wasm.json")
        if not (os.path.exists(pn) and os.path.exists(pw)):
            print(f"✗ {fig}: falta {'el nativo' if not os.path.exists(pn) else 'el resultado de Pyodide'}"); malas += 1; continue
        with open(pn) as f:
            nat = json.load(f)
        with open(pw) as f:
            wasm = _resumen(json.load(f))
        dif = []
        if nat["ok"] != wasm["ok"] or nat["problems"] != wasm["problems"]:
            dif.append(f"veredicto: nativo ok={nat['ok']} {nat['problems']} · Pyodide ok={wasm['ok']} {wasm['problems']}")
        if set(nat["piezas"]) != set(wasm["piezas"]):
            dif.append(f"piezas distintas: {sorted(set(nat['piezas']) ^ set(wasm['piezas']))}")
        dvol = 0.0
        for k in sorted(set(nat["piezas"]) & set(wasm["piezas"])):
            a, b = nat["piezas"][k], wasm["piezas"][k]
            rel = abs(a["volumen"] - b["volumen"]) / max(abs(a["volumen"]), 1e-9)
            dvol = max(dvol, rel)
            if rel > VOL_TOL:
                dif.append(f"«{k}»: volumen {a['volumen']:.2f} → {b['volumen']:.2f} ({rel:.3%})")
            if a["componentes"] != b["componentes"]:
                dif.append(f"«{k}»: componentes {a['componentes']} → {b['componentes']}")
        dgap = 0.0
        for k in sorted(set(nat["gaps"]) | set(wasm["gaps"])):
            a, b = nat["gaps"].get(k), wasm["gaps"].get(k)
            if a is None or b is None:
                dif.append(f"holgura «{k}»: {a} → {b}"); continue
            dgap = max(dgap, abs(a - b))
            if abs(a - b) > GAP_TOL:
                dif.append(f"holgura «{k}»: {a} → {b}")
        marca = "✓" if not dif else "✗"
        print(f"{marca} {fig}: ok={wasm['ok']} · Δvolumen máx. {dvol:.3%} · Δholgura máx. {dgap:.4f} mm")
        for d in dif:
            print("    " + d)
        malas += bool(dif)
    return 1 if malas else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("preparar", "comparar"):
        sys.exit(__doc__)
    if sys.argv[1] == "preparar":
        preparar(sys.argv[2])
    else:
        sys.exit(comparar(sys.argv[2]))
