"""`afm vehiculo analizar|armar` (etapa V1 de `docs/PLAN_vehiculos.md`)."""
from __future__ import annotations

import json
import os
import sys


def add_parsers(sub) -> None:
    v = sub.add_parser("vehiculo", help="vehículos: separar ruedas, hélices y volantes de un STL y articularlos al chasis")
    vs = v.add_subparsers(dest="veh_cmd", required=True)
    a = vs.add_parser("analizar", help="detectar las ruedas y escribir el JSON del vehículo (editable) y una vista a color")
    a.add_argument("stl")
    a.add_argument("-o", "--out", default="vehiculo.json")
    a.add_argument("--largo", type=float, default=150.0, help="largo del modelo impreso en mm (150)")
    b = vs.add_parser("armar", help="generar los STL para imprimir a partir del JSON del vehículo")
    b.add_argument("json")
    b.add_argument("-o", "--out", default="vehiculo_salida")


def run(args) -> int:
    from . import vehicle as V
    try:
        if args.veh_cmd == "analizar":
            cfg, shells = V.analyze(args.stl, args.largo)
            base = os.path.dirname(os.path.abspath(args.out))
            cfg["origen"] = os.path.relpath(os.path.abspath(args.stl), base)
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=1)
            ply = os.path.splitext(args.out)[0] + ".ply"
            if cfg["piezas"]:
                V.preview(shells, cfg, ply)
            print(f"{len(shells)} cáscaras; {len(cfg['piezas'])} ruedas detectadas -> {args.out}" + (f" y {ply}" if cfg["piezas"] else ""))
            for p in cfg["piezas"]:
                print(f"  {p['nombre']}: {len(p['cascaras'])} cáscaras, eje {p['eje']}")
            return 0
        with open(args.json, encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["origen"] = os.path.join(os.path.dirname(os.path.abspath(args.json)), cfg["origen"])
        result = V.build(cfg, progress=print)
        for path in V.export(result, args.out):
            print(path)
        for w in result["informe"]["avisos"]:
            print(f"aviso: {w}", file=sys.stderr)
        return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"vehículo: {exc}", file=sys.stderr)
        return 1
