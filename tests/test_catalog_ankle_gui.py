"""Gestor del catálogo: modo «Cortar el pie…» (lógica sin GTK; la ventana solo reenvía clics y dibuja)."""
import numpy as np
import pytest

from afm import solids as S
from afm.catalog import Catalog
from afm.extract import extract_all
from afm.gui import catalog_manager as CM
from afm.gui.controller import Controller
from afm.project import demo_project
from afm.testfigure import make_doll

ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]


@pytest.fixture(scope="module")
def doll_stl(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("doll") / "muneco.stl")
    make_doll().export(path)
    return path


@pytest.fixture()
def ctrl(tmp_path, doll_stl):
    proj = tmp_path / "muneco.proyecto"
    demo_project().save(str(proj))
    c = Controller()
    c.open_project(str(proj), doll_stl)
    Catalog.create(str(tmp_path / "linea"), "prueba", 100.0)
    assert c.open_catalog(str(tmp_path / "linea"))
    return c


@pytest.fixture()
def cutter(ctrl):
    cat = ctrl.session._catalog()
    e = extract_all(S.to_manifold(make_doll()), demo_project(), "muneco", places=["pierna"]).pieces[0]
    cat.add_piece(e.mesh, e.meta)
    mgr = CM.CatalogManager(ctrl)
    meta = next(m for m in mgr.pieces() if m.tipo == "pierna")
    return CM.WristCutter(ctrl, meta, mgr.mesh(meta.ref), kind="pie")


def test_can_cut_ankle_only_for_a_leg_without_ankle_port(cutter):
    assert CM.can_cut_ankle(cutter.meta) == (True, "")
    assert not CM.can_cut_ankle(None)[0]
    assert "tobillo" in CM.can_cut_ankle(
        type(cutter.meta)(**{**cutter.meta.__dict__, "puertos": {**cutter.meta.puertos, "tobillo": cutter.meta.puertos["cadera"]}}))[1]
    arm = type(cutter.meta)(**{**cutter.meta.__dict__, "tipo": "brazo"})
    assert not CM.can_cut_ankle(arm)[0]


def test_the_cutter_speaks_about_the_ankle_and_proposes_the_foot_id(cutter):
    assert "tobillo" in cutter.message() and cutter.default_hand_id().startswith("pie-")
    cutter.points = [np.array(p) for p in ANKLE]
    cutter._recompute()
    assert cutter.plan is not None and cutter.error == ""
    assert "Pie cortado" in cutter.message()
    names = [n for n, _m, _c in cutter.preview_parts()]
    assert names == ["pierna", "pie"]


def test_saving_stores_a_legless_foot_version_and_the_foot(ctrl, cutter):
    cutter.points = [np.array(p) for p in ANKLE]
    cutter._recompute()
    res = cutter.save()
    assert res is not None and res.kind == "pie"
    cat = ctrl.session._catalog()
    assert "tobillo" in cat.meta(res.arm.ref).puertos and cat.meta(res.hand.ref).tipo == "pie"
    assert "Pierna sin pie" in ctrl.message


def test_a_bad_ankle_cut_reports_in_the_message_and_returns_none(ctrl, cutter):
    assert ctrl.catalog_cut_ankle(cutter.meta.ref, [(0, 0, 500), (1, 0, 500), (0, 1, 500)]) is None
    assert "No se cortó el pie" in ctrl.message
