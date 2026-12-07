"""Propuesta automática de siluetas (afm.autosil)."""
import importlib.util
import os

import numpy as np
import pytest

from afm import autosil, limbs as L, solids as S
from afm.gui.controller import Controller, Mode
from afm.gui.session import Session
from afm.limbs import LimbSpec
from afm.planes import Plane
from afm.solids import Manifold

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "examples")


def box(x0, x1, z0, z1, y=10.0):
    return Manifold.cube((x1 - x0, 2 * y, z1 - z0)).translate((x0, -y, z0))


def make_figure():
    """Tronco z 40–80 (x ±10), hombros hasta x = 18 (z 70–76), brazos x 14–18 z 40–76 separados del tronco
    bajo z = 70, piernas x 1–9 (z 0–40) con hueco en x = 0 bajo la entrepierna (z = 40)."""
    parts = [box(-10, 10, 40, 80), box(-18, 18, 70, 76), box(14, 18, 40, 76)]
    for s in (1, -1):
        parts.append(box(1, 9, 0, 40) if s > 0 else box(-9, -1, 0, 40))
    return S.to_trimesh(S.union(*parts))


@pytest.fixture(scope="module")
def fig():
    return make_figure()


def test_slice_separates_arm_and_leg_components(fig):
    s = autosil.slice_at(fig, 55.0)
    assert s.inner == pytest.approx((0.0, 10.0), abs=1e-6)
    assert len(s.outer) == 1 and s.outer[0][0] == pytest.approx(14.0, abs=1e-6)
    low = autosil.slice_at(fig, 20.0)
    assert low.inner[0] == pytest.approx(1.0, abs=1e-6) and low.outer == []


def test_propose_arm_covers_arm_not_torso(fig):
    p = autosil.propose_arm(fig)
    assert p is not None
    from shapely.geometry import Polygon
    pg = Polygon(p)
    assert pg.is_valid
    zmin, zmax = pg.bounds[1], pg.bounds[3]
    assert 38.0 < zmin < 41.0 and 76.0 < zmax < 78.0           # de la mano al tope del hombro (+1 mm de margen)
    # en la parte separada el borde cae en el hueco entre tronco (x=10) y brazo (x=14)
    from shapely.geometry import box as sbox
    band = pg.intersection(sbox(-50, 50, 50, 60))
    assert 10.0 < band.bounds[0] < 14.0
    # y el brazo entero queda adentro
    assert pg.contains(sbox(14.0, 41, 18.0, 75))


def test_propose_arm_none_when_always_fused():
    m = S.to_trimesh(S.union(box(-10, 10, 40, 80), box(-18, 18, 60, 76)))
    assert autosil.propose_arm(m) is None


def test_propose_leg_uses_crotch_and_hip_chunk(fig):
    p = autosil.propose_leg(fig)
    from shapely.geometry import Polygon, box as sbox
    pg = Polygon(p)
    assert pg.is_valid
    assert pg.bounds[3] == pytest.approx(50.0, abs=0.6)          # entrepierna (40) + 10 mm de cadera
    assert pg.contains(sbox(1.0, 1, 9.0, 39))                      # columna completa
    assert not pg.intersects(sbox(0.1, 41, 6.5, 49))               # arriba de la entrepierna solo x > 7
    assert pg.intersects(sbox(8, 41, 9, 49))
    q = autosil.propose_leg(fig, crotch_z=30.0)
    assert Polygon(q).bounds[3] == pytest.approx(40.0, abs=0.6)


def test_outline_on_plane_lateral_shoulder_plane(fig):
    """Plano lateral en la cara del hombro (normal ≈ X): el contorno se ve de costado (y–z) y cubre el brazo."""
    poly_xz = autosil.propose_arm(fig)
    lat = Plane.from_points(np.array([12.0, 0, 60]), np.array([12.0, 10, 60]), np.array([12.0, 0, 75]), "hombro")
    out = autosil.outline_on_plane(fig, poly_xz, lat)
    assert np.allclose((out - lat.origin) @ lat.normal, 0.0, atol=1e-9)       # está sobre el plano
    from shapely.geometry import Polygon
    uv = Polygon(lat.to_uv(out))
    assert uv.is_valid and uv.area > 100
    zs = out[:, 2]
    assert 38.5 < zs.min() < 41.0 and 76.0 < zs.max() < 78.0                   # de la mano al hombro
    ys = out[:, 1]
    assert ys.min() < -9.0 and ys.max() > 9.0                                  # abarca la profundidad (y ±10)


def test_outline_on_frontal_plane_matches_region(fig):
    fp = Plane.from_normal((0, 0.0, 0), (0, 1, 0))
    out = autosil.outline_on_plane(fig, autosil.propose_leg(fig), fp)
    assert np.allclose(out[:, 1], 0.0, atol=1e-9)
    assert out[:, 2].max() == pytest.approx(50.0, abs=1.0) and out[:, 0].min() < 1.0


def test_lateral_plane_limb_separates_arm_with_outward_slab(fig):
    """Flujo real: plano lateral + losa «outward» → el brazo sale sin llevarse el tronco."""
    from afm.gui.session import ARM_SLAB_MM
    lat = Plane.from_points(np.array([12.0, 0, 60]), np.array([12.0, 10, 60]), np.array([12.0, 0, 75]), "hombro")
    poly = autosil.outline_on_plane(fig, autosil.propose_arm(fig), lat)
    spec = LimbSpec("brazo", "arm", lat, poly, ARM_SLAB_MM, extrude="outward")
    arm = S.largest_component(S.intersection(S.to_manifold(fig), L.limb_prism(spec)))
    b = S.to_trimesh(arm).bounds
    assert b[0, 0] >= 11.9 and b[1, 0] <= 18.1 and b[0, 2] < 41 and b[1, 2] > 75   # solo x ≥ 12, de mano a hombro
    assert arm.volume() > 0.9 * 4 * 20 * 36                                         # brazo (4×20×36) casi entero


def _session(fig, tmp_path):
    path = str(tmp_path / "fig.stl")
    fig.export(path)
    s = Session()
    s.load(path, crown_z=80.0)
    return s


def test_session_propose_silhouette_saves_polygon(fig, tmp_path):
    s = _session(fig, tmp_path)
    fp = Plane.from_normal((0, 0, 0), (0, 1, 0), "frontal")
    s.add_limb("brazo", "arm", fp)
    poly = s.propose_silhouette("brazo")
    assert len(poly) >= 4 and np.allclose(s.limb("brazo").polygon, poly)
    s.add_limb("pierna", "leg", fp)
    assert len(s.propose_silhouette("pierna", crotch_z=40.0)) >= 4
    with pytest.raises(KeyError):
        s.propose_silhouette("nada")


def test_session_propose_fails_with_clear_message(tmp_path):
    fused = S.to_trimesh(S.union(box(-10, 10, 40, 80), box(-18, 18, 60, 76)))
    s = _session(fused, tmp_path)
    s.add_limb("brazo", "arm", Plane.from_normal((0, 0, 0), (0, 1, 0)))
    with pytest.raises(ValueError, match="tramo"):
        s.propose_silhouette("brazo")


def test_controller_propose_replaces_draft(fig, tmp_path):
    path = str(tmp_path / "fig.stl")
    fig.export(path)
    c = Controller()
    c.open_stl(path)
    c.session.add_limb("brazo", "arm", Plane.from_normal((0, 0, 0), (0, 1, 0)))
    c.propose_silhouette()                       # fuera del modo silueta: no hace nada
    assert c.draft is None
    c.start_polygon("brazo")
    c.propose_silhouette()
    assert c.mode == Mode.POLYGON and c.draft.closed and len(c.draft.pts) >= 4
    assert len(c.session.limb("brazo").polygon) == len(c.draft.pts)


def test_drag_adjusts_a_proposed_silhouette(fig, tmp_path):
    """Después de «proponer silueta» el vértice se afina arrastrándolo; al soltar se guarda."""
    path = str(tmp_path / "fig.stl")
    fig.export(path)
    c = Controller()
    c.open_stl(path)
    plane = Plane.from_normal((0, 0, 0), (0, 1, 0))
    c.session.add_limb("brazo", "arm", plane)
    c.start_polygon("brazo")
    c.propose_silhouette()
    w, h = 800, 600
    c.camera.look_along(plane.normal, target=plane.origin)
    uv0 = c.draft.pts[1].copy()
    target = uv0 + np.array([1.5, -1.0])
    x0, y0 = c.camera.project(plane.to_world(uv0), w, h)[0, :2]
    x1, y1 = c.camera.project(plane.to_world(target), w, h)[0, :2]
    assert c.begin_vertex_drag(x0, y0, w, h)
    c.drag_vertex((x0 + x1) / 2, (y0 + y1) / 2, w, h)
    c.drag_vertex(x1, y1, w, h)
    assert c.end_vertex_drag()
    assert np.allclose(c.draft.pts[1], target, atol=0.2)
    assert np.allclose(plane.to_uv(c.session.limb("brazo").polygon)[1], target, atol=0.2)


# ---- contra los polígonos hechos a mano de los personajes reales (más lento) -------------------------------

def _example(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(EX, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _xor_pct(body, a, b):
    vi = S.intersection(a, b).volume()
    return (a.volume() + b.volume() - 2 * vi) / b.volume() * 100


@pytest.mark.parametrize("name,stl,arm_x,crotch,arm_tol,leg_tol", [
    ("guemes", "guemes_segmentado_lq_fixed_resized.stl", 12.0, None, 1.0, 6.0),
    ("belgrano", "belgrano_lq_segmentado.stl", 11.0, 38.0, 1.0, 6.0),
    ("azurduy", "azurduy_lq_segmentado.stl", 9.0, 42.0, 1.0, 6.0),
])
def test_matches_hand_drawn_silhouettes(name, stl, arm_x, crotch, arm_tol, leg_tol):
    """Brazo: plano lateral en la cara del hombro + losa «outward» (como en la GUI). Pierna: plano frontal."""
    from afm.gui.session import ARM_SLAB_MM
    m = _example(name)
    s = Session(m.proj)
    s.load(os.path.join(EX, stl), m.proj.crown_z)
    sl = autosil.scan(s.work)
    body = S.to_manifold(s.work)
    arm, leg = m.proj.limbs
    lat = Plane.from_points(np.array([arm_x, 0, 60.0]), np.array([arm_x, 10, 60.0]), np.array([arm_x, 0, 75.0]))
    a_auto = LimbSpec("brazo", "arm", lat, autosil.outline_on_plane(s.work, autosil.propose_arm(s.work, sl), lat),
                      ARM_SLAB_MM, extrude="outward")
    l_auto = LimbSpec("pierna", "leg", leg.plane,
                      autosil.outline_on_plane(s.work, autosil.propose_leg(s.work, sl, crotch_z=crotch), leg.plane), 100.0)
    for auto, ref, tol in ((a_auto, arm, arm_tol), (l_auto, leg, leg_tol)):
        a = S.largest_component(S.intersection(body, L.limb_prism(auto)))
        b = S.largest_component(S.intersection(body, L.limb_prism(ref)))
        assert _xor_pct(body, a, b) < tol, (name, ref.name)


# ---- 3.ª silueta (desde arriba) propuesta automáticamente -----------------------------------------------------

def _arm_session(fig, tmp_path):
    """Brazo sobre un plano lateral (x = 12) con su silueta principal ya propuesta, como en la GUI."""
    s = _session(fig, tmp_path)
    lat = Plane.from_points(np.array([12.0, 0, 60]), np.array([12.0, 10, 60]), np.array([12.0, 0, 75]), "hombro")
    s.add_limb("brazo", "arm", lat)
    s.propose_silhouette("brazo")
    return s


def test_session_propose_cross2_is_the_top_view_of_the_limb(fig, tmp_path):
    s = _arm_session(fig, tmp_path)
    assert s.limb("brazo").cross2 is None
    poly = s.propose_silhouette("brazo", cross2=True)
    spec = s.limb("brazo")
    assert spec.cross2 is not None and spec.cross2.valid() and np.allclose(spec.cross2.polygon, poly)
    assert abs(float(spec.cross2.plane.normal[2])) > 0.999                    # plano horizontal: vista desde arriba
    lo, hi = poly.min(axis=0), poly.max(axis=0)
    wb = s.work.bounds                                                        # la figura se escala al cargarla (corona a 100 mm)
    assert lo[0] == pytest.approx(12.0 - 0.4, abs=0.1) and hi[0] == pytest.approx(wb[1, 0] + 0.4, abs=0.1)   # x desde el plano hasta la mano
    assert lo[1] == pytest.approx(wb[0, 1] - 0.4, abs=0.1) and hi[1] == pytest.approx(wb[1, 1] + 0.4, abs=0.1)   # y: todo el espesor
    assert s.limb("brazo").cross is None                                      # no toca la 2.ª silueta


def test_cross2_proposal_keeps_the_limb_it_delimits(fig, tmp_path):
    """Con la 3.ª propuesta, el miembro (figura ∩ prismas) no pierde volumen: la propuesta cubre del todo."""
    s = _arm_session(fig, tmp_path)
    spec = s.limb("brazo")
    before = S.intersection(S.to_manifold(s.work), L.limb_prism(spec)).volume()
    s.propose_silhouette("brazo", cross2=True)
    after = S.intersection(S.to_manifold(s.work), L.limb_prism(s.limb("brazo"))).volume()
    assert before > 0 and after == pytest.approx(before, rel=1e-3)


def test_cross2_proposal_without_main_outline_fails_clearly(fig, tmp_path):
    s = _session(fig, tmp_path)
    s.add_limb("brazo", "arm", Plane.from_normal((12, 0, 0), (1, 0, 0), "hombro"))
    with pytest.raises(ValueError, match="brazo"):
        s.propose_silhouette("brazo", cross2=True)
    with pytest.raises(KeyError):
        s.propose_silhouette("nada", cross2=True)


def test_controller_propose_fills_the_third_outline_draft(fig, tmp_path):
    path = str(tmp_path / "fig.stl")
    fig.export(path)
    c = Controller()
    c.open_stl(path)
    lat = Plane.from_points(np.array([12.0, 0, 60]), np.array([12.0, 10, 60]), np.array([12.0, 0, 75]), "hombro")
    c.session.add_limb("brazo", "arm", lat)
    c.session.propose_silhouette("brazo")
    c.start_polygon("brazo", cross2=True)
    assert c.mode == Mode.POLYGON and c.edit_cross2 and c.draft is not None
    c.propose_silhouette()
    assert c.draft.closed and len(c.draft.pts) >= 3
    assert c.session.limb("brazo").cross2 is not None
    assert len(c.session.limb("brazo").cross2.polygon) == len(c.draft.pts)


# ---- la cámara se fija de frente al plano también en la 1.ª silueta ---------------------------------------------

@pytest.mark.parametrize("pts", [((12, 0, 60), (12, 10, 60), (12, 0, 75)), ((12, 0, 60), (12, 0, 75), (12, 10, 60))])
def test_first_outline_camera_faces_the_plane_from_the_working_side(fig, tmp_path, pts):
    """Sin importar el orden de los 3 puntos (normal ±X), la cámara queda del lado +X mirando el plano de costado."""
    path = str(tmp_path / "fig.stl")
    fig.export(path)
    c = Controller()
    c.open_stl(path)
    c.session.add_limb("pierna", "leg", Plane.from_points(*map(np.array, map(np.asarray, pts)), "cadera"))
    c.camera.look_along((0, -1, 0))                                           # vista de frente, como al abrir la figura
    c.start_polygon("pierna")
    assert c.mode == Mode.POLYGON
    assert c.camera.yaw % 360.0 == pytest.approx(0.0, abs=1e-6) and c.camera.pitch == pytest.approx(0.0, abs=1e-6)
    assert np.allclose(c.camera.target, c.draft.plane.origin)
