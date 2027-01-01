"""Vehículos (etapa V1): detección de ruedas, eje partido y armado."""
import os

import numpy as np
import pytest
import trimesh
from afm.gui.vehicle_state import VehicleState

from afm import joint_types as JT
from afm import solids as S
from afm import vehicle as V
from afm.joint_types.testing import check_type, failures

AVION = os.path.join(os.path.dirname(__file__), "..", "examples", "avion.stl")


def _disc(x, y, r, w):
    m = trimesh.creation.cylinder(radius=r, height=w, sections=48)
    m.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], [1, 0, 0]))
    m.apply_translation([x, y, r])
    return m


@pytest.fixture
def car(tmp_path):
    body = trimesh.creation.box((30.0, 90.0, 20.0))
    body.apply_translation([0, 0, 22.0])
    decal = trimesh.Trimesh([[0, 0, 40], [5, 0, 40], [0, 5, 40]], [[0, 1, 2]])
    wheels = [_disc(x, y, 12.0, 8.0) for x in (-21.0, 21.0) for y in (-30.0, 30.0)]
    path = str(tmp_path / "auto.stl")
    trimesh.util.concatenate([body, decal, *wheels]).export(path)
    return path


def test_split_axle_pasa_el_kit():
    assert "split_axle" in JT.BUILTIN and JT.get("split_axle").slots == {"rueda"}
    assert failures(check_type(JT.get("split_axle"))) == []


def test_split_axle_cabeza_agarra_y_las_unas_cierran():
    jp = JT.get("split_axle").default_params(None, "rueda")
    assert jp.head_r - jp.bore_r == pytest.approx(jp.lip)
    assert jp.slot_w > 2 * jp.lip
    assert jp.strain(wheel_w=7.0) < 0.02


def test_ranura_angosta_es_un_error():
    t = JT.get("split_axle")
    site, _ = t.test_site()
    from dataclasses import replace
    with pytest.raises(ValueError, match="ranura"):
        t.build(replace(site, jp=replace(site.jp, slot_w=0.5)))


def test_auto_cuatro_ruedas(car, tmp_path):
    cfg, shells = V.analyze(car, largo_mm=90.0)
    assert len(cfg["piezas"]) == 4 and {p["eje"] for p in cfg["piezas"]} == {"x"}
    res = V.build(cfg, shells)
    assert len(res["piezas"]) == 4
    assert all(a["interferencia_mm3"] < 1e-3 for a in res["informe"]["piezas"])
    assert len(res["chasis"].decompose()) == 1
    # la rueda no se sale tirando hacia afuera ni hacia adentro
    for a in res["informe"]["piezas"]:
        d = np.array(a["eje"])
        for sign in (1.0, -1.0):
            moved = res["piezas"][a["nombre"]].translate(tuple(d * sign))
            assert (moved ^ res["chasis"]).volume() > 1e-3
    files = V.export(res, str(tmp_path / "out"))
    wheel = trimesh.load(next(f for f in files if f.endswith("rueda_1.stl")))
    assert wheel.is_watertight and wheel.extents[2] == pytest.approx(8.0, abs=0.1)     # acostada sobre la cama


def test_cascara_repetida_es_un_error(car):
    cfg, shells = V.analyze(car, largo_mm=90.0)
    cfg["piezas"][1]["cascaras"] = cfg["piezas"][0]["cascaras"]
    with pytest.raises(ValueError, match="ya es de"):
        V.build(cfg, shells)


def test_avion_de_ejemplo_detecta_sus_ruedas():
    cfg, shells = V.analyze(AVION, largo_mm=150.0)
    assert len(shells) == 480 and len(cfg["piezas"]) == 4


def test_cascara_abierta_no_se_recorta():
    shells = V.load_shells(AVION, 150.0)
    mf = V.solidify(shells[0])                       # fuselaje abierto: MeshFix solo le comía 33 mm
    lo, hi = np.array(mf.bounding_box()).reshape(2, 3)
    assert np.allclose(hi - lo, shells[0].extents, atol=1.0)


def test_corte_y_pasador(tmp_path):
    """Un bloque con un saliente: se corta, se separa con pasador hongo y el chasis no lo toca."""
    body = trimesh.creation.box((60, 30, 30))
    knob = trimesh.creation.box((20, 20, 20))
    knob.apply_translation((38, 0, 0))
    path = str(tmp_path / "b.stl")
    trimesh.boolean.union([body, knob]).export(path)
    st = VehicleState()
    st.load_stl(path, 78.0)
    x = 39.0 - 18.0                                   # plano x = cte, dentro del saliente
    name = st.cut({"cascara": 0, "puntos": [[x, 0, 0], [x, 10, 0], [x, 0, 30]]})
    assert name == "pieza_1" and len(st.shells) == 2
    joint = st.active_joint()
    assert joint["normal"][0] == pytest.approx(-1.0)
    assert st.move_pin((100.0, 1.0, 15.0), (-1.0, 0.0, 0.0)) and joint["punto"][1] == pytest.approx(1.0)
    st.save_json(str(tmp_path / "v.json"))
    other = VehicleState()
    other.load_json(str(tmp_path / "v.json"))
    other.set_length(100.0)
    other.set_length(78.0)
    res = other.build()
    assert (res["piezas"]["pieza_1"] ^ res["chasis"]).volume() < 0.5
    files = other.export(str(tmp_path / "out"))
    assert sorted(os.path.basename(f) for f in files) == ["armado_vista.stl", "chasis.stl", "informe.json"]
    assert len(trimesh.load(str(tmp_path / "out" / "chasis.stl")).split(only_watertight=False)) == 2
    other.undo_cut()
    assert len(other.shells) == 1 and not other.parts
