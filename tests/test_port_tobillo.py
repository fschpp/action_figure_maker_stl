"""Clase de puerto `tobillo` y tipo de pieza `pie` (plan del pie, camino A, lo que faltaba para el catálogo).

El tobillo es un lugar más: no lleva pasador propio en el contrato de la línea (como rodilla y codo), así que la clase se acopla
por clase y rol y no cambia el contrato de interfaz ni la capacidad del anfitrión.
"""
import numpy as np
import pytest

from afm import capacity as C
from afm import parts as P
from afm import ports as PO
from afm import solids as S
from afm.joint_types import resolve as R
from afm.params import Params

M = S.Manifold
PARAMS = Params()
PTS = [(3.0, 0.0, 0.0), (-1.5, -2.6, 0.0), (-1.5, 2.6, 0.0)]       # plano z = 0


def cyl(r, h, z0):
    return S.to_trimesh(M.cylinder(h, r, r, 96).translate((0, 0, z0)))


def ankle_ports():
    calf = cyl(5, 30, 0.0)                    # la pantorrilla está en z > 0, la toma mira hacia −Z
    foot = cyl(5, 12, -12.0)                  # el pie está en z < 0, el enchufe mira hacia +Z
    return (PO.port_from_points(calf, PTS, "tobillo", "toma"), PO.port_from_points(foot, PTS, "tobillo", "enchufe"))


def test_tobillo_is_a_port_class_and_pie_a_piece_type():
    assert "tobillo" in PO.PORT_CLASSES and PO.port_class("tobillo") == "tobillo"
    assert PO.port_class("tobillo_izq") == "tobillo"
    assert "pie" in P.TYPES and P.PORT_SPEC["pie"] == {"tobillo": ("enchufe", True)}
    assert P.PORT_SPEC["pantorrilla"]["tobillo"] == ("toma", False) and P.PORT_SPEC["pierna"]["tobillo"] == ("toma", False)
    assert P.PORT_SPEC["pantorrilla"]["rodilla"] == ("toma", True)        # lo de siempre no cambia


def test_a_foot_needs_its_ankle_port_and_a_calf_may_carry_it():
    sock, plug = ankle_ports()
    foot = P.PieceMeta(id="pie-test-01", version=1, tipo="pie", puertos={"tobillo": plug})
    assert foot.problems() == []
    assert any("falta el puerto «tobillo»" in p for p in P.PieceMeta(id="pie-test-01", version=1, tipo="pie", puertos={}).problems())
    calf = P.PieceMeta(id="panto-test-01", version=1, tipo="pantorrilla", puertos={"rodilla": PO.port_from_points(cyl(5, 30, 0.0), PTS, "rodilla", "toma"), "tobillo": sock})
    assert calf.problems() == []
    wrong_role = P.PieceMeta(id="pie-test-02", version=1, tipo="pie", puertos={"tobillo": sock})       # un pie con toma: el rol no es el del tipo
    assert any("el rol es «toma» y una pieza «pie» lleva «enchufe»" in p for p in wrong_role.problems())


def test_the_ankle_pair_couples_and_other_classes_do_not():
    sock, plug = ankle_ports()
    c = PO.port_compat(plug, sock, params=PARAMS)
    assert c.nivel == "ok" and not c.motivos and c.iou == pytest.approx(1.0, abs=0.02)
    knee = PO.port_from_points(cyl(5, 12, -12.0), PTS, "rodilla", "enchufe")
    bad = PO.port_compat(knee, sock, params=PARAMS)
    assert bad.nivel == "no" and any("clases distintas" in m for m in bad.motivos)


def test_the_ankle_carries_no_pin_in_the_line_contract_like_knee_and_elbow():
    assert R.class_type_id("tobillo", PARAMS) is None and R.class_pin("tobillo", PARAMS) is None
    assert R.class_requirements("tobillo", PARAMS) is None and C.demand("tobillo", PARAMS) is None and C.pin_shift("tobillo", PARAMS) == 0.0
    sock, _ = ankle_ports()
    assert C.measure(cyl(5, 30, 0.0), sock, PARAMS) is None                 # sin pasador de la línea no hay capacidad que medir


def test_the_port_survives_the_piece_file_roundtrip():
    sock, plug = ankle_ports()
    meta = P.PieceMeta(id="pie-test-01", version=1, tipo="pie", puertos={"tobillo": plug})
    back = P.PieceMeta.from_dict(meta.to_dict())
    assert back.tipo == "pie" and back.puertos["tobillo"].clase == "tobillo" and back.puertos["tobillo"].rol == "enchufe"
    assert np.allclose(back.puertos["tobillo"].frame.axis, plug.frame.axis)
