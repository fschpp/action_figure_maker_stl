"""«Agregar plano de brazo / pierna desde la simetría»: el plano del miembro se toma del plano de simetría y el corte queda a un
desplazamiento (en vez de elegir 3 puntos sobre la malla)."""
import numpy as np
import pytest

from afm.gui.controller import Controller
from afm.limbs import DEFAULT_ARM_CUT_X, DEFAULT_LEG_CUT_X, cut_plane, effective_cut_offset, limb_prism, plane_on_symmetry
from afm.planes import Plane
from afm.project import Project
from afm.testfigure import make_doll

SIL = np.array([[0, -10, 40], [0, 10, 40], [0, 10, 80], [0, -10, 80]], float)      # silueta de costado (y–z) sobre x = 0


@pytest.fixture()
def ctrl(tmp_path):
    m = make_doll()
    m.apply_scale(0.05)
    path = str(tmp_path / "muneco.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    return c


def test_needs_the_symmetry_plane_first(ctrl):
    ctrl.add_limb_from_symmetry("arm")
    assert ctrl.session.project.limbs == [] and "plano de simetría" in ctrl.message
    with pytest.raises(ValueError):
        ctrl.session.add_limb_on_symmetry("brazo", "arm")


def test_plane_is_the_symmetry_plane_with_default_offsets(ctrl):
    ctrl.auto_symmetry()
    ctrl.add_limb_from_symmetry("arm")
    ctrl.add_limb_from_symmetry("leg")
    arm, leg = ctrl.session.limb("brazo"), ctrl.session.limb("pierna")
    for spec in (arm, leg):
        assert plane_on_symmetry(spec.plane, spec.contact_axis)
        assert np.allclose(spec.plane.origin, 0) and np.allclose(spec.plane.normal, (1, 0, 0))
        assert spec.extrude == "outward"                                         # un plano de costado es la cara de contacto
    assert arm.cut_offset == DEFAULT_ARM_CUT_X and leg.cut_offset == DEFAULT_LEG_CUT_X
    assert effective_cut_offset(arm) == DEFAULT_ARM_CUT_X
    assert ctrl.session.limb_offset("brazo") == DEFAULT_ARM_CUT_X
    assert "«pierna»" in ctrl.message and "7 mm" in ctrl.message and "Corte a" in ctrl.message and "silueta" in ctrl.message


def test_corte_a_edits_the_new_plane_and_moves_the_cut(ctrl):
    ctrl.auto_symmetry()
    ctrl.add_limb_from_symmetry("arm")
    assert ctrl.offset_limb() == "brazo"                                          # «Corte a» trabaja sobre el recién agregado
    ctrl.set_limb_offset("brazo", 15.0)
    spec = ctrl.session.limb("brazo")
    assert spec.cut_offset == 15.0 and cut_plane(spec).origin[0] == pytest.approx(15.0)


def test_same_cut_as_three_points_on_the_symmetry_plane(ctrl):
    """Equivale a elegir 3 puntos sobre x = 0 y fijar el mismo desplazamiento: el prisma de corte es el mismo."""
    ctrl.auto_symmetry()
    ses = ctrl.session
    a = ses.add_limb_on_symmetry("a", "arm", offset=13.0)
    a.polygon = SIL.copy()
    b = ses.add_limb("b", "arm", Plane.from_points((0, 0, 0), (0, 1, 0), (0, 0, 1), "b"))
    b.cut_offset, b.polygon = 13.0, SIL.copy()
    assert limb_prism(a).volume() == pytest.approx(limb_prism(b).volume(), rel=1e-9)
    assert limb_prism(a).volume() > 100.0


def test_offset_out_of_range_is_refused_and_roundtrips_in_the_project(ctrl):
    ctrl.auto_symmetry()
    with pytest.raises(ValueError):
        ctrl.session.add_limb_on_symmetry("brazo", "arm", offset=0.1)
    assert ctrl.session.limb("brazo") is None
    ctrl.add_limb_from_symmetry("leg")
    d = ctrl.session.project.to_dict()
    again = Project.from_dict(d)
    assert again.limbs[0].cut_offset == DEFAULT_LEG_CUT_X and plane_on_symmetry(again.limbs[0].plane)
