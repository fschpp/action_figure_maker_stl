import numpy as np
import pytest

moderngl = pytest.importorskip("moderngl")

from afm.gui.camera import OrbitCamera
from afm.planes import Plane
from afm.testfigure import make_doll


@pytest.fixture(scope="module")
def off():
    from afm.gui.render import OffscreenRenderer
    try:
        return OffscreenRenderer(480, 640)
    except Exception as e:           # sin EGL/GL en este entorno
        pytest.skip(f"sin contexto OpenGL fuera de pantalla: {e}")


@pytest.fixture(scope="module")
def doll():
    return make_doll()


def _cam(doll):
    cam = OrbitCamera()
    cam.frame(doll.bounds)
    cam.set_view("frente")
    return cam


def _bg(off):
    return (np.array(off.scene.background) * 255).astype(int)


def test_mesh_is_drawn_where_camera_says(off, doll):
    off.scene.clear()
    off.scene.set_mesh("figura", doll)
    cam = _cam(doll)
    img = off.render(cam)
    bg = _bg(off)
    px, py, _ = cam.project(np.array([0.0, 0.0, 55.0]), off.width, off.height)[0]     # torso
    assert np.abs(img[int(py), int(px), :3].astype(int) - bg[:3]).max() > 40            # pinta la malla
    assert np.abs(img[5, 5, :3].astype(int) - bg[:3]).max() < 4                          # fondo en la esquina


def test_point_sprite_lands_on_projected_pixel(off, doll):
    off.scene.clear()
    off.scene.set_mesh("figura", doll)
    cam = _cam(doll)
    pt = np.array([0.0, 11.0, 55.0])                       # sobre la superficie frontal del torso
    off.scene.set_points("pick", [pt], color=(1, 0, 0, 1), size=14)
    img = off.render(cam)
    px, py, _ = cam.project(pt, off.width, off.height)[0]
    r, g, b = img[int(round(py)), int(round(px)), :3].astype(int)
    assert r > 200 and g < 60 and b < 60


def test_clip_x_hides_half(off, doll):
    off.scene.clear()
    off.scene.set_mesh("figura", doll, clip_x=0.0)
    cam = _cam(doll)
    img = off.render(cam)
    bg = _bg(off)
    keep = cam.project(np.array([9.0, 0.0, 20.0]), off.width, off.height)[0]    # pierna +X (se ve)
    cut = cam.project(np.array([-9.0, 0.0, 20.0]), off.width, off.height)[0]    # pierna -X (recortada)
    assert keep[0] < cut[0]                  # vista frontal: +X queda a la izquierda de la pantalla
    shown = img[int(keep[1]), int(keep[0]), :3].astype(int)
    hidden = img[int(cut[1]), int(cut[0]), :3].astype(int)
    assert np.abs(shown - bg[:3]).max() > 40 and np.abs(hidden - bg[:3]).max() < 4


def test_plane_and_lines_render_without_error(off, doll, tmp_path):
    off.scene.clear()
    off.scene.set_mesh("figura", doll)
    off.scene.set_plane("plano", Plane.from_normal((0, 0, 0), (0, 1, 0)), 60, center=(0, 0, 50))
    off.scene.set_lines("poli", np.array([[15, 0, 43], [26, 0, 43], [26, 0, 76], [15, 0, 76]], float), closed=True)
    img = off.render(_cam(doll))
    assert img.shape == (640, 480, 4)
    off.save_png(_cam(doll), str(tmp_path / "escena.png"))
    off.scene.remove("plano")
    assert "plano" not in off.scene.items and "plano:borde" not in off.scene.items


def test_ghost_mesh_is_translucent_and_does_not_hide_what_is_behind(off, doll):
    """Un fantasma (ghost=True, alfa < 1) se mezcla con lo que tiene detrás y no tapa una malla opaca que queda atrás."""
    cam = _cam(doll)
    px, py, _ = cam.project(np.array([0.0, 0.0, 55.0]), off.width, off.height)[0]
    px, py = int(px), int(py)
    bg = _bg(off)

    off.scene.clear()
    off.scene.set_mesh("figura", doll, color=(0.8, 0.8, 0.8, 1.0))
    opaque = off.render(cam)[py, px, :3].astype(int)

    off.scene.clear()
    off.scene.set_mesh("fantasma", doll, color=(0.15, 0.85, 1.0, 0.30), ghost=True)
    only_ghost = off.render(cam)[py, px, :3].astype(int)
    assert np.abs(only_ghost - bg[:3]).max() > 8                       # se ve...
    assert np.abs(only_ghost - bg[:3]).max() < np.abs(opaque - bg[:3]).max()   # ...pero más tenue que la misma malla opaca

    off.scene.clear()
    off.scene.set_mesh("figura", doll, color=(0.8, 0.8, 0.8, 1.0))
    off.scene.set_mesh("fantasma", doll, color=(0.15, 0.85, 1.0, 0.30), ghost=True)
    both = off.render(cam)[py, px, :3].astype(int)
    assert np.abs(both - opaque).max() < 120                           # la figura opaca sigue siendo lo que se ve (con un tinte)
    assert both[2] >= opaque[2] - 5                                    # y el fantasma celeste la tiñe hacia el azul
    off.scene.clear()


def test_translucent_figure_lets_an_inside_ghost_show_and_restores(off, doll):
    """Un fantasma metido dentro de una figura opaca no se ve; con la figura translúcida (`set_translucent`) sí; y `None` la vuelve opaca."""
    cam = _cam(doll)
    px, py, _ = cam.project(np.array([0.0, 0.0, 55.0]), off.width, off.height)[0]
    px, py = int(px), int(py)
    inside = doll.copy()
    inside.apply_scale((0.5, 0.5, 1.0))                               # más angosto: queda dentro del torso, tapado por su frente

    def shot(alpha):
        off.scene.clear()
        off.scene.set_mesh("figura", doll, color=(0.8, 0.8, 0.8, 1.0))
        off.scene.set_mesh("fantasma", inside, color=(0.0, 0.9, 1.0, 0.5), ghost=True)
        if alpha is not None:
            off.scene.set_translucent("figura", alpha)
        return off.render(cam)[py, px, :3].astype(int)

    opaque, translucent = shot(None), shot(0.5)
    assert np.abs(opaque - translucent).max() > 25                     # la figura translúcida deja ver / cambia lo que hay adentro
    off.scene.set_translucent("figura", None)
    assert np.abs(off.render(cam)[py, px, :3].astype(int) - opaque).max() < 4        # vuelve a opaca: el fantasma interior otra vez tapado
    off.scene.set_translucent("no-existe", 0.5)                        # un nombre que no está no rompe
    off.scene.clear()


# ----------------------------------------------------------------- radiografía (vista translúcida, como Bambu Studio)
def _px(img, cam, off, pt):
    px, py, _ = cam.project(np.array(pt), off.width, off.height)[0]
    return img[int(py), int(px), :3].astype(int)


def test_xray_makes_the_figure_translucent_and_shows_what_is_inside(off, doll):
    import trimesh
    pt = [0.0, 0.0, 55.0]
    cam = _cam(doll)
    bg = _bg(off)[:3]
    pin = trimesh.creation.cylinder(radius=3.0, height=30.0, transform=trimesh.transformations.translation_matrix(pt))

    def shot(xray: bool, with_pin: bool):
        off.scene.clear()
        off.scene.set_xray(xray)
        off.scene.set_mesh("figura", doll)
        if with_pin:                                      # un pasador metido dentro del torso
            off.scene.set_mesh("pose:pasador", pin, color=(0.05, 0.2, 0.9, 1.0))
        return _px(off.render(cam), cam, off, pt)

    opaque, opaque_pin = shot(False, False), shot(False, True)
    xr, xr_pin = shot(True, False), shot(True, True)
    off.scene.set_xray(False)
    assert np.abs(opaque_pin - opaque).max() < 4                         # opaco: el pasador de adentro queda tapado
    assert np.abs(xr - bg).max() < np.abs(opaque - bg).max()             # el torso deja pasar el fondo: más cerca de él que opaco
    assert np.abs(xr_pin - xr).max() > 12                                # radiografía: el pasador de adentro se nota


def test_xray_leaves_marks_and_ghosts_alone(off, doll):
    off.scene.clear()
    off.scene.set_xray(True)
    off.scene.set_mesh("figura", doll)
    off.scene.set_mesh("pasador:cara", doll, color=(1.0, 0.0, 0.0, 1.0))      # no es «la figura»: sigue opaco
    assert off.scene._xray_item("figura", off.scene.items["figura"])
    assert not off.scene._xray_item("pasador:cara", off.scene.items["pasador:cara"])
    off.scene.set_mesh("pose:x", doll, color=(1, 1, 1, 0.5), ghost=True)
    assert not off.scene._xray_item("pose:x", off.scene.items["pose:x"])       # los fantasmas ya son translúcidos
    off.scene.set_xray(False)
    assert not off.scene._xray_item("figura", off.scene.items["figura"])
    off.scene.clear()


def test_xray_shows_the_inner_piece_whichever_is_drawn_first(off, doll):
    import trimesh
    pt = [0.0, 0.0, 55.0]
    cam = _cam(doll)
    pin = trimesh.creation.cylinder(
        radius=3.0, height=30.0, transform=trimesh.transformations.translation_matrix(pt))
    off.scene.clear()
    off.scene.set_xray(True)
    off.scene.set_mesh("figura", doll)
    alone = _px(off.render(cam), cam, off, pt)
    for pin_first in (False, True):                        # sin escribir profundidad, el pasador se ve antes o después de la piel
        off.scene.clear()
        off.scene.set_xray(True)
        if pin_first:
            off.scene.set_mesh("pose:pasador", pin, color=(0.05, 0.2, 0.9, 1.0))
        off.scene.set_mesh("figura", doll)
        if not pin_first:
            off.scene.set_mesh("pose:pasador", pin, color=(0.05, 0.2, 0.9, 1.0))
        assert np.abs(_px(off.render(cam), cam, off, pt) - alone).max() > 12
    off.scene.set_xray(False)
