"""«Frente hacia» arranca en -Y al abrir el programa y al abrir un STL; Session()/Project() siguen en +Y."""
import afm.gui.session as S
from afm.gui.controller import Controller
from afm.project import Project


def test_default_front_is_minus_y_in_the_gui(monkeypatch):
    monkeypatch.setattr(S, "DEFAULT_FRONT", S.FACTORY_FRONT)          # el conftest lo fija en +Y para las figuras de prueba
    assert S.FACTORY_FRONT == "-Y"
    assert S.new_session().project.front == "-Y"
    assert Controller().session.project.front == "-Y"


def test_open_stl_starts_in_minus_y(monkeypatch, tmp_path):
    from afm.testfigure import make_doll
    monkeypatch.setattr(S, "DEFAULT_FRONT", S.FACTORY_FRONT)
    m = make_doll()
    m.apply_scale(0.05)
    path = str(tmp_path / "muneco.stl")
    m.export(path)
    c = Controller()
    c.open_stl(path)
    assert c.session.project.front == "-Y"


def test_engine_defaults_do_not_change():
    assert S.Session().project.front == "+Y"
    assert Project().front == "+Y"
    assert Project.from_dict({}).front == "+Y"          # proyectos guardados sin el campo
