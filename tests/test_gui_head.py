"""GUI (sin GTK): plano del cuello, entrada en la lista de planos, generación solo con cabeza."""
import dataclasses

import numpy as np
import pytest

from afm.gui.controller import Controller, Mode
from afm.gui.picking import PickResult
from afm.testfigure import make_doll

NECK = [(-5, -5, 80.0), (5, -5, 80.0), (0, 5, 80.0)]


@pytest.fixture()
def ctrl(tmp_path):
    m = make_doll()
    path = str(tmp_path / "muneco.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    c.auto_symmetry()
    return c


def feed(c, pts):
    it = iter(pts)
    c.picker.pick_pixel = lambda *a, **k: PickResult(*(np.asarray(p, float) for p in (next(it),) * 2), 0,
                                                     np.array([0.0, 1.0, 0.0]), True)
    for _ in pts:
        c.click(10, 10, 100, 100)


def test_neck_plane_needs_symmetry(tmp_path):
    m = make_doll()
    path = str(tmp_path / "m.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    c.start_neck_plane()
    assert c.mode == Mode.VIEW and "simetría" in c.message


def test_three_clicks_define_the_head(ctrl):
    ctrl.start_neck_plane()
    assert ctrl.mode == Mode.NECK_PLANE
    feed(ctrl, NECK)
    assert ctrl.mode == Mode.VIEW and ctrl.session.project.head is not None
    ent = {e.id: e for e in ctrl.plane_entries()}
    assert ent["cabeza"].kind == "head"
    assert "cabeza" in ctrl.trim_targets()
    assert ctrl.problems() == []                       # solo la cabeza alcanza para generar


def test_vertical_neck_plane_is_rejected(ctrl):
    ctrl.start_neck_plane()
    feed(ctrl, [(0, 0, 70.0), (0, 10, 70.0), (0, 0, 80.0)])
    assert ctrl.session.project.head is None and "No sirve" in ctrl.message


def test_remove_head_plane_and_symmetry(ctrl):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    ctrl.remove_plane("cabeza")
    assert ctrl.session.project.head is None and not any(e.id == "cabeza" for e in ctrl.plane_entries())
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    ctrl.remove_plane("simetria")
    assert ctrl.session.project.head is None           # depende de la simetría, igual que los miembros


def test_generate_head_only_and_pose_ignores_head(ctrl):
    sess = ctrl.session
    sess.project.params = dataclasses.replace(sess.project.params, decimate=0,
                                              neck_pin=dataclasses.replace(sess.project.params.neck_pin,
                                                                           shaft_d=3.2, head_d=5.2))
    sess.set_head(sess.plane_from_points(NECK, "cabeza"))
    out = sess.build()
    assert set(out.result.pieces) == {"torso", "cabeza"} and out.validation["ok"], out.validation["problems"]
    ctrl.session.outcome = out
    assert ctrl.pose_limit() is None                   # la cabeza no cuenta como cadera
    assert ctrl._posed_pieces(90.0) == {}              # ni entra en la pose sentada
    # …pero la vista de la figura generada sí la dibuja (quieta, con el torso): no se pierde la cabeza
    class _Scene:
        def __init__(self):
            self.items = {}

        def __getattr__(self, name):                   # el resto de la API del visor no importa acá
            return lambda *a, **k: None

        def set_mesh(self, name, mesh, color=None, **k):
            self.items[name] = mesh

        def clear(self):
            self.items.clear()

    ctrl.set_pose_view(True)
    sc = _Scene()
    ctrl._sync_pose(sc)
    assert {"pose:torso", "pose:cabeza"} <= set(sc.items)
    ctrl.set_pose_view(False)


def test_front_change_clears_head(ctrl):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    ctrl.session.set_front("-Y")
    assert ctrl.session.project.head is None


# ------------------------------------------------------------ cabeza de reemplazo
@pytest.fixture()
def new_head(tmp_path):
    import trimesh
    from afm import solids as S
    ball = S.Manifold.sphere(15, 64)
    flat = S.intersection(ball, S.Manifold.cube((100, 100, 100), center=True).translate((0, 0, 40)))   # base plana z = -10
    path = str(tmp_path / "otra_cabeza.stl")
    S.to_trimesh(flat).export(path)
    return path


def _small_pin(ctrl):
    sess = ctrl.session
    sess.project.params = dataclasses.replace(sess.project.params, decimate=0,
                                              neck_pin=dataclasses.replace(sess.project.params.neck_pin,
                                                                           shaft_d=3.2, head_d=5.2))


def test_replacement_needs_the_neck_plane(ctrl, new_head):
    assert ctrl.set_head_replacement(new_head) is False
    assert "plano del cuello" in ctrl.message and ctrl.session.project.head is None


def test_replacement_is_loaded_and_reported(ctrl, new_head):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(new_head) is True
    h = ctrl.session.project.head
    assert h.replacement_path == new_head and "escala ×" in ctrl.message and "base coincide" in ctrl.message
    assert ctrl.session.outcome is None
    # cambiar el plano del cuello conserva la cabeza elegida
    ctrl.session.set_head(ctrl.session.plane_from_points([(-5, -5, 79.0), (5, -5, 79.0), (0, 5, 79.0)], "cabeza"))
    assert ctrl.session.project.head.replacement_path == new_head


def test_bad_replacement_changes_nothing(ctrl, tmp_path):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(str(tmp_path / "no_existe.stl")) is False
    assert "No se pudo usar esa cabeza" in ctrl.message and ctrl.session.project.head.replacement_path is None
    bad = tmp_path / "vacio.stl"
    bad.write_text("solid x\nendsolid x\n")
    assert ctrl.set_head_replacement(str(bad)) is False and ctrl.session.project.head.replacement_path is None


def test_generate_with_replacement_then_back_to_original(ctrl, new_head):
    _small_pin(ctrl)
    sess = ctrl.session
    sess.set_head(sess.plane_from_points(NECK, "cabeza"))
    top0 = sess.build().result.pieces["cabeza"].bounding_box()[5]
    assert ctrl.set_head_replacement(new_head)
    out = sess.build()
    assert out.validation["ok"], out.validation["problems"]
    assert out.result.pieces["cabeza"].bounding_box()[5] < top0 - 3          # otra cabeza, más baja
    ctrl.clear_head_replacement()
    assert sess.project.head.replacement_path is None and "original" in ctrl.message
    assert sess.outcome is None


def test_cli_build_with_replacement_exports_the_toy(tmp_path, new_head):
    import os

    import trimesh

    from afm import cli
    from afm.project import demo_project
    stl, proj, out = str(tmp_path / "m.stl"), str(tmp_path / "m.proyecto"), str(tmp_path / "out")
    make_doll().export(stl)
    demo_project().save(proj)
    assert cli.main(["build", stl, proj, "--cabeza", new_head, "--out", out, "--name", "toy"]) == 0
    head = trimesh.load(os.path.join(out, "piezas", "toy_cabeza.stl"))
    asm = trimesh.load(os.path.join(out, "toy_ensamblada.stl"))
    assert head.is_watertight and head.bounds[1][2] < 97.0                    # la original llegaba a 100 mm
    assert asm.bounds[1][2] == pytest.approx(head.bounds[1][2], abs=1e-3)
    saved = open(os.path.join(out, "toy.proyecto")).read()
    assert "otra_cabeza.stl" in saved                                         # el proyecto guardado recuerda la cabeza


# ------------------------------------------------- orientación X/Y, escala y corte de la base de la cabeza importada
def test_adjust_needs_a_loaded_replacement(ctrl):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_adjust(scale=1.2) is False
    assert "Primero cargá una cabeza de reemplazo" in ctrl.message


def test_adjust_scale_and_rotation(ctrl, new_head):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(new_head)
    base = ctrl.head_preview()[1]
    assert ctrl.set_head_adjust(scale=1.5)
    assert ctrl.session.project.head.replacement_scale == 1.5
    assert ctrl.head_preview()[1]["alto_mm"] == pytest.approx(1.5 * base["alto_mm"], rel=1e-6)   # la vista previa se recalcula
    assert ctrl.set_head_adjust(rx=15.0, ry=-10.0)
    h = ctrl.session.project.head
    assert (h.replacement_scale, h.replacement_rx, h.replacement_ry) == (1.5, 15.0, -10.0) and ctrl.session.outcome is None
    ctrl.clear_head_replacement()
    h = ctrl.session.project.head
    assert (h.replacement_scale, h.replacement_rx, h.replacement_ry, h.replacement_cut_points) == (1.0, 0.0, 0.0, None)


def test_out_of_range_scale_changes_nothing(ctrl, new_head):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(new_head)
    assert ctrl.set_head_adjust(scale=50.0) is False and "escala" in ctrl.message
    assert ctrl.session.project.head.replacement_scale == 1.0


def _on_head(ctrl, z):
    """3 puntos del mundo sobre la cabeza naranja, en un plano horizontal a la cota z."""
    return [(-3.0, 0.0, z), (3.0, 0.0, z), (0.0, 3.0, z)]


def test_cut_needs_a_replacement(ctrl):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    ctrl.start_head_cut_plane()
    assert ctrl.mode == Mode.VIEW and "Primero cargá una cabeza de reemplazo" in ctrl.message


def test_three_clicks_cut_the_replacement_base(ctrl, new_head):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(new_head)
    before = ctrl.head_preview()
    original_picker = ctrl.picker
    ctrl.start_head_cut_plane()
    assert ctrl.mode == Mode.HEAD_CUT_PLANE and ctrl.picker is not original_picker    # los clics caen sobre la cabeza naranja
    assert ctrl.picker.mesh is before[0]
    feed(ctrl, _on_head(ctrl, 85.0))
    h = ctrl.session.project.head
    assert ctrl.mode == Mode.VIEW and h.replacement_cut_points is not None
    assert ctrl.picker is not None and ctrl.picker.mesh is ctrl.session.work               # vuelve a picar la figura
    after = ctrl.head_preview()
    assert after[1]["corte_plano"] and after[1]["alto_mm"] < before[1]["alto_mm"] - 1.0   # se cortó la base
    assert after[0].bounds[0][2] == pytest.approx(80.0, abs=1e-3) and ctrl.session.outcome is None
    assert "plano de 3 puntos" in ctrl.message
    # girar la cabeza conserva el plano de corte (queda pegado a la malla)
    assert ctrl.set_head_adjust(yaw=90.0)
    assert ctrl.session.project.head.replacement_cut_points == h.replacement_cut_points
    assert ctrl.head_preview()[1]["corte_plano"]
    ctrl.clear_head_cut_plane()
    assert ctrl.session.project.head.replacement_cut_points is None and not ctrl.head_preview()[1]["corte_plano"]


def test_bad_cut_plane_changes_nothing_and_asks_again(ctrl, new_head):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    assert ctrl.set_head_replacement(new_head)
    ctrl.start_head_cut_plane()
    feed(ctrl, [(0.0, 0.0, 85.0), (0.0, 3.0, 85.0), (0.0, 0.0, 90.0)])         # plano vertical
    assert "casi vertical" in ctrl.message and ctrl.session.project.head.replacement_cut_points is None
    assert ctrl.mode == Mode.HEAD_CUT_PLANE and ctrl.pending == []
    ctrl.cancel(quiet=True)
    assert ctrl.mode == Mode.VIEW and ctrl.picker.mesh is ctrl.session.work


def test_cli_head_scale_cut_plane_and_tilt_are_saved(tmp_path, new_head):
    import json
    import os

    from afm import cli
    from afm.project import demo_project
    stl, proj, out = str(tmp_path / "m.stl"), str(tmp_path / "m.proyecto"), str(tmp_path / "out")
    make_doll().export(stl)
    demo_project().save(proj)
    assert cli.main(["build", stl, proj, "--cabeza", new_head, "--cabeza-escala", "1.1", "--cabeza-rx", "5", "--cabeza-ry", "-5",
                     "--cabeza-corte", "0", "0", "-5", "1", "0", "-5", "0", "1", "-5", "--out", out, "--name", "toy"]) == 0
    head = json.load(open(os.path.join(out, "toy.proyecto")))["head"]
    assert (head["replacement_scale"], head["replacement_rx"], head["replacement_ry"]) == (1.1, 5.0, -5.0)
    assert head["replacement_cut_points"] == [[0.0, 0.0, -5.0], [1.0, 0.0, -5.0], [0.0, 1.0, -5.0]]


# ---------------------------------------------------------------- pasador del cuello desde el costado
def _side_click(c, y, z):
    """Clic en la vista de costado (cámara en +X, ortográfica) sobre el punto (y, z) del plano de simetría."""
    c.camera.look_along((1.0, 0.0, 0.0))
    c.camera.ray = lambda *a, **k: (np.array([50.0, y, z]), np.array([-1.0, 0.0, 0.0]))
    c.click(10, 10, 100, 100)


def _head_ctrl(ctrl):
    ctrl.session.set_head(ctrl.session.plane_from_points(NECK, "cabeza"))
    ctrl.start_head_pin()
    return ctrl


def test_head_pin_needs_the_neck_plane(ctrl):
    ctrl.start_head_pin()
    assert ctrl.mode == Mode.VIEW and "cuello" in ctrl.message


def test_head_pin_mode_looks_from_the_side(ctrl):
    _head_ctrl(ctrl)
    assert ctrl.mode == Mode.HEAD_PIN
    assert abs(ctrl.camera.eye()[0]) > abs(ctrl.camera.eye()[1])        # cámara sobre el eje X
    assert ctrl.session.project.head.pin_center is None and "automática" in ctrl.message


def test_side_click_moves_pin_along_the_neck_plane(ctrl):
    _head_ctrl(ctrl)
    auto = ctrl.head_pin_prev.default_center.copy()
    _side_click(ctrl, auto[1] + 0.8, auto[2] + 30.0)         # la altura del clic no importa: va al plano
    spec = ctrl.session.project.head
    n = ctrl.head_pin_prev.plane.normal
    c = np.asarray(spec.pin_center)
    assert c[0] == 0.0 and abs((c - ctrl.head_pin_prev.plane.origin) @ n) < 1e-9
    assert abs(c[1] - (auto[1] + 0.8)) < 1e-9 and "elegida" in ctrl.message


def test_arrows_nudge_and_reset(ctrl):
    _head_ctrl(ctrl)
    auto = ctrl.head_pin_prev.default_center.copy()
    ctrl.nudge_head_pin(1, 0)
    ctrl.nudge_head_pin(0, 1, big=True)
    off = (np.asarray(ctrl.session.project.head.pin_center) - auto) @ ctrl.head_pin_prev.along
    assert abs(off - 1.1) < 1e-9                                       # 0,1 + 1,0 mm hacia adelante
    ctrl.nudge_head_pin(-1, 0)
    assert abs((np.asarray(ctrl.session.project.head.pin_center) - auto) @ ctrl.head_pin_prev.along - 1.0) < 1e-9
    ctrl.reset_head_pin()
    assert ctrl.session.project.head.pin_center is None


def test_pin_far_from_the_face_is_rejected(ctrl):
    _head_ctrl(ctrl)
    _side_click(ctrl, 500.0, 80.0)
    assert ctrl.session.project.head.pin_center is None and "No se movió" in ctrl.message


def test_edge_on_view_message(ctrl):
    _head_ctrl(ctrl)
    ctrl.camera.ray = lambda *a, **k: (np.array([0.0, 50.0, 80.0]), np.array([0.0, -1.0, 0.0]))
    ctrl.click(10, 10, 100, 100)
    assert ctrl.session.project.head.pin_center is None and "costado" in ctrl.message


def test_chosen_pin_is_used_and_survives_save(ctrl, tmp_path):
    sess = ctrl.session
    sess.project.params = dataclasses.replace(sess.project.params, decimate=0,
                                              neck_pin=dataclasses.replace(sess.project.params.neck_pin,
                                                                           shaft_d=3.2, head_d=5.2))
    _head_ctrl(ctrl)
    auto = ctrl.head_pin_prev.default_center.copy()
    ctrl.nudge_head_pin(1, 0, big=True)
    ctrl.nudge_head_pin(1, 0, big=True)                                # 2 mm hacia adelante
    want = np.asarray(sess.project.head.pin_center)
    out = sess.build()
    assert out.validation["ok"], out.validation["problems"]
    n, o = ctrl.head_pin_prev.plane.normal, ctrl.head_pin_prev.plane.origin
    from afm import solids as S
    sec = S.to_trimesh(out.result.pieces["cabeza"]).section(plane_origin=want - n * 1.0, plane_normal=n)
    pts = np.asarray(sec.vertices)                                     # a 1 mm de la cara solo corta el vástago
    assert np.allclose(pts.mean(axis=0), want - n * 1.0, atol=0.15)
    assert abs((want - auto) @ ctrl.head_pin_prev.along - 2.0) < 1e-9
    from afm.project import Project
    path = str(tmp_path / "p.proyecto")
    sess.project.save(path)
    assert np.allclose(Project.load(path).head.pin_center, want)


def test_new_neck_plane_discards_the_chosen_pin(ctrl):
    _head_ctrl(ctrl)
    ctrl.nudge_head_pin(1, 0)
    assert ctrl.session.project.head.pin_center is not None
    ctrl.session.set_head(ctrl.session.plane_from_points([(-5, -5, 81.0), (5, -5, 81.0), (0, 5, 81.0)], "cabeza"))
    assert ctrl.session.project.head.pin_center is None


def test_scene_draws_side_profile(ctrl):
    _head_ctrl(ctrl)
    class Fake:
        items = {}
        def set_lines(self, k, *a, **kw): self.items[k] = a
        def set_points(self, k, *a, **kw): self.items[k] = a
        def remove(self, k): self.items.pop(k, None)
    f = Fake()
    ctrl._sync_head_pin(f)
    assert {"pasador_cabeza:cara", "pasador_cabeza:perfil", "pasador_cabeza:centro"} <= set(f.items)
    ctrl.cancel(quiet=True)
    ctrl._sync_head_pin(f)
    assert not f.items


def test_reset_outside_the_mode_reenters_it_and_shows_the_pin(ctrl):
    _head_ctrl(ctrl)
    ctrl.nudge_head_pin(1, 0)
    ctrl.cancel()                                      # «ok»: termina el modo
    assert ctrl.mode == Mode.VIEW
    ctrl.reset_head_pin()
    assert ctrl.mode == Mode.HEAD_PIN and ctrl.session.project.head.pin_center is None
    assert "automática" in ctrl.message and "Clic" in ctrl.message
