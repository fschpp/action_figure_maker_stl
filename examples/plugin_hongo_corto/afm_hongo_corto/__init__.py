"""Plugin de ejemplo: el tipo `hongo_corto` es el hongo de siempre con el vástago un 30 % más corto (para cuerpos poco profundos).

Es lo más corto que puede ser un tipo: hereda de `Mushroom` (que ya sabe armar el pasador, la cavidad barrida y el movimiento) y solo cambia
el `id`, las etiquetas y las medidas por defecto. Un tipo de verdad implementa `build(site)` (ver `docs/GUIA_tipos_de_articulacion.md`).

    pip install ./examples/plugin_hongo_corto
    afm joint-type plugins listar                       # ep:hongo_corto  sin_aprobar
    afm joint-type plugins aprobar ep:hongo_corto       # (o «Plugins…» en Parámetros)
    afm joint-type list                                 # aparece «hongo_corto» con lugares y parámetros
    afm joint-type check hongo_corto                    # el kit de conformidad

Después se elige como cualquier tipo: en Parámetros → «Tipo de articulación por lugar» (hombro, cadera…) o en `Params.joints`.
"""
import dataclasses

from afm.joint_types.mushroom import Mushroom
from afm.params import PinSpec

__all__ = ["HongoCorto"]


class HongoCorto(Mushroom):
    id = "hongo_corto"
    version = 1                                  # súbelo al cambiar la geometría: entra en la clave de la caché de compatibilidad
    labels = {"es": "Hongo corto", "en": "Short mushroom", "pt": "Cogumelo curto"}
    slots = frozenset({"hombro", "cadera"})

    def default_params(self, params, slot) -> PinSpec:
        pin = super().default_params(params, slot)
        return dataclasses.replace(pin, shaft_len=round(pin.shaft_len * 0.7, 3))
