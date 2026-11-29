"""Camino B del pie, etapa 6: la GUI (sin GTK) del pie estándar: extraer con 3 clics en el tobillo, guardar, pegar en otro modelo,
ajustar (giro, lado, unión), verlo en la escena, `foot_pin` en Parámetros y el armado desde la sesión."""
import os

import numpy as np
import pytest

from afm import solids as S
from afm.gui import param_diagram as PD, param_meta as PM
from afm.gui.controller import PARAM_FIELDS, Controller, Mode
from afm.gui.picking import PickResult
from afm.gui.session import Session
from afm.hand import extract_standard_hand, hand_meta, load_standard_hand, save_standard_hand
from afm.project import demo_project
from afm.testfigure import make_doll

from test_gui_phases35 import FakeScene

# plano horizontal del tobillo izquierdo (+X) del muñeco de 100 mm (pie = z 0..6, pierna z 6..34)
ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]


@pytest.fixture(scope="module")
def std_foot(tmp_path_factory):
    foot, split = extract_standard_hand(S.to_manifold(make_doll()).trim_by_plane((1, 0, 0), 0.0), ANKLE, kind="pie")
    path = str(tmp_path_factory.mktemp("pie") / "pie.stl")
    save_standard_hand(path, foot, hand_meta(split, height_mm=100.0, source="muneco"))
    return path


@pytest.fixture()
def ctrl(tmp_path):
    stl = str(tmp_path / "muneco.stl")
    make_doll().export(stl)
    c = Controller()
    c.open_stl(stl)
    c.auto_symmetry()
    assert c.session.project.symmetry is not None
    return c


def feed(c, pts):
    it = iter(pts)
    c.picker.pick_pixel = lambda *a, **k: PickResult(*(np.asarray(p, float) for p in (next(it),) * 2), 0,
                                                     np.array([0.0, 1.0, 0.0]), True)
    for _ in pts:
        c.click(10, 10, 100, 100)


# ------------------------------------------------------------------------------------------------ extraer
def test_extract_needs_symmetry(tmp_path):
    stl = str(tmp_path / "m.stl")
    make_doll().export(stl)
    c = Controller()
    c.open_stl(stl)
    c.start_foot_extract()
    assert c.mode == Mode.VIEW and "simetría" in c.message


def test_three_clicks_extract_the_foot(ctrl):
    ctrl.start_foot_extract()
    assert ctrl.mode == Mode.FOOT_EXTRACT and ctrl.hover_active()
    assert "tobillo IZQUIERDO" in ctrl.message
    feed(ctrl, ANKLE)
    assert ctrl.mode == Mode.VIEW and ctrl.foot_extract is not None
    assert "Pie izquierdo cortado" in ctrl.message and "Ø" in ctrl.message
    assert ctrl.hand_extract is None                                           # no toca el flujo de la mano
    mesh = ctrl.foot_preview()
    assert mesh is not None and mesh.bounds[1][2] <= 6.0 + 1e-6                # solo lo que está debajo del plano z = 6
    assert ctrl.blocked("foot_extract") is None


def test_extract_bad_plane_reports_and_keeps_nothing(ctrl):
    ctrl.start_foot_extract()
    feed(ctrl, [(60.0, 0.0, 6.0), (60.0, -2.0, 6.0), (60.0, 2.0, 6.0)])         # fuera de la figura
    assert ctrl.mode == Mode.VIEW and "No sirve" in ctrl.message and ctrl.foot_extract is None
    assert ctrl.blocked("foot_extract") is not None


def test_invert_discard_and_save(ctrl, tmp_path):
    ctrl.start_foot_extract()
    feed(ctrl, ANKLE)
    ctrl.invert_foot_extract()                                                 # ahora el «pie» es el lado de arriba
    assert ctrl.foot_extract["invert"] is True
    ctrl.invert_foot_extract()
    assert ctrl.foot_extract["invert"] is False
    out = str(tmp_path / "pie_estandar.stl")
    meta = ctrl.save_foot_extract(out)
    assert meta is not None and os.path.isfile(out) and os.path.isfile(out[:-4] + ".mano.json")
    assert "Pie estándar guardado" in ctrl.message
    foot, _meta = load_standard_hand(out)                                      # el pie guardado se vuelve a leer como mano estándar
    assert foot.volume() > 100
    ctrl.discard_foot_extract()
    assert ctrl.foot_extract is None and ctrl.foot_preview() is None and "descartado" in ctrl.message


def test_save_and_invert_need_an_extraction(ctrl, tmp_path):
    ctrl.invert_foot_extract()
    assert "Primero extraé un pie" in ctrl.message
    assert ctrl.save_foot_extract(str(tmp_path / "x.stl")) is None


# ------------------------------------------------------------------------------------------------ pegar
def test_place_needs_symmetry(tmp_path, std_foot):
    stl = str(tmp_path / "m.stl")
    make_doll().export(stl)
    c = Controller()
    c.open_stl(stl)
    c.start_foot_place(std_foot)
    assert c.mode == Mode.VIEW and "simetría" in c.message


def test_place_rejects_unreadable_file(ctrl, tmp_path):
    bad = tmp_path / "roto.stl"
    bad.write_text("no es una malla")
    ctrl.start_foot_place(str(bad))
    assert ctrl.mode == Mode.VIEW and "No se pudo leer" in ctrl.message and ctrl.session.project.foot is None


def test_three_clicks_place_the_foot(ctrl, std_foot):
    ctrl.start_foot_place(std_foot)
    assert ctrl.mode == Mode.FOOT_PLACE and ctrl.hover_active() and "tobillo" in ctrl.message
    feed(ctrl, ANKLE)
    assert ctrl.mode == Mode.VIEW
    foot = ctrl.session.project.foot
    assert foot is not None and foot.kind == "pie" and foot.path == std_foot and ctrl.session.project.hand is None
    assert foot.points[0] == pytest.approx(ANKLE[0], abs=1e-6)
    assert "Pie estándar pegado" in ctrl.message
    fit = ctrl.foot_fit()
    assert fit is not None and fit["info"]["puntos_espejados"] is False
    assert fit["figure"].volume < ctrl.session.work.volume                     # sin el pie original
    assert ctrl.blocked("foot_placed") is None


def test_points_on_the_right_leg_work_too(ctrl, std_foot):
    ctrl.start_foot_place(std_foot)
    feed(ctrl, [(-x, y, z) for x, y, z in ANKLE])
    assert ctrl.session.project.foot is not None
    assert ctrl.foot_fit()["info"]["puntos_espejados"] is True


def test_bad_plane_keeps_the_project_untouched(ctrl, std_foot):
    ctrl.start_foot_place(std_foot)
    feed(ctrl, [(60.0, 0.0, 6.0), (60.0, -2.0, 6.0), (60.0, 2.0, 6.0)])
    assert ctrl.mode == Mode.VIEW and "No sirve" in ctrl.message
    assert ctrl.session.project.foot is None and ctrl.foot_fit() is None
    assert ctrl.blocked("foot_placed") is not None


def test_cancel_forgets_the_pending_file(ctrl, std_foot):
    ctrl.start_foot_place(std_foot)
    ctrl.cancel(quiet=True)
    assert ctrl.mode == Mode.VIEW and ctrl._foot_path_pending is None


def test_yaw_invert_swivel_and_clear(ctrl, std_foot):
    ctrl.start_foot_place(std_foot)
    feed(ctrl, ANKLE)
    assert ctrl.set_foot_adjust(yaw=90.0) and ctrl.session.project.foot.yaw == 90.0
    assert ctrl.invert_foot_place() and ctrl.session.project.foot.invert is True
    assert ctrl.invert_foot_place() and ctrl.session.project.foot.invert is False
    assert ctrl.set_foot_swivel(True) and ctrl.session.project.foot.join == "giro"
    assert "Articulado" in ctrl.message and "dentro de la pierna" in ctrl.message
    assert ctrl.foot_fit()["info"]["pasador"]["vastago_mm"] > 0
    assert ctrl.set_foot_swivel(False) and ctrl.session.project.foot.join == "solape"
    ctrl.clear_foot()
    assert ctrl.session.project.foot is None and ctrl.foot_fit() is None and "pie original" in ctrl.message
    assert not ctrl.set_foot_adjust(yaw=10.0) and "Primero elegí un pie" in ctrl.message


def test_adjust_that_fails_changes_nothing(ctrl, std_foot, monkeypatch):
    ctrl.start_foot_place(std_foot)
    feed(ctrl, ANKLE)
    before = ctrl.session.project.foot
    monkeypatch.setattr("afm.gui.session.Session._fit_end", lambda self, spec, name: (_ for _ in ()).throw(ValueError("plano malo")))
    assert not ctrl.set_foot_adjust(yaw=45.0)
    assert ctrl.session.project.foot == before and "plano malo" in ctrl.message


# ------------------------------------------------------------------------------------------------ escena
def test_sync_draws_the_new_foot_and_hides_the_old_one(ctrl, std_foot):
    scene = FakeScene()
    ctrl.sync(scene)
    assert "pie:reemplazo" not in scene.items and scene.items["figura"][1] is ctrl.session.work
    ctrl.start_foot_place(std_foot)
    feed(ctrl, ANKLE)
    ctrl.sync(scene)
    fit = ctrl.foot_fit()
    assert scene.items["pie:reemplazo"][1] is fit["hand"]
    assert scene.items["figura"][1] is fit["figure"]                           # la figura sin el pie original
    ctrl.clear_foot()
    ctrl.sync(scene)
    assert "pie:reemplazo" not in scene.items and scene.items["figura"][1] is ctrl.session.work


def test_sync_draws_the_extracted_foot_in_green(ctrl):
    scene = FakeScene()
    ctrl.start_foot_extract()
    feed(ctrl, ANKLE)
    ctrl.sync(scene)
    assert scene.items["pie:extraido"][1] is ctrl.foot_preview() and "mano:extraida" not in scene.items
    ctrl.discard_foot_extract()
    ctrl.sync(scene)
    assert "pie:extraido" not in scene.items


def test_opening_another_figure_drops_the_extracted_foot(ctrl, tmp_path):
    ctrl.start_foot_extract()
    feed(ctrl, ANKLE)
    assert ctrl.foot_extract is not None
    stl = str(tmp_path / "otro.stl")
    make_doll().export(stl)
    ctrl.open_stl(stl)
    assert ctrl.foot_extract is None


def test_figure_without_ends_subtracts_both_originals(ctrl, std_foot):
    """Con mano y pie de reemplazo la figura base pierde los dos originales (cada vista previa resta solo el suyo)."""
    ctrl.start_foot_place(std_foot)
    feed(ctrl, ANKLE)
    sess = ctrl.session
    foot_fit = sess.foot_replacement_preview()
    chunk = S.Manifold.cube((4, 4, 4), center=True).translate((18.0, 0.0, 60.0))                # un trozo del brazo = «mano original»
    full = S.to_manifold(sess.work)
    fake_hand = {"figure": S.to_trimesh(S.difference(full, chunk)), "original": chunk}
    sess.hand_replacement_preview = lambda: fake_hand
    both = sess.figure_without_ends()
    expected = foot_fit["figure"].volume - float(S.intersection(S.to_manifold(foot_fit["figure"]), chunk).volume())
    assert both.volume == pytest.approx(expected, rel=1e-3) and both.volume < min(foot_fit["figure"].volume, fake_hand["figure"].volume)
    assert sess.figure_without_ends() is both                                                    # en caché


# ------------------------------------------------------------------------------------------------ parámetros
def test_foot_pin_is_a_parameter_group_with_help_and_diagram():
    keys = [f[0] for f in PARAM_FIELDS if f[0].startswith("foot_pin.")]
    assert keys == ["foot_pin.shaft_d", "foot_pin.shaft_len", "foot_pin.head_d", "foot_pin.head_h"]
    assert all(PM.group_of(k) == "Pie articulado" for k in keys) and "Pie articulado" in PM.PARAM_GROUPS
    assert PM.help_key("foot_pin.head_h") == "pin_head_h" and "pie articulado" in PM.help_text("foot_pin.head_d")
    assert PD.scene_id_for_key("foot_pin.head_d") == ("pin", "foot_pin")
    assert PD.scene_title(("pin", "foot_pin")) == "Pasador de pie (corte por el eje)"


def test_foot_pin_fields_read_and_write_the_params(ctrl):
    p = ctrl.session.project.params
    assert p.foot_pin.shaft_d == 4.0
    assert ctrl.set_param("foot_pin.shaft_d", 3.5)
    assert ctrl.session.project.params.foot_pin.shaft_d == 3.5


# ------------------------------------------------------------------------------------------------ sesión: armar con el pie
@pytest.fixture(scope="module")
def doll_stl(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("doll") / "muneco.stl")
    make_doll().export(path)
    return path


def _session(doll_stl):
    s = Session()
    s.load(doll_stl)
    s.auto_symmetry()
    for l in demo_project().limbs:
        s.add_limb(l.name, l.kind, l.plane, l.thickness, auto=False)
        s.set_limb_polygon(l.name, l.polygon)
    return s


def test_session_builds_with_a_swivel_foot(doll_stl, std_foot):
    s = _session(doll_stl)
    s.set_foot(std_foot, ANKLE, join="giro")
    assert s.problems() == []
    out = s.build()
    assert "pie_izq" in out.result.pieces and out.result.report["pie"]["union"] == "giro"
    assert out.validation["pie"]["giro_libre"] and out.validation["pie"]["cautiva"]


def test_session_reports_a_missing_foot_file(doll_stl, std_foot, tmp_path):
    import shutil
    copy = str(tmp_path / "pie_copia.stl")
    shutil.copy(std_foot, copy)
    shutil.copy(std_foot[:-4] + ".mano.json", copy[:-4] + ".mano.json")
    s = _session(doll_stl)
    s.set_foot(copy, ANKLE)
    os.remove(copy)
    assert any("pie estándar" in p and "ya no existe" in p for p in s.problems())
    s._foot_fit = None                                                           # sin ajuste en caché: obliga a releer el archivo
    assert s.foot_replacement_preview() is None                                  # un archivo borrado no tumba la vista


def test_session_foot_survives_the_project_roundtrip(doll_stl, std_foot, tmp_path):
    s = _session(doll_stl)
    s.set_foot(std_foot, ANKLE, yaw=15.0, join="giro")
    s.build()
    s.export(str(tmp_path), "muneco")
    s2 = Session.open_project(str(tmp_path / "muneco.proyecto"))
    foot = s2.project.foot
    assert foot is not None and foot.kind == "pie" and foot.yaw == 15.0 and foot.join == "giro"
    assert s2.foot_replacement_preview() is not None


def test_session_clear_foot_forgets_the_outcome(doll_stl, std_foot):
    s = _session(doll_stl)
    s.set_foot(std_foot, ANKLE)
    s.build()
    assert s.outcome is not None
    assert s.clear_foot() and s.outcome is None and not s.clear_foot()
