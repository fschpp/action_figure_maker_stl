"""GUI: la figura generada, en la vista de pose (sentada, «sin soportes», corte con la cama), conserva el color de la textura.

Antes la vista de pose pintaba cada pieza de un color liso y la figura perdía la textura justo al configurar el corte plano.
"""
import numpy as np
import pytest

from afm.gui.controller import Controller, Mode
from afm.testfigure import make_doll
from color_helpers import write_doll_fbx
from tests.test_gui_phases35 import FakeScene, fill_limbs


class TexScene(FakeScene):
    """`FakeScene` que además anota las mallas con textura y los velos translúcidos."""

    def __init__(self):
        super().__init__()
        self.tex = {}
        self.ghosts = set()

    def set_mesh(self, name, mesh, color=None, clip_x=-1e9, clip_plane=None, ghost=False):
        super().set_mesh(name, mesh, color, clip_x, clip_plane, ghost)
        if ghost:
            self.ghosts.add(name)
        self.tex.pop(name, None)

    def set_textured_mesh(self, name, mesh, corner_uv, image, color=None, clip_x=-1e9, clip_plane=None, ghost=False, key=None):
        self.items[name] = ("mesh", mesh, clip_x, clip_plane)
        self.tex[name] = (np.asarray(corner_uv), np.asarray(image))

    def clear(self):
        super().clear()
        self.tex.clear()
        self.ghosts.clear()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("pose_tex")
    stl = str(d / "muneco.stl")
    make_doll().export(stl)
    c = Controller()
    c.open_stl(stl)
    fill_limbs(c)
    assert c.set_color(write_doll_fbx(d / "muneco.fbx"), texel_mm=0.3)
    out = c.generate()
    assert out is not None and out.validation["ok"], out and out.validation["problems"]
    return c


@pytest.fixture()
def c(built):
    built.show_texture = False
    yield built
    built.cancel(quiet=True)
    built.set_pose_view(False)
    built.pose_color, built.pose_tex_launcher, built._pose_tex_req, built.busy = True, None, None, False
    built.show_texture = False
    built.show_overhangs = False
    built.session.project.params.flat_depth = 1.0


def _pose_scene(c):
    sc = TexScene()
    c.sync(sc)
    return sc


def test_pose_without_texture_stays_flat(c):
    c.set_pose_view(True)
    sc = _pose_scene(c)
    assert sc.tex == {} and any(k.startswith("pose:") for k in sc.items)


def test_pose_keeps_the_texture_colors(c):
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    sc = _pose_scene(c)
    assert {"pose:torso", "pose:brazo_izq", "pose:pierna_izq"} <= set(sc.tex)
    uv, img = sc.tex["pose:pierna_izq"]
    assert uv.ndim == 3 and uv.shape[1:] == (3, 2) and img.ndim == 3 and img.shape[2] == 3
    assert len(np.unique(img.reshape(-1, 3), axis=0)) > 1                       # la pierna del muñeco lleva más de un color
    assert len(sc.tex["pose:torso"][1]) > 0 and len(sc.items["pose:torso"][1].faces) == len(uv_faces(sc, "pose:torso"))


def uv_faces(sc, name):
    return sc.tex[name][0]


def test_flat_plane_keeps_the_texture_and_moving_the_plane_does_not_rebake(c, monkeypatch):
    assert c.set_show_texture(True)
    c.start_flat_plane()
    assert c.mode == Mode.FLAT_PLANE
    sc = _pose_scene(c)
    assert "plano_sin_soportes" in sc.items and "pose:pierna_izq" in sc.tex      # el plano va encima de la figura con color
    calls = []
    real = c.session.pose_texture_parts
    monkeypatch.setattr(c.session, "pose_texture_parts", lambda *a, **k: calls.append(1) or real(*a, **k))
    c.nudge_flat(+1)
    c.nudge_flat(+1, big=True)
    sc2 = _pose_scene(c)
    assert not calls and "pose:pierna_izq" in sc2.tex                           # solo cambió la altura del plano


def test_texture_off_in_the_toolbar_drops_back_to_flat_colors(c):
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    assert _pose_scene(c).tex
    assert c.set_show_texture(False)
    assert _pose_scene(c).tex == {}


def test_interference_is_a_red_veil_over_the_texture(c, monkeypatch):
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    monkeypatch.setattr(c, "pose_check", lambda angle=None: {"angle": c._pose_angle(), "limit": 90.0, "torso": {"brazo_izq": 12.0},
                                                             "pairs": {}, "ok": False})
    c.pose_report = None
    sc = _pose_scene(c)
    assert "pose:brazo_izq" in sc.tex and "pose:brazo_izq:choque" in sc.ghosts
    assert "pose:pierna_izq:choque" not in sc.ghosts


def test_overhangs_view_uses_flat_colors(c):
    assert c.set_show_texture(True)
    c.show_overhangs = True
    c.set_pose_view(True)
    assert _pose_scene(c).tex == {}


def test_a_missing_fbx_does_not_break_the_pose(c, tmp_path):
    spec = c.session.project.color
    old = spec.source_path
    spec.source_path = str(tmp_path / "no_esta.fbx")
    c.session._pose_cz = None
    c._pose_tex = None
    c.show_texture = True                                                       # como si la textura viniera encendida
    try:
        c.set_pose_view(True)
        sc = _pose_scene(c)
        assert sc.tex == {} and any(k.startswith("pose:") for k in sc.items)
        assert "no_esta.fbx" in c.message
    finally:
        spec.source_path = old
        c.session._pose_cz = None
        c._pose_tex = None


def test_the_tilde_off_keeps_flat_colors_and_computes_nothing(c, monkeypatch):
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    c.set_pose_color(False)
    calls = []
    real = c.session.pose_texture_parts
    monkeypatch.setattr(c.session, "pose_texture_parts", lambda *a, **k: calls.append(1) or real(*a, **k))
    sc = _pose_scene(c)
    assert sc.tex == {} and any(k.startswith("pose:") for k in sc.items) and not calls
    c.set_pose_color(True)
    assert "pose:torso" in _pose_scene(c).tex and calls


def test_with_a_window_the_bake_runs_as_a_task_with_progress(c):
    """La ventana pone `pose_tex_launcher`: el visor pide el coloreado, lo corre un hilo con pasos por pieza y al terminar se ve la textura."""
    asked = []
    c.pose_tex_launcher = lambda: asked.append(1)
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    c._pose_tex = None
    sc = _pose_scene(c)
    assert asked and sc.tex == {} and any(k.startswith("pose:") for k in sc.items)        # mientras tanto, lisas
    key, job = c.begin_pose_texture()
    assert c.busy and c.begin_pose_texture() is None                                       # un solo pedido a la vez
    names = {st.key for st in c.progress_stages}
    assert {"Coloreando «torso»", "Coloreando «pierna_izq»"} <= names
    seen = []
    result = job(seen.append)
    assert {t.rstrip("…") for t in seen} == names
    c.finish_pose_texture(key, result, None)
    assert not c.busy
    asked.clear()
    sc2 = _pose_scene(c)
    assert {"pose:torso", "pose:brazo_izq", "pose:pierna_izq"} <= set(sc2.tex) and not asked


def test_a_cancelled_bake_leaves_flat_colors_and_is_not_retried(c):
    from afm.progress import TaskCancelled

    asked = []
    c.pose_tex_launcher = lambda: asked.append(1)
    assert c.set_show_texture(True)
    c.set_pose_view(True)
    c._pose_tex = None
    _pose_scene(c)
    key, _job = c.begin_pose_texture()
    c.finish_pose_texture(key, None, TaskCancelled())
    asked.clear()
    assert _pose_scene(c).tex == {} and not asked and not c.busy                        # no vuelve a pedirlo en cada repintado
    c.set_pose_color(False)
    c.set_pose_color(True)                                                              # el tilde lo repite
    _pose_scene(c)
    assert asked
