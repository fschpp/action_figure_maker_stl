"""Camino B, etapa 5: `Project.foot` y la CLI del pie (`afm extraer-pie`, `afm build --pie…`)."""
import dataclasses
import json
import os

import pytest

from afm import solids as S
from afm.hand import EndSpec
from afm.project import Project, demo_project
from afm.testfigure import make_doll

ANKLE = [(12.0, 0.0, 6.0), (7.0, 2.0, 6.0), (7.0, -2.0, 6.0)]       # plano horizontal del tobillo izquierdo (+X) del muñeco


def test_project_without_foot_is_unchanged():
    proj = demo_project()
    d = proj.to_dict()
    assert "foot" not in d and d.get("version", 1) == 1
    assert Project.from_dict(d).foot is None


def test_project_foot_roundtrip_and_version():
    proj = demo_project()
    proj.foot = EndSpec("pie.stl", tuple(ANKLE), join="giro", yaw=15.0, kind="pie")
    d = proj.to_dict()
    assert d["version"] == 2 and d["foot"]["kind"] == "pie"        # un motor anterior se negaría a abrirlo en vez de perder el pie
    back = Project.from_dict(json.loads(json.dumps(d)))
    assert back.foot == proj.foot and back.hand is None


def test_scale_geometry_scales_foot_points_only():
    proj = demo_project()
    proj.foot = EndSpec("pie.stl", tuple(ANKLE), kind="pie")
    proj.scale_geometry(2.0)
    assert proj.foot.points[0] == (24.0, 0.0, 12.0) and proj.foot.overlap == 0.5


@pytest.fixture(scope="module")
def doll_files(tmp_path_factory):
    d = tmp_path_factory.mktemp("cli_pie")
    stl = str(d / "muneco.stl")
    S.to_trimesh(S.to_manifold(make_doll())).export(stl)
    pf = str(d / "muneco.proyecto")
    demo_project().save(pf)
    return d, stl, pf


def test_extract_foot_then_build_with_it(doll_files, capsys):
    from afm.cli import main

    d, stl, pf = doll_files
    flat = [str(c) for q in ANKLE for c in q]
    rc = main(["extraer-pie", stl, pf, "--puntos", *flat, "--out", str(d / "pie")])
    out = capsys.readouterr().out
    assert rc == 0 and "Pie estándar guardado" in out and "tobillo Ø" in out
    assert os.path.exists(d / "pie" / "pie.stl")
    rc = main(["build", stl, pf, "--out", str(d / "out"), "--name", "fig", "--pie", str(d / "pie" / "pie.stl"),
               "--pie-puntos", *flat, "--pie-union", "giro"])
    assert rc == 0, capsys.readouterr()
    saved = Project.load(str(d / "out" / "fig.proyecto"))
    assert saved.foot is not None and saved.foot.kind == "pie" and saved.foot.join == "giro" and saved.foot.points[0] == ANKLE[0]
    names = os.listdir(d / "out" / "piezas")
    assert any(f == "fig_pie_izq.stl" for f in names) and any(f == "fig_pie_der.stl" for f in names), names


def test_build_pie_needs_ankle_points(doll_files):
    from afm.cli import main

    d, stl, pf = doll_files
    with pytest.raises(SystemExit):
        main(["build", stl, pf, "--out", str(d / "o"), "--pie", str(d / "pie" / "pie.stl")])


def test_bad_ankle_plane_is_reported_with_foot_words(doll_files, capsys):
    from afm.cli import main

    d, stl, pf = doll_files
    far = [str(c) for c in (60, 0, 70, 60, -2, 60, 60, 2, 60)]
    rc = main(["extraer-pie", stl, pf, "--puntos", *far, "--out", str(d / "pie_mal")])
    assert rc == 2 and "ERROR" in capsys.readouterr().err
