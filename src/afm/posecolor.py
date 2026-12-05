"""Color de la textura en la vista de pose (figura generada sentada, «sin soportes», corte con la cama), sin GTK ni OpenGL.

Después de generar, el visor deja de mostrar el modelo cargado y dibuja las piezas en pose (`posed_pieces` + torso). Esas piezas se
pintaban con un color liso por pieza y la figura perdía la textura justo cuando se configura el corte con la cama. Acá se les da el color
con el mismo camino que usa el exportador (`Colorizer`: registrar la pieza contra la fuente, desplegar y hornear), pero en grueso
(`PREVIEW_TEXEL_MM`): es solo una vista previa, no se escribe nada y el color que sale al exportar es el de siempre.

La pose que se ve no depende de la altura del corte (el plano solo se dibuja encima), así que se hornea una vez por pose y no en cada clic.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
import trimesh

PREVIEW_TEXEL_MM = 0.6        # tamaño del texel de la vista previa (el export usa el de `project.color`, 0,2 mm por defecto)
PREVIEW_EPS_MM = 0.3          # tolerancia de origen de la vista previa (más holgada que al exportar)


def stage_text(name: str) -> str:
    """Lo que se anuncia al empezar a colorear la pieza `name` (el paso de `pose_stages` lleva el mismo texto sin «…»)."""
    return f"Coloreando «{name}»…"


def pose_stages(meshes: dict, skip=lambda name: False) -> list:
    """Pasos esperados del coloreado de la pose (`progress.Stage`), uno por pieza y con peso = triángulos: así la barra avanza pareja."""
    from .progress import Stage

    return [Stage(stage_text(n).rstrip("…"), max(1.0, float(len(m.faces)))) for n, m in meshes.items() if not skip(n)]


class PoseTexPart(NamedTuple):
    """Una pieza en pose lista para `PreviewRenderer.set_textured_mesh`."""

    mesh: trimesh.Trimesh           # la pieza (subdividida como la despliega `unwrap_triangles`: misma geometría)
    corner_uv: np.ndarray           # (F, 3, 2) con v hacia arriba
    image: np.ndarray               # (alto, ancho, 3) uint8, fila 0 arriba
    estado: str                     # cómo se registró la pieza contra la fuente («identidad», «semilla», «barrido»)


def bake_pose_parts(cz, meshes: dict, res, *, texel_mm: float = PREVIEW_TEXEL_MM, eps: float = PREVIEW_EPS_MM,
                    skip=lambda name: False, progress=None) -> tuple[dict, dict]:
    """Colorea `meshes` (`{nombre: trimesh}` en pose) con el `Colorizer` `cz` ya armado con la fuente de la figura.

    Devuelve `(partes, omitidas)`: `partes` = `{nombre: PoseTexPart}` de las piezas que se pudieron colorear y `omitidas` =
    `{nombre: motivo}` de las que quedan con color liso (sin origen en la fuente, o un error al hornear). `skip(nombre)` deja afuera,
    sin intentar nada, las piezas que no llevan color (por ejemplo los ejes sueltos). No deja nada en `cz.pieces` ni cambia sus
    parámetros al terminar. `progress(texto)`, si se pasa, recibe `Coloreando «pieza»…` antes de cada pieza (`pose_stages` arma los pasos esperados);
    si lanza (se canceló la tarea) el `Colorizer` queda como estaba.
    """
    parts: dict = {}
    skipped: dict = {}
    keep = (cz.texel_mm, cz.eps, cz.fill, dict(cz.pieces))
    cz.texel_mm, cz.eps = max(float(cz.texel_mm), float(texel_mm)), max(float(cz.eps), float(eps))
    cz.fill = "extend"                                  # sin «relleno plano»: la vista previa no se ve con agujeros
    try:
        for name, mesh in meshes.items():
            if skip(name):
                continue
            if progress is not None:
                progress(stage_text(name))
            try:
                cz(name, mesh, res)
                unw, bk, reg, _info = cz.pieces[name]
            except Exception as exc:                    # noqa: BLE001  (una pieza que no se hornea queda lisa; no rompe el repintado)
                skipped[name] = f"{type(exc).__name__}: {exc}"
                continue
            finally:
                cz.pieces.pop(name, None)
            if reg.status == "sin_origen":
                skipped[name] = "sin_origen"
                continue
            tm = trimesh.Trimesh(np.asarray(unw.vertices, float), np.asarray(unw.faces, np.int64), process=False)
            parts[name] = PoseTexPart(tm, np.asarray(unw.uv, np.float32), np.asarray(bk.atlas, np.uint8), reg.status)
    finally:
        cz.texel_mm, cz.eps, cz.fill = keep[0], keep[1], keep[2]
        cz.pieces.clear()
        cz.pieces.update(keep[3])
        cz._bambu_col = None
    return parts, skipped
