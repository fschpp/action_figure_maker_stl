"""Panel «Tipo de articulación por lugar» de la pestaña Parámetros: la parte que no depende de GTK (plan de plugins, Fase 5).

El controlador ya sabe elegir el tipo de cada lugar (`Controller.set_joint_type`) y editar sus medidas (`set_joint_param`); este módulo
arma lo que la ventana dibuja (una fila por lugar con su lista de tipos y sus campos) y traduce lo que la persona hace en llamadas al
controlador. Así la ventana (`joint_profile_panel.py`) queda en puro dibujo y esto se prueba sin `gi`.
"""
from __future__ import annotations

from dataclasses import dataclass

from .. import i18n
from ..i18n import tr

# Lugares del perfil de línea, en el orden en que se muestran. «brazo» y «pierna» no están: son los mismos que hombro y cadera.
PANEL_SLOTS = ("hombro", "cadera", "codo", "rodilla", "biceps", "muslo", "canilla", "tobillo")


@dataclass(frozen=True)
class FieldRow:
    name: str
    label: str
    kind: str                 # "float" | "int" | "bool"
    value: float
    default: float
    lo: float
    hi: float
    step: float
    decimals: int
    modified: bool


@dataclass(frozen=True)
class SlotRow:
    slot: str
    label: str
    type_ids: tuple[str, ...]          # tipos que sirven en el lugar, sin el «de siempre»
    type_labels: tuple[str, ...]
    selected: int                      # 0 = «el de siempre» (el perfil no fija tipo); i = type_ids[i - 1]
    fields: tuple[FieldRow, ...]

    @property
    def signature(self) -> tuple:
        """Lo que obliga a rearmar los campos: cuál es el tipo y qué campos tiene (no sus valores)."""
        return (self.slot, self.selected, tuple((f.name, f.kind, f.lo, f.hi, f.step, f.decimals) for f in self.fields))


def slot_label(slot: str) -> str:
    key = f"parametros.lugar.{slot}"
    text = tr(key)
    return slot if text == key else text


def field_label(name: str) -> str:
    """Etiqueta del campo; los de un tipo de terceros (sin traducción) salen con su nombre."""
    key = f"parametros.campo.{name}"
    text = tr(key)
    return name if text == key else text


def type_label(type_id: str) -> str:
    from .. import joint_types as JT
    labels = getattr(JT.get(type_id), "labels", None) or {}
    return labels.get(i18n.get_language()) or labels.get(i18n.SOURCE_LANGUAGE) or type_id


def default_label() -> str:
    return tr("parametros.tipo_de_siempre")


def slots(ctrl) -> list[str]:
    """Lugares que el registro de tipos sabe atender, en el orden de `PANEL_SLOTS`."""
    have = set(ctrl.joint_profile_slots())
    return [s for s in PANEL_SLOTS if s in have]


def slot_row(ctrl, slot: str) -> SlotRow:
    ids = tuple(ctrl.joint_profile_types(slot))
    cur = ctrl.joint_profile_type(slot)
    selected = ids.index(cur) + 1 if cur in ids else 0
    fields = tuple(
        FieldRow(f.name, field_label(f.name), f.kind, ctrl.get_joint_param(slot, f.name), f.default, f.lo, f.hi, f.step, f.decimals,
                 ctrl.joint_param_modified(slot, f.name))
        for f in ctrl.joint_profile_fields(slot))
    return SlotRow(slot, slot_label(slot), ids, tuple(type_label(i) for i in ids), selected, fields)


def slot_rows(ctrl) -> list[SlotRow]:
    return [slot_row(ctrl, s) for s in slots(ctrl)]


def choose_type(ctrl, slot: str, index: int) -> bool:
    """La persona eligió el elemento `index` de la lista del lugar (0 = el de siempre)."""
    ids = ctrl.joint_profile_types(slot)
    if index <= 0:
        return ctrl.set_joint_type(slot, None)
    if index > len(ids):
        return False
    return ctrl.set_joint_type(slot, ids[index - 1])


def set_field(ctrl, slot: str, name: str, value: float) -> bool:
    return ctrl.set_joint_param(slot, name, value)


def reset_field(ctrl, slot: str, name: str) -> bool:
    return ctrl.reset_joint_param(slot, name)


def summary(ctrl) -> str:
    """Una línea con lo que el perfil fija hoy («hombro: Rótula · tobillo: Giro (pivote)»); vacía si no fija nada."""
    parts = [f"{slot_label(s)}: {type_label(t)}" for s in slots(ctrl) if (t := ctrl.joint_profile_type(s))]
    return " · ".join(parts)
