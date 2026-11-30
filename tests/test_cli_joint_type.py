"""`afm joint-type list|check` (plan de plugins, Fase 5, uso interno): listar tipos y correr el kit de conformidad desde la terminal."""
import sys

from afm import joint_types as JT
from afm.cli import main


def test_list_shows_every_registered_type_with_its_slots_and_params(capsys):
    assert main(["joint-type", "list"]) == 0
    out = capsys.readouterr().out
    for i in JT.ids():
        assert out.count(f"{i} ") >= 1
    assert "ball_d, neck_d, neck_len, half_angle" in out and "hombro" in out


def test_campos_prints_the_form_of_each_type(capsys):
    assert main(["joint-type", "campos", "swivel"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("swivel:") and "shaft_d" in out and "rango 2–8" in out and "paso 0.1" in out
    assert main(["joint-type", "campos"]) == 0
    out = capsys.readouterr().out
    assert all(f"{i}:" in out for i in JT.ids())


def test_check_a_registered_type_passes(capsys):
    assert main(["joint-type", "check", "ball"]) == 0
    assert capsys.readouterr().out.startswith("ball: ")


def test_check_an_unregistered_class_and_exit_code_on_failure(tmp_path, monkeypatch, capsys):
    (tmp_path / "mi_tipo.py").write_text(
        "from afm.joint_types.ball import Ball\n\n\nclass Roto(Ball):\n    id = 'roto'\n\n    def build(self, site):\n        raise RuntimeError('no arma')\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "mi_tipo", raising=False)
    assert main(["joint-type", "check", "--clase", "mi_tipo:Roto"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("roto: ") and "✗" in out and "no arma" in out
    assert "roto" not in JT.REGISTRY                                           # no hace falta registrarlo para probarlo


def test_check_rejects_a_bad_class_spec(capsys):
    assert main(["joint-type", "check", "--clase", "sin_dos_puntos"]) == 2
