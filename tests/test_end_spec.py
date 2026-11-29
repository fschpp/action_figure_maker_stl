"""EndSpec (etapa 1 del camino B del plan del pie): la mano y el pie comparten la misma mecánica; `HandSpec` sigue siendo la mano."""
import numpy as np
import pytest

from afm import solids as S
from afm.hand import (END_KINDS, EndSpec, HandError, HandSpec, WristFrame, end_pin, end_words, extract_standard_hand,
                      fit_hand_pin, split_at_wrist)
from afm.params import Params, PinSpec
from afm.project import Project

M = S.Manifold
PTS = [(36.0, 0.0, 72.0), (36.0, -2.5, 68.5), (36.0, 2.5, 68.5)]


def _figure():
    parts = [M.cube((30, 16, 50), center=True).translate((0, 0, 55)), M.cube((24, 14, 30), center=True).translate((0, 0, 15)),
             M.sphere(10, 48).translate((0, 0, 90))]
    for sx in (+1, -1):
        arm = M.cylinder(30.0, 3.0, 3.0, 32).rotate((0, 90, 0)).translate((15, 0, 70))
        parts.append(arm.mirror((1, 0, 0)) if sx < 0 else arm)
        parts.append(M.sphere(5.0, 32).translate((sx * 42.0, 0, 70)))
    return S.union(*parts)


def test_handspec_is_endspec_of_kind_mano():
    assert HandSpec is EndSpec
    assert EndSpec(path="a.stl").kind == "mano"
    assert END_KINDS == ("mano", "pie")


def test_to_dict_writes_kind_only_when_it_is_not_mano():
    mano = EndSpec(path="m.stl", points=tuple(PTS))
    assert "kind" not in mano.to_dict()                                       # los proyectos de antes no cambian ni un byte
    pie = EndSpec(path="p.stl", points=tuple(PTS), kind="pie", join="giro")
    assert pie.to_dict()["kind"] == "pie"
    assert EndSpec.from_dict(pie.to_dict()) == pie
    assert EndSpec.from_dict(mano.to_dict()) == mano
    old = {k: v for k, v in mano.to_dict().items()}                          # un JSON viejo, sin `kind`, se lee como mano
    assert EndSpec.from_dict(old).kind == "mano"


def test_unknown_kind_fails_on_load():
    d = EndSpec(path="x.stl", points=tuple(PTS)).to_dict()
    d["kind"] = "ala"
    with pytest.raises(HandError, match="desconocida"):
        EndSpec.from_dict(d)


def test_project_round_trips_a_foot_spec():
    pr = Project()
    pr.hand = EndSpec(path="pie.stl", points=tuple(PTS), kind="pie")
    back = Project.from_dict(pr.to_dict())
    assert back.hand.kind == "pie" and back.hand == pr.hand


def test_end_pin_uses_hand_pin_and_foot_pin():
    p = Params()
    assert end_pin(p, "mano") is p.hand_pin
    assert end_pin(p, "pie") is p.foot_pin and p.foot_pin.shaft_d > p.hand_pin.shaft_d
    with pytest.raises(HandError):
        end_pin(p, "ala")


def test_mano_messages_are_unchanged():
    with pytest.raises(HandError) as e:
        WristFrame.from_points([(0, 0, 0), (1, 0, 0)])
    assert str(e.value) == "el plano de muñeca necesita 3 puntos (x, y, z)"
    with pytest.raises(HandError) as e:
        WristFrame.from_points([(36, 0, 70), (36, 1, 70), (36, 2, 70)])
    assert str(e.value) == "los 3 puntos de la muñeca están alineados: elegí 3 puntos que formen un triángulo"
    body = _figure()
    with pytest.raises(HandError) as e:
        split_at_wrist(body, WristFrame.from_points([(0, 0, 55), (0, 5, 60), (0, -5, 60)]))
    assert str(e.value) == ("el plano de muñeca parte la pieza casi por la mitad (100%): no separa una mano; "
                            "elegí 3 puntos en la muñeca (o usá «invertir» si la mano es el lado grande)")


def test_pie_messages_use_ankle_words():
    with pytest.raises(HandError, match="plano de tobillo necesita 3 puntos"):
        WristFrame.from_points([(0, 0, 0), (1, 0, 0)], kind="pie")
    with pytest.raises(HandError, match="los 3 puntos del tobillo están alineados"):
        WristFrame.from_points([(36, 0, 70), (36, 1, 70), (36, 2, 70)], kind="pie")
    body = _figure()
    with pytest.raises(HandError) as e:
        split_at_wrist(body, WristFrame.from_points([(0, 0, 55), (0, 5, 60), (0, -5, 60)], "pie"), kind="pie")
    assert "no separa un pie" in str(e.value) and "en el tobillo" in str(e.value) and "si el pie es el lado grande" in str(e.value)
    assert end_words("pie")["plane"] == "tobillo"


def test_split_and_fit_are_the_same_geometry_for_pie():
    body = _figure()
    fr = WristFrame.from_points(PTS)
    a = split_at_wrist(body, fr)
    b = split_at_wrist(body, fr, kind="pie")
    assert a.hand_volume == pytest.approx(b.hand_volume) and a.rest_volume == pytest.approx(b.rest_volume)
    assert np.allclose(a.frame.center, b.frame.center)
    import dataclasses
    p = dataclasses.replace(Params(), foot_pin=Params().hand_pin)       # mismo pasador: lo que se compara es la geometría
    pa = fit_hand_pin(a.rest, a.frame, p)
    pb = fit_hand_pin(b.rest, b.frame, p, kind="pie")
    assert pa[1:] == pb[1:] and pa[0] == pb[0]


def test_foot_pin_roundtrip_and_old_lines_unchanged():
    import dataclasses
    from afm.params import PinSpec
    p = Params()
    assert "foot_pin" not in p.to_dict()                                   # por defecto no se escribe: la clave de caché no cambia
    q = dataclasses.replace(p, foot_pin=PinSpec(3.6, 3.0, 5.6, 1.4))
    assert Params.from_dict(q.to_dict()).foot_pin == q.foot_pin
    old = p.to_dict()
    old.pop("hand_pin")
    assert Params.from_dict(old).foot_pin == Params().foot_pin            # proyectos y líneas viejas sin foot_pin


def test_mushroom_offers_foot_pin_at_the_ankle():
    from afm.joint_types import REGISTRY
    p = Params()
    assert REGISTRY["mushroom"].default_params(p, "tobillo") is p.foot_pin
    assert REGISTRY["mushroom"].default_params(p, "hombro") is p.shoulder_pin
