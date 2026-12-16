"""`web/param_fields.json` (el formulario «Parámetros» de la página) tiene que coincidir con lo que genera `afm.webparams`."""
import json
import os

from afm import webparams
from afm.params import Params

JSON_PATH = os.path.normpath(webparams.OUT)


def test_the_committed_json_is_up_to_date():
    with open(JSON_PATH, encoding="utf-8") as f:
        assert f.read() == webparams.render(), "web/param_fields.json quedó desactualizado: python -m afm.webparams"


def test_every_field_is_a_real_params_attribute_with_a_sane_range():
    import dataclasses
    doc = json.loads(webparams.render())
    full = dataclasses.asdict(Params())
    assert len(doc["fields"]) == 49
    keys = [f["key"] for f in doc["fields"]]
    assert len(set(keys)) == len(keys)
    for f in doc["fields"]:
        v = full
        for k in f["key"].split("."):
            v = v[k]                                   # existe en Params
        assert f["group"] in doc["groups"], f["key"]
        assert f["label"] and f["help"], f["key"]
        assert f["min"] <= (float(f["default"]) if not f["bool"] else 0) <= f["max"] or f["bool"], f["key"]
        assert isinstance(f["default"], bool) == f["bool"], f["key"]
    assert next(f for f in doc["fields"] if f["key"] == "clearance")["default"] == 0.5


def test_what_the_page_writes_into_a_project_loads_as_params():
    """Lo que escribe `web/params.js` (`withParams`): pasadores completos, bloques parciales de clic y bisagra, booleanos como true/false."""
    raw = {"ref_height": 100, "clearance": 0.8, "torso_mirror": False, "shoulder_detent": True,
           "hip_pin": {"shaft_d": 5.0, "shaft_len": 4.1, "head_d": 7.5, "head_h": 2.5},
           "foot_pin": {"shaft_d": 4.5, "shaft_len": 3.2, "head_d": 6.1, "head_h": 1.6},
           "detent": {"n_notches": 6}, "hinge_pin": {"tongue_t": 2.0, "neck": False}}
    p = Params.from_dict(raw)
    assert (p.clearance, p.torso_mirror, p.shoulder_detent) == (0.8, False, True)
    assert p.hip_pin.head_d == 7.5 and p.foot_pin.shaft_d == 4.5
    assert p.detent.n_notches == 6 and p.detent.disc_d == Params().detent.disc_d
    assert p.hinge_pin.tongue_t == 2.0 and p.hinge_pin.neck is False and p.hinge_pin.rod is True
    assert Params.from_dict(p.to_dict()) == p


def test_every_field_has_its_english_and_portuguese_texts_from_the_desktop_catalogs():
    """`tr[en|pt]` sale de los mismos catálogos que el escritorio (`afm.i18n`): etiqueta, ayuda y grupo, y los grupos van en el mismo orden."""
    doc = json.loads(webparams.render())
    assert doc["version"] == 2
    for lang in ("en", "pt"):
        assert len(doc["groups_tr"][lang]) == len(doc["groups"])
        assert len(set(doc["groups_tr"][lang])) == len(doc["groups"]), "grupos repetidos: la traducción no distingue dos grupos"
    for f in doc["fields"]:
        for lang in ("en", "pt"):
            tr = f["tr"][lang]
            assert tr["label"] and tr["help"] and tr["group"], (f["key"], lang)
            assert tr["group"] == doc["groups_tr"][lang][doc["groups"].index(f["group"])], (f["key"], lang)
        assert f["tr"]["en"]["label"] != f["label"] or f["key"] in {"hip_pin.shaft_d"}, f["key"]      # sin dejar el español en el inglés
    from afm import i18n
    assert i18n.get_language() == "es", "generar el JSON no puede dejar otro idioma puesto"
