"""¿Exportar dos veces el mismo resultado da el mismo STL? Si cambia, ¿cambia la forma o solo el orden de los datos?"""
import hashlib
import os
import sys
import tempfile

import numpy as np

from afm import pipeline as P, solids as S
from color_helpers import doll_params, doll_pieces


def h(*arrays):
    d = hashlib.sha256()
    for a in arrays:
        d.update(np.ascontiguousarray(a).tobytes())
    return d.hexdigest()[:12]


def sin_orden(tri, decimales=4):
    """Huella de la nube de triángulos, sin importar el orden de la lista ni el vértice por el que empieza cada uno."""
    filas = []
    for t in np.round(np.asarray(tri, float), decimales) + 0.0:
        v = [tuple(x) for x in t]
        filas.append(min(tuple(v[i:] + v[:i]) for i in range(3)))
    return hashlib.sha256(repr(sorted(filas)).encode()).hexdigest()[:12]


def malla(mf):
    m = mf.to_mesh()
    return np.asarray(m.vert_properties), np.asarray(m.tri_verts)


params = doll_params()
res = doll_pieces(params)
print("plataforma", sys.platform, "| núcleos", os.cpu_count())
for i in range(8):
    mf = res.pieces["torso"]
    v, f = malla(mf)
    sv, sf = malla(mf.simplify(1e-3))
    tm = S.to_printable_trimesh(mf)
    d = tempfile.mkdtemp()
    P.export(res, d, "muneco", orient=False, params=params)
    stl = open(os.path.join(d, "piezas", "muneco_torso.stl"), "rb").read()
    print(f"vuelta {i}: pieza {h(v, f)} | simplify {h(sv, sf)} ({len(sf)} tri, forma {sin_orden(sv[:, :3][sf])}) | "
          f"imprimible {h(tm.vertices, tm.faces)} ({len(tm.faces)} tri, forma {sin_orden(tm.triangles)}, "
          f"forma 0,01 {sin_orden(tm.triangles, 2)}, vol {tm.volume:.6f}, área {tm.area:.6f}) | stl {hashlib.sha256(stl).hexdigest()[:16]}")
print("--- construcciones nuevas")
for i in range(3):
    r = doll_pieces(params)
    v, f = malla(r.pieces["torso"])
    tm = S.to_printable_trimesh(r.pieces["torso"])
    print(f"construcción {i}: pieza {h(v, f)} ({len(f)} tri, forma {sin_orden(v[:, :3][f])}) | vol {tm.volume:.6f}")
