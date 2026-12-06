"""«Corregir automáticamente tolerancias al generar articulaciones»: si las cabezas de los pasadores de las dos caderas no dejan la holgura
entre sí, se acorta el vástago (y, si no alcanza, se achica la cabeza) de `hip_pin` y se vuelve a generar."""
import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from afm import pipeline as P
from afm.gui.controller import Controller
from afm.params import Params
from afm.pipeline import MIN_HEAD_SHAFT_RATIO, hip_pin_walls
from afm.project import demo_project
from afm.testfigure import make_doll

_REAL_WALLS = hip_pin_walls


def _fake_res(center, direction, shift=0.0):
    """Figura «de mentira» con el informe mínimo que lee `hip_pin_gap_fix` para la pierna del proyecto de demostración."""
    leg = next(l for l in demo_project().limbs if l.kind == "leg")
    rep = {"limbs": {leg.name: {"pin_center": list(center), "pin_dir": list(direction), "pin_shift_mm": shift}}}
    return SimpleNamespace(report=rep, right=None, right_limbs=[]), [leg]


def _sep(p, center, direction):
    return hip_pin_walls(p.hip_pin, np.asarray(center, float), direction, p.clearance)["separacion_cabezas_mm"]


def test_nothing_to_fix_when_gap_is_enough():
    p = Params()
    res, limbs = _fake_res((13.3, 0, 38), (-1, 0, 0))
    assert _sep(p, (13.3, 0, 38), (-1, 0, 0)) > 2 * p.clearance
    assert P.hip_pin_gap_fix(res, p, limbs) is None


def test_shortens_the_shaft_just_enough():
    p = Params()                                             # vástago 4,1 + cabeza 2,5: la punta llega a x = 7 − 6,6 = 0,4 → separación 0,8 mm
    res, limbs = _fake_res((7.0, 0, 38), (-1, 0, 0))
    assert _sep(p, (7.0, 0, 38), (-1, 0, 0)) == pytest.approx(0.8)
    fix = P.hip_pin_gap_fix(res, p, limbs)
    assert fix["resuelto"] and fix["motivo"] == ""
    new = fix["pin"]
    assert new.head_d == p.hip_pin.head_d and new.shaft_d == p.hip_pin.shaft_d and new.head_h == p.hip_pin.head_h
    assert new.shaft_len < p.hip_pin.shaft_len
    assert new.shaft_len >= p.min_wall + 2 * p.clearance - 1e-9                 # pared detrás de la cabeza
    q = dataclasses.replace(p, hip_pin=new)
    assert _sep(q, (7.0, 0, 38), (-1, 0, 0)) >= 2 * p.clearance                 # ya deja la holgura
    assert p.hip_pin.shaft_len - new.shaft_len < 0.2                            # lo justo, no de más


def test_narrows_the_head_when_shortening_is_not_enough():
    p = Params().with_hip_reference()                                           # cabeza 9,25 / vástago 4,8: hay margen hasta la relación 1,6
    d = np.array([-0.8, 0.6, 0.0])                                              # eje inclinado: ahí el ancho de la cabeza cuenta
    c = (6.7, 0, 38)
    res, limbs = _fake_res(c, d)
    L_min = p.min_wall + 2 * p.clearance
    short = dataclasses.replace(p, hip_pin=dataclasses.replace(p.hip_pin, shaft_len=L_min))
    assert _sep(short, c, d) < 2 * p.clearance                                  # acortar no alcanza
    fix = P.hip_pin_gap_fix(res, p, limbs)
    assert fix["resuelto"]
    new = fix["pin"]
    assert new.shaft_len == pytest.approx(L_min, abs=0.011) and new.head_d < p.hip_pin.head_d
    assert new.head_d / new.shaft_d >= MIN_HEAD_SHAFT_RATIO - 1e-9
    assert _sep(dataclasses.replace(p, hip_pin=new), c, d) >= 2 * p.clearance


def test_does_not_narrow_a_head_that_is_already_below_the_ratio():
    p = Params()                                                                # 6,6 / 5,0 = 1,32: achicar la cabeza la dejaría peor
    res, limbs = _fake_res((3.0, 0, 38), (-0.8, 0.6, 0.0))
    fix = P.hip_pin_gap_fix(res, p, limbs)
    assert fix["resuelto"] is False and fix["motivo"] == "no_alcanza" and "pin" not in fix


def test_gives_up_without_changing_anything_when_it_cannot():
    p = Params()
    res, limbs = _fake_res((2.0, 0, 38), (-1, 0, 0))                            # a lo largo de X la cabeza no ayuda y el vástago ya no se puede acortar más
    fix = P.hip_pin_gap_fix(res, p, limbs)
    assert fix["resuelto"] is False and fix["motivo"] == "no_alcanza" and "pin" not in fix


def test_param_defaults_to_off_and_is_not_saved_when_off():
    p = Params()
    assert p.auto_fix_tolerances is False and "auto_fix_tolerances" not in p.to_dict()
    q = Params.from_dict({**p.to_dict(), "auto_fix_tolerances": True})
    assert q.auto_fix_tolerances is True and Params.from_dict(q.to_dict()).auto_fix_tolerances is True


# ----------------------------------------------------------------------------------- de punta a punta (Controller + build real)
@pytest.fixture()
def ctrl(tmp_path, monkeypatch):
    m = make_doll()
    m.apply_scale(0.05)
    path = str(tmp_path / "muneco.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    c.auto_symmetry()
    for l in demo_project().limbs:
        c.session.add_limb(l.name, l.kind, l.plane, l.thickness, auto=False)
        c.session.set_limb_polygon(l.name, l.polygon)

    def narrow_hips(pin, center, direction, clearance):                         # la pelvis «angosta»: el pasador mira al centro, a 7 mm de él
        return _REAL_WALLS(pin, np.array([7.0, 0.0, 0.0]), (-1.0, 0.0, 0.0), clearance)

    monkeypatch.setattr(P, "hip_pin_walls", narrow_hips)
    return c


def test_generate_without_the_option_leaves_the_problem(ctrl):
    out = ctrl.generate()
    assert out.auto_fix is None
    assert any("cabezas de las dos caderas" in x for x in out.validation["problems"])
    assert ctrl.session.project.params.hip_pin.shaft_len == 4.1


def test_generate_with_the_option_fixes_params_and_regenerates(ctrl):
    ctrl.set_auto_fix_tolerances(True)
    assert ctrl.session.project.params.auto_fix_tolerances
    out = ctrl.generate()
    fix = out.auto_fix
    assert fix and fix["resuelto"] and fix["validacion_ok"]
    assert not any("cabezas de las dos caderas" in x for x in out.validation["problems"]), out.validation["problems"]
    pin = ctrl.session.project.params.hip_pin
    assert pin.shaft_len < 4.1 and fix["despues"] == pin                        # los valores nuevos quedan en el proyecto
    assert "Tolerancias corregidas" in ctrl.message and "4.10" in ctrl.message and f"{pin.shaft_len:.2f}" in ctrl.message


def test_generate_with_the_option_but_nothing_to_fix_changes_nothing(ctrl, monkeypatch):
    monkeypatch.setattr(P, "hip_pin_walls", _REAL_WALLS)                        # medidas reales de la figura de prueba: ya hay holgura de sobra
    ctrl.set_auto_fix_tolerances(True)
    out = ctrl.generate()
    assert out.auto_fix is None and ctrl.session.project.params.hip_pin.shaft_len == 4.1
    assert "Tolerancias corregidas" not in ctrl.message
