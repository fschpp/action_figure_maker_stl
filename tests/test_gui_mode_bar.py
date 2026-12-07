from afm.gui import mode_bar as MB
from afm.gui.controller import Mode


def test_every_tool_mode_has_a_bar_and_view_has_none():
    assert MB.help_for(Mode.VIEW) is None
    missing = [m for m in Mode if m is not Mode.VIEW and MB.help_for(m) is None]
    assert missing == []


def test_hints_are_one_short_line_and_actions_exist():
    for mode, (hint, acts) in MB.MODE_HELP.items():
        assert 0 < len(hint) <= 200 and "\n" not in hint, mode
        assert acts and set(acts) <= set(MB.ACTION_LABELS), mode
        assert "Esc" in hint, mode


def test_polygon_bar_offers_close_and_undo():
    _, acts = MB.help_for(Mode.POLYGON)
    assert {"close", "undo_point", "cancel"} <= set(acts)


def test_pin_bar_has_the_accept_reject_pair_only_as_a_proposal_answer():
    _, acts = MB.help_for(Mode.PIN)
    assert set(MB.PROPOSAL_ACTIONS) <= set(acts) <= set(MB.ACTION_LABELS)
    for other in (Mode.HEAD_PIN, Mode.WAIST_PIN, Mode.POLYGON):              # la pregunta es solo del pasador de brazo / cadera
        assert not set(MB.PROPOSAL_ACTIONS) & set(MB.help_for(other)[1])


def test_polygon_bar_offers_suggest_and_finish_in_order():
    _, acts = MB.help_for(Mode.POLYGON)
    assert list(acts) == ["undo_point", "close", "propose", "done", "cancel", "preview", "sim_xray"]
    assert MB.ACTION_LABELS["propose"][0] == "Proponer silueta automática"      # el mismo texto que el botón del panel
    assert MB.ACTION_LABELS["done"][0] == "Terminar"
    assert "propose" not in MB.help_for(Mode.PIN)[1]


def test_polygon_bar_buttons_call_the_controller():
    """«Proponer» llena el borrador y «Terminar» sale del modo (como Esc); se prueba con el controlador, sin GTK."""
    import os, tempfile

    import numpy as np

    from afm import solids as S
    from afm.gui.controller import Controller
    from afm.planes import Plane

    parts = [S.Manifold.cube((w, 20, h)).translate((x, -10, z)) for x, w, z, h in
             ((-10, 20, 40, 40), (-18, 36, 70, 6), (14, 4, 40, 36), (1, 8, 0, 40), (-9, 8, 0, 40))]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fig.stl")
        S.to_trimesh(S.union(*parts)).export(path)
        c = Controller()
        c.open_stl(path)
        c.session.add_limb("brazo", "arm", Plane.from_normal((0, 0, 0), (0, 1, 0)))
        c.start_polygon("brazo")
        c.propose_silhouette()                       # lo que llama el botón «propose»
        assert c.draft.closed and len(c.draft.pts) >= 4
        c.cancel()                                   # lo que llama el botón «done»
        assert c.mode == Mode.VIEW
