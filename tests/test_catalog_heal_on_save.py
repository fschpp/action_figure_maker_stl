"""Guardar una versión nueva de una pieza que ya está en el catálogo con una arista de 4 caras: se cura en vez de fallar."""
import numpy as np
import trimesh

from afm import parts as P
from afm.catalog import Catalog


def _box_with_flat_fragment() -> trimesh.Trimesh:
    """Una caja más un fragmento sin volumen (dos caras opuestas) apoyado en una de sus aristas, que queda con 4 caras."""
    box = trimesh.creation.box((10, 10, 10))
    a, b = box.edges_sorted[0]
    tip = len(box.vertices)
    vertices = np.vstack([box.vertices, box.vertices[[a, b]].mean(axis=0) * 2.0])
    faces = np.vstack([box.faces, [[a, b, tip], [b, a, tip]]])
    return trimesh.Trimesh(vertices, faces, process=False)


def test_non_watertight_stored_mesh_is_healed(tmp_path):
    broken = _box_with_flat_fragment()
    assert not P.as_read_from_stl(broken).is_watertight
    warnings: list = []
    healed = Catalog._closed_mesh("pieza", broken, warnings)
    assert P.as_read_from_stl(healed).is_watertight
    assert abs(float(healed.volume) - 1000.0) < 0.1
    assert warnings and "pieza" in warnings[0]


def test_good_mesh_is_left_untouched():
    box, warnings = trimesh.creation.box((10, 10, 10)), []
    assert Catalog._closed_mesh("pieza", box, warnings) is box and not warnings
