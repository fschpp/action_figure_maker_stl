"""Muñeco de prueba con giro libre (`swivel`) en el muslo y bisagra en la rodilla de la misma pierna
(docs/PLAN_plugins_articulacion.md §4.1 y §5, Fase 3; `docs/GUIA_tipos_de_articulacion.md`).

No necesita ningún STL: arma el muñeco de `afm.testfigure`. Es el caso de `tests/test_joint_swivel_chain.py`
con todo lo que el cliente ve: el tipo va en `JointSpec.type`, sus medidas (mm absolutos) en `type_params`, y la
pierna sale en tres piezas del torso a la punta (`muslo_alto`, `muslo_bajo`, `pantorrilla`).

Uso:  python examples/muneco_giro.py out/muneco_giro
"""
import dataclasses
import os
import sys

from afm.cli import run
from afm.joints import JointSpec
from afm.planes import Plane
from afm.project import demo_project
from afm.testfigure import make_doll


def make_project():
    proj = demo_project()
    twist = JointSpec(name="giro_muslo", limb="pierna", kind="muslo", type="swivel",
                      plane=Plane.from_normal((0, 0, 26.0), (0, 0, 1), "giro"), axis_center=(9.0, 0.0, 26.0),
                      prox_name="muslo_alto", dist_name="muslo_bajo",
                      type_params={"shaft_d": 3.5})                       # vástago de Ø3,5 (por defecto, el del tipo)
    knee = JointSpec(name="rodilla", limb="pierna", kind="knee", plane=Plane.from_normal((0, 0, 14.0), (0, 0, 1), "art"),
                     axis_center=(9.0, 0.0, 17.4), prox_name="muslo_bajo", dist_name="pantorrilla")
    return dataclasses.replace(proj, params=dataclasses.replace(proj.params, decimate=0), joints=[twist, knee])


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    stl = os.path.join(out, "muneco.stl")
    make_doll().export(stl)
    info = run(stl, make_project(), out, "muneco_giro")
    v = info["validacion"]
    print("OK" if v["ok"] else "PROBLEMAS", v["problems"])
    print("avisos", v["avisos"])
    for n, rec in v["articulaciones"].items():
        print(n, {k: rec[k] for k in ("holgura_mm", "recorrido_mm3") if k in rec})
