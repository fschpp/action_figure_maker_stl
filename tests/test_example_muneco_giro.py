"""`examples/muneco_giro.py` (Fase 3): el ejemplo de giro + rodilla arma tres piezas por pierna y valida sin problemas."""
import importlib.util
import os

from afm import pipeline as P, solids as S
from afm.testfigure import make_doll

_PATH = os.path.join(os.path.dirname(__file__), "..", "examples", "muneco_giro.py")


def test_example_builds_three_leg_pieces_and_validates():
    spec = importlib.util.spec_from_file_location("muneco_giro", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    proj = mod.make_project()
    res = P.build(S.to_manifold(make_doll()), proj.limbs, proj.params, proj.symmetry, joints=proj.joints)
    assert P._limb_piece_names(res, "pierna") == ["muslo_alto", "muslo_bajo", "pantorrilla"]
    v = P.validate(res, proj.params, proj.limbs, joints=proj.joints)
    assert v["problems"] == [], v["problems"]
    assert v["articulaciones"]["giro_muslo"]["recorrido_mm3"] <= 1e-3
