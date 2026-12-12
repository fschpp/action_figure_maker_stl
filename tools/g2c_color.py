"""Puerta G2c del plan del port: figura desde un catálogo real, con color y 3MF de Bambu, igual en Pyodide que en nativo.

    python tools/g2c_color.py preparar CATALOGO RECETA OUT     # arma en nativo (`afm armar … --bambu-3mf`) y guarda OUT/nativo.json
    node tools/g2c_color.mjs <pyodide> CATALOGO RECETA OUT     # lo mismo bajo Pyodide en Node: OUT/wasm.json
    python tools/g2c_color.py comparar OUT                     # sale con 1 si difieren

Criterios (los mismos del motor: la decimación acepta hasta 0,2 % de cambio de volumen):
  · mismos archivos en el ZIP (nombres), con 3MF de Bambu y la textura de cada pieza con color;
  · mismo veredicto de la validación, con la misma cantidad de problemas;
  · volumen de cada pieza, Δ ≤ 0,2 %;
  · mismos colores en el 3MF (los hex del informe) y cada área, Δ ≤ 1 punto porcentual.
Los tiempos (segundos) y la cantidad de triángulos reducidos no se comparan: dependen de la plataforma.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

VOL_TOL = 2e-3
AREA_TOL_PCT = 1.0


def _walk(root: str) -> list:
    out = []
    for r, _d, fs in os.walk(root):
        for fn in fs:
            out.append(os.path.relpath(os.path.join(r, fn), root).replace(os.sep, "/"))
    return sorted(out)


def preparar(cat: str, receta: str, out: str) -> None:
    from afm import cli

    os.makedirs(out, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        info = cli.run_armar(receta, t, None, cat, progress=lambda *_: None, bambu={"max_colors": 8, "min_area_pct": 0.5})
        archivos = _walk(t)
    json.dump({"informe": json.loads(json.dumps(info, default=float)), "archivos": archivos}, open(os.path.join(out, "nativo.json"), "w"))
    v = info["validacion"]
    print(f"nativo: ok={v['ok']}, {len(v['problems'])} problemas, {len(archivos)} archivos")


def _resumen(d: dict) -> dict:
    info = d["informe"]
    v = info["validacion"]
    bambu = ((info.get("archivos") or {}).get("color") or {}).get("bambu") or (info.get("color") or {}).get("bambu") or {}
    return {
        "ok": v["ok"], "problemas": len(v["problems"]),
        "volumenes": {k: x["volumen"] for k, x in v["pieces"].items()},
        "archivos": sorted(d["archivos"]),
        "colores": {c["hex"]: c["area_pct"] for c in bambu.get("colores", [])},
    }


def comparar(out: str) -> int:
    n = _resumen(json.load(open(os.path.join(out, "nativo.json"))))
    w = _resumen(json.load(open(os.path.join(out, "wasm.json"))))
    bad = []
    if n["archivos"] != w["archivos"]:
        bad.append(f"archivos distintos: solo nativo {sorted(set(n['archivos']) - set(w['archivos']))[:5]}, solo Pyodide {sorted(set(w['archivos']) - set(n['archivos']))[:5]}")
    if not any(a.endswith(".3mf") for a in w["archivos"]):
        bad.append("falta el 3MF de Bambu en la salida de Pyodide")
    if (n["ok"], n["problemas"]) != (w["ok"], w["problemas"]):
        bad.append(f"veredicto distinto: nativo ok={n['ok']} ({n['problemas']} problemas), Pyodide ok={w['ok']} ({w['problemas']})")
    for k, a in n["volumenes"].items():
        b = w["volumenes"].get(k)
        if b is None or abs(a - b) / a > VOL_TOL:
            bad.append(f"volumen de {k}: nativo {a:.2f}, Pyodide {b}")
    if set(n["colores"]) != set(w["colores"]):
        bad.append(f"colores del 3MF distintos: solo nativo {sorted(set(n['colores']) - set(w['colores']))}, solo Pyodide {sorted(set(w['colores']) - set(n['colores']))}")
    for hx, a in n["colores"].items():
        if hx in w["colores"] and abs(a - w["colores"][hx]) > AREA_TOL_PCT:
            bad.append(f"área de {hx}: nativo {a} %, Pyodide {w['colores'][hx]} %")
    dv = max((abs(a - w["volumenes"].get(k, 0)) / a for k, a in n["volumenes"].items()), default=0)
    da = max((abs(a - w["colores"].get(hx, 0)) for hx, a in n["colores"].items()), default=0)
    print(f"{'✗' if bad else '✓'} {len(w['archivos'])} archivos, {len(w['colores'])} colores en el 3MF; Δ volumen máx. {dv * 100:.3f} %, Δ área de color máx. {da:.2f} puntos")
    for b in bad:
        print("   ", b)
    return 1 if bad else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "preparar" and len(sys.argv) == 5:
        preparar(*sys.argv[2:5])
    elif cmd == "comparar" and len(sys.argv) == 3:
        sys.exit(comparar(sys.argv[2]))
    else:
        print(__doc__); sys.exit(2)
