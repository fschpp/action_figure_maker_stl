"""Probetas de la Fase 6: T-crotch (grilla holgura × Ø de bola con el cono asimétrico) y pasador suelto (holgura × Ø del pasador)."""
import io
import json
import zipfile

import numpy as np
import pytest

from afm import probes as P
from afm import profile as PF
from afm import solids as S
from afm.cli import main
from afm.params import Params

TOL = 1e-3


def _parts(mesh):
    return sorted(S.to_trimesh(mesh).split(only_watertight=False), key=lambda t: t.bounds[1][2])


# --- T-crotch ----------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def tc_cells():
    return P.tcrotch_probe_cells(Params())


def test_tcrotch_grid_is_clearance_by_ball_diameter_with_the_asymmetric_cone(tc_cells):
    assert len(tc_cells) == 12 and tc_cells[0].label == "0.2/7.0" and tc_cells[-1].label == "0.5/9.0"
    assert all(c.lip_margin > 0 and (c.spec.swing, c.spec.spread) == (30.0, 12.0) for c in tc_cells)
    txt = P.tcrotch_labels_text(tc_cells).splitlines()
    assert len(txt) == 12 and "balanceo 30° / abertura 12°" in txt[0]
    assert P.tcrotch_probe_cells(Params(), clearances=(1.0,), diameter_deltas=(-1.0,)) == []         # sin labio no hay celda


def test_tcrotch_cell_is_a_block_and_a_loose_member_that_turn_free_inside_the_ellipse(tc_cells):
    c = tc_cells[5]                                                              # 0,3 / Ø8
    block, member = (S.to_manifold(t) for t in _parts(P._ball_cell(c, Params(), number=1)))
    q = Params()
    depth = q.min_wall + c.spec.neck_len + c.spec.ball_d + c.clearance
    center = np.array([0.0, 0.0, depth - (c.spec.neck_len + c.spec.ball_d / 2)])
    d = np.array([0.0, 0.0, -1.0])                                                # hacia adentro del bloque
    for tilt, az in ((0.0, 0.0), (c.spec.swing, 0.0), (c.spec.spread, 90.0), (c.spec.swing / 2, 45.0)):      # azimut 0 = +Y (el balanceo)
        a = np.radians(az)
        toward = np.array([np.sin(a), np.cos(a), 0.0])                           # hacia dónde se inclina el cuello
        m = S.rotate_about_axis(member, center, np.cross(d, toward), tilt)
        assert float(S.intersection(block, m).volume()) < TOL, f"roza a {tilt:g}° hacia {az:g}°"
    wide = S.rotate_about_axis(member, center, np.cross(d, [1.0, 0.0, 0.0]), c.spec.swing)               # el mismo ángulo hacia el costado ya no entra
    assert float(S.intersection(block, wide).volume()) > TOL
    assert float(S.intersection(block, member.translate((0, 0, 1.0))).volume()) > TOL          # el labio retiene la bola


def test_probe_files_tcrotch_manifest_summary_and_profile():
    files, text = P.probe_files("tcrotch", clearances=[0.3, 0.4], deltas=[0.0])
    man = json.loads(files["probetas.json"])
    assert man["tipo"] == "tcrotch" and len(man["celdas"]) == 2 and text.startswith("#1:")
    assert {"balanceo", "abertura", "labio", "bola", "cuello", "holgura"} <= set(man["celdas"][0])
    assert zipfile.ZipFile(io.BytesIO(files["probetas.3mf"])).read("3D/3dmodel.model").decode().count("<object ") == 2
    assert PF.probe_cell_changes(man, 2) == {"clearance": 0.4}
    assert "(T-crotch)" in PF.probe_cell_summary(man, PF.probe_cell(man, 2))
    with pytest.raises(ValueError, match="retiene"):
        P.probe_files("tcrotch", clearances=[1.0], deltas=[-1.0])


# --- pasador de la bisagra -----------------------------------------------------------------------------------------------
def test_pin_fit_grid_is_hole_fit_by_axis_diameter():
    cells = P.pin_fit_probe_cells(Params())
    assert len(cells) == 15 and cells[0].label == "0/2.2" and cells[-1].label == "0.2/2.6"
    assert P.pin_fit_labels_text(cells).splitlines()[0].startswith("#1: ajuste del agujero 0 mm, eje Ø2.2 mm × 10 mm")
    assert P.pin_fit_probe_cells(Params(), base_pin_d=0.5, pin_deltas=(-0.1,)) == []


def test_pin_fit_cell_is_a_holed_block_and_a_loose_axis_lying_on_the_bed():
    c = P.pin_fit_probe_cells(Params(), fits=(0.1,), pin_deltas=(0.0,))[0]
    block, pin = [S.to_manifold(t) for t in sorted(_parts(P._pin_fit_cell(c, Params(), number=1)), key=lambda t: t.volume)[::-1]]
    lo, hi = np.asarray(pin.bounding_box(), float).reshape(2, 3)
    assert lo[2] == pytest.approx(0.0, abs=1e-6) and hi[2] == pytest.approx(c.pin_d, abs=1e-6) and hi[1] - lo[1] == pytest.approx(P.PIN_PROBE_LEN, abs=1e-6)
    assert float(S.intersection(block, pin).volume()) < TOL
    inside = pin.translate((-(lo[0] + hi[0]) / 2, 0.0, P.PIN_PROBE_BLOCK_H / 2 - c.pin_d / 2))              # metido en el agujero cabe sin tocar
    assert float(S.intersection(block, inside).volume()) < TOL


def test_probe_files_pasador_bisagra_manifest_summary_and_cli(tmp_path):
    files, text = P.probe_files("pasador_bisagra", clearances=[0.05, 0.1], deltas=[0.0])
    man = json.loads(files["probetas.json"])
    assert man["tipo"] == "pasador_bisagra" and len(man["celdas"]) == 2 and "suelto" in text
    assert PF.probe_cell_changes(man, 2) == {"hinge_pin.pin_d": man["celdas"][1]["eje"]}
    assert "(pasador de la bisagra)" in PF.probe_cell_summary(man, PF.probe_cell(man, 1))
    out = tmp_path / "p"
    assert main(["probe", "--tipo", "pasador_bisagra", "--clearances", "0.1", "--deltas", "0", "--out", str(out)]) == 0
    assert json.loads((out / "probetas.json").read_text())["tipo"] == "pasador_bisagra"
