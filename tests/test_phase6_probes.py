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


# --- pasador suelto ----------------------------------------------------------------------------------------------------
def test_disc_pin_grid_is_clearance_by_pin_diameter():
    cells = P.disc_pin_probe_cells(Params())
    assert len(cells) == 15 and cells[0].label == "0.1/1.4" and cells[-1].label == "0.3/1.8"
    assert P.disc_pin_labels_text(cells).splitlines()[0].startswith("#1: holgura 0.1 mm, pasador Ø1.4 mm × 10 mm")
    assert P.disc_pin_probe_cells(Params(), pin_deltas=(-5.0,)) == []


@pytest.fixture(scope="module")
def pin_cell():
    c = P.disc_pin_probe_cells(Params(), clearances=(0.2,), pin_deltas=(0.0,))[0]
    block, member, pin = [S.to_manifold(t) for t in sorted(_parts(P._disc_pin_cell(c, Params(), number=1)), key=lambda t: t.volume)[::-1]]
    return c, block, member, pin


def test_pin_cell_is_three_loose_pieces_with_the_pin_lying_on_the_bed(pin_cell):
    c, block, member, pin = pin_cell
    lo, hi = np.asarray(pin.bounding_box(), float).reshape(2, 3)
    assert lo[2] == pytest.approx(0.0, abs=1e-6) and hi[2] == pytest.approx(c.spec.pin_d, abs=1e-6)         # apoyado en la cama
    assert hi[1] - lo[1] == pytest.approx(c.spec.pin_len, abs=1e-6)                                       # tirado a lo largo del canal
    assert float(S.intersection(block, pin).volume()) < TOL and float(S.intersection(member, pin).volume()) < TOL


def test_the_shaft_spins_free_in_its_block_and_cannot_be_pulled_out_with_the_pin_in_place(pin_cell):
    c, block, member, pin = pin_cell
    for ang in (45.0, 135.0, 270.0):
        assert float(S.intersection(block, S.rotate_about_axis(member, (0, 0, 7.3), (0, 0, 1), ang)).volume()) < TOL
    # el pasador, en su sitio (dentro del canal) retiene el vástago: sin él sube libre, con él topa en la ranura
    from afm.joint_types.disc_pin import DiscPin
    from afm.joint_types.base import JointSite
    from afm.limbs import ContactFace
    q = Params(clearance=c.clearance, allow_loose_pieces=True)
    stem = S.cylinder_along((0, 0, -0.01), (0, 0, 1), c.spec.shaft_d / 2, 8.01, 48, start=0)
    face = ContactFace(center=np.zeros(3), outward=np.array([0.0, 0.0, -1.0]), area=1.0)
    r = DiscPin().build(JointSite(slot="hombro", side="izq", child=stem, face=face, params=q, jp=c.spec, segments=24,
                                  print_hint={"pin_dir": (0.0, 1.0, 0.0)}))
    assert float(S.intersection(r.pieces["child"].translate((0, 0, 1.0)), r.extras["pasador"]).volume()) > TOL


def test_probe_files_pasador_suelto_and_cli(tmp_path):
    files, text = P.probe_files("pasador_suelto", clearances=[0.2, 0.3], deltas=[0.0])
    man = json.loads(files["probetas.json"])
    assert man["tipo"] == "pasador_suelto" and len(man["celdas"]) == 2 and "suelto" in text
    assert PF.probe_cell_changes(man, 2) == {"clearance": 0.3}
    assert "(pasador suelto)" in PF.probe_cell_summary(man, PF.probe_cell(man, 1))
    out = tmp_path / "p"
    assert main(["probe", "--tipo", "pasador_suelto", "--clearances", "0.2", "--deltas", "0", "--out", str(out)]) == 0
    assert json.loads((out / "probetas.json").read_text())["tipo"] == "pasador_suelto"
