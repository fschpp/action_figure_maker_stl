"""Cada silueta guardada (miembro × número) se dibuja con su propio color."""
from afm.gui import controller as C


def test_four_limbs_with_three_silhouettes_never_repeat():
    colors = [C.silhouette_color(i, k) for i in range(4) for k in range(3)]
    assert len(set(colors)) == len(colors)


def test_silhouettes_do_not_reuse_the_editing_colors():
    assert not {C.DRAFT_COLOR, C.DRAFT_SELECTED_COLOR, C.GUIDE_COLOR} & set(C.SILHOUETTE_COLORS)
