"""Reparar sin pymeshfix (Pyodide no lo tiene): la malla con agujeros y aristas de 3 caras se cierra en Python, sin caer en la
voxelización, que deformaba la cabeza de Sucre (base de la cabeza al 0 % contra el cuello, 25 % más de volumen)."""
import os

import numpy as np
import pytest
import trimesh

from afm import meshio

ROOT = os.path.dirname(os.path.dirname(__file__))


def _sphere_with_defects(cap_z: float = 0.93, side_x: float = 0.97, extra_face: bool = True):
    sph = trimesh.creation.icosphere(subdivisions=4, radius=10.0)
    c = sph.triangles_center / 10.0
    keep = ~((c[:, 2] > cap_z) | (c[:, 0] > side_x))                       # dos agujeros de distinto tamaño
    faces = sph.faces[keep]
    verts = sph.vertices
    if extra_face:                                                          # una lámina que cuelga de una arista sana: arista de 3 caras
        a, b = faces[0][0], faces[0][1]
        verts = np.vstack([verts, verts[a] * 1.15 + 0.3])
        faces = np.vstack([faces, [[a, b, len(verts) - 1]]])
    return trimesh.Trimesh(verts, faces, process=False), sph.volume


@pytest.fixture
def sin_meshfix(monkeypatch):
    monkeypatch.setattr(meshio, "_meshfix", lambda m: None)


def test_pyfix_closes_holes_and_triple_edges_keeping_volume():
    mesh, vol = _sphere_with_defects()
    assert not mesh.is_watertight
    _, cnt = np.unique(mesh.edges_sorted, axis=0, return_counts=True)
    assert (cnt > 2).any() and (cnt == 1).any()                             # los dos defectos están
    fixed = meshio._pyfix(mesh)
    assert fixed is not None
    assert fixed.is_watertight and fixed.is_winding_consistent
    assert abs(fixed.volume - vol) / vol < 0.02
    assert meshio.S.to_manifold(fixed).status() == meshio.S.m3.Error.NoError


def test_repair_without_meshfix_does_not_voxelize(sin_meshfix):
    mesh, vol = _sphere_with_defects()
    rep = meshio.LoadReport()
    out = meshio.repair(mesh, rep)
    assert rep.repaired and not rep.remeshed
    assert out.is_watertight and abs(out.volume - vol) / vol < 0.02
    assert len(out.faces) < 3 * len(mesh.faces)                             # la voxelización multiplicaba los triángulos
    assert any("sin pymeshfix" in w for w in rep.warnings)


def test_loops_longer_than_the_limit_are_left_to_voxelization():
    mesh, _ = _sphere_with_defects(cap_z=0.2, extra_face=False)             # casquete enorme: borde de decenas de aristas
    assert meshio._fill_loops_min_area(mesh) is not None
    assert meshio._fill_loops_min_area(mesh, max_loop=10) is None


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "examples", "belgrano_lq_rsized.stl")), reason="falta el STL de ejemplo")
def test_belgrano_rsized_repairs_in_python_when_meshfix_is_missing(sin_meshfix):
    mesh, rep = meshio.load_figure(os.path.join(ROOT, "examples", "belgrano_lq_rsized.stl"), 100.0, None)
    assert rep.repaired and not rep.remeshed
    assert mesh.is_watertight and 9000 < len(mesh.faces) < 11000
