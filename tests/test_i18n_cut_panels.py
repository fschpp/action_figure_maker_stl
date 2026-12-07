"""Los textos del panel de Planos (pasos laterales, referencia del corte, mira del corte y del pasador) se traducen: en inglés y en
portugués no queda español suelto (captura: «Symmetry + 2 planos», «Trims: ninguno», «Brazo: tu corte a…», «Cut sight: dibujá…»)."""
import numpy as np
import pytest

from afm import cut_aid as CA, cut_ref as CR, i18n
from afm.gui.controller import Controller
from afm.gui.step_state import step_states
from afm.pin_aid import AimReading
from afm.testfigure import make_doll

SPANISH = ("plano", "miembro", "recorte", "ninguno", "tu corte", "corta a", "mové", "dibujá", "silueta", "centro", "vástago", "pared",
           "sin cara", "pose sentada", "chocan", "catálogo", "simetría", "desplazamiento")


@pytest.fixture(autouse=True)
def _volver_al_espanol():
    yield
    i18n.set_language("es")


@pytest.fixture()
def ctrl(tmp_path):
    m = make_doll()
    m.apply_scale(0.05)
    path = str(tmp_path / "muneco.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    c.auto_symmetry()
    c.add_limb_from_symmetry("arm")
    return c


# en portugués «plano», «recorte», «catálogo»… se escriben igual: solo se buscan las palabras que son únicamente españolas
SPANISH_ONLY = ("tu corte", "mové", "dibujá", "ninguno", "vástago", "miembro", "chocan", "sin cara", "el centro está", "sin catálogo", "elegí")


def _no_spanish(text: str, lang: str = "en") -> None:
    low = text.lower()
    words = SPANISH if lang == "en" else SPANISH_ONLY
    assert not [w for w in words if w in low], text


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_side_steps_and_cut_texts_are_translated(lang, ctrl):
    i18n.set_language(lang)
    st = step_states(ctrl)
    for key in ("planos", "recortes", "miembros"):
        _no_spanish(st[key].detail, lang)
    ref = CR.RefCut("Güemes", "arm", "brazo-guemes-01@1", 7.7, 130.0)
    txt = CR.readout_text("Arm", 6.2, ref, 100.0)
    _no_spanish(txt.replace("Güemes", ""), lang)
    assert "Güemes" in txt
    _no_spanish(CA.unsupported(ctrl.session.limb("brazo")) or "x", lang)             # la silueta todavía no está dibujada
    r = AimReading(uv=(0, 0), clase="hombro", dentro=True, margen_mm=0.4, shaft_d=4.0, min_wall=1.2)
    _no_spanish(r.texto(), lang)
    _no_spanish(AimReading(uv=(0, 0), clase="hombro", dentro=False, margen_mm=0.4, shaft_d=4.0, min_wall=1.2).pared(), lang)
    _no_spanish(CA.CutReading(7.0).texto(), lang)


def test_english_uses_decimal_point_and_spanish_keeps_the_comma():
    ref = CR.RefCut("Güemes", "arm", "x", 7.7, 130.0)
    i18n.set_language("en")
    assert CR.readout_text("Arm", 6.2, ref) == "Arm: your cut at 6.20 mm · Güemes cuts at 7.70 mm → move +1.50 mm"
    i18n.set_language("es")
    assert CR.readout_text("Brazo", 6.2, ref) == "Brazo: tu corte a 6,20 mm · Güemes corta a 7,70 mm → mové +1,50 mm"


def test_spanish_texts_are_unchanged(ctrl):
    st = step_states(ctrl)
    assert st["planos"].detail == "Simetría + 1 plano"
    assert st["recortes"].detail == "ninguno"
    assert CA.unsupported(ctrl.session.limb("brazo")) == "dibujá primero la silueta del miembro"
    assert CA.CutReading(7.0).texto() == "corte a 7,00 mm · sin cara de contacto"
