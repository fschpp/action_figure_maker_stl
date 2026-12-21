"""EngineSession: la API de bytes que usa el navegador (Pyodide). Corre con la figura sintética."""
import io
import json
import os
import zipfile

import pytest

from afm.testfigure import make_doll
from afm.webapi import EngineSession


def test_load_stl_reports_the_mesh_and_rejects_garbage():
    s = EngineSession()
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    r = s.load_stl(buf.getvalue())
    assert r["triangulos"] > 100 and 90 < r["alto_mm"] < 110
    with pytest.raises(ValueError):
        s.load_stl(b"esto no es un stl")
    s.close()


def test_load_stl_warns_about_heavy_meshes(monkeypatch):
    import afm.webapi as webapi
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    data = buf.getvalue()
    s = EngineSession()
    assert not any("triángulos" in a for a in s.load_stl(data)["avisos"])
    monkeypatch.setattr(webapi, "HEAVY_STL_TRIANGLES", 100)      # la muñeca supera este umbral
    avisos = s.load_stl(data)["avisos"]
    assert any("decimarlo" in a for a in avisos)
    s.close()


def test_decimate_loaded_reduces_keeping_height_and_requires_stl():
    pytest.importorskip("fast_simplification")
    import trimesh
    with pytest.raises(RuntimeError):
        EngineSession().decimate_loaded(500)
    heavy = make_doll().subdivide().subdivide()                 # ~16x los triángulos
    buf = io.BytesIO()
    heavy.export(buf, file_type="stl")
    s = EngineSession()
    info = s.load_stl(buf.getvalue())
    assert info["pesado"] is (info["triangulos"] > 15_000)
    r = s.decimate_loaded(2000)
    assert r["reducido"] and r["stl"] and r["triangulos"] < r["triangulos_antes"]
    assert abs(r["alto_mm"] - info["alto_mm"]) < 0.005 * info["alto_mm"]
    assert len(trimesh.load(io.BytesIO(r["stl"]), file_type="stl").faces) == r["triangulos"]
    assert s.decimate_loaded(10**6)["reducido"] is False          # ya es más chico que el objetivo
    with pytest.raises(ValueError):
        s.decimate_loaded(5)
    s.close()


def test_decimate_loaded_handles_open_meshes_keeping_height():
    """Figura real del dueño: no estanca. Con agujeros sueltos la decimación reduce, no rompe y mantiene el alto."""
    pytest.importorskip("fast_simplification")
    import numpy as np
    import trimesh
    heavy = make_doll().subdivide().subdivide()
    keep = np.ones(len(heavy.faces), bool)
    keep[np.random.default_rng(0).choice(len(heavy.faces), 60, replace=False)] = False
    buf = io.BytesIO()
    trimesh.Trimesh(heavy.vertices, heavy.faces[keep], process=False).export(buf, file_type="stl")
    s = EngineSession()
    info = s.load_stl(buf.getvalue())
    assert info["estanca"] is False and info["pesado"]
    r = s.decimate_loaded(10_000)
    assert r["reducido"] and r["triangulos"] < 0.5 * r["triangulos_antes"]
    assert abs(r["alto_mm"] - info["alto_mm"]) < 0.005 * info["alto_mm"]
    assert r["triangulos"] < 1.5 * 10_000                         # llega a ~el objetivo (medido: ~+20 %)
    s.close()


def test_decimate_loaded_says_when_the_reduction_falls_short(monkeypatch):
    fs = pytest.importorskip("fast_simplification")
    heavy = make_doll().subdivide().subdivide()
    buf = io.BytesIO()
    heavy.export(buf, file_type="stl")
    real = fs.simplify
    # la biblioteca real se detiene lejos del objetivo en algunas mallas: se simula pidiéndole el triple
    monkeypatch.setattr(fs, "simplify", lambda v, f, target_reduction, **kw: real(v, f, target_reduction=1 - 3 * (1 - target_reduction), **kw))
    s = EngineSession()
    info = s.load_stl(buf.getvalue())
    assert info["triangulos"] > 6000
    r = s.decimate_loaded(2000)
    assert r["reducido"] and r["reduccion_corta"] and r["triangulos"] > 3000
    assert any("se detuvo en" in a for a in r["avisos"]) and not any("conviene decimarlo" in a for a in r["avisos"])
    s.close()


def test_build_requires_a_loaded_stl():
    with pytest.raises(RuntimeError):
        EngineSession().build("{}")


def test_demo_returns_a_zip_with_the_parts_and_the_report():
    s = EngineSession()
    msgs = []
    r = s.demo(progress_cb=msgs.append)
    assert msgs, "el progreso debería informar etapas"
    z = zipfile.ZipFile(io.BytesIO(r["zip"]))
    assert sorted(z.namelist()) == r["archivos"]
    assert any(n.endswith(".stl") for n in r["archivos"]) and "muneco_informe.json" in r["archivos"]
    assert json.loads(z.read("muneco_informe.json"))["validacion"]["ok"] is True
    assert r["informe"]["validacion"]["ok"] is True
    s.close()


# --- M2: puntos elegidos sobre el STL crudo → marco de la figura; miembros desde 3 puntos --------------------------
def _odd_doll(tmp_path):
    """Muñeco en otras unidades (÷100) y fuera del origen: el caso en que el marco del archivo ≠ el de la figura."""
    from afm.testfigure import make_doll

    m = make_doll()
    m.apply_scale(0.01)
    m.apply_translation([5, 3, 2])
    p = tmp_path / "odd.stl"
    m.export(str(p))
    return p, m


def test_figure_frame_maps_file_points_into_the_normalized_figure(tmp_path):
    import numpy as np

    from afm.webapi import EngineSession

    p, m = _odd_doll(tmp_path)
    s = EngineSession()
    info = s.load_stl(p.read_bytes())
    assert info["z_arriba"] and not info["avisos"]
    fr = s.figure_frame()
    q = np.asarray(fr["k"]) * m.bounds + np.asarray(fr["offset"])
    # la caja del archivo cae sobre la de la figura normalizada: pies en z=0, coronilla en 100, centrada en X e Y
    assert np.allclose(q[:, 2], [0.0, 100.0], atol=1e-6)
    assert np.allclose(q[:, :2].sum(axis=0), 0.0, atol=1e-6)


def test_figure_frame_refuses_a_file_that_is_not_z_up(tmp_path):
    import numpy as np
    import pytest

    from afm.testfigure import make_doll
    from afm.webapi import EngineSession

    m = make_doll()
    m.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float))   # Y arriba
    p = tmp_path / "yup.stl"
    m.export(str(p))
    s = EngineSession()
    info = s.load_stl(p.read_bytes())
    assert info["z_arriba"] is False and info["avisos"]
    with pytest.raises(ValueError, match="Z arriba"):
        s.figure_frame()


def test_new_limb_on_symmetry_matches_the_desktop_session():
    """«Desde la simetría» (PLA-4): mismo miembro que `Session.add_limb_on_symmetry`, con el corte de su tipo o el pedido (PLA-12)."""
    import numpy as np

    from afm.gui.session import Session
    from afm.limbs import LimbSpec, cut_plane
    from afm.project import Project
    from afm.planes import Plane

    sess = Session(Project(symmetry=Plane.from_normal((0, 0, 0), (1, 0, 0), "simetría")))
    for kind, name, default in (("arm", "brazo", 12.0), ("leg", "pierna", 7.0)):
        web = EngineSession.new_limb_on_symmetry(name, kind)
        desk = sess.add_limb_on_symmetry(name, kind).to_dict()
        assert web == desk, (web, desk)
        spec = LimbSpec.from_dict(web)
        assert spec.cut_offset == default and spec.extrude == "outward"
        assert np.allclose(spec.plane.origin, 0) and np.allclose(spec.plane.normal, (1, 0, 0))
        assert np.allclose(cut_plane(spec).origin, (default, 0, 0)), "el plano de corte queda a `offset` mm del de simetría"
    assert EngineSession.new_limb_on_symmetry("brazo", "arm", 9.5)["cut_offset"] == 9.5
    assert EngineSession.new_limb_on_symmetry("brazo", "arm", None)["cut_offset"] == 12.0
    for bad in (0.2, 250, float("nan")):
        with pytest.raises(ValueError):
            EngineSession.new_limb_on_symmetry("brazo", "arm", bad)
    with pytest.raises(ValueError):
        EngineSession.new_limb_on_symmetry("x", "head")


def test_new_limb_defaults_and_collinear_points():
    import pytest

    from afm.limbs import LimbSpec
    from afm.webapi import EngineSession

    arm = EngineSession.new_limb("brazo", "arm", [0, 3, 0], [1, 3, 0], [0, 3, 1])
    leg = EngineSession.new_limb("pierna", "leg", [0, 3, 0], [1, 3, 0], [0, 3, 1])
    assert arm["extrude"] == "outward" and abs(arm["thickness"] - 12 * 1.653) < 1e-9
    assert leg["extrude"] == "symmetric" and leg["thickness"] == 100.0       # plano frontal: prisma simétrico
    assert arm["polygon"] == [] and arm["auto"] is True
    LimbSpec.from_dict(arm)                                                  # el JSON vuelve a leerse como LimbSpec
    side = EngineSession.new_limb("pierna", "leg", [7, 0, 0], [7, 1, 0], [7, 0, 1])
    assert side["extrude"] == "outward"                                       # plano de costado = la cara de contacto
    with pytest.raises(ValueError, match="colineales"):
        EngineSession.new_limb("x", "leg", [0, 0, 0], [1, 1, 1], [2, 2, 2])
    with pytest.raises(ValueError, match="arm"):
        EngineSession.new_limb("x", "head", [0, 0, 0], [1, 0, 0], [0, 1, 0])


def test_new_head_and_new_waist_from_three_points():
    import pytest

    from afm.head import HeadSpec
    from afm.waist import WaistSpec
    from afm.webapi import EngineSession

    # cuello: 2 puntos en la nuca y 1 bajo el mentón (plano casi horizontal, algo inclinado)
    head = EngineSession.new_head([-5, -5, 80], [5, -5, 80], [0, 5, 82])
    assert head["auto"] is True and head["pin_center"] is None and head["replacement_path"] is None
    assert HeadSpec.from_dict(head).plane.normal[2] > 0.9
    waist = EngineSession.new_waist([-8, 0, 50], [8, 0, 50], [0, 6, 50])
    assert WaistSpec.from_dict(waist).plane.normal[2] > 0.99 and waist["pin_on"] == "lower"
    # los mismos rechazos que la GUI de escritorio: plano vertical, de costado o con puntos colineales
    with pytest.raises(ValueError, match="vertical"):
        EngineSession.new_head([0, 0, 0], [1, 0, 0], [0, 0, 1])
    with pytest.raises(ValueError, match="costado"):
        EngineSession.new_waist([0, 0, 50], [0, 1, 50], [1, 0, 53])
    with pytest.raises(ValueError, match="colineales"):
        EngineSession.new_waist([0, 0, 0], [1, 1, 1], [2, 2, 2])


# --- preview_pose: figura generada con la cadera en otro ángulo (slider de la página) -----------------------------
def test_preview_pose_rotates_the_legs_and_keeps_the_body():
    import numpy as np
    import pytest

    from afm.webapi import EngineSession

    s = EngineSession()
    with pytest.raises(RuntimeError, match="generar"):
        s.preview_pose(0)
    s.demo()

    def verts(pose, name):
        return np.frombuffer(pose["piezas"][name]["v"], np.float32).reshape(-1, 3)

    p0, p90, p_big = s.preview_pose(0), s.preview_pose(90), s.preview_pose(500, collisions=False)
    assert {"torso", "pierna_izq", "pierna_der"} <= set(p90["piezas"])
    assert p_big["angulo"] == 95.0                                    # sit_angle 90° + margen 5°
    assert p_big["colisiones"] == {}                                  # sin `collisions` no se calcula
    for pose in (p0, p90):
        i = np.frombuffer(pose["piezas"]["pierna_izq"]["i"], np.uint32)
        assert i.size % 3 == 0 and i.max() < len(verts(pose, "pierna_izq"))
    assert np.allclose(verts(p0, "torso"), verts(p90, "torso"))       # el torso no se mueve
    a, b = verts(p0, "pierna_izq"), verts(p90, "pierna_izq")
    assert abs(a[:, 1].mean() - b[:, 1].mean()) > 5 or abs(a[:, 2].mean() - b[:, 2].mean()) > 5   # la pierna giró
    assert p0["colisiones"] == {} and p90["colisiones"] == {}         # el recorrido libre de la demo no choca
    assert np.allclose(verts(p90, "pierna_der")[:, 0].mean(), -verts(p90, "pierna_izq")[:, 0].mean(), atol=1e-3)  # espejo


# --- M3: datos del editor de polígonos 2D ------------------------------------------------------------------------
def _doll_session():
    s = EngineSession()
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    s.load_stl(buf.getvalue())
    return s


def test_limb_editor_gives_plane_background_polygon_and_proposal():
    import numpy as np

    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    for l in d["limbs"]:
        if l["kind"] == "leg":
            l["polygon"] = []
    r = s.limb_editor(d, "pierna")
    u, v, n = (np.array(r[k]) for k in ("u", "v", "normal"))
    assert abs(u @ v) < 1e-9 and abs(np.linalg.norm(np.cross(u, v)) - 1) < 1e-9 and abs(abs(n @ np.cross(u, v)) - 1) < 1e-9
    assert r["silueta"] and len(r["silueta"][0]["exterior"]) >= 3 and r["polygon"] == []
    assert r["propuesta"] and len(r["propuesta"]) >= 3 and r["aviso"] is None
    # el polígono propuesto (u, v) vuelve a 3D sobre el plano: la misma pasada que hace la página
    world = np.array(r["origin"]) + np.outer(np.array(r["propuesta"])[:, 0], u) + np.outer(np.array(r["propuesta"])[:, 1], v)
    assert np.allclose((world - np.array(r["origin"])) @ n, 0, atol=1e-9)
    s.close()


def test_limb_editor_returns_the_existing_polygon_and_explains_when_it_cannot_propose():
    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    r = s.limb_editor(d, "brazo")                 # el brazo del muñeco: con polígono; no hay tramo libre para proponer
    assert len(r["polygon"]) == 4 and r["propuesta"] is None and "a mano" in r["aviso"]
    assert s.limb_editor(d, "brazo", propose=False)["aviso"] is None
    with pytest.raises(ValueError, match="no tiene un miembro"):
        s.limb_editor(d, "alas")
    with pytest.raises(RuntimeError):
        EngineSession().limb_editor(d, "brazo")
    s.close()


def test_make_test_coupons_zip_matches_the_cli(tmp_path):
    from afm import cli
    s = EngineSession()
    r = s.make_test_coupons("hongo", clearances=[0.4], deltas=[0.0])
    assert r["archivos"] == ["probetas.3mf", "probetas.json", "probetas.stl", "probetas.txt"] and r["texto"]
    z = zipfile.ZipFile(io.BytesIO(r["zip"]))
    assert cli.main(["probe", "--out", str(tmp_path), "--clearances", "0.4", "--deltas", "0"]) == 0
    assert z.read("probetas.stl") == (tmp_path / "probetas.stl").read_bytes()
    assert z.read("probetas.txt") == (tmp_path / "probetas.txt").read_bytes()
    with pytest.raises(ValueError):
        s.make_test_coupons("nada")
    s.close()


def test_trim_editor_symmetry_plane_and_limb_plane():
    import numpy as np

    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    r = s.trim_editor(d)
    assert r["plano"] == "simetria" and np.allclose(r["origin"], 0) and np.allclose(r["normal"], [1, 0, 0])
    u, v = np.array(r["u"]), np.array(r["v"])
    assert abs(u @ v) < 1e-9 and r["silueta"] and len(r["silueta"][0]["exterior"]) >= 3
    r2 = s.trim_editor(d, "pierna")
    assert r2["plano"] == "pierna" and r2["silueta"]
    with pytest.raises(ValueError, match="no tiene un miembro"):
        s.trim_editor(d, "alas")
    with pytest.raises(RuntimeError):
        EngineSession().trim_editor(d)
    s.close()


def test_a_trim_drawn_in_uv_on_the_symmetry_plane_cuts_the_torso():
    """Lo que hace la página: polígono (u, v) → 3D → `project.trims` → el build lo resta del torso."""
    import numpy as np

    from afm.planes import Plane
    from afm.project import Project, demo_project
    from afm.trims import Trim

    s = _doll_session()
    r = s.trim_editor(demo_project().to_dict())
    pl = Plane.from_normal(r["origin"], r["normal"], "simetría")
    assert np.allclose(pl.u, r["u"]) and np.allclose(pl.v, r["v"])      # la página usa u, v del motor: tienen que coincidir
    sil = np.array(r["silueta"][0]["exterior"])
    c = sil.mean(axis=0)
    uv = np.array([[c[0] - 6, c[1] - 6], [c[0] + 6, c[1] - 6], [c[0] + 6, c[1] + 6], [c[0] - 6, c[1] + 6]])
    world = np.array(r["origin"]) + np.outer(uv[:, 0], r["u"]) + np.outer(uv[:, 1], r["v"])
    t = Trim("torso", pl, world, distance=40.0, symmetric=True, op="subtract")
    prj = Project.from_dict(demo_project().to_dict())
    prj.trims = [t]
    back = Project.from_dict(json.loads(json.dumps(prj.to_dict())))
    assert len(back.trims) == 1 and back.trims[0].op == "subtract" and np.allclose(back.trims[0].polygon, world)
    # y el build del motor lo aplica de verdad: el torso pierde volumen
    import trimesh

    def torso_volume(project):
        z = zipfile.ZipFile(io.BytesIO(s_.build(project)["zip"]))
        name = next(n for n in z.namelist() if n.lower().endswith(".stl") and "torso" in n.lower())
        return abs(trimesh.load(io.BytesIO(z.read(name)), file_type="stl").volume)

    s_ = s
    v0 = torso_volume(demo_project().to_dict())
    v1 = torso_volume(json.loads(json.dumps(prj.to_dict())))
    assert v1 < v0 - 50, (v0, v1)
    s.close()


def test_load_stl_rejects_files_over_the_browser_limits(monkeypatch):
    import afm.webapi as webapi
    s = EngineSession()
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    monkeypatch.setattr(webapi, "MAX_STL_BYTES", 1000)
    with pytest.raises(ValueError, match="el máximo en el navegador es"):
        s.load_stl(buf.getvalue())
    monkeypatch.setattr(webapi, "MAX_STL_BYTES", 10**9)
    monkeypatch.setattr(webapi, "MAX_STL_TRIANGLES", 100)
    with pytest.raises(ValueError, match="triángulos"):
        s.load_stl(buf.getvalue())
    assert s._stl_path is None                      # el rechazo no deja un STL a medio cargar
    s.close()


# --- D2: archivos que el proyecto cita por ruta (cabeza de reemplazo, mano, pie) ------------------------------------
def _project_with_head(path="/home/sa/Desktop/proyectos/sucre/sucre_cabeza.stl", **extra):
    from afm.project import demo_project

    d = demo_project().to_dict()
    d["head"]["replacement_path"] = path
    d.update(extra)
    return d


def _sphere_stl(radius=7.0) -> bytes:
    import trimesh

    buf = io.BytesIO()
    trimesh.creation.icosphere(subdivisions=2, radius=radius).export(buf, file_type="stl")
    return buf.getvalue()


def test_project_files_lists_what_the_project_cites_and_whether_it_is_attached():
    s = EngineSession()
    d = _project_with_head()
    r = s.project_files(json.dumps(d))
    assert [(a["archivo"], a["adjunto"]) for a in r["archivos"]] == [("sucre_cabeza.stl", False)]
    assert r["bloqueos"] == [] and r["avisos"] == []
    s.add_files({"sucre_cabeza.stl": b"x"})
    assert s.project_files(d)["archivos"][0]["adjunto"] is True
    s.close()


def test_project_files_sees_windows_paths_and_the_hand_measures_file():
    s = EngineSession()
    d = _project_with_head(path="C:\\figuras\\sucre\\cabeza.stl")
    d["hand"] = {"path": "C:\\manos\\mano_std.stl"}
    nombres = [(a["archivo"], a["opcional"]) for a in s.project_files(d)["archivos"]]
    assert nombres == [("cabeza.stl", False), ("mano_std.stl", False), ("mano_std.mano.json", True)]
    s.close()


def test_add_files_keeps_only_the_basename_and_refuses_oversize(monkeypatch):
    import afm.webapi as webapi

    s = EngineSession()
    r = s.add_files({"../../etc/passwd.stl": b"abc", "C:\\x\\cabeza.stl": b"def"})
    assert r["adjuntos"] == ["cabeza.stl", "passwd.stl"]
    assert all(p.startswith(s._adj) for p in (os.path.join(s._adj, n) for n in r["adjuntos"]))
    with pytest.raises(ValueError):
        s.add_files({"": b"x"})
    monkeypatch.setattr(webapi, "MAX_STL_BYTES", 10)
    with pytest.raises(ValueError, match="pesa"):
        s.add_files({"grande.stl": b"x" * 11})
    with pytest.raises(ValueError, match="suman demasiado"):
        s.add_files({"a.stl": b"x" * 9, "b.stl": b"x" * 9, "c.stl": b"x" * 9})
    s.close()


def test_build_tells_which_file_to_attach_before_doing_any_work():
    s = EngineSession()
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    s.load_stl(buf.getvalue())
    with pytest.raises(ValueError, match=r"adjuntar.*«sucre_cabeza\.stl»"):
        s.build(_project_with_head())
    s.close()


def test_build_refuses_what_changes_the_figure_and_warns_about_color():
    s = EngineSession()
    s.add_files({"sucre_cabeza.stl": _sphere_stl()})
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    s.load_stl(buf.getvalue())
    with pytest.raises(ValueError, match="catálogo"):
        s.build(_project_with_head(parts={"brazo_izq": {"ref": "x", "linea": "y"}}))
    with pytest.raises(ValueError, match="accesorios"):
        s.build(_project_with_head(accesorios=[{"ref": "espada"}]))
    d, avisos = s._attach_paths(_project_with_head(color={"source_path": "/home/sa/sucre.fbx", "roles": "/home/sa/sucre.color.npz"}))
    assert any("color" in a for a in avisos) and "color" not in d
    assert d["head"]["replacement_path"] == os.path.join(s._adj, "sucre_cabeza.stl")
    s.close()


def test_build_with_an_attached_replacement_head_uses_the_attached_copy():
    s = EngineSession()
    s.add_files({"sucre_cabeza.stl": _sphere_stl()})
    buf = io.BytesIO()
    make_doll().export(buf, file_type="stl")
    s.load_stl(buf.getvalue())
    r = s.build(_project_with_head())
    assert r["informe"]["validacion"]["ok"] is True
    assert any("cabeza" in n for n in r["archivos"]) and r["avisos"] == []
    s.close()


def test_new_project_is_the_desktop_default_and_survives_a_roundtrip():
    from afm.project import Project

    d = EngineSession.new_project()
    assert d == Project().to_dict() == Project.from_dict(d).to_dict()
    assert d["symmetry"] is None and d["limbs"] == [] and d["front"] == "+Y"
    json.dumps(d)                      # llega a la página como JSON


def test_a_new_project_with_the_pieces_picked_in_the_viewer_builds_the_doll():
    """El flujo del escritorio en la web: STL solo → proyecto nuevo + planos elegidos (los de demo_project) → figura."""
    from afm.project import demo_project

    d = EngineSession.new_project()
    demo = demo_project().to_dict()
    for k in ("symmetry", "limbs", "head"):
        d[k] = demo[k]
    s = _doll_session()
    r = s.build(d, name="nueva")
    assert any(n.endswith(".stl") for n in r["archivos"]) and "validacion" in r["informe"]
    with zipfile.ZipFile(io.BytesIO(r["zip"])) as z:
        assert any(n.endswith(".stl") for n in z.namelist())
    s.close()


def test_params_changed_in_the_page_reach_the_build():
    """Lo que escribe el paso «Parámetros» de la página (pasador completo, booleano, clic parcial) lo usa el motor."""
    from afm.project import demo_project

    d = EngineSession.new_project()
    demo = demo_project().to_dict()
    for k in ("symmetry", "limbs", "head"):
        d[k] = demo[k]
    d["params"] = {**d["params"], "clearance": 0.6, "hip_pin": {"shaft_d": 5.0, "shaft_len": 4.1, "head_d": 7.0, "head_h": 2.5},
                   "detent": {"n_notches": 6}}
    s = _doll_session()
    r = s.build(d, name="params")
    assert any(n.endswith(".stl") for n in r["archivos"])
    with zipfile.ZipFile(io.BytesIO(r["zip"])) as z:
        echoed = json.loads(z.read("params.proyecto"))["params"]
    assert echoed["clearance"] == 0.6 and echoed["hip_pin"]["head_d"] == 7.0
    s.close()


def test_export_options_orient_and_flat_reach_the_export():
    """«Apoyar en la cama» y «imprimir sin soportes» de «Generar» (como en el escritorio) llegan al export del motor."""
    from afm.project import demo_project

    s = _doll_session()
    plain = s.build(demo_project().to_dict(), name="a")
    assert not {"orientacion", "sin_soportes"} & set(plain["informe"]["archivos"])
    oriented = _doll_session().build(demo_project().to_dict(), name="b", orient=True)
    assert "orientacion" in oriented["informe"]["archivos"] and "sin_soportes" not in oriented["informe"]["archivos"]
    flat = _doll_session().build(demo_project().to_dict(), name="c", orient=True, flat=True, fill_hip=True)
    sin = flat["informe"]["archivos"]
    assert sin["sin_soportes"]["corte_sobre_cola_mm"] == 1.0 and "orientacion" in sin       # el corte es `Params.flat_depth`


def test_scale_project_rescales_the_geometry_like_the_desktop():
    """FIG-3: cambiar la altura de la figura multiplica planos, siluetas y recortes por k y deja las medidas absolutas (pasadores, holgura)."""
    from afm.project import demo_project

    proj = demo_project()
    d0 = proj.to_dict()
    h0 = d0["params"]["ref_height"]
    d1 = EngineSession.scale_project(d0, h0 * 1.5)
    assert d1["params"]["ref_height"] == pytest.approx(h0 * 1.5)
    assert d1["symmetry"]["origin"] == pytest.approx([c * 1.5 for c in d0["symmetry"]["origin"]])
    assert d1["limbs"][0]["plane"]["origin"] == pytest.approx([c * 1.5 for c in d0["limbs"][0]["plane"]["origin"]])
    flat = lambda poly: [x for v in poly for x in v]       # noqa: E731
    assert flat(d1["limbs"][0]["polygon"]) == pytest.approx([x * 1.5 for x in flat(d0["limbs"][0]["polygon"])])
    assert d1["params"]["clearance"] == d0["params"]["clearance"]                     # absoluto: no se escala
    assert flat(EngineSession.scale_project(json.dumps(d0), h0)["limbs"][0]["polygon"]) == pytest.approx(flat(d0["limbs"][0]["polygon"]))   # misma altura: nada
    for bad in (10, 401, float("nan")):
        with pytest.raises(ValueError, match="entre 20 y 400"):
            EngineSession.scale_project(d0, bad)


def test_auto_fix_tolerances_rebuilds_with_the_fixed_hip_pin_and_reports_it(monkeypatch):
    """«Corregir tolerancias automáticamente» (GEN-3): con la casilla en el proyecto el motor llama a `hip_pin_gap_fix` y, si da una
    solución, vuelve a generar con ese `hip_pin`; el informe dice qué cambió y el .proyecto guardado lleva el pasador nuevo."""
    import dataclasses

    from afm import pipeline as P
    from afm.project import demo_project

    calls = []
    real = P.hip_pin_gap_fix

    def fake(res, p, limbs):
        calls.append(p.hip_pin)
        if len(calls) > 1:
            return None
        new = dataclasses.replace(p.hip_pin, shaft_len=p.hip_pin.shaft_len - 0.5)
        return {"antes": p.hip_pin, "piernas": {"pierna": 0.4}, "resuelto": True, "motivo": "", "pin": new, "separacion_despues": 1.2}

    monkeypatch.setattr(P, "hip_pin_gap_fix", fake)
    # sin la casilla ni se mira
    s = _doll_session()
    off = s.build(demo_project().to_dict(), name="off")
    assert calls == [] and "auto_fix" not in off["informe"]
    d = demo_project().to_dict()
    d["params"] = {**d["params"], "auto_fix_tolerances": True}
    r = _doll_session().build(d, name="on")
    fix = r["informe"]["auto_fix"]
    assert fix["resuelto"] and fix["validacion_ok"] and fix["despues"]["shaft_len"] == pytest.approx(fix["antes"]["shaft_len"] - 0.5)
    assert len(calls) == 1                                      # una sola mirada: tras corregir se genera de nuevo, sin volver a corregir
    with zipfile.ZipFile(io.BytesIO(r["zip"])) as z:
        saved = json.loads(z.read("on.proyecto"))["params"]
    assert saved["hip_pin"]["shaft_len"] == fix["despues"]["shaft_len"] and saved["auto_fix_tolerances"] is True
    monkeypatch.setattr(P, "hip_pin_gap_fix", real)


# --- idioma del motor (HDR-7): lo que el motor dice sale en el idioma que pide la página y el código no depende de las palabras ---
@pytest.fixture
def language():
    from afm.i18n import get_language, set_language
    before = get_language()
    yield set_language
    set_language(before)


def test_engine_messages_follow_the_language(language):
    said = {}
    for lang in ("es", "en", "pt"):
        language(lang)
        s = EngineSession()
        with pytest.raises(ValueError) as exc:
            s.load_stl(b"abc")
        said[lang] = str(exc.value)
        s.close()
    assert len(set(said.values())) == 3 and "malla de triángulos" in said["es"] and "triangle mesh" in said["en"] and "malha de triângulos" in said["pt"]


def test_referenced_files_do_not_depend_on_the_words(language):
    from afm.webapi import _referenced_files
    data = {"hand": {"path": "/x/mano.stl"}}
    language("es")
    es = _referenced_files(data)
    language("en")
    en = _referenced_files(data)
    assert [e[1:] for e in es] == [e[1:] for e in en]                       # mismo archivo, opcional, campo y marca de medidas
    assert es[0][0] != en[0][0] and en[1][0] == "standard hand (measurements)" and en[1][4] is True


@pytest.mark.parametrize("lang, corta", [("es", "se detuvo en"), ("en", "stopped at"), ("pt", "parou em")])
def test_heavy_warning_is_removed_by_identity_not_by_a_word(language, monkeypatch, lang, corta):
    import afm.webapi as webapi
    fs = pytest.importorskip("fast_simplification")
    language(lang)
    monkeypatch.setattr(webapi, "HEAVY_STL_TRIANGLES", 1000)          # para que la malla de la prueba ya sea «pesada» al cargarla
    heavy = make_doll().subdivide().subdivide()
    buf = io.BytesIO()
    heavy.export(buf, file_type="stl")
    real = fs.simplify
    monkeypatch.setattr(fs, "simplify", lambda v, f, target_reduction, **kw: real(v, f, target_reduction=1 - 3 * (1 - target_reduction), **kw))
    s = EngineSession()
    info = s.load_stl(buf.getvalue())
    assert webapi._aviso_pesado(info["triangulos"]) in info["avisos"]
    r = s.decimate_loaded(2000)
    assert r["reduccion_corta"] and any(corta in a for a in r["avisos"])
    assert webapi._aviso_pesado(r["triangulos"]) not in r["avisos"] and not any(a.startswith(webapi._aviso_pesado(0)[:20]) for a in r["avisos"])
    s.close()


@pytest.mark.parametrize("lang, lugar, siempre", [("es", "Hombro", "El de siempre"), ("en", "Shoulder", "Default"), ("pt", "Ombro", "O de sempre")])
def test_joint_profile_lists_the_slots_types_and_fields_of_the_desktop_panel(language, lang, lugar, siempre):
    from afm.gui import joint_profile as JP
    language(lang)
    d = EngineSession.joint_profile(None)
    assert [s["slot"] for s in d["slots"]] == ["hombro", "cadera", "codo", "rodilla", "biceps", "muslo", "canilla", "tobillo"]
    assert d["default_label"] == siempre and d["slots"][0]["label"] == lugar and d["title"] and d["help"]
    by = {s["slot"]: {t["id"]: t for t in s["types"]} for s in d["slots"]}
    assert set(by["hombro"]) == {"ball", "ball_swivel", "detent", "mushroom"} and set(by["biceps"]) == {"swivel"}
    assert "pin_hinge" not in by["codo"]                                  # pide piezas sueltas: solo si la línea las permite
    assert "pin_hinge" in {t["id"] for s in EngineSession.joint_profile({"allow_loose_pieces": True})["slots"] if s["slot"] == "codo" for t in s["types"]}
    f = {x["name"]: x for x in by["hombro"]["ball"]["fields"]}["ball_d"]     # lo mismo que el controlador de escritorio
    assert (f["kind"], f["default"], f["lo"], f["hi"], f["label"]) == ("float", 7.0, 4.0, 12.0, JP.field_label("ball_d"))
    json.dumps(d)                                                           # viaja como JSON al navegador


def test_joint_profile_accepts_params_as_text_and_rejects_a_bad_profile():
    d = EngineSession.joint_profile(json.dumps({"allow_loose_pieces": True}))
    assert any(t["id"] == "pin_hinge" for s in d["slots"] for t in s["types"])
    with pytest.raises(ValueError):
        EngineSession.joint_profile({"joints": {"codo": {"params": {}}}})   # falta el «type»


def test_new_joint_matches_the_desktop_session_and_rejects_bad_planes():
    from afm.gui.session import Session
    from afm.limbs import LimbSpec
    from afm.project import Project
    arm = EngineSession.new_limb("brazo", "arm", [5, 0, 60], [5, 10, 60], [5, 0, 70])
    proj = Project()
    proj.limbs = [LimbSpec.from_dict(arm)]
    pts = [[0, 0, 40], [10, 0, 40], [0, 10, 40]]
    j = EngineSession.new_joint(proj.to_dict(), "brazo", *pts)
    ref = Session(Project.from_dict(proj.to_dict())).add_joint("brazo", Session.plane_from_points(pts, "articulación"), anchor=[10 / 3, 10 / 3, 40])
    assert j == ref.to_dict() and j["name"] == "codo" and j["limb"] == "brazo" and j["kind"] == "elbow"
    assert j["plane"]["normal"] == [0.0, 0.0, 1.0] and j["axis_center"][2] > 40
    json.dumps(j)
    with pytest.raises(ValueError):
        EngineSession.new_joint(proj.to_dict(), "alas", *pts)                                   # miembro inexistente
    with pytest.raises(ValueError):
        EngineSession.new_joint(proj.to_dict(), "brazo", [0, 0, 0], [10, 0, 0], [0, 0, 10])      # plano vertical: no sirve de articulación
    proj.joints = [Session(Project.from_dict(proj.to_dict())).add_joint("brazo", Session.plane_from_points(pts, "a"))]
    with pytest.raises(ValueError):
        EngineSession.new_joint(proj.to_dict(), "brazo", *pts)                                  # ya tiene articulación


def test_limb_editor_serves_the_second_and_third_silhouette_like_the_desktop_session():
    import numpy as np

    from afm.gui.session import Session
    from afm.project import Project, demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    r2 = s.limb_editor(d, "pierna", propose=True, which=2)
    r3 = s.limb_editor(d, "pierna", propose=True, which=3)
    assert r2["which"] == 2 and r2["plane_name"] in ("frente", "costado") and r2["polygon"] == []
    assert r3["which"] == 3 and r3["plane_name"] == "arriba" and np.allclose(r3["normal"], [0, 0, 1])
    assert r2["silueta"] and (r2["propuesta"] is None or len(r2["propuesta"]) >= 3)
    sess = Session(Project.from_dict(d))
    sess.load(s._stl_path, crown_z=sess.project.crown_z)
    ref2 = sess.cross_plane("pierna")                                # el mismo plano que el escritorio
    assert np.allclose(r2["origin"], ref2.origin) and np.allclose(r2["normal"], ref2.normal)
    with pytest.raises(ValueError, match="which"):
        s.limb_editor(d, "pierna", which=4)
    s.close()


def test_apply_limb_cut_matches_set_limb_cross_and_cross2():
    import numpy as np

    from afm.gui.session import Session
    from afm.project import Project, demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    poly = [[-12, 0, 5], [12, 0, 5], [12, 0, 45], [-12, 0, 45]]
    leg = s.apply_limb_cut(d, "pierna", 2, poly)
    sess = Session(Project.from_dict(d))
    sess.load(s._stl_path, crown_z=sess.project.crown_z)
    sess.set_limb_cross("pierna", np.asarray(poly, float))
    assert leg == sess.limb("pierna").to_dict() and leg["cross"]["polygon"] == [list(map(float, p)) for p in poly]
    # con el plano en que se dibujó: se respeta aunque la sesión daría otro (la 3.ª depende de la silueta principal)
    top = {"origin": [0, 0, 11.0], "normal": [0, 0, 1], "name": "arriba"}
    arm = s.apply_limb_cut(d, "brazo", 3, [[0, -5, 11], [8, -5, 11], [8, 5, 11], [0, 5, 11]], top)
    assert arm["cross2"]["plane"]["origin"] == [0.0, 0.0, 11.0] and len(arm["cross2"]["polygon"]) == 4
    for bad in (1, 4):
        with pytest.raises(ValueError, match="which"):
            s.apply_limb_cut(d, "pierna", bad, poly)
    with pytest.raises(ValueError, match="no tiene un miembro"):
        s.apply_limb_cut(d, "alas", 2, poly)
    with pytest.raises(RuntimeError):
        EngineSession().apply_limb_cut(d, "pierna", 2, poly)
    json.dumps(leg)
    s.close()


def test_pin_editor_gives_the_contact_face_like_the_desktop_pin_mode():
    import numpy as np

    from afm.gui.session import Session
    from afm.project import Project, demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    r = s.pin_editor(d, "brazo")
    sess = Session(Project.from_dict(d))
    sess.load(s._stl_path, crown_z=sess.project.crown_z)
    prev = sess.pin_preview("brazo", allow_small=True)
    assert np.allclose(r["origin"], prev.plane.origin) and np.allclose(r["normal"], prev.plane.normal)
    assert r["face"] and len(r["face"][0]["exterior"]) >= 4 and r["auto"] is True
    assert np.allclose(r["center"], prev.project(prev.default_center))
    pin = sess.pin_spec("brazo")
    assert r["pin"]["shaft_d"] == pin.shaft_d and r["keys"]["shaft_d"] == "shoulder_pin.shaft_d"
    assert r["widest"]["d"] > 0 and r["lo_shaft"] > 0 and r["min_wall"] == sess.project.params.min_wall
    leg = s.pin_editor(d, "pierna")
    assert leg["keys"]["head_d"] == "hip_pin.head_d"
    # un centro elegido en el proyecto se devuelve (en u, v de la cara) y deja de ser «automático»
    world = prev.plane.to_world(np.array([[prev.project(prev.default_center)[0] + 0.5, prev.project(prev.default_center)[1]]]))[0]
    for l in d["limbs"]:
        if l["name"] == "brazo":
            l["pin_center"] = world.tolist()
    r2 = s.pin_editor(d, "brazo")
    assert r2["auto"] is False and abs(r2["center"][0] - (r["center"][0] + 0.5)) < 1e-6
    with pytest.raises(ValueError):
        s.pin_editor(d, "alas")
    with pytest.raises(RuntimeError):
        EngineSession().pin_editor(d, "brazo")
    s.close()


def test_pin_fix_proposes_a_smaller_pin_and_needs_no_mesh():
    face = [{"exterior": [[0, 0], [6, 0], [6, 6], [0, 6], [0, 0]], "holes": []}]
    s = EngineSession()
    r = s.pin_fix(face, [3, 3], 5.0, 9.0, 0.8, 1.0, 2.0)               # Ø5 en una cara de 6×6: no deja pared
    assert r["proposal"] is not None and r["proposal"]["shaft_d"] < 5.0 and r["proposal"]["room"] == pytest.approx(6.0)
    assert r["proposal"]["head_d"] == pytest.approx(round(9.0 * r["proposal"]["shaft_d"] / 5.0, 1))
    ok = s.pin_fix(face, [3, 3], 2.0, 4.0, 0.8)                         # ya entra: la propuesta es el mismo pasador
    assert ok["proposal"]["shaft_d"] == 2.0 and ok["proposal"]["moved_mm"] == 0.0 or ok["proposal"]["moved_mm"] < 1e-6
    far = s.pin_fix(face, [30, 30], 2.0, 4.0, 0.8)
    assert far["proposal"] is None and far["reason"] == "no_toca"
    low = s.pin_fix(face, [3, 3], 5.0, 9.0, 0.8, 5.0, 9.0)
    assert low["proposal"] is None and low["reason"] == "bajo_minimo"


def test_pin_aim_reads_the_catalog_for_the_imán_and_the_heat_map(tmp_path):
    import os

    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    assert s.pin_editor(d, "brazo")["aim"] is None                       # sin catálogo: el editor anda igual, solo sin la mira
    with pytest.raises(ValueError, match="catálogo"):
        s.pin_aim("read", [0, 0])
    root = os.path.join(os.path.dirname(__file__), "..", "catalogo", "ejemplo")
    files = {}
    for r, _d, fs in os.walk(root):
        for fn in fs:
            with open(os.path.join(r, fn), "rb") as f:
                files[os.path.relpath(os.path.join(r, fn), root).replace(os.sep, "/")] = f.read()
    s.add_catalog(files)
    s.catalog_add(d, "fig_a")
    s.catalog_add(d, "fig_b")                                             # otra figura con el mismo corte: el catálogo tiene con qué comparar
    ed = s.pin_editor(d, "brazo", figure="muneco")
    assert ed["aim"]["catalogo"] and ed["aim"]["lectura"]["nivel"] in ("ok", "aviso", "no")
    assert "/" in ed["aim"]["lectura"]["contador"] or ed["aim"]["lectura"]["contador"] == ""
    rd = s.pin_aim("read", ed["center"])["lectura"]
    assert rd["nivel"] == ed["aim"]["lectura"]["nivel"]
    snap = s.pin_aim("snap", ed["center"])["lectura"]
    assert snap is None or (len(snap["uv"]) == 2 and snap["nivel"] in ("ok", "aviso", "no"))
    heat = s.pin_aim("heat")["puntos"]
    assert heat and set(heat) <= {"ok", "aviso", "no", "sin_catalogo"} and all(len(p) == 2 for v in heat.values() for p in v)
    shrunk = s.pin_aim("read", ed["center"], shaft_d=ed["pin"]["shaft_d"] / 2, head_d=ed["pin"]["head_d"] / 2, pre="shoulder_pin")["lectura"]
    assert shrunk["nivel"] in ("ok", "aviso", "no")                      # mide con el pasador «achicado» sin guardar
    with pytest.raises(ValueError):
        s.pin_aim("zzz", ed["center"])
    s.close()


def test_joint_pin_editor_serves_the_neck_and_waist_faces_on_their_line():
    import numpy as np

    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    d["waist"] = EngineSession.new_waist([-5, -5, 60], [5, -5, 60], [0, 5, 60])
    for lugar in ("cuello", "cintura"):
        r = s.joint_pin_editor(d, lugar)
        p0, dd = np.array(r["line"]["p0"]), np.array(r["line"]["d"])
        assert r["face"] and r["tipo"] == lugar and r["auto"] is True and abs(np.linalg.norm(dd) - 1) < 1e-9 and r["span"][1] > r["span"][0]
        for uv in (r["center"], r["default"], r["widest"]["uv"]):               # todo sobre la recta x = 0 del plano
            w = np.array(r["origin"]) + uv[0] * np.array(r["u"]) + uv[1] * np.array(r["v"])
            assert abs(w[0]) < 1e-6, (lugar, w)
        assert r["keys"]["shaft_d"] == ("neck_pin.shaft_d" if lugar == "cuello" else "waist_pin.shaft_d") and r["widest"]["d"] > 0
        assert np.dot(np.array(r["u"]) * dd[0] + np.array(r["v"]) * dd[1], [0, 1, 0]) > 0      # d apunta hacia adelante (+Y)
    d2 = demo_project().to_dict()
    d2["head"] = None
    with pytest.raises(ValueError, match="plano del cuello"):
        s.joint_pin_editor(d2, "cuello")
    with pytest.raises(ValueError, match="plano de la cintura"):
        s.joint_pin_editor(demo_project().to_dict(), "cintura")
    d3 = dict(d)
    d3["limbs"] = [dict(m, polygon=[]) for m in d["limbs"]]
    with pytest.raises(ValueError, match="silueta de cada miembro"):          # sin las siluetas no hay torso: error legible y no un fallo de numpy
        s.joint_pin_editor(d3, "cintura")
    with pytest.raises(ValueError):
        s.joint_pin_editor(d, "mano")
    # un centro elegido se devuelve sobre la recta y deja de ser automático
    r = s.joint_pin_editor(d, "cuello")
    t0 = np.array(r["center"]) + np.array(r["line"]["d"]) * 0.7
    w = np.array(r["origin"]) + t0[0] * np.array(r["u"]) + t0[1] * np.array(r["v"])
    d["head"]["pin_center"] = w.tolist()
    r2 = s.joint_pin_editor(d, "cuello")
    assert r2["auto"] is False and np.allclose(r2["center"], t0, atol=1e-6)
    s.close()


def test_pivot_preview_simulates_the_hip_and_the_shoulder_turn():
    from afm.project import demo_project

    s = _doll_session()
    d = demo_project().to_dict()
    with pytest.raises(RuntimeError, match="simular el giro"):
        s.pivot_flex(10)
    msgs = []
    r = s.pivot_preview(d, "pierna", progress_cb=msgs.append)
    assert r["tipo"] == "leg" and r["mecanismo"] in ("hongo", "clic") and r["tallado_mm3"] > 0 and msgs
    lo, hi = r["rango"]
    assert hi > lo and r["flex"] == hi and set(r["piezas"]) == {"torso", "pierna"}
    assert len(r["piezas"]["torso"]["v"]) % 12 == 0 and len(r["piezas"]["pierna"]["i"]) % 12 == 0
    g = s.pivot_flex(lo)                                              # girar es barato y solo trae el miembro
    assert g["flex"] == lo and set(g["piezas"]) == {"pierna"} and g["colision_mm3"] == 0
    assert s.pivot_flex(hi + 500)["flex"] == hi                       # el ángulo se encierra en el barrido
    a = s.pivot_preview(d, "brazo")                                   # el brazo cuelga: barrido 0…0
    assert a["tipo"] == "arm" and a["rango"] == [0.0, 0.0] and set(a["piezas"]) == {"torso", "brazo"} and a["margen"] is not None
    with pytest.raises(ValueError, match="no existe"):
        s.pivot_preview(d, "cola")
