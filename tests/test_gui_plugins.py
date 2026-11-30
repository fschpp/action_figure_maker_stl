"""Ventana «Plugins de articulación»: lógica sin GTK (estado, aprobar, revocar), textos es/en/pt y pegado a la ventana."""
import ast
import json
import os
import re

import pytest

from afm import i18n
from afm import joint_types as JT
from afm.gui import plugins_state as PS
from afm.joint_types import plugins as PL

SRC = os.path.join(os.path.dirname(i18n.__file__), "gui")
PLUGIN = 'from afm.joint_types.mushroom import Mushroom\nclass T(Mushroom):\n    id = "tercero"\nJOINT_TYPES = [T]\n'


@pytest.fixture
def env(tmp_path, monkeypatch):
    d = tmp_path / "plugins"
    d.mkdir()
    monkeypatch.setenv("AFM_PLUGINS", str(d))
    monkeypatch.setenv("AFM_PLUGINS_CONFIG", str(tmp_path / "plugins.json"))
    monkeypatch.delenv("AFM_SIN_PLUGINS", raising=False)
    monkeypatch.setattr(PL, "_LOADED", {})
    before = dict(JT.REGISTRY)
    yield d, tmp_path
    JT.REGISTRY.clear()
    JT.REGISTRY.update(before)
    PL.PLUGIN_INFO.clear()
    i18n.set_language("es")


def _row(st, key="dir:t.py"):
    return next(r for r in st.rows if r.key == key)


def test_new_plugin_is_listed_unapproved_and_not_imported(env):
    d, _ = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    r = _row(st)
    assert r.state == PS.SIN_APROBAR and r.can_approve and not r.can_revoke and not r.loaded and len(r.sha256) == 64
    assert "tercero" not in JT.REGISTRY
    assert "1 plugin" in st.summary()


def test_approve_then_revoke_roundtrip_and_restart_messages(env):
    d, tmp = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    assert "Reiniciá" in st.approve("dir:t.py")
    r = _row(st)
    assert r.state == PS.APROBADO and r.can_revoke and not r.can_approve
    assert json.loads((tmp / "plugins.json").read_text())["aprobados"]["dir:t.py"]["sha256"] == r.sha256
    PL.load_approved()                                    # el próximo arranque
    assert _row(PS.PluginsState()).loaded
    st.revoke("dir:t.py")
    assert _row(st).state == PS.SIN_APROBAR


def test_revoking_a_loaded_plugin_says_it_stays_until_restart(env):
    d, _ = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    st.approve("dir:t.py")
    PL.load_approved()
    st.refresh()
    assert _row(st).loaded and _row(st).ids == ("tercero",)
    assert "Sigue cargado" in st.revoke("dir:t.py")


def test_changed_code_is_flagged_and_confirmation_warns(env):
    d, _ = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    st.approve("dir:t.py")
    (d / "t.py").write_text(PLUGIN + "# cambio\n")
    st.refresh()
    r = _row(st)
    assert r.state == PS.CAMBIADO and r.can_approve and r.can_revoke
    title, lines = st.approval_warning(r)
    assert "dir:t.py" in title and any("cambió" in x for x in lines) and any(r.sha256 in x for x in lines)


def test_approved_but_removed_plugin_shows_as_absent_and_can_be_revoked(env):
    d, _ = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    st.approve("dir:t.py")
    (d / "t.py").unlink()
    st.refresh()
    r = _row(st)
    assert r.state == PS.AUSENTE and r.can_revoke and not r.can_approve
    st.revoke("dir:t.py")
    assert st.rows == []


def test_unreadable_plugins_json_blocks_actions_and_is_not_overwritten(env):
    d, tmp = env
    (d / "t.py").write_text(PLUGIN)
    (tmp / "plugins.json").write_text("{roto")
    st = PS.PluginsState()
    r = _row(st)
    assert not r.can_approve and not r.can_revoke and st.problem and st.problem in st.summary()
    with pytest.raises(ValueError):
        st.approve("dir:t.py")
    assert (tmp / "plugins.json").read_text() == "{roto"


def test_cannot_approve_what_is_not_there_or_revoke_what_was_not_approved(env):
    st = PS.PluginsState()
    with pytest.raises(ValueError):
        st.approve("dir:nada.py")
    with pytest.raises(ValueError):
        st.revoke("dir:nada.py")


def test_disabled_session_is_said_in_the_summary(env, monkeypatch):
    monkeypatch.setenv("AFM_SIN_PLUGINS", "1")
    assert "desactivados" in PS.PluginsState().summary()


def test_detail_rows_hide_empty_fields(env):
    d, _ = env
    (d / "t.py").write_text(PLUGIN)
    st = PS.PluginsState()
    labels = [k for k, _ in st.detail_rows(_row(st))]
    assert labels[:2] == ["Clave", "Estado"] and "sha256" in labels and "Tipos que registra" not in labels


# ------------------------------------------------------------------------------------------------ textos
def _flat(d, p=""):
    for k, v in d.items():
        yield from _flat(v, p + k + ".") if isinstance(v, dict) else [(p + k, v)]


def _used_keys():
    keys = set()
    for fn in ("plugins_state.py", "plugins_window.py", "joint_profile_panel.py"):
        src = open(os.path.join(SRC, fn), encoding="utf-8").read()
        keys |= {m for m in re.findall(r'tr\("(plugins\.[a-z_.]+)"', src)}
    keys |= {f"plugins.estado.{s}" for s in (PS.SIN_APROBAR, PS.APROBADO, PS.CAMBIADO, PS.AUSENTE, PS.ERROR)}
    keys |= {"plugins.revocado", "plugins.revocado_reiniciar"}            # elegidas con tr(f"...") en `revoke`
    return keys


@pytest.mark.parametrize("lang", ["es", "en", "pt"])
def test_every_key_the_window_uses_exists_in_each_language(lang):
    with open(os.path.join(os.path.dirname(i18n.__file__), "locales", f"{lang}.json"), encoding="utf-8") as fh:
        have = dict(_flat(json.load(fh)))
    missing = sorted(k for k in _used_keys() if k not in have)
    assert not missing, missing


def test_english_and_portuguese_render_the_state_texts(env):
    i18n.set_language("en")
    assert PS.state_text(PS.SIN_APROBAR) == "not approved"
    i18n.set_language("pt")
    assert PS.state_text(PS.APROBADO) == "aprovado"


# ------------------------------------------------------------------------------------------------ pegado a la ventana (sin gi)
def test_window_files_parse_and_the_button_opens_the_window():
    for fn in ("plugins_window.py", "plugins_state.py", "joint_profile_panel.py"):
        ast.parse(open(os.path.join(SRC, fn), encoding="utf-8").read())
    panel = open(os.path.join(SRC, "joint_profile_panel.py"), encoding="utf-8").read()
    assert "PluginsWindow(self.win)" in panel and 'tr("plugins.boton")' in panel
    win = open(os.path.join(SRC, "plugins_window.py"), encoding="utf-8").read()
    assert "self.st.approve(" in win and "self.st.revoke(" in win and "approval_warning" in win
    assert "import_module" not in win and "plugins_state" in win       # la ventana no toca el motor de plugins directamente
