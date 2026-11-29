"""Güemes de 13 cm con giro libre (`swivel`) en el bíceps (plan de plugins, Fase 3).

Para agregar un codo detrás del giro (cadena de dos articulaciones, tres piezas) hay que dar `pin_center` en el hombro: el orden de la
cadena se mide desde el centro del pasador hacia el centro del miembro. Sin `pin_center` ni `auto`, la cara de contacto queda a media
altura y dos planos horizontales empatan (error «en el mismo lugar»). Con el brazo de Güemes (fino, ~7 mm) la cadena arma y se ordena
bien, pero la bisagra del codo no tiene pared para imprimirse (0,55 mm < 0,8 mm): por eso el ejemplo lleva solo el giro. Las siluetas de `guemes.py` están en mm de una figura de 100 mm: aquí se escalan por
K = 129/100, como en `guemes_clic.py`; las medidas de las articulaciones son mm absolutos.

Uso:  python examples/guemes_giro.py examples/guemes_segmentado_lq_fixed_resized.stl out/guemes_giro
"""
import dataclasses
import os
import sys

import numpy as np

from afm.cli import run
from afm.joints import JointSpec
from afm.limbs import LimbSpec
from afm.params import Params
from afm.planes import Plane
from afm.project import Project

K = 1.29
fp = Plane.from_normal((0, 0, 0), (0, 1, 0), "corte al medio")
arm = LimbSpec("brazo", "arm", fp, K * np.array([[12, 0, 44], [32, 0, 44], [32, 0, 95], [12, 0, 95]], float), K * 40.0,
               pin_center=(K * 22.0, 0.0, K * 88.0))                                # el hombro: de acá se ordena la cadena
leg = LimbSpec("pierna", "leg", fp,
               K * np.array([[0, 0, -1], [18, 0, -1], [18, 0, 58], [7, 0, 58], [7, 0, 47], [0, 0, 47]], float), K * 40.0,
               cut_offset=K * 7.0)
biceps = JointSpec(name="giro_biceps", limb="brazo", kind="biceps", type="swivel",
                   plane=Plane.from_normal((0, 0, K * 80.0), (0, 0, 1), "giro"), axis_center=(K * 22.0, 0.0, K * 80.0),
                   prox_name="biceps_alto", dist_name="biceps_bajo",
                   type_params={"shaft_d": 2.2, "shaft_len": 2.6, "head_d": 3.6, "head_h": 1.0})   # el brazo de Güemes es fino
proj = Project(params=Params.reference_figure(), symmetry=Plane.from_normal((0, 0, 0), (1, 0, 0), "simetría"), crown_z=100.0,
               front="-Y", limbs=[arm, leg], joints=[biceps])

if __name__ == "__main__":
    stl, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    info = run(stl, proj, out, "guemes_giro", orient=True)
    v = info["validacion"]
    print("OK" if v["ok"] else "PROBLEMAS", v["problems"])
    print("avisos", v["avisos"])
    print({k: {x: r[x] for x in ("recorrido_mm3", "pared_mm", "holgura_mm") if x in r} for k, r in v.get("articulaciones", {}).items()})
