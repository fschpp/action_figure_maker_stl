"""S.compact: la misma pieza con muchos menos triángulos (suelda vértices duplicados, reconstruye y simplifica)."""
import numpy as np
import trimesh

from afm import solids as S


def _subdivided_box(size=0.5):
    box = trimesh.creation.box(extents=(20.0, 12.0, 8.0))
    v, f = trimesh.remesh.subdivide_to_size(box.vertices, box.faces, max_edge=size)
    return trimesh.Trimesh(v, f, process=False)


def test_compact_collapses_coplanar_triangles_keeping_shape():
    mf = S.to_manifold(_subdivided_box())
    n0 = mf.num_tri()
    assert n0 > 5000                                                    # una caja con las caras llenas de triángulos
    out = S.compact(mf, min_tris=1000)
    assert out.num_tri() < n0 / 20
    assert abs(out.volume() - mf.volume()) <= 2e-3 * mf.volume()
    assert np.allclose(out.bounding_box(), mf.bounding_box(), atol=1e-3)
    assert out.status() == S.m3.Error.NoError


def test_compact_leaves_small_pieces_alone():
    mf = S.Manifold.cube((5, 5, 5), center=True)
    assert S.compact(mf) is mf                                          # por debajo de min_tris
    dense = S.to_manifold(_subdivided_box())
    assert S.compact(dense, min_tris=10_000_000) is dense


def test_compact_does_not_collapse_real_curvature():
    sph = S.to_manifold(trimesh.creation.icosphere(subdivisions=5, radius=10.0))      # 20 480 triángulos, todos necesarios
    out = S.compact(sph, min_tris=1000)
    assert abs(out.volume() - sph.volume()) <= 2e-3 * sph.volume()
    assert out.num_tri() > 0.5 * sph.num_tri()                                         # la curvatura se conserva


def test_rebuild_keeps_every_vertex_where_it_was():
    """La reconstrucción no mueve ni une vértices (con `trimesh.merge_vertices` el torso de Belgrano ganaba 0,024 mm³ y su holgura
    con el brazo bajaba de 0,4772 a 0,4481 mm: figura dorada `belgrano`, AFM_GOLDEN_FULL=1)."""
    mf = S.to_manifold(_subdivided_box()) - S.Manifold.cylinder(30.0, 3.0, 3.0, 24, True)
    before = {tuple(v) for v in np.round(np.asarray(mf.to_mesh().vert_properties)[:, :3].astype(float), 6)}
    out = S._rebuild_exact(mf)
    after = {tuple(v) for v in np.round(np.asarray(out.to_mesh().vert_properties)[:, :3].astype(float), 6)}
    assert after <= before                                      # ningún vértice nuevo ni desplazado
    assert out.num_tri() <= mf.num_tri() and abs(out.volume() - mf.volume()) < 1e-3


def test_compact_keeps_the_clearance_to_a_neighbour():
    probe = S.Manifold.cube((6, 6, 6), center=True).translate((20.5, 0, 0))                 # a 0,5 mm de la cara x = 10 de la caja
    mf = S.to_manifold(_subdivided_box()) - S.Manifold.cylinder(30.0, 3.0, 3.0, 24, True)
    out = S.compact(mf, min_tris=1000)
    assert out.num_tri() < mf.num_tri() / 5
    assert abs(out.min_gap(probe, 3.0) - mf.min_gap(probe, 3.0)) < 1e-4


def test_compact_keeps_the_original_if_the_component_count_changes(monkeypatch):
    """Egon: el torso tiene una punta de 0,1 mm³ unida por un solo vértice; al reconstruir quedaba suelta («2 componentes»)."""
    mf = S.to_manifold(_subdivided_box())
    real = S._rebuild_exact
    speck = S.Manifold.cube((0.1, 0.1, 0.1)).translate((40, 0, 0))
    monkeypatch.setattr(S, "_rebuild_exact", lambda m: real(m) + speck)       # la reconstrucción «separa» una pieza minúscula
    assert S.compact(mf, min_tris=1000) is mf
    monkeypatch.setattr(S, "_rebuild_exact", real)
    assert S.compact(mf, min_tris=1000) is not mf                              # sin eso, sí compacta
