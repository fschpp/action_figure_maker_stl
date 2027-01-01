"""Estado de la ventana «Vehículo» (sin GTK): cáscaras, piezas, selección, medidas del eje, armado y exportación.

Usa el mismo motor y el mismo JSON que `afm vehiculo` (`afm.vehicle`).
"""
from __future__ import annotations

import colorsys
import json
import os
from dataclasses import replace

import numpy as np
import trimesh

from .. import vehicle as V
from ..joint_types.split_axle import SplitAxleSpec
from ..params import Params
from ..pins import mushroom_pin
from .picking import ray_first_hit

AXLE_FIELDS = (("axle_d", 3.0, 12.0, 0.5), ("slot_w", 0.8, 4.0, 0.1), ("lip", 0.2, 1.0, 0.05), ("bore_clearance", 0.1, 0.6, 0.05))
CHASSIS_COLOR = (0.62, 0.64, 0.68, 1.0)
SELECTION_COLOR = (1.0, 0.95, 0.35, 1.0)


PIN_FIELDS = (("shaft_d", 2.0, 20.0, 0.1), ("shaft_len", 1.0, 10.0, 0.1), ("head_d", 3.0, 30.0, 0.1), ("head_h", 0.8, 6.0, 0.05))
PIN_COLOR = (1.0, 0.25, 0.8, 1.0)
GHOST_ALPHA = 0.28


def part_color(n: int) -> tuple:
    return (*colorsys.hsv_to_rgb((n * 0.618) % 1.0, 0.75, 0.95), 1.0)


class VehicleState:
    def __init__(self):
        self.stl = ""
        self.largo = 150.0
        self.shells: list[trimesh.Trimesh] = []
        self.parts: list[dict] = []           # las entradas «piezas» del JSON
        self.selection: set[int] = set()
        self.result: dict | None = None
        self.cuts: list[dict] = []            # las entradas «cortes» del JSON
        self.points: list = []                # puntos marcados del corte en curso: (cáscara, xyz)
        self.active: int | None = None        # pieza cuyo pasador se está ajustando
        self.axle = {name: getattr(SplitAxleSpec(), name) for name, *_ in AXLE_FIELDS}
        self._tris = self._owner = None

    # ------------------------------------------------------------------ abrir y guardar
    def _set_shells(self, shells) -> None:
        self.shells = shells
        self._tris = np.concatenate([np.asarray(s.triangles, float) for s in shells])
        self._owner = np.concatenate([np.full(len(s.faces), i) for i, s in enumerate(shells)])
        self.selection.clear()
        self.points = []
        self.active = None
        self.result = None

    def load_stl(self, path: str, largo: float | None = None) -> None:
        largo = float(largo or self.largo)
        cfg, shells = V.analyze(path, largo)
        self.stl, self.largo, self.parts = os.path.abspath(path), largo, cfg["piezas"]
        self.cuts = []
        self._set_shells(shells)

    def load_json(self, path: str) -> None:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
        if cfg.get("formato") != V.FORMAT:
            raise ValueError(f"no es un vehículo {V.FORMAT}")
        stl = os.path.join(os.path.dirname(os.path.abspath(path)), cfg["origen"])
        cuts = cfg.get("cortes", [])
        shells = V.apply_cuts(V.load_shells(stl, cfg["largo_mm"]), cuts)
        self.cuts = cuts
        parts = cfg.get("piezas", [])
        for p in parts:                       # `caja` pasa a lista de cáscaras: la ventana trabaja con números
            p["cascaras"] = V.resolve_shells(p, shells)
            p.pop("caja", None)
        self.stl, self.largo, self.parts = os.path.abspath(stl), float(cfg["largo_mm"]), parts
        self._set_shells(shells)
        for name in self.axle:
            values = [p.get("articulacion", {}).get(name) for p in parts]
            if values and values[0] is not None:
                self.axle[name] = float(values[0])

    def set_length(self, largo: float) -> None:
        """Reescala sin perder las piezas: los números de cáscara no cambian con la escala; `centro` sí se escala."""
        largo = float(largo)
        if not self.stl or abs(largo - self.largo) < 1e-6:
            return
        ratio = largo / self.largo
        cuts = [{**c, "puntos": [[x * ratio for x in q] for q in c["puntos"]]} for c in self.cuts]
        shells = V.apply_cuts(V.load_shells(self.stl, largo), cuts)
        self.cuts = cuts
        for p in self.parts:
            if p.get("centro"):
                p["centro"] = [round(x * ratio, 3) for x in p["centro"]]
            if p["tipo"] == V.PINNED:
                p["articulacion"]["punto"] = [x * ratio for x in p["articulacion"]["punto"]]
        self.largo = largo
        self._set_shells(shells)

    def set_axle(self, name: str, value: float) -> None:
        if abs(self.axle[name] - value) > 1e-9:
            self.axle[name] = float(value)
            self.result = None

    def config(self) -> dict:
        defaults = SplitAxleSpec()
        parts = []
        for p in self.parts:
            if p["tipo"] == V.PINNED:
                parts.append(p)
                continue
            joint = dict(p.get("articulacion") or {"tipo": "split_axle"})
            for name, value in self.axle.items():
                if abs(value - getattr(defaults, name)) > 1e-9:
                    joint[name] = round(value, 3)
                else:
                    joint.pop(name, None)
            parts.append({**p, "articulacion": joint})
        return {"formato": V.FORMAT, "origen": self.stl, "largo_mm": self.largo, "cortes": self.cuts, "piezas": parts}

    def save_json(self, path: str) -> None:
        cfg = self.config()
        cfg["origen"] = os.path.relpath(self.stl, os.path.dirname(os.path.abspath(path)))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)

    # ------------------------------------------------------------------ selección y piezas
    def shell_at(self, origin, direction) -> int | None:
        if self._tris is None:
            return None
        hit = ray_first_hit(self._tris, origin, direction)
        return None if hit is None else int(self._owner[hit[0]])

    # ------------------------------------------------------------------ corte y pasador
    def add_cut_point(self, origin, direction) -> str | None:
        """Suma un punto del corte sobre la superficie; con el tercero corta y devuelve el nombre de la pieza nueva."""
        if self._tris is None:
            return None
        hit = ray_first_hit(self._tris, origin, direction)
        if hit is None:
            return None
        shell = int(self._owner[hit[0]])
        if self.points and shell != self.points[0][0]:
            raise ValueError("los 3 puntos tienen que estar sobre la misma parte")
        self.points.append((shell, np.asarray(origin, float) + np.asarray(direction, float) * hit[1]))
        self.result = None
        if len(self.points) < 3:
            return None
        cut = {"cascara": shell, "puntos": [[float(x) for x in q] for _s, q in self.points]}
        self.points = []
        return self.cut(cut)

    def cut(self, cut: dict) -> str:
        owner = next((p for p in self.parts if cut["cascara"] in p["cascaras"]), None)
        if owner is not None:
            raise ValueError(f"esa parte ya es de «{owner['nombre']}»: quitá la pieza antes de cortarla")
        shells, centre, into = V.cut_shell(self.shells, cut)
        self.cuts.append(cut)
        parts = self.parts
        self._set_shells(shells)
        pin = Params().shoulder_pin
        names = {p["nombre"] for p in parts}
        n = 1
        while f"pieza_{n}" in names:
            n += 1
        joint = {"tipo": "mushroom", "punto": [float(x) for x in centre], "normal": [float(x) for x in into],
                 **{f: getattr(pin, f) for f, *_ in PIN_FIELDS}}
        parts.append({"nombre": f"pieza_{n}", "tipo": V.PINNED, "cascaras": [len(shells) - 1],
                      "eje": "xyz"[int(np.argmax(np.abs(into)))], "articulacion": joint})
        self.active = len(parts) - 1
        return f"pieza_{n}"

    def undo_cut(self) -> None:
        """Deshace el último corte y quita las piezas que usaban la parte separada."""
        if not self.cuts:
            return
        gone = len(self.shells) - 1
        cuts = self.cuts[:-1]
        shells = V.apply_cuts(V.load_shells(self.stl, self.largo), cuts)
        for p in self.parts:
            p["cascaras"] = [i for i in p["cascaras"] if i != gone]
        self.parts = [p for p in self.parts if p["cascaras"]]
        self.cuts = cuts
        self._set_shells(shells)

    def active_joint(self) -> dict | None:
        if self.active is None or not 0 <= self.active < len(self.parts) or self.parts[self.active]["tipo"] != V.PINNED:
            return None
        return self.parts[self.active]["articulacion"]

    def move_pin(self, origin, direction) -> bool:
        """Lleva el pasador activo adonde el rayo cruza el plano de corte."""
        j = self.active_joint()
        if j is None:
            return False
        o, d, n, c = (np.asarray(x, float) for x in (origin, direction, j["normal"], j["punto"]))
        den = float(d @ n)
        if abs(den) < 0.05:                   # plano visto casi de canto: el clic no dice dónde
            return False
        j["punto"] = [float(x) for x in o + d * float((c - o) @ n) / den]
        self.result = None
        return True

    def set_pin(self, name: str, value: float) -> None:
        j = self.active_joint()
        if j is not None and abs(j[name] - value) > 1e-9:
            j[name] = float(value)
            self.result = None

    def toggle(self, shell: int) -> None:
        self.selection ^= {shell}

    def select_inside(self) -> None:
        """Suma las cáscaras que caben enteras en la caja de lo elegido (rayos de una rueda, tornillos de una hélice)."""
        if not self.selection:
            return
        lo = np.min([self.shells[i].bounds[0] for i in self.selection], axis=0) - 0.3
        hi = np.max([self.shells[i].bounds[1] for i in self.selection], axis=0) + 0.3
        self.selection |= {i for i, s in enumerate(self.shells) if (s.bounds[0] >= lo).all() and (s.bounds[1] <= hi).all()}

    def guess_axis(self) -> str:
        """El eje es la normal del buje o aro redondo más grande de lo elegido; sin ninguno, el lado más fino de la caja (un disco).

        Solo el lado más fino no alcanza: en una hélice de dos palas lo más fino es el ancho de la pala, no el eje."""
        best = None
        for i in self.selection:
            e = np.ptp(self.shells[i].bounds, axis=0)
            for k in range(3):
                across = np.delete(e, k)
                if across.min() >= 0.92 * across.max() and abs(e[k] - across.max()) > 0.1 * across.max():
                    if best is None or across.max() > best[0]:
                        best = (float(across.max()), k)
        if best is not None:
            return "xyz"[best[1]]
        lo = np.min([self.shells[i].bounds[0] for i in self.selection], axis=0)
        hi = np.max([self.shells[i].bounds[1] for i in self.selection], axis=0)
        return "xyz"[int(np.argmin(hi - lo))]

    def add_part(self, kind: str, axis: str | None = None) -> str:
        if kind not in V.TYPES:
            raise ValueError(f"tipo desconocido: {kind}")
        if not self.selection:
            raise ValueError("no hay cáscaras elegidas")
        axis = axis or self.guess_axis()
        taken = set(self.selection)
        for p in self.parts:                  # una cáscara es de una sola pieza
            p["cascaras"] = [i for i in p["cascaras"] if i not in taken]
        self.parts = [p for p in self.parts if p["cascaras"]]
        names = {p["nombre"] for p in self.parts}
        n = 1
        while f"{kind}_{n}" in names:
            n += 1
        name = f"{kind}_{n}"
        part = {"nombre": name, "tipo": kind, "cascaras": sorted(taken), "eje": axis, "articulacion": {"tipo": "split_axle"}}
        centre = self._hub_centre(taken, "xyz".index(axis)) if kind != "rueda" else None
        if centre:
            part["centro"] = centre
        self.parts.append(part)
        self.active = None
        self.selection.clear()
        self.result = None
        return name

    def _hub_centre(self, ids, k: int) -> list | None:
        """Centro del eje de una hélice o un volante: el de la cáscara redonda (buje, aro) más grande vista a lo largo del eje."""
        best = None
        for i in ids:
            lo, hi = self.shells[i].bounds
            e = np.delete(hi - lo, k)
            if e.min() >= 0.92 * e.max() and (best is None or e.max() > best[0]):
                best = (float(e.max()), (lo + hi) / 2)
        return None if best is None else [round(float(x), 3) for x in best[1]]

    def remove_part(self, index: int) -> None:
        del self.parts[index]
        self.active = None
        self.result = None

    # ------------------------------------------------------------------ armado y vista
    def build(self, progress=None) -> dict:
        self.result = V.build(self.config(), self.shells, progress=progress)
        return self.result

    def export(self, outdir: str) -> list[str]:
        if self.result is None:
            raise ValueError("primero hay que armar")
        return V.export(self.result, outdir)

    def scene(self, show_result: bool, pin_view: bool = False) -> list[tuple[str, trimesh.Trimesh, tuple]]:
        """`[(nombre, malla, color)]` de lo que se dibuja."""
        if show_result and self.result is not None:
            out = [("chasis", V.S.to_trimesh(self.result["chasis"]), CHASSIS_COLOR)]
            return out + [(k, V.S.to_trimesh(m), part_color(n)) for n, (k, m) in enumerate(self.result["piezas"].items())]
        owner = {i: n for n, p in enumerate(self.parts) for i in p["cascaras"]}
        groups: dict = {}
        for i, s in enumerate(self.shells):
            key = "sel" if i in self.selection else owner.get(i, "chasis")
            groups.setdefault(key, []).append(s)
        color = lambda k: SELECTION_COLOR if k == "sel" else CHASSIS_COLOR if k == "chasis" else part_color(k)
        out = [(f"g{k}", trimesh.util.concatenate(v), color(k)) for k, v in groups.items()]
        for n, (_s, q) in enumerate(self.points):
            dot = trimesh.creation.icosphere(subdivisions=2, radius=1.2)
            dot.apply_translation(q)
            out.append((f"punto{n}", dot, PIN_COLOR))
        j = self.active_joint()
        if pin_view and j is not None:        # todo translúcido para ver el pasador, que queda adentro
            out = [(k, m, (*c[:3], GHOST_ALPHA) if k.startswith("g") else c) for k, m, c in out]
            spec = replace(Params().shoulder_pin, **{f: j[f] for f, *_ in PIN_FIELDS})
            out.append(("pin", V.S.to_trimesh(mushroom_pin(np.asarray(j["punto"]), np.asarray(j["normal"]), spec)), PIN_COLOR))
        return out
