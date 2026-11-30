"""Campos de formulario de un tipo de articulación, derivados de su `params_cls` (plan de plugins §5, Fase 5: «formularios de parámetros
generados desde `params_cls`»).

Hasta ahora la pestaña «Parámetros» tenía una tupla fija (`gui.controller.PARAM_FIELDS`) con los campos de los tipos internos viejos; un
tipo nuevo (giro, rótula, o uno propio) no tenía dónde editar sus medidas. Acá cada tipo se describe solo:

  * los campos salen de `dataclasses.fields(t.params_cls)` (solo los numéricos y los booleanos: lo demás no se edita con un cuadro);
    si lo que se edita no es el `params_cls` (la bisagra recibe un `JointSpec` con plano y eje, pero sus medidas son las de `HingeSpec`),
    el tipo declara `form_cls` y `form_defaults(params, lugar)`;
  * el valor por defecto es el de `t.default_params(params, lugar)` (o `t.form_defaults`);
  * el rango y el paso salen de `t.param_ranges` si el tipo lo declara (`{campo: (mín, máx, paso)}`); si no, se deducen del valor por
    defecto (de 0 a 4 veces el valor, con un piso razonable), de modo que un plugin de terceros ya trae su formulario sin escribir nada más.

No depende de GTK: la ventana (y `Controller`) solo consumen la lista de `ParamField`.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from ..params import Params


@dataclass(frozen=True)
class ParamField:
    name: str
    kind: str             # "float" | "int" | "bool"
    default: float
    lo: float
    hi: float
    step: float
    decimals: int

    def clamp_ok(self, value: float) -> bool:
        return self.lo - 1e-9 <= float(value) <= self.hi + 1e-9

    def coerce(self, value):
        """El valor con el tipo del campo (bool → bool, int → int redondeado, float → float)."""
        if self.kind == "bool":
            return bool(round(float(value)))
        if self.kind == "int":
            return int(round(float(value)))
        return float(value)


def _kind(default) -> str | None:
    if isinstance(default, bool):
        return "bool"
    if isinstance(default, int):
        return "int"
    if isinstance(default, float):
        return "float"
    return None


def _decimals(step: float) -> int:
    s = f"{step:.6f}".rstrip("0")
    return len(s.split(".")[1]) if "." in s else 0


def derive_range(default: float, kind: str) -> tuple[float, float, float]:
    """Rango y paso razonables para un campo sin rango declarado: de 0 a 4 veces el valor por defecto (mínimo 1)."""
    if kind == "bool":
        return 0.0, 1.0, 1.0
    d = abs(float(default))
    if kind == "int":
        return 0.0, float(max(4, round(4 * d))), 1.0
    hi = max(4.0 * d, 1.0)
    step = 0.1 if d >= 1.0 else 0.05
    return 0.0, hi, step


def _default_obj(t, params: Params | None, slot: str | None):
    p = params if params is not None else Params()
    s = slot or (sorted(t.slots)[0] if t.slots else "")
    if hasattr(t, "form_defaults"):
        return t.form_defaults(p, s)
    try:
        return t.default_params(p, s)
    except Exception:                                   # un plugin sin valores por defecto para ese lugar: los del dataclass
        return getattr(t, "form_cls", t.params_cls)()


def fields_of(type_id: str, params: Params | None = None, slot: str | None = None) -> list[ParamField]:
    """Campos editables del tipo `type_id`, en el orden de su `params_cls`. Vacío si el `params_cls` no es un dataclass."""
    from . import get
    t = get(type_id)
    cls = getattr(t, "form_cls", t.params_cls)
    if not dataclasses.is_dataclass(cls):
        return []
    base = _default_obj(t, params, slot)
    declared = getattr(t, "param_ranges", None) or {}
    out: list[ParamField] = []
    for f in dataclasses.fields(cls):
        default = getattr(base, f.name, None)
        kind = _kind(default)
        if kind is None:                                # tuplas, textos, etc.: no se editan con un cuadro numérico
            continue
        lo, hi, step = declared.get(f.name) or derive_range(float(default), kind)
        lo, hi = min(lo, float(default)), max(hi, float(default))     # el valor por defecto siempre cabe
        out.append(ParamField(f.name, kind, float(default), float(lo), float(hi), float(step), _decimals(step)))
    return out


def field_of(type_id: str, name: str, params: Params | None = None, slot: str | None = None) -> ParamField | None:
    return next((f for f in fields_of(type_id, params, slot) if f.name == name), None)
