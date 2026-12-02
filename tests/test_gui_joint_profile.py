"""Panel «Tipo de articulación por lugar» (plan de plugins, Fase 5): lógica sin GTK y pegado a la ventana."""
import ast
import os

import pytest

from afm import i18n
from afm import joint_types as JT
from afm.gui import joint_profile as JP
from afm.gui.controller import Controller

SRC = os.path.join(os.path.dirname(i18n.__file__), "gui")


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    i18n.set_language("es")


def _row(c, slot):
    return next(r for r in JP.slot_rows(c) if r.slot == slot)


def test_rows_follow_the_panel_order_and_offer_the_registry_types():
    c = Controller()
    rows = JP.slot_rows(c)
    assert [r.slot for r in rows] == list(JP.PANEL_SLOTS)            # brazo y pierna no: son hombro y cadera
    hombro = _row(c, "hombro")
    assert set(hombro.type_ids) == {"mushroom", "detent", "ball", "ball_swivel"} and len(hombro.type_labels) == 4
    assert hombro.selected == 0 and hombro.fields == ()                 # sin perfil: «el de siempre» y ningún campo
    assert _row(c, "canilla").type_ids == ("swivel",) and _row(c, "rodilla").type_ids == ("double_hinge", "hinge")


def test_choosing_a_type_shows_its_fields_and_choosing_the_default_clears_them():
    c = Controller()
    c.session.outcome = object()
    h = _row(c, "hombro")
    assert JP.choose_type(c, "hombro", h.type_ids.index("ball") + 1) is True
    assert c.session.outcome is None and c.session.project.params.joints == {"hombro": {"type": "ball"}}
    r = _row(c, "hombro")
    assert r.type_ids[r.selected - 1] == "ball" and {"ball_d", "neck_d", "half_angle"} <= {f.name for f in r.fields}
    assert JP.summary(c) == "Hombro: Rótula"
    assert JP.choose_type(c, "hombro", 0) is True
    assert c.session.project.params.joints == {} and _row(c, "hombro").selected == 0 and JP.summary(c) == ""


def test_an_index_out_of_the_list_changes_nothing():
    c = Controller()
    assert JP.choose_type(c, "canilla", 5) is False
    assert c.session.project.params.joints == {}


def test_editing_a_field_marks_it_and_reset_goes_back_to_the_type_value():
    c = Controller()
    JP.choose_type(c, "canilla", 1)
    f0 = next(f for f in _row(c, "canilla").fields if f.name == "shaft_d")
    assert (f0.value, f0.modified, f0.kind) == (3.0, False, "float") and f0.lo <= f0.value <= f0.hi
    assert JP.set_field(c, "canilla", "shaft_d", 3.5) is True
    f1 = next(f for f in _row(c, "canilla").fields if f.name == "shaft_d")
    assert (f1.value, f1.modified) == (3.5, True)
    assert c.session.project.params.joints == {"canilla": {"type": "swivel", "params": {"shaft_d": 3.5}}}
    assert JP.set_field(c, "canilla", "shaft_d", 99.0) is False and c.get_joint_param("canilla", "shaft_d") == 3.5     # fuera de rango: no cambia
    assert JP.reset_field(c, "canilla", "shaft_d") is True
    assert c.session.project.params.joints == {"canilla": {"type": "swivel"}}


def test_bool_fields_of_the_hinge_are_switches():
    c = Controller()
    JP.choose_type(c, "rodilla", 2)          # 0 = el de siempre, 1 = double_hinge, 2 = hinge
    neck = next(f for f in _row(c, "rodilla").fields if f.name == "neck")
    assert neck.kind == "bool" and neck.value in (0.0, 1.0)


def test_signature_changes_with_the_type_but_not_with_the_values():
    c = Controller()
    JP.choose_type(c, "tobillo", 1)
    a = _row(c, "tobillo").signature
    JP.choose_type(c, "tobillo", _row(c, "tobillo").type_ids.index("swivel") + 1)
    b = _row(c, "tobillo").signature
    assert a != b                                                       # otro tipo: hay que rearmar los campos
    JP.set_field(c, "tobillo", "shaft_d", 3.6)
    assert _row(c, "tobillo").signature == b                            # otro valor: solo se actualiza el cuadro


def test_labels_follow_the_interface_language_and_unknown_fields_keep_their_name():
    c = Controller()
    JP.choose_type(c, "hombro", _row(c, "hombro").type_ids.index("ball") + 1)
    assert _row(c, "hombro").label == "Hombro" and JP.type_label("ball") == "Rótula" and JP.default_label() == "El de siempre"
    i18n.set_language("en")
    assert _row(c, "hombro").label == "Shoulder" and JP.type_label("swivel") == "Swivel" and JP.default_label() == "Default"
    assert JP.field_label("ball_d") == "Ball Ø"
    i18n.set_language("pt")
    assert JP.slot_label("rodilla") == "Joelho" and JP.field_label("shaft_d") == "Ø da haste"
    assert JP.field_label("campo_de_un_plugin") == "campo_de_un_plugin"      # sin traducción: el nombre tal cual


def test_every_panel_slot_and_every_swivel_ball_hinge_field_is_translated():
    for lang in ("es", "en", "pt"):
        i18n.set_language(lang)
        for s in JP.PANEL_SLOTS:
            assert JP.slot_label(s) != s, (lang, s)
        for tid in ("swivel", "ball", "hinge", "mushroom"):
            for f in JT.fields.fields_of(tid):
                assert JP.field_label(f.name) != f.name, (lang, tid, f.name)


def test_the_profile_travels_with_the_saved_line_profile(tmp_path):
    c = Controller()
    JP.choose_type(c, "hombro", _row(c, "hombro").type_ids.index("ball") + 1)
    JP.set_field(c, "hombro", "ball_d", 6.5)
    assert c.save_profile("rotula", str(tmp_path)) is not None
    d = Controller()
    assert d.load_profile("rotula", str(tmp_path)) is True
    r = _row(d, "hombro")
    assert r.type_ids[r.selected - 1] == "ball" and next(f for f in r.fields if f.name == "ball_d").value == 6.5


# ------------------------------------------------------------------------------------------------ pegado a la ventana (sin gi)
def _src(*parts):
    with open(os.path.join(SRC, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_glue_files_parse_and_are_wired_into_the_params_tab_and_the_refresh():
    for rel in (("joint_profile_panel.py",), ("steps", "parametros.py"), ("window.py",)):
        ast.parse(_src(*rel))
    assert "JointProfilePanel(win, sec)" in _src("steps", "parametros.py")
    assert "self.joint_profile.refresh()" in _src("window.py")
    panel = _src("joint_profile_panel.py")
    assert "JP.choose_type" in panel and "JP.set_field" in panel and "JP.reset_field" in panel
