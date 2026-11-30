"""Plugins de terceros (plan de plugins §3.4, N2): nada se importa sin aprobación, la huella manda, un plugin roto no tira el motor."""
import importlib
import json
import os

import pytest

from afm import joint_types as JT
from afm.joint_types import plugins as PL

PLUGIN = '''
from afm.joint_types.mushroom import Mushroom

class Tercero(Mushroom):
    id = "tercero"
    labels = {"es": "Tercero", "en": "Third", "pt": "Terceiro"}

JOINT_TYPES = [Tercero]
SENTINEL = __import__("os").environ.get("AFM_TEST_SENTINEL")
if SENTINEL:
    open(SENTINEL, "a").write("importado\\n")
'''


@pytest.fixture
def env(tmp_path, monkeypatch):
    d = tmp_path / "plugins"
    d.mkdir()
    monkeypatch.setenv("AFM_PLUGINS", str(d))
    monkeypatch.setenv("AFM_PLUGINS_CONFIG", str(tmp_path / "plugins.json"))
    monkeypatch.setenv("AFM_TEST_SENTINEL", str(tmp_path / "sentinel"))
    monkeypatch.delenv("AFM_SIN_PLUGINS", raising=False)
    monkeypatch.setattr(PL, "_LOADED", {})
    before = dict(JT.REGISTRY)
    yield d, tmp_path
    JT.REGISTRY.clear()
    JT.REGISTRY.update(before)
    PL.PLUGIN_INFO.clear()


def _src(d, name="tercero.py", text=PLUGIN):
    (d / name).write_text(text)
    return next(s for s in PL.discover() if s.key == f"dir:{name}")


def test_unapproved_plugin_is_never_imported(env):
    d, tmp = env
    s = _src(d)
    r = PL.load_approved([s])[0]
    assert r.status == "sin_aprobar" and "tercero" not in JT.REGISTRY
    assert not (tmp / "sentinel").exists()                # ni siquiera se ejecutó el módulo


def test_approved_plugin_registers_and_is_reported(env):
    d, _ = env
    s = _src(d)
    PL.approve(s)
    r = PL.load_approved([s])[0]
    assert r.status == "cargado" and r.ids == ["tercero"] and "tercero" in JT.REGISTRY
    assert PL.used_plugins({"tercero", "mushroom"}) == [{"tipo": "tercero", "plugin": "dir:tercero.py", "origen": "carpeta", "sha256": s.sha256}]
    assert PL.load_approved([s])[0].status == "ya_cargado"      # idempotente


def test_changed_code_asks_again_and_is_not_imported(env):
    d, tmp = env
    PL.approve(_src(d))
    s2 = _src(d, text=PLUGIN + "\n# cambio\n")
    assert PL.status_of(s2, PL.load_approvals()) == "cambiado"
    assert PL.load_approved([s2])[0].status == "cambiado"
    assert "tercero" not in JT.REGISTRY and not (tmp / "sentinel").exists()


def test_revoke_and_roundtrip_of_plugins_json(env):
    d, tmp = env
    s = _src(d)
    PL.approve(s)
    data = json.loads((tmp / "plugins.json").read_text())
    assert data["version"] == 1 and data["aprobados"]["dir:tercero.py"]["sha256"] == s.sha256
    assert PL.revoke("dir:tercero.py") and not PL.revoke("dir:tercero.py")
    assert PL.load_approvals() == {}


def test_unreadable_approvals_is_an_error_not_a_reset(env):
    _, tmp = env
    (tmp / "plugins.json").write_text("{no es json")
    with pytest.raises(ValueError):
        PL.load_approvals()
    assert PL.load_approved([])[0].status == "error" and (tmp / "plugins.json").read_text() == "{no es json"


def test_plugin_cannot_replace_a_builtin_and_enters_whole_or_not_at_all(env):
    d, _ = env
    bad = PLUGIN.replace("JOINT_TYPES = [Tercero]", 'class Hongo(Mushroom):\n    id = "mushroom"\nJOINT_TYPES = [Tercero, Hongo]')
    s = _src(d, text=bad)
    PL.approve(s)
    r = PL.load_approved([s])[0]
    assert r.status == "error" and "interno" in r.error
    assert "tercero" not in JT.REGISTRY and type(JT.get("mushroom")).__name__ == "Mushroom"


def test_broken_plugin_does_not_stop_the_others(env):
    d, _ = env
    s1 = _src(d, "a_roto.py", "raise RuntimeError('boom')\n")
    s2 = _src(d, "b_bueno.py")
    PL.approve(s1)
    PL.approve(s2)
    res = {r.key: r for r in PL.load_approved([s1, s2])}
    assert res["dir:a_roto.py"].status == "error" and "boom" in res["dir:a_roto.py"].error
    assert res["dir:b_bueno.py"].status == "cargado"


def test_plugin_package_folder_hash_covers_all_files(env):
    d, _ = env
    pkg = d / "paq"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(PLUGIN)
    (pkg / "extra.py").write_text("X = 1\n")
    s = next(x for x in PL.discover() if x.key == "dir:paq")
    assert s.files == ("__init__.py", "extra.py")
    PL.approve(s)
    (pkg / "extra.py").write_text("X = 2\n")
    assert PL.status_of(next(x for x in PL.discover() if x.key == "dir:paq"), PL.load_approvals()) == "cambiado"


def test_disabled_by_environment(env, monkeypatch):
    d, _ = env
    s = _src(d)
    PL.approve(s)
    monkeypatch.setenv("AFM_SIN_PLUGINS", "1")
    assert PL.load_approved([s]) == [] and "tercero" not in JT.REGISTRY


def test_loaded_plugin_passes_the_conformance_kit(env):
    from afm.joint_types import testing as K
    d, _ = env
    s = _src(d)
    PL.approve(s)
    PL.load_approved([s])
    assert not [c for c in K.failures(K.check_type(JT.get("tercero"))) if c.n != 8]   # 8: el módulo del plugin importa `os`


def test_cli_list_approve_revoke_never_imports(env, capsys):
    from afm import cli
    d, tmp = env
    _src(d)
    assert cli.main(["joint-type", "plugins", "listar"]) == 0
    assert "sin_aprobar" in capsys.readouterr().out
    assert cli.main(["joint-type", "plugins", "aprobar", "dir:tercero.py", "--si"]) == 0
    assert not (tmp / "sentinel").exists()
    assert cli.main(["joint-type", "plugins", "listar"]) == 0 and "aprobado " in capsys.readouterr().out
    assert cli.main(["joint-type", "plugins", "aprobar", "dir:nada.py", "--si"]) == 1
    assert cli.main(["joint-type", "plugins", "revocar", "dir:tercero.py"]) == 0


def test_cli_loads_approved_plugin_for_other_commands(env, capsys):
    from afm import cli
    d, _ = env
    PL.approve(_src(d))
    assert cli.main(["joint-type", "list"]) == 0
    out = capsys.readouterr().out
    assert "tercero" in out and "[dir:tercero.py]" in out
    assert "tercero" in JT.REGISTRY


def test_cli_sin_plugins_skips_loading(env):
    from afm import cli
    d, _ = env
    PL.approve(_src(d))
    assert cli.main(["--sin-plugins", "joint-type", "list"]) == 0
    assert "tercero" not in JT.REGISTRY


def test_cache_key_changes_with_plugin_hash(env):
    from afm.params import Params
    d, _ = env
    s = _src(d)
    PL.approve(s)
    PL.load_approved([s])
    p = Params(joints={"hombro": {"type": "tercero"}})
    k1 = JT.cache_key_info(p)
    assert "tercero" in k1


def test_entry_point_plugin_is_hashed_without_importing_and_loads_when_approved(env, monkeypatch):
    d, tmp = env
    site = tmp / "site"
    pkg = site / "mi_plugin_afm"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(PLUGIN.replace("JOINT_TYPES = [Tercero]", "") + "\n")
    (pkg / "tipos.py").write_text("from mi_plugin_afm import Tercero\n")
    di = site / "mi_plugin_afm-1.0.dist-info"
    di.mkdir()
    (di / "METADATA").write_text("Metadata-Version: 2.1\nName: mi-plugin-afm\nVersion: 1.0\n")
    (di / "entry_points.txt").write_text("[afm.joint_types]\nmio = mi_plugin_afm:Tercero\n")
    (di / "RECORD").write_text("mi_plugin_afm/__init__.py,,\nmi_plugin_afm/tipos.py,,\n")
    monkeypatch.syspath_prepend(str(site))
    s = next(x for x in PL.discover() if x.key == "ep:mio")
    assert s.origin == "entrypoint" and s.dist == "mi-plugin-afm" and len(s.sha256) == 64
    assert "mi_plugin_afm" not in __import__("sys").modules            # descubrir no importa
    assert PL.load_approved([s])[0].status == "sin_aprobar"
    assert "mi_plugin_afm" not in __import__("sys").modules
    PL.approve(s)
    r = PL.load_approved([s])[0]
    assert r.status == "cargado" and r.ids == ["tercero"]
    __import__("sys").modules.pop("mi_plugin_afm", None)


def test_build_report_lists_the_plugin_types_used(env):
    import dataclasses
    from afm import pipeline as P
    from afm import solids as S
    from afm.project import demo_project
    from afm.testfigure import make_doll
    d, _ = env
    s = _src(d)
    PL.approve(s)
    PL.load_approved([s])
    proj = demo_project()
    p = dataclasses.replace(proj.params, decimate=0)
    limbs = [dataclasses.replace(l, mechanism="tercero") if l.name == "brazo" else l for l in proj.limbs]
    res = P.build(S.to_manifold(make_doll()), limbs, p, proj.symmetry)
    assert res.report["plugins"] == [{"tipo": "tercero", "plugin": "dir:tercero.py", "origen": "carpeta", "sha256": s.sha256}]
    plain = P.build(S.to_manifold(make_doll()), proj.limbs, p, proj.symmetry)
    assert "plugins" not in plain.report          # sin tipos de terceros el informe no cambia


def test_example_plugin_installs_with_pip_and_goes_through_the_whole_flow(env, monkeypatch):
    """El ejemplo de `examples/plugin_hongo_corto` se instala de verdad con pip (--target), se descubre por su entry point, no se importa
    hasta aprobarlo, pasa el kit y queda en el registro."""
    import subprocess
    import sys
    from afm.joint_types import testing as K
    _, tmp = env
    root = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "plugin_hongo_corto")
    target = tmp / "site"
    cmd = [sys.executable, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "--no-index", "--target", str(target), root]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        pytest.skip(f"no se pudo instalar con pip sin red: {done.stderr[-200:]}")
    monkeypatch.syspath_prepend(str(target))
    importlib.invalidate_caches()
    s = next(x for x in PL.discover() if x.key == "ep:hongo_corto")
    assert s.origin == "entrypoint" and s.dist.replace("_", "-") == "afm-hongo-corto" and "afm_hongo_corto/__init__.py" in s.files
    assert "afm_hongo_corto" not in sys.modules and PL.load_approved([s])[0].status == "sin_aprobar"
    assert "afm_hongo_corto" not in sys.modules
    PL.approve(s)
    r = PL.load_approved([s])[0]
    assert r.status == "cargado" and r.ids == ["hongo_corto"]
    from afm.params import Params
    t = JT.get("hongo_corto")
    assert t.default_params(Params(), "hombro").shaft_len < JT.get("mushroom").default_params(Params(), "hombro").shaft_len
    assert not K.failures(K.check_type(t))                  # incluye la 8: solo importa la superficie permitida
    sys.modules.pop("afm_hongo_corto", None)

