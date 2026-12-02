"""Formularios de parámetros generados desde `params_cls` (plan de plugins, Fase 5)."""
import dataclasses

import pytest

from afm import joint_types as JT
from afm import pipeline as P
from afm.gui.controller import Controller
from afm.joint_types import fields as F
from afm.joints import JointSpec
from afm.params import Params
from afm.planes import Plane


def _names(fs):
    return [f.name for f in fs]


@pytest.mark.parametrize("tid", sorted(JT.REGISTRY))
def test_every_registered_type_has_a_coherent_form(tid):
    t = JT.get(tid)
    fs = F.fields_of(tid)
    allowed = {f.name for f in dataclasses.fields(getattr(t, "form_cls", t.params_cls))}
    assert set(_names(fs)) <= allowed and len(set(_names(fs))) == len(fs)
    for f in fs:
        assert f.lo <= f.default <= f.hi, (tid, f)
        assert f.step > 0 and f.decimals >= 0
        assert f.kind in ("float", "int", "bool")


def test_swivel_and_ball_use_their_declared_ranges():
    sw = {f.name: f for f in F.fields_of("swivel")}
    assert list(sw) == ["shaft_d", "shaft_len", "head_d", "head_h"]
    assert (sw["shaft_d"].lo, sw["shaft_d"].hi, sw["shaft_d"].step) == (2.0, 8.0, 0.1) and sw["shaft_d"].decimals == 1
    assert sw["head_h"].decimals == 2 and sw["shaft_d"].default == 3.0
    ball = {f.name: f for f in F.fields_of("ball")}
    assert ball["half_angle"].default == 20.0 and (ball["half_angle"].lo, ball["half_angle"].hi) == (5.0, 45.0)
    assert ball["relief_step"].default == 0.0 and ball["relief_step"].lo == 0.0


def test_hinge_form_is_hingespec_with_the_line_defaults():
    hf = {f.name: f for f in F.fields_of("hinge")}
    assert list(hf) == ["pin_d", "pin_len", "tongue_t", "end_r", "neck", "rod", "rod_wall"]
    p = Params(hinge_pin=dataclasses.replace(Params().hinge_pin, pin_d=2.8))
    assert F.field_of("hinge", "pin_d", p).default == 2.8 and hf["pin_d"].default == 2.4
    assert hf["neck"].kind == "bool" and (hf["neck"].lo, hf["neck"].hi) == (0.0, 1.0)
    assert hf["rod"].coerce(0.0) is False and hf["rod"].coerce(1.0) is True


def test_a_third_party_type_gets_a_form_without_declaring_ranges():
    @dataclasses.dataclass
    class Spec:
        radius: float = 2.5
        teeth: int = 6
        locked: bool = False
        label: str = "x"                       # no numérico: no entra en el formulario
        window: tuple = (0.0, 1.0)

    class Fake:
        id = "fake_form"
        api_version = JT.API_VERSION
        labels = {"es": "Fake", "en": "Fake", "pt": "Fake"}
        params_cls = Spec
        slots = frozenset({"canilla"})

        def default_params(self, params, slot):
            return Spec()

    JT.REGISTRY["fake_form"] = Fake()
    try:
        fs = {f.name: f for f in F.fields_of("fake_form")}
        assert list(fs) == ["radius", "teeth", "locked"]
        assert (fs["radius"].lo, fs["radius"].hi, fs["radius"].step) == (0.0, 10.0, 0.1)
        assert fs["teeth"].kind == "int" and fs["teeth"].coerce(6.4) == 6 and fs["teeth"].hi == 24.0
        assert fs["locked"].kind == "bool"
    finally:
        del JT.REGISTRY["fake_form"]


def test_default_always_fits_even_when_the_declared_range_misses_it():
    class T:
        id = "x"
        slots = frozenset({"canilla"})
        params_cls = dataclasses.make_dataclass("S", [("a", float, 9.0)])
        param_ranges = {"a": (1.0, 2.0, 0.1)}

        def default_params(self, params, slot):
            return self.params_cls()

    JT.REGISTRY["x_range"] = T()
    try:
        (f,) = F.fields_of("x_range")
        assert f.lo <= 1.0 and f.hi == 9.0
    finally:
        del JT.REGISTRY["x_range"]


# ----------------------------------------------------------------------------------------------------- Controller
def test_controller_lists_types_per_slot():
    c = Controller()
    assert "tobillo" in c.joint_profile_slots()
    assert c.joint_profile_types("canilla") == ["swivel"] and c.joint_profile_types("rodilla") == ["double_hinge", "hinge"]
    assert c.joint_profile_types("tobillo") == ["detent", "mushroom", "swivel"]       # el pie de catálogo se acopla con hongo o clic; el giro es la otra opción
    assert set(c.joint_profile_types("hombro")) == {"mushroom", "detent", "ball", "ball_swivel"}
    assert c.joint_profile_type("tobillo") is None and c.joint_profile_fields("tobillo") == []


def test_set_joint_type_then_param_writes_the_line_profile_and_invalidates():
    c = Controller()
    c.session.outcome = object()
    assert c.set_joint_type("canilla", "swivel") is True and c.session.outcome is None
    assert c.session.project.params.joints == {"canilla": {"type": "swivel"}}
    assert _names(c.joint_profile_fields("canilla")) == ["shaft_d", "shaft_len", "head_d", "head_h"]
    assert c.get_joint_param("canilla", "shaft_d") == 3.0 and not c.joint_param_modified("canilla", "shaft_d")
    assert c.set_joint_param("canilla", "shaft_d", 3.5) is True
    assert c.session.project.params.joints == {"canilla": {"type": "swivel", "params": {"shaft_d": 3.5}}}
    assert c.get_joint_param("canilla", "shaft_d") == 3.5 and c.joint_param_modified("canilla", "shaft_d")
    assert c.reset_joint_param("canilla", "shaft_d") is True               # volver al valor del tipo borra la pisada
    assert c.session.project.params.joints == {"canilla": {"type": "swivel"}}


def test_invalid_values_and_types_change_nothing_and_explain():
    c = Controller()
    assert c.set_joint_type("canilla", "mushroom") is False and "no sirve" in c.message
    assert c.set_joint_type("canilla", "nope") is False
    assert c.set_joint_param("canilla", "shaft_d", 3.5) is False and "elegir el tipo" in c.message
    c.set_joint_type("canilla", "swivel")
    assert c.set_joint_param("canilla", "shaft_d", 99.0) is False and "fuera de rango" in c.message
    assert c.set_joint_param("canilla", "nope", 1.0) is False
    assert c.session.project.params.joints == {"canilla": {"type": "swivel"}}


def test_changing_the_type_drops_the_measures_of_the_old_one_and_none_removes_the_entry():
    c = Controller()
    c.set_joint_type("hombro", "detent")
    c.set_joint_param("hombro", "disc_d", 9.0)
    assert c.session.project.params.joints["hombro"]["params"] == {"disc_d": 9.0}
    assert c.set_joint_type("hombro", "detent") is True and c.session.project.params.joints["hombro"]["params"] == {"disc_d": 9.0}
    assert c.set_joint_type("hombro", "ball") is True and c.session.project.params.joints["hombro"] == {"type": "ball"}
    assert c.set_joint_param("hombro", "half_angle", 30.0) and c.get_joint_param("hombro", "half_angle") == 30.0
    assert c.set_joint_type("hombro", None) is True and not c.session.project.params.joints
    assert c.set_joint_type("hombro", None) is True                          # ya estaba así


def test_int_and_bool_fields_are_stored_with_their_own_type():
    c = Controller()
    c.set_joint_type("rodilla", "hinge")
    assert c.set_joint_param("rodilla", "rod", 0.0) is True
    assert c.session.project.params.joints["rodilla"]["params"] == {"rod": False}
    assert isinstance(c.session.project.params.joints["rodilla"]["params"]["rod"], bool)


def test_changes_can_be_undone():
    c = Controller()
    c.record_history()
    c.set_joint_type("canilla", "swivel")
    c.set_joint_param("canilla", "head_d", 6.0)
    assert c.session.project.params.joints["canilla"]["params"] == {"head_d": 6.0}


def test_profile_value_reaches_the_engine_and_survives_a_json_round_trip():
    c = Controller()
    c.set_joint_type("muslo", "swivel")
    c.set_joint_param("muslo", "shaft_d", 3.5)
    p = c.session.project.params
    assert Params.from_dict(p.to_dict()) == p
    twist = JointSpec(name="giro_muslo", limb="pierna", kind="muslo", type="swivel",
                      plane=Plane.from_normal((0, 0, 26.0), (0, 0, 1), "giro"), axis_center=(9.0, 0.0, 26.0),
                      prox_name="muslo_alto", dist_name="muslo_bajo")
    spec = P._swivel_spec(twist, p)
    assert spec.shaft_d == 3.5 and spec.head_d == 5.0                        # lo del formulario llega al pasador; lo demás queda del tipo
