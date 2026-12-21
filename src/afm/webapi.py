"""API del motor para el navegador (Pyodide): bytes de entrada y de salida, sin rutas del usuario (plan del port, §6.1).

No depende de GTK ni de la GUI. Usa el flujo de `cli.run`; los archivos intermedios van a un directorio temporal, que
en Pyodide es el sistema de archivos en memoria (nada toca el disco del usuario ni sale del navegador).

    s = EngineSession()
    s.load_stl(bytes_del_stl)                 # → {"triangulos", "alto_mm", "estanca", "avisos"}
    r = s.build(texto_del_proyecto_json)      # → {"zip": bytes, "archivos": [...], "informe": {...}}
    r = s.demo()                              # figura sintética + proyecto de ejemplo
    s.add_catalog({"linea.json": b"...", "piezas/cabeza/x.stl": b"..."})   # carpeta de catálogo (rutas relativas)
    s.catalog_info()                          # → {"linea", "recetas", "paleta", "archivos", "bytes"}
    r = s.armar(texto_de_la_receta_json, bambu={"max_colors": 8, "min_area_pct": 0.5})   # figura desde piezas de catálogo, con color
"""
from __future__ import annotations

import dataclasses
import io
import json
import os
import shutil
import tempfile
import zipfile
from typing import Callable

from .i18n import tr

ProgressCb = Callable[[str], None]


def _aviso_pesado(n: int) -> str:
    """El aviso de «STL pesado»: `decimate_stl` lo quita (o lo cambia) comparando el texto entero, no una palabra del idioma."""
    return tr("web.aviso_pesado", n=n, max=HEAVY_STL_TRIANGLES)


def _progress(cb: ProgressCb | None):
    """El motor informa con `progress("texto")`; se adapta a cualquier callback de un argumento."""
    if cb is None:
        return lambda *a, **k: None
    return lambda *a, **k: cb(" ".join(str(x) for x in a))


# Por encima de esto el navegador tarda mucho (figura real de 19 532 tri: >1950 s; los STL de ejemplo tienen ~10 000).
HEAVY_STL_TRIANGLES = 15_000
# Límite duro: un STL binario pesa 84 B + 50 B por triángulo, así que 75 MB ≈ 1,5 M de triángulos. Más que eso no entra con
# holgura en la memoria de WebAssembly (Pyodide, ≤ 4 GB por pestaña, con el STL copiado varias veces) y se rechaza con un mensaje.
MAX_STL_TRIANGLES = 1_500_000
MAX_STL_BYTES = 75 * 1024 * 1024
MAX_CATALOG_BYTES = 300 * 1024 * 1024        # lo que se copia de la carpeta del catálogo al disco en memoria (el publicado de la línea pesa ~16–25 MB)


# Campos del proyecto que citan un archivo del escritorio: (ruta dentro del dict, descripción, ¿se puede omitir?).
_FILE_FIELDS = (("head.replacement_path", "web.campo_cabeza", False), ("hand.path", "web.campo_mano", False), ("foot.path", "web.campo_pie", False))


def _field_holder(d: dict, campo: str):
    *parents, key = campo.split(".")
    for k in parents:
        d = d[k]
    return d, key


def _referenced_files(data: dict) -> list:
    """[(descripción del campo, nombre del archivo, opcional, ruta del campo, ¿son las medidas?)] de lo que el proyecto cita; la mano
    suma su `.mano.json`. La descripción sale en el idioma actual: nada del código se apoya en ese texto."""
    out = []
    for campo, clave, opcional in _FILE_FIELDS:
        desc = tr(clave)
        try:
            holder, key = _field_holder(data, campo)
        except (KeyError, TypeError):
            continue
        ruta = holder.get(key) if isinstance(holder, dict) else None
        if not ruta:
            continue
        nombre = os.path.basename(str(ruta).replace("\\", "/"))
        out.append((desc, nombre, opcional, campo, False))
        if campo in ("hand.path", "foot.path"):
            out.append((tr("web.campo_medidas", campo=desc), os.path.splitext(nombre)[0] + ".mano.json", True, campo, True))
    return out


def _unsupported(data: dict) -> tuple[list, list]:
    """(bloqueos, avisos) de lo que el proyecto pide y la web no tiene. Un bloqueo cambiaría la figura (hay que generarla en el
    escritorio); un aviso solo quita el color, que la web no hornea."""
    bloqueos, avisos = [], []
    if data.get("parts"):
        bloqueos.append(tr("web.bloqueo_parts"))
    if data.get("accesorios"):
        bloqueos.append(tr("web.bloqueo_accesorios"))
    if data.get("color"):
        avisos.append(tr("web.aviso_color"))
    if (data.get("head") or {}).get("replacement_color_path"):
        avisos.append(tr("web.aviso_cabeza_fbx"))
    return bloqueos, avisos


class EngineSession:
    def __init__(self) -> None:
        self._dir = tempfile.mkdtemp(prefix="afm_")
        self._stl_path: str | None = None
        self._z_up = True
        self._last: dict | None = None
        self._adj = os.path.join(self._dir, "adjuntos")     # archivos que el proyecto referencia (cabeza, mano, pie)
        self._cat = os.path.join(self._dir, "catalogo")     # carpeta del catálogo (linea.json, paleta.json, piezas/, recetas/), copiada de la página
        self._cat_seen: dict[str, tuple] = {}               # archivo del catálogo → (tamaño, mtime) que la página ya tiene (la copió o la leyó con `catalog_read`)

    # ------------------------------------------------------------------ entrada
    def load_stl(self, data: bytes) -> dict:
        """Guarda el STL de la sesión y devuelve un resumen. Rechaza lo que no se pueda leer como malla."""
        import trimesh

        if len(data) > MAX_STL_BYTES:
            raise ValueError(tr("web.stl_pesa", mb=f"{len(data) / 1048576:.0f}", max=MAX_STL_BYTES // 1048576))
        try:
            mesh = trimesh.load(io.BytesIO(bytes(data)), file_type="stl", process=False)
        except Exception as exc:        # noqa: BLE001 — se informa tal cual al usuario
            raise ValueError(tr("web.stl_ilegible", detail=exc)) from exc
        if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
            raise ValueError(tr("web.stl_sin_malla"))
        if len(mesh.faces) > MAX_STL_TRIANGLES:
            raise ValueError(tr("web.stl_triangulos", n=len(mesh.faces), max=MAX_STL_TRIANGLES))
        path = os.path.join(self._dir, "figura.stl")
        with open(path, "wb") as f:
            f.write(bytes(data))
        self._stl_path = path
        self._z_up = int(mesh.extents.argmax()) == 2
        merged = mesh.copy()
        merged.merge_vertices()
        avisos = [] if self._z_up else [tr("web.aviso_eje")]
        if len(mesh.faces) > HEAVY_STL_TRIANGLES:
            avisos.append(_aviso_pesado(len(mesh.faces)))
        return {"triangulos": int(len(mesh.faces)),
                "alto_mm": float(mesh.bounds[1][2] - mesh.bounds[0][2]),
                "estanca": bool(merged.is_watertight),
                "z_arriba": self._z_up,
                "pesado": len(mesh.faces) > HEAVY_STL_TRIANGLES,
                "avisos": avisos}

    def decimate_loaded(self, target: int = 10_000) -> dict:
        """Reduce el STL cargado a ~`target` triángulos (decimación cuadrática) y lo deja como el STL de la sesión.

        No cambia el sistema de coordenadas (solo hay menos caras), así que los puntos elegidos en el visor siguen
        valiendo. Devuelve el resumen de `load_stl` más `stl` (bytes del STL reducido) y `reducido`; si ya tiene
        `target` triángulos o menos, no toca nada (`stl` = None)."""
        import numpy as np
        import trimesh

        if self._stl_path is None:
            raise RuntimeError(tr("web.primero_stl"))
        target = int(target)
        if target < 100:
            raise ValueError(tr("web.decimar_chico"))
        mesh = trimesh.load(self._stl_path, file_type="stl", process=False)
        mesh.merge_vertices()
        n0 = len(mesh.faces)
        if n0 <= target:
            with open(self._stl_path, "rb") as f:
                info = self.load_stl(f.read())
            return {**info, "stl": None, "reducido": False, "triangulos_antes": n0}
        try:
            import fast_simplification as fs
        except ImportError as exc:
            raise RuntimeError("falta fast_simplification: no se puede decimar") from exc
        v, f = fs.simplify(mesh.vertices.astype(np.float32), mesh.faces.astype(np.int32),
                           target_reduction=1.0 - target / n0, agg=5)
        out = trimesh.Trimesh(v, f, process=False)
        data = bytes(out.export(file_type="stl"))
        info = self.load_stl(data)
        # el alto no debe moverse más de 0,5 %: si se mueve, la decimación se comió el modelo
        h0 = float(mesh.bounds[1][2] - mesh.bounds[0][2])
        if h0 > 0 and abs(info["alto_mm"] - h0) > 0.005 * h0:
            with open(self._stl_path, "wb") as fh:      # no se aplica: se vuelve al original
                trimesh.Trimesh(mesh.vertices, mesh.faces, process=False).export(fh, file_type="stl")
            info = self.load_stl(open(self._stl_path, "rb").read())
            return {**info, "stl": None, "reducido": False, "triangulos_antes": n0,
                    "avisos": info["avisos"] + [tr("web.decimar_altura")]}
        # fast_simplification puede detenerse lejos del objetivo (esfera UV de 1,48 M tri pedida a 10 000 → 47 482, también
        # en nativo y con más pasadas): se dice tal cual en vez de repetir el aviso genérico de «conviene decimarlo».
        corto = info["triangulos"] > 1.5 * target
        avisos = [x for x in info["avisos"] if x != _aviso_pesado(info["triangulos"])] if corto else info["avisos"]
        if corto:
            avisos.append(tr("web.decimar_corta", n=info["triangulos"], target=target))
        return {**info, "avisos": avisos, "stl": data, "reducido": True, "reduccion_corta": corto, "triangulos_antes": n0}

    def figure_frame(self, crown_z: float | None = None, ref_height: float = 100.0) -> dict:
        """Transformación del STL crudo (Z arriba) al marco normalizado en que se guardan los planos del proyecto:
        `figura = k·archivo + offset`. `crown_z` es la cota de la coronilla en unidades del archivo (None = punto más
        alto). Usa la misma carga y reparación que el motor (`meshio.load_figure`), así que el centro coincide."""
        from . import meshio

        if self._stl_path is None:
            raise ValueError("primero hay que cargar un STL")
        if not self._z_up:
            raise ValueError("el STL no tiene Z arriba: no se pueden llevar puntos del visor a la figura")
        _mesh, rep = meshio.load_figure(self._stl_path, float(ref_height), crown_z)
        return {"k": float(rep.scale), "offset": rep.to_figure([0.0, 0.0, 0.0])[0].tolist(),
                "ref_height": float(ref_height)}

    # ------------------------------------------------------------------ proyecto
    @staticmethod
    def new_project() -> dict:
        """Proyecto nuevo con los valores por defecto (el mismo `Project()` del escritorio): sin simetría, sin miembros.

        Permite empezar desde el STL solo, como en el programa de escritorio: los planos se marcan en el visor y la página los
        suma a este proyecto al generar o al guardar."""
        from .project import Project

        return Project().to_dict()

    @staticmethod
    def scale_project(project: str | dict, ref_height: float) -> dict:
        """«Altura de la figura» (FIG-3): lo que hace `Session.set_ref_height` con el proyecto. Cambia `params.ref_height` y multiplica por
        k = nueva / actual todo lo que está medido sobre la figura (planos, siluetas, recortes, centros de pasador, ejes: `Project.scale_geometry`).
        Las medidas absolutas de impresión (pasadores, holgura, clic) no se tocan. Mismo rango que el escritorio (`Session.REF_HEIGHT_RANGE`)."""
        import math

        from .gui.session import Session
        from .project import Project

        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        proj = Project.from_dict(data)
        mm = float(ref_height)
        lo, hi = Session.REF_HEIGHT_RANGE
        if not math.isfinite(mm) or not (lo <= mm <= hi):
            raise ValueError(f"la altura tiene que estar entre {lo:g} y {hi:g} mm")
        k = mm / float(proj.params.ref_height)
        if abs(k - 1.0) > 1e-9:
            proj.scale_geometry(k)
            proj.params.ref_height = mm
        return proj.to_dict()

    # ------------------------------------------------------------------ tipo de articulación por lugar (PAR-3)
    @staticmethod
    def joint_profile(params: str | dict | None = None) -> dict:
        """Lo que la página necesita para «Tipo de articulación por lugar» (`gui.joint_profile` del escritorio, sin GTK).

        ``params`` es el bloque ``params`` del proyecto (objeto o texto; ``None``: los de fábrica): de él salen el permiso de piezas
        sueltas (``allow_loose_pieces``) y los valores por defecto de cada campo, que dependen de los pasadores y la holgura de la línea.
        Devuelve ``{"title", "help", "default_label", "slots": [{"slot", "label", "types": [{"id", "label", "fields": [{"name", "label", "kind",
        "default", "lo", "hi", "step", "decimals"}]}]}]}`` con los lugares en el orden del escritorio, los tipos que sirven en cada uno
        (los que piden piezas sueltas solo si la línea las permite) y los textos en el idioma del motor.
        """
        from . import joint_types as JT
        from .gui import joint_profile as JP
        from .joint_types.fields import fields_of
        from .params import Params

        raw = json.loads(params) if isinstance(params, (str, bytes)) else params
        p = Params.from_dict(raw) if raw else Params()
        loose = bool(getattr(p, "allow_loose_pieces", False))
        have = {s for i in JT.ids() for s in JT.get(i).slots}
        slots = []
        for slot in (s for s in JP.PANEL_SLOTS if s in have):
            types = []
            for tid in JT.ids():
                t = JT.get(tid)
                if slot not in t.slots or (getattr(t, "needs_loose", False) and not loose):
                    continue
                fields = [{"name": f.name, "label": JP.field_label(f.name), "kind": f.kind, "default": f.default, "lo": f.lo, "hi": f.hi,
                           "step": f.step, "decimals": f.decimals} for f in fields_of(tid, p, slot)]
                types.append({"id": tid, "label": JP.type_label(tid), "fields": fields})
            slots.append({"slot": slot, "label": JP.slot_label(slot), "types": types})
        return {"title": tr("parametros.tipo_de_articulacion_por_lugar"), "help": tr("parametros.tipo_por_lugar_ayuda"),
                "default_label": JP.default_label(), "slots": slots}

    # ------------------------------------------------------------------ miembros
    @staticmethod
    def new_limb(name: str, kind: str, p0, p1, p2, auto: bool = True) -> dict:
        """Miembro (brazo/pierna) cuyo plano pasa por 3 puntos del STL, listo para el `.proyecto`.

        Mismos valores por defecto que `gui.session.Session.add_limb` (losa «outward» de 12 × 1,653 mm en brazos y en
        planos de costado; prisma simétrico de 100 mm en el resto). Con `auto=True` la silueta la propone el motor
        (`autosil`) al generar; el editor de polígonos (M3) la corrige después. Devuelve `LimbSpec.to_dict()`.
        """
        import numpy as np

        from .limbs import LimbSpec, check_limb_plane, plane_is_lateral
        from .planes import Plane

        if kind not in ("arm", "leg"):
            raise ValueError(tr("web.miembro_tipo"))
        plane = Plane.from_points(p0, p1, p2, name)        # ValueError si son colineales
        check_limb_plane(plane)
        outward = kind == "arm" or plane_is_lateral(plane)
        thickness = 12 * 1.653 if outward else 100.0       # ARM_SLAB_MM / prisma de cadera
        spec = LimbSpec(name, kind, plane, np.zeros((0, 3)), thickness, auto=auto,
                        extrude="outward" if outward else "symmetric")
        return spec.to_dict()

    @staticmethod
    def new_limb_on_symmetry(name: str, kind: str, offset: float | None = None, auto: bool = True) -> dict:
        """Miembro cuyo plano se TOMA del de simetría (en el marco de trabajo, x = 0 con normal +X) y se corta `offset` mm hacia
        afuera (`LimbSpec.cut_offset`): «Agregar plano de brazo / pierna desde la simetría» del escritorio, sin elegir 3 puntos.
        Por defecto 7 mm en la pierna y 12 mm en el brazo. Mismos valores que `Session.add_limb_on_symmetry`. Devuelve `LimbSpec.to_dict()`."""
        import numpy as np

        from .gui.session import ARM_SLAB_MM
        from .limbs import DEFAULT_ARM_CUT_X, DEFAULT_LEG_CUT_X, LimbSpec
        from .planes import Plane

        if kind not in ("arm", "leg"):
            raise ValueError(tr("web.miembro_tipo"))
        off = float(DEFAULT_LEG_CUT_X if kind == "leg" else DEFAULT_ARM_CUT_X) if offset is None else float(offset)
        if not np.isfinite(off) or not (0.5 <= off <= 200.0):
            raise ValueError(tr("session.el_desplazamiento_del_corte_tiene_que"))
        plane = Plane.from_normal((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), name)
        spec = LimbSpec(name, kind, plane, np.zeros((0, 3)), ARM_SLAB_MM, auto=auto, extrude="outward")
        spec.cut_offset = off
        return spec.to_dict()

    @staticmethod
    def new_joint(project: str | dict, limb: str, p0, p1, p2) -> dict:
        """Rodilla (pierna) o codo (brazo) cuyo plano pasa por 3 puntos, ya en el marco de la figura: «Plano de la rodilla / del codo» del
        escritorio (`Controller._finish_joint_plane` → `Session.add_joint`). ``project`` es el proyecto con el miembro ``limb`` (los
        miembros elegidos en la página ya están adentro). Lo mismo que el escritorio: el eje de la bisagra arranca sobre el plano a la
        altura mínima de pared y sigue su inclinación. ValueError con el motivo si el miembro no existe, ya tiene articulación o el plano
        es casi vertical. Devuelve `JointSpec.to_dict()`; la página lo agrega a ``project.joints``."""
        import numpy as np

        from .gui.session import Session
        from .project import Project

        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        sess = Session(Project.from_dict(data))
        if sess.limb(limb) is None:
            raise ValueError(tr("web.sin_miembro", name=limb))
        pts = np.asarray([p0, p1, p2], float)
        plane = Session.plane_from_points(pts, "articulación")
        return sess.add_joint(limb, plane, anchor=pts.mean(axis=0)).to_dict()

    # ------------------------------------------------------------------ cuello y cintura
    @staticmethod
    def new_head(p0, p1, p2, name: str = "cabeza cuerpo") -> dict:
        """Cabeza articulada cuyo plano del cuello pasa por 3 puntos (2 en la nuca y 1 bajo el mentón), ya en el marco
        de la figura. Misma validación que `Session.set_head` (plano casi vertical o girado de costado → ValueError);
        el pasador lo propone el motor. Devuelve `HeadSpec.to_dict()`."""
        from .head import HeadSpec, neck_plane
        from .planes import Plane

        spec = HeadSpec(Plane.from_points(p0, p1, p2, name))
        neck_plane(spec)
        return spec.to_dict()

    @staticmethod
    def new_waist(p0, p1, p2, name: str = "cintura") -> dict:
        """Cintura articulada cuyo plano de corte pasa por 3 puntos, ya en el marco de la figura. Misma validación que
        `Session.set_waist`; el pasador lo propone el motor. Devuelve `WaistSpec.to_dict()`."""
        from .planes import Plane
        from .waist import WaistSpec, waist_plane

        spec = WaistSpec(Plane.from_points(p0, p1, p2, name))
        waist_plane(spec)
        return spec.to_dict()

    # ------------------------------------------------------------------ archivos que el proyecto referencia
    def add_files(self, files: dict) -> dict:
        """Guarda archivos adjuntos ({nombre: bytes}) para los proyectos que los citan por ruta (cabeza de reemplazo, mano,
        pie). Se identifican por el nombre del archivo; la ruta del escritorio del proyecto no se usa."""
        os.makedirs(self._adj, exist_ok=True)
        total = sum(os.path.getsize(os.path.join(self._adj, f)) for f in os.listdir(self._adj))
        guardados = []
        for raw, data in files.items():
            nombre = os.path.basename(str(raw).replace("\\", "/"))
            if not nombre or nombre in (".", ".."):
                raise ValueError(tr("web.nombre_invalido", raw=repr(raw)))
            data = bytes(data)
            if len(data) > MAX_STL_BYTES:
                raise ValueError(tr("web.archivo_pesa", nombre=nombre, mb=f"{len(data) / 1048576:.0f}", max=MAX_STL_BYTES // 1048576))
            total += len(data)
            if total > 2 * MAX_STL_BYTES:
                raise ValueError("los archivos adjuntos suman demasiado para el navegador")
            with open(os.path.join(self._adj, nombre), "wb") as f:
                f.write(data)
            guardados.append(nombre)
        return {"adjuntos": sorted(os.listdir(self._adj)), "guardados": sorted(guardados)}

    # ------------------------------------------------------------------ catálogo (piezas, recetas y color)
    def add_catalog(self, files: dict) -> dict:
        """Copia archivos de un catálogo ({ruta relativa: bytes}) al disco en memoria. La página manda lo que hay en la carpeta que elige la
        persona (los nombres pueden traer la carpeta elegida como primer tramo: `catalog_info` encuentra la raíz). Se pueden mandar de a tandas."""
        os.makedirs(self._cat, exist_ok=True)
        total = sum(os.path.getsize(os.path.join(r, f)) for r, _d, fs in os.walk(self._cat) for f in fs)
        for raw, data in files.items():
            rel = "/".join(t for t in str(raw).replace("\\", "/").split("/") if t not in ("", "."))
            if not rel or ".." in rel.split("/"):
                raise ValueError(tr("web.ruta_invalida", raw=repr(raw)))
            data = bytes(data)
            total += len(data)
            if total > MAX_CATALOG_BYTES:
                raise ValueError(tr("web.catalogo_pesa", max=MAX_CATALOG_BYTES // 1048576))
            dest = os.path.join(self._cat, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
            self._cat_seen[rel] = self._cat_stat(rel)
        return self.catalog_info()

    def _cat_stat(self, rel: str) -> tuple:
        st = os.stat(os.path.join(self._cat, *rel.split("/")))
        return (st.st_size, st.st_mtime_ns)

    def catalog_changed(self) -> list:
        """Archivos del catálogo que la página todavía no tiene (los que crea `new_catalog` o `catalog_add`), para que los traiga con `catalog_read`: así
        el catálogo sobrevive a «Cancelar» (el worker nuevo arranca vacío y la página reenvía lo que guardó)."""
        out = []
        for r, _d, fs in os.walk(self._cat):
            for fn in fs:
                rel = os.path.relpath(os.path.join(r, fn), self._cat).replace(os.sep, "/")
                if self._cat_seen.get(rel) != self._cat_stat(rel):
                    out.append(rel)
        return sorted(out)

    def catalog_read(self, rel: str) -> bytes:
        """Un archivo del catálogo (ruta de `catalog_changed`); queda anotado como entregado."""
        rel = "/".join(t for t in str(rel).replace("\\", "/").split("/") if t not in ("", "."))
        if not rel or ".." in rel.split("/"):
            raise ValueError(tr("web.ruta_invalida", raw=repr(rel)))
        with open(os.path.join(self._cat, *rel.split("/")), "rb") as f:
            data = f.read()
        self._cat_seen[rel] = self._cat_stat(rel)
        return data

    def _catalog_root(self) -> str | None:
        """La carpeta más cercana a la raíz que tiene `linea.json` (la persona puede haber elegido la carpeta de arriba)."""
        best = None
        for root, dirs, files in os.walk(self._cat):
            dirs.sort()
            if "linea.json" in files and (best is None or root.count(os.sep) < best.count(os.sep)):
                best = root
        return best

    def catalog_info(self) -> dict:
        """Qué hay en el catálogo copiado: la línea, las recetas (con su contenido, para elegir y editar en la página), si trae paleta."""
        root = self._catalog_root()
        n = sum(len(fs) for _r, _d, fs in os.walk(self._cat)) if os.path.isdir(self._cat) else 0
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _d, fs in os.walk(self._cat) for f in fs) if n else 0
        if root is None:
            return {"linea": None, "recetas": [], "paleta": False, "roles": [], "archivos": n, "bytes": size}
        with open(os.path.join(root, "linea.json"), encoding="utf-8") as f:
            linea = json.load(f)
        recetas = []
        for carpeta in ("figuras", "recetas"):
            d = os.path.join(root, carpeta)
            for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if fn.endswith(".receta.json"):
                    with open(os.path.join(d, fn), encoding="utf-8") as f:
                        recetas.append({"archivo": f"{carpeta}/{fn}", "personaje": fn[: -len(".receta.json")], "receta": json.load(f)})
        roles = []
        try:
            with open(os.path.join(root, "paleta.json"), encoding="utf-8") as f:
                roles = [{"id": r["id"], "nombre": r.get("nombre", r["id"]), "hex": r["hex"]} for r in json.load(f).get("roles", []) if r.get("id") and r.get("hex")]
        except (OSError, ValueError, AttributeError):
            pass                              # sin paleta (o ilegible): la figura sale con el color que traigan las piezas
        piezas = []
        try:
            from .catalog import Catalog

            piezas = [{"ref": m.ref, "id": m.id, "version": m.version, "tipo": m.tipo} for m in Catalog.open(root).list(all_versions=True)]
        except Exception:                     # noqa: BLE001 — un catálogo a medio copiar no rompe el resumen
            pass
        return {"linea": {"nombre": linea.get("nombre"), "altura_mm": linea.get("altura_mm")}, "recetas": recetas, "piezas": piezas,
                "paleta": os.path.isfile(os.path.join(root, "paleta.json")), "roles": roles, "archivos": n, "bytes": size}

    # ------------------------------------------------------------------ catalogar la figura cortada
    def new_catalog(self, nombre: str, altura_mm: float = 100.0) -> dict:
        """«Crear catálogo» (CAT-2): una línea vacía en el disco en memoria, para catalogar la figura cuando todavía no hay una abierta."""
        from .catalog import Catalog, CatalogError

        if self._catalog_root() is not None:
            raise ValueError(tr("web.catalogo_abierto"))
        nombre = str(nombre or "").strip()
        try:
            Catalog.create(os.path.join(self._cat, nombre or "linea"), nombre, float(altura_mm))
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc
        return self.catalog_info()

    def _catalog_session(self, project: str | dict, name: str, progress_cb: ProgressCb | None = None, need_catalog: bool = True):
        """El `Session` del escritorio con la figura cargada, el proyecto de la página y el catálogo abierto: lo que usa «Catalogar esta figura»."""
        from .gui.session import Session
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        root = self._catalog_root()
        if root is None and need_catalog:
            raise ValueError(tr("web.catalogo_primero"))
        progress = _progress(progress_cb)
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        data, avisos = self._attach_paths(data)
        proj = Project.from_dict(data)
        sess = Session(proj)
        progress(tr("web.cargando_figura"))
        sess.load(self._stl_path, crown_z=proj.crown_z)
        for limb in [l.name for l in proj.limbs if len(l.polygon) == 0]:     # miembros sin silueta: la propone `autosil`, como al generar
            progress(tr("web.proponiendo_silueta", limb=limb))
            try:
                sess.propose_silhouette(limb)
            except ValueError as exc:
                raise ValueError(tr("web.silueta_no", limb=limb, detail=exc)) from exc
        if root is not None:
            sess.open_catalog(root)
        sess.stl_path = str(name or "figura") + ".stl"       # el prefijo de los ids y el origen de las piezas salen del nombre (no de figura.stl)
        return sess, avisos

    def catalog_add_options(self, project: str | dict, name: str = "figura") -> dict:
        """Lo que ofrece «Catalogar esta figura…»: prefijo, los lugares (cabeza, torso, brazo, pierna) con si están disponibles y las piezas que
        ya salieron de esta figura (`Session.catalog_add_options`)."""
        sess, _ = self._catalog_session(project, name)
        return sess.catalog_add_options()

    def catalog_add(self, project: str | dict, name: str = "figura", places=None, new_version: bool = False, progress_cb: ProgressCb | None = None) -> dict:
        """«Catalogar esta figura» (CAT-3): saca las piezas crudas con puertos de la figura cortada y las guarda en el catálogo copiado, con el
        mismo código del escritorio (`Session.catalog_add` → `extract_all` + `Catalog.add_piece`). Devuelve {piezas, avisos, catalogo}."""
        sess, avisos = self._catalog_session(project, name, progress_cb)
        _progress(progress_cb)(tr("web.sacando_piezas"))
        res = sess.catalog_add(sess.catalog_prefix(), places=list(places) if places else None, new_version=bool(new_version))
        piezas = [{"ref": m.ref, "id": m.id, "version": m.version, "tipo": m.tipo} for m in res["piezas"]]
        return {"piezas": piezas, "avisos": avisos + list(res["avisos"]), "catalogo": self.catalog_info()}

    def catalog_zip(self) -> dict:
        """El catálogo copiado (con lo catalogado) como ZIP, para bajarlo y llevarlo a su carpeta: el navegador no puede escribir en ella."""
        root = self._catalog_root()
        if root is None:
            raise RuntimeError(tr("web.sin_catalogo"))
        base = os.path.basename(root.rstrip(os.sep)) or "catalogo"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for r, dirs, files in os.walk(root):
                dirs[:] = sorted(d for d in dirs if d != ".git")
                for fn in sorted(files):
                    full = os.path.join(r, fn)
                    z.write(full, base + "/" + os.path.relpath(full, root).replace(os.sep, "/"))
        return {"zip": buf.getvalue(), "nombre": base}

    def armar(self, receta: str | dict, progress_cb: ProgressCb | None = None, name: str | None = None, color_overrides: dict | None = None,
              bambu: dict | None = None, orient: bool | str = False, flat: bool = False, fill_hip: bool = False) -> dict:
        """`afm armar` en el navegador: arma la figura de la receta solo con piezas del catálogo copiado (`add_catalog`), la valida y exporta con
        el color de las piezas y, si se pide, el 3MF de Bambu (`bambu` = {max_colors, min_area_pct}). `color_overrides` = {rol: "#RRGGBB"}.
        `orient` apoya las piezas en la cama (sentada, cabeza arriba; "auto" = menor voladizo); `flat` (con `orient`) imprime sin soportes con el corte
        de `Params.flat_depth` y `fill_hip` rellena los muslos hasta la pelvis (como las opciones de exportación de «Generar» del escritorio).
        Devuelve lo mismo que `build`: el ZIP, la lista de archivos y el informe."""
        from . import cli

        root = self._catalog_root()
        if root is None:
            raise RuntimeError(tr("web.catalogo_copiar"))
        text = receta if isinstance(receta, str) else json.dumps(receta)
        path = os.path.join(self._dir, "receta.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        out = os.path.join(self._dir, "salida")
        shutil.rmtree(out, ignore_errors=True)
        info = cli.run_armar(path, out, name, root, progress=_progress(progress_cb), orient=orient, flat=-1.0 if flat else None, fill_hip=bool(fill_hip and flat),
                             color_overrides=color_overrides or None, bambu=bambu)
        self._last = None                  # `preview_pose` es del flujo con STL
        res = self._zip_dir(out, progress_cb, info)
        res["avisos"] = []
        return res

    def project_files(self, project: str | dict) -> dict:
        """Qué archivos externos cita el proyecto y cuáles ya están adjuntos: [{campo, archivo, adjunto, opcional}]."""
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        have = set(os.listdir(self._adj)) if os.path.isdir(self._adj) else set()
        bloqueos, avisos = _unsupported(data)
        return {"archivos": [{"campo": campo, "archivo": nombre, "adjunto": nombre in have, "opcional": opcional}
                             for campo, nombre, opcional, _, _m in _referenced_files(data)], "bloqueos": bloqueos, "avisos": avisos}

    def _attach_paths(self, data: dict) -> tuple[dict, list]:
        """(copia del proyecto lista para la web, avisos): rutas de archivos externos apuntando a los adjuntos y sin el color.
        Si el proyecto pide algo que la web no tiene o falta un archivo, `ValueError` dice qué."""
        bloqueos, avisos = _unsupported(data)
        if bloqueos:
            raise ValueError("el proyecto usa algo que la web no soporta: " + "; ".join(bloqueos))
        have = set(os.listdir(self._adj)) if os.path.isdir(self._adj) else set()
        out = json.loads(json.dumps(data))
        faltan = []
        for campo, nombre, opcional, ruta_campo, medidas in _referenced_files(data):
            if nombre in have:
                if not medidas:
                    holder, key = _field_holder(out, ruta_campo)
                    holder[key] = os.path.join(self._adj, nombre)
            elif not opcional:
                faltan.append(f"«{nombre}» ({campo})")
        if faltan:
            raise ValueError(tr("web.faltan_archivos", lista=", ".join(faltan)))
        out.pop("color", None)
        if isinstance(out.get("head"), dict):
            out["head"].pop("replacement_color_path", None)
        return out, avisos

    # ------------------------------------------------------------------ salida
    def build(self, project: str | dict, progress_cb: ProgressCb | None = None, name: str = "figura",
              orient: bool | str = False, flat: bool = False, fill_hip: bool = False) -> dict:
        """Articula el STL cargado con el proyecto (texto JSON o dict). Devuelve el ZIP con todos los archivos.

        `orient`: apoya las piezas en la cama (True) o en la orientación de menor voladizo ("auto"). `flat`: imprimir sin soportes (aplana piernas
        y cola con el corte `Params.flat_depth` y gira los brazos); `fill_hip`: con `flat`, el muslo se queda con la loncha de pelvis que saca el corte."""
        from . import cli
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        data, avisos = self._attach_paths(data)
        proj = Project.from_dict(data)
        if flat and fill_hip:
            proj.params = dataclasses.replace(proj.params, flat_fill_hip=True)
        self._fill_silhouettes(proj, _progress(progress_cb))
        res = self._run(self._stl_path, proj, name, progress_cb, orient, cli, proj.params.flat_depth if flat else None)
        res["avisos"] = avisos
        return res

    def _fill_silhouettes(self, proj, progress) -> None:
        """Miembros sin polígono (creados en el visor con 3 puntos): la silueta la propone `autosil`, igual que
        «Proponer silueta» en la GUI de escritorio. Se corrige después con el editor de polígonos (M3)."""
        pending = [l.name for l in proj.limbs if len(l.polygon) == 0]
        if not pending:
            return
        from .gui.session import Session

        progress(tr("web.proponiendo_siluetas"))
        sess = Session(proj)
        sess.load(self._stl_path, crown_z=proj.crown_z)
        for name in pending:
            try:
                sess.propose_silhouette(name)
            except ValueError as exc:
                raise ValueError(tr("web.silueta_no", limb=name, detail=exc)) from exc

    def limb_editor(self, project: str | dict, name: str, propose: bool = True, which: int = 1) -> dict:
        """Datos para el editor de polígonos 2D de la página (M3) del miembro ``name`` del proyecto.

        Devuelve el plano del miembro (``origin``, ``u``, ``v``, ``normal``: con ellos la página pasa de (u, v) a 3D),
        el fondo (``silueta``: polígonos ``{exterior, holes}`` en (u, v) de la figura proyectada sobre ese plano, el lado
        de trabajo x ≥ 0 como en la GUI de escritorio), el polígono actual en (u, v) (``polygon``, vacío si el miembro
        no tiene) y, con ``propose``, la propuesta de `autosil` (``propuesta``; ``None`` y ``aviso`` si no hay tramo
        donde el miembro quede separado del tronco, p. ej. el brazo pegado al cuerpo: hay que dibujarlo).

        ``which`` elige la silueta: 1 = la principal (plano del miembro), 2 = la 2.ª (plano perpendicular, normalmente de frente:
        `Session.cross_plane`) y 3 = la 3.ª (vista desde arriba: `Session.cross2_plane`). Con 2 y 3 también devuelve ``plane_name``
        (el nombre del plano de dibujo) y ``thickness`` (la de la silueta si ya existe).
        """
        import numpy as np

        from .gui.session import Session
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        proj = Project.from_dict(data)
        sess = Session(proj)
        sess.load(self._stl_path, crown_z=proj.crown_z)
        spec = sess.limb(name)
        if spec is None:
            raise ValueError(tr("web.sin_miembro", name=name))
        if which not in (1, 2, 3):
            raise ValueError("which tiene que ser 1, 2 o 3")
        cut = spec.cross if which == 2 else spec.cross2 if which == 3 else None
        plane = spec.plane if which == 1 else sess.cross_plane(name) if which == 2 else sess.cross2_plane(name)
        poly_now = spec.polygon if which == 1 else (cut.polygon if cut is not None else [])
        out: dict = {"nombre": name, "tipo": spec.kind, "which": which, "plane_name": plane.name,
                     "thickness": None if cut is None else float(cut.thickness),
                     "origin": plane.origin.tolist(), "u": plane.u.tolist(), "v": plane.v.tolist(), "normal": plane.normal.tolist(),
                     "silueta": [{"exterior": g["exterior"].tolist(), "holes": [h.tolist() for h in g["holes"]]}
                                 for g in sess.silhouette(plane)],
                     "polygon": plane.to_uv(np.asarray(poly_now, float)).tolist() if len(poly_now) >= 3 else [],
                     "propuesta": None, "aviso": None}
        if propose:
            try:
                poly = sess.propose_silhouette(name, cross=which == 2, cross2=which == 3)
                out["propuesta"] = plane.to_uv(np.asarray(poly, float)).tolist()
            except ValueError as exc:
                out["aviso"] = str(exc)
        return out

    def apply_limb_cut(self, project: str | dict, name: str, which: int, polygon, plane: dict | None = None) -> dict:
        """Pone la 2.ª (``which`` = 2) o la 3.ª silueta (3) de ``name`` con ``polygon`` (Nx3, en el marco del proyecto, sobre ``plane`` =
        ``{"origin", "normal", "name"}``; sin él, el plano que da la sesión: `cross_plane` / `cross2_plane`). Usa `Session.set_limb_cross` /
        `set_limb_cross2`, así que una pierna con plano de costado y 2.ª silueta de frente queda como en el escritorio (principal simétrica).
        Devuelve el `LimbSpec.to_dict()` completo del miembro, que la página pone en su lugar de ``project.limbs``."""
        import numpy as np

        from .gui.session import Session
        from .limbs import LimbCut
        from .planes import Plane
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        if which not in (2, 3):
            raise ValueError("which tiene que ser 2 o 3")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        proj = Project.from_dict(data)
        sess = Session(proj)
        sess.load(self._stl_path, crown_z=proj.crown_z)
        spec = sess.limb(name)
        if spec is None:
            raise ValueError(tr("web.sin_miembro", name=name))
        poly = np.asarray(polygon, float)
        if plane is not None:                         # el plano en que se dibujó: no se recalcula (el de la 3.ª depende de la silueta principal)
            pl = Plane.from_normal(plane["origin"], plane["normal"], plane.get("name") or "")
            seed = LimbCut(pl, np.zeros((0, 3)))
            if which == 2:
                spec.cross = seed
            else:
                spec.cross2 = seed
        if which == 2:
            sess.set_limb_cross(name, poly)
        else:
            sess.set_limb_cross2(name, poly)
        return spec.to_dict()

    def pin_editor(self, project: str | dict, name: str, figure: str | None = None) -> dict:
        """Datos para colocar el pasador del miembro ``name`` sobre su cara de contacto (MIE-9), como el modo PIN del escritorio.

        Devuelve el plano de la cara (``origin``, ``u``, ``v``, ``normal`` = hacia el torso, ``outward``), la huella de la cara en (u, v)
        (``face``: polígonos ``{exterior, holes}``), el centro del pasador (``center``, (u, v); ``auto`` si lo propone el programa y no el
        proyecto), el que propondría el programa (``default``), las medidas del pasador (``pin``) con la holgura y la pared mínima, el
        punto más ancho de la cara (``widest``), el aviso de cruce con el pasador del espejo (``reach``, mm o ``None``) y los mínimos
        de la herramienta (``lo_shaft``, ``lo_head``) y las claves de parámetro que cambia «achicar» (``keys``).

        Con un catálogo abierto también arma la mira asistida (`pin_aid.PinAid`, ``figure`` = nombre de esta figura para no contarla) y la
        deja lista para `pin_aim`; ``aim`` trae el nombre del catálogo y la lectura del centro actual (``None`` sin catálogo o si el miembro no
        lleva puerto de catálogo).
        """
        import numpy as np

        from .gui.controller import PARAM_FIELDS
        from .gui.session import Session
        from .pin_ghost import widest_point
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        sess = Session(Project.from_dict(data))
        sess.load(self._stl_path, crown_z=sess.project.crown_z)
        spec = sess.limb(name)
        if spec is None:
            raise ValueError(tr("web.sin_miembro", name=name))
        if len(spec.polygon) < 3:                      # sin silueta: la propone `autosil`, como al generar
            try:
                sess.propose_silhouette(name)
            except ValueError as exc:
                raise ValueError(tr("web.silueta_no", limb=name, detail=exc)) from exc
        prev = sess.pin_preview(name, allow_small=True)
        pl, pin, prm = prev.plane, sess.pin_spec(name), sess.project.params
        pre = "hip_pin" if spec.kind == "leg" else "shoulder_pin"
        lo = {f[0]: f[2] for f in PARAM_FIELDS}
        wuv, wd = widest_point(prev.shape)
        geoms = list(prev.shape.geoms) if hasattr(prev.shape, "geoms") else [prev.shape]
        face = [{"exterior": [list(map(float, c)) for c in g.exterior.coords],
                 "holes": [[list(map(float, c)) for c in h.coords] for h in g.interiors]}
                for g in geoms if g.geom_type == "Polygon" and not g.is_empty]
        center = prev.project(np.asarray(spec.pin_center, float) if spec.pin_center is not None else prev.default_center)
        aim = self._aim_open(sess, prev, spec.kind, figure, center)
        return {"nombre": name, "aim": aim, "tipo": spec.kind, "origin": pl.origin.tolist(), "u": pl.u.tolist(), "v": pl.v.tolist(),
                "normal": pl.normal.tolist(), "outward": np.asarray(prev.face.outward, float).tolist(),
                "face": face, "area": float(prev.face.area), "auto": spec.pin_center is None,
                "center": [float(x) for x in center], "default": [float(x) for x in prev.project(prev.default_center)],
                "pin": {"shaft_d": float(pin.shaft_d), "shaft_len": float(pin.shaft_len), "head_d": float(pin.head_d), "head_h": float(pin.head_h)},
                "clearance": float(prm.clearance), "min_wall": float(prm.min_wall),
                "widest": {"uv": [float(x) for x in wuv], "d": float(wd)},
                "reach": sess.pin_reach_margin(name),
                "keys": {"shaft_d": f"{pre}.shaft_d", "head_d": f"{pre}.head_d"},
                "lo_shaft": float(lo[f"{pre}.shaft_d"]), "lo_head": float(lo[f"{pre}.head_d"])}

    def joint_pin_editor(self, project: str | dict, lugar: str, figure: str | None = None) -> dict:
        """Como `pin_editor` pero para el pasador del cuello (``lugar`` = ``"cuello"``) o de la cintura (``"cintura"``), que solo se mueve por la recta
        x = 0 de la cara (adelante / atrás): `neck_waist_aid.neck_preview` / `waist_preview`. Trae lo mismo que `pin_editor` y además ``line`` =
        ``{"p0": [u, v], "d": [du, dv]}`` (la recta en (u, v) de la cara; ``d`` apunta hacia adelante) y ``span`` (el tramo de la recta dentro de la cara,
        mm sobre ``d`` desde ``p0``); ``widest`` es el punto de la recta donde cabe el vástago más grueso. ``center`` ya está sobre la recta."""
        import numpy as np
        from shapely.geometry import LineString, Point

        from . import solids as S
        from .gui.session import Session
        from .neck_waist_aid import neck_preview, waist_preview, waist_torso
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        if lugar not in ("cuello", "cintura"):
            raise ValueError("lugar tiene que ser cuello o cintura")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        sess = Session(Project.from_dict(data))
        sess.load(self._stl_path, crown_z=sess.project.crown_z)
        spec = sess.project.head if lugar == "cuello" else sess.project.waist
        if spec is None:
            raise ValueError(tr("session.primero_defini_el_plano_del_cuello" if lugar == "cuello" else "session.primero_defini_el_plano_de_la"))
        if lugar == "cintura":                                       # el torso de la cintura se obtiene restando los miembros: sin su silueta no se puede
            sin = [str(m.name) for m in sess.project.limbs if len(m.polygon) < 3]
            if sin:
                raise ValueError(tr("web.cintura_sin_siluetas", lista=", ".join(sin)))
        body = S.to_manifold(sess.work)
        prev = neck_preview(body, spec) if lugar == "cuello" else waist_preview(waist_torso(body, sess.project), spec)
        pl, prm = prev.plane, sess.project.params
        pin = prm.neck_pin if lugar == "cuello" else prm.waist_pin
        d = prev.line_dir_uv()
        ux, vx = float(pl.u[0]), float(pl.v[0])                      # la recta x = 0 del plano de la cara: p0 es su punto más cercano al origen de (u, v)
        den = ux * ux + vx * vx
        p0 = np.zeros(2) if den < 1e-12 else -float(pl.origin[0]) * np.array([ux, vx]) / den
        snap = lambda uv: p0 + d * float((np.asarray(uv, float) - p0) @ d)           # noqa: E731
        span = None
        hit = prev.shape.intersection(LineString([p0 - d * 1e3, p0 + d * 1e3]))
        parts = [g for g in (list(hit.geoms) if hasattr(hit, "geoms") else [hit]) if g.geom_type == "LineString" and not g.is_empty]
        if parts:
            g = max(parts, key=lambda q: q.length)
            ts = [float((np.asarray(c) - p0) @ d) for c in g.coords]
            span = [min(ts), max(ts)]
        best_t, best_d = 0.0, 0.0
        if span is not None:
            for t in np.arange(span[0], span[1] + 1e-9, 0.25):
                q = p0 + d * float(t)
                if prev.shape.contains(Point(*q)):
                    dist = 2.0 * float(prev.shape.boundary.distance(Point(*q)))
                    if dist > best_d:
                        best_t, best_d = float(t), dist
        geoms = list(prev.shape.geoms) if hasattr(prev.shape, "geoms") else [prev.shape]
        face = [{"exterior": [list(map(float, c)) for c in g.exterior.coords],
                 "holes": [[list(map(float, c)) for c in h.coords] for h in g.interiors]}
                for g in geoms if g.geom_type == "Polygon" and not g.is_empty]
        default = snap(prev.project(prev.default_center))
        center = snap(prev.project(np.asarray(spec.pin_center, float))) if spec.pin_center is not None else default
        pre = "neck_pin" if lugar == "cuello" else "waist_pin"
        aim = self._aim_open(sess, prev, lugar, figure, center, line=True)
        return {"nombre": lugar, "tipo": lugar, "aim": aim, "origin": pl.origin.tolist(), "u": pl.u.tolist(), "v": pl.v.tolist(), "normal": pl.normal.tolist(),
                "outward": np.asarray(prev.face.outward, float).tolist(), "face": face, "area": float(prev.face.area), "auto": spec.pin_center is None,
                "center": [float(x) for x in center], "default": [float(x) for x in default],
                "pin": {"shaft_d": float(pin.shaft_d), "shaft_len": float(pin.shaft_len), "head_d": float(pin.head_d), "head_h": float(pin.head_h)},
                "clearance": float(prm.clearance), "min_wall": float(prm.min_wall),
                "widest": {"uv": [float(x) for x in p0 + d * best_t], "d": float(best_d)}, "reach": None,
                "keys": {"shaft_d": f"{pre}.shaft_d", "head_d": f"{pre}.head_d"}, "lo_shaft": 0.0, "lo_head": 0.0,
                "line": {"p0": [float(x) for x in p0], "d": [float(x) for x in d]}, "span": span}

    # ------------------------------------------------------------------ mira del catálogo para el pasador (imán y mapa de calor)
    def _aim_reading(self, r) -> dict:
        return {"uv": [float(r.uv[0]), float(r.uv[1])], "nivel": r.nivel, "contador": r.contador(), "motivo": r.peor_motivo()}

    def _aim_open(self, sess, prev, kind: str, figure: str | None, center, line: bool = False) -> dict | None:
        """Arma la `PinAid` del miembro abierto (si hay catálogo) y la guarda para `pin_aim`. None si no hay catálogo o el miembro no lleva puerto.
        Con ``line`` es la del cuello o la cintura (`neck_waist_aid.LinePinAid`: el pasador solo recorre la recta x = 0 de la cara; ``kind`` = el lugar)."""
        self._aim = None
        if self._catalog_root() is None:
            return None
        from .neck_waist_aid import LinePinAid
        from .pin_aid import PinAid

        sess.open_catalog(self._catalog_root())
        params = sess.project.params
        stl = (str(figure) + ".stl") if figure else None
        cls = LinePinAid if line else PinAid
        try:
            aid = cls(prev, kind, sess._catalog(), params, height_mm=params.ref_height, exclude_figure=stl)
        except (ValueError, KeyError, OSError):
            return None
        self._aim = {"aid": aid, "prev": prev, "kind": kind, "cat": sess._catalog(), "params": params, "stl": stl, "size": None, "cls": cls}
        return {"catalogo": sess.catalog_name(), "lectura": self._aim_reading(aid.evaluate(center))}

    def pin_aim(self, op: str, uv=None, shaft_d: float | None = None, head_d: float | None = None, pre: str = "") -> dict:
        """La mira asistida del pasador abierto con `pin_editor` (necesita catálogo): ``op`` = ``"read"`` (lee ``uv``), ``"snap"`` (el imán: la mejor
        posición a ≤ 2 mm de ``uv``; ``reading`` None si ninguna cae en la cara) o ``"heat"`` (barre la cara: ``puntos`` = ``{nivel: [[u, v], …]}``).
        ``shaft_d`` / ``head_d`` (con ``pre`` = «hip_pin» o «shoulder_pin») miden con un pasador distinto al del proyecto (el «achicado» sin guardar)."""
        import copy

        a = getattr(self, "_aim", None)
        if a is None:
            raise ValueError(tr("web.mira_sin_catalogo"))
        size = None if shaft_d is None else (float(shaft_d), None if head_d is None else float(head_d), pre)
        if size != a["size"]:                                            # otro pasador: la mira se rearma con él (el catálogo se compara con sus medidas)
            params = copy.deepcopy(a["params"])
            if size is not None:
                pin = getattr(params, size[2])
                pin.shaft_d = size[0]
                if size[1] is not None:
                    pin.head_d = size[1]
            a["aid"] = a["cls"](a["prev"], a["kind"], a["cat"], params, height_mm=params.ref_height, exclude_figure=a["stl"])
            a["size"] = size
        aid = a["aid"]
        if op == "heat":
            groups: dict = {}
            for p, nivel in aid.heatmap():
                groups.setdefault(nivel, []).append([float(p[0]), float(p[1])])
            return {"puntos": groups}
        if uv is None:
            raise ValueError("falta uv")
        if op == "snap":
            best = aid.best_near((float(uv[0]), float(uv[1])))
            return {"lectura": None if best is None else self._aim_reading(best)}
        if op == "read":
            return {"lectura": self._aim_reading(aid.evaluate((float(uv[0]), float(uv[1]))))}
        raise ValueError("op tiene que ser read, snap o heat")

    @staticmethod
    def _mesh_bytes(m) -> dict:
        import numpy as np

        return {"v": np.asarray(m.vertices, np.float32).tobytes(), "i": np.asarray(m.faces, np.uint32).tobytes()}

    def _pivot_info(self, prev, flex: float) -> dict:
        lo, hi = prev.flex_range
        flex = float(min(max(flex, min(lo, hi)), max(lo, hi)))
        return {"limb": prev.limb, "tipo": prev.kind, "mecanismo": prev.mechanism, "tallado_mm3": float(prev.carved_mm3),
                "tallado_pct": float(prev.carved_pct), "rango": [float(lo), float(hi)], "margen": None if prev.pin_margin_mm is None else float(prev.pin_margin_mm),
                "avisos": [str(w) for w in prev.warnings], "flex": flex, "colision_mm3": float(prev.collision_mm3(flex))}

    def pivot_preview(self, project: str | dict, name: str, flex: float | None = None, figure: str | None = None,
                      progress_cb: ProgressCb | None = None) -> dict:
        """«Simular el giro» del pasador del hombro (brazo) o de la cadera (pierna) del miembro ``name`` (MIE-10): `Session.joint_preview_job`
        del escritorio, o sea `preview_hip` / `preview_shoulder` (el torso o la pelvis tallados por el barrido y el miembro con su pasador,
        recortados a una caja alrededor del pasador), con el miembro girado ``flex`` grados (por omisión, el tope del barrido).

        Es lo caro (corta el miembro y talla el hueco) y deja el resultado para `pivot_flex`, que solo gira el miembro. Devuelve ``tallado_mm3`` / ``tallado_pct``
        (lo que el hueco le saca al torso), ``rango`` del barrido, ``margen`` del vástago al borde de la cara, ``avisos``, ``flex``, ``colision_mm3``
        (lo que el miembro girado se mete en el torso: 0 = gira libre) y ``piezas``: el torso tallado y el miembro (``{v, i}`` en bytes)."""
        from .joint_preview import pivot_preview_name

        self._piv = None
        sess, _avisos = self._catalog_session(project, figure or "figura", progress_cb, need_catalog=False)
        spec = sess.limb(name)
        if spec is None:
            raise ValueError(tr("web.miembro_no_existe", name=name))
        if spec.kind not in ("leg", "arm"):
            raise ValueError(tr("web.solo_pierna_o_brazo", name=name))
        prev = sess.joint_preview_job(pivot_preview_name(spec))({}, progress=_progress(progress_cb))
        self._piv = {"prev": prev, "limb": name}
        lo, hi = prev.flex_range
        info = self._pivot_info(prev, float(hi if flex is None else flex))
        return {**info, "piezas": {"torso": self._mesh_bytes(prev.proximal_mesh()), spec.kind == "leg" and "pierna" or "brazo": self._mesh_bytes(prev.distal_mesh(info["flex"]))}}

    def pivot_flex(self, flex: float) -> dict:
        """Gira el miembro de la simulación abierta (`pivot_preview`) a ``flex`` grados: solo el miembro y los números (``colision_mm3``)."""
        if not getattr(self, "_piv", None):
            raise RuntimeError(tr("web.sin_simulacion"))
        prev = self._piv["prev"]
        info = self._pivot_info(prev, float(flex))
        return {**info, "piezas": {prev.kind == "leg" and "pierna" or "brazo": self._mesh_bytes(prev.distal_mesh(info["flex"]))}}

    def pin_fix(self, face: list, uv, shaft_d: float, head_d: float, min_wall: float, lo_shaft: float = 0.0, lo_head: float = 0.0) -> dict:
        """«Achicar»: qué pasador más chico entraría cerca de ``uv`` de la cara ``face`` (la de `pin_editor`), con `pin_ghost.propose_smaller_pin`.
        No necesita el STL. Devuelve ``{"proposal": {uv, shaft_d, head_d, room, moved_mm} | None, "reason", "room"}``."""
        from shapely.geometry import Polygon
        from shapely.ops import unary_union

        from .params import PinSpec
        from .pin_ghost import propose_smaller_pin

        shape = unary_union([Polygon(g["exterior"], g.get("holes") or []).buffer(0) for g in face])
        res = propose_smaller_pin(shape, (float(uv[0]), float(uv[1])), PinSpec(float(shaft_d), 0.0, float(head_d), 0.0), float(min_wall),
                                  float(lo_shaft), float(lo_head))
        pr = res.proposal
        return {"proposal": None if pr is None else {"uv": [float(pr.uv[0]), float(pr.uv[1])], "shaft_d": float(pr.shaft_d), "head_d": float(pr.head_d),
                                                       "room": float(pr.room), "moved_mm": float(pr.moved_mm)},
                "reason": res.reason, "room": float(res.room)}

    def trim_editor(self, project: str | dict, plane: str = "simetria") -> dict:
        """Datos para dibujar un recorte manual (§8.8): plano de dibujo y fondo, como `limb_editor` pero sin polígono.

        ``plane`` = ``"simetria"`` (x = 0 del marco de trabajo, normal +X: el plano por defecto del plan) o el nombre de un
        miembro del proyecto (se dibuja sobre el plano de ese miembro). El polígono que dibuje la página, llevado a 3D
        con ``origin``/``u``/``v``, viaja en ``project.trims`` (``Trim.to_dict``) y lo aplica el build.
        """
        from .gui.session import Session
        from .planes import Plane
        from .project import Project

        if self._stl_path is None:
            raise RuntimeError("primero hay que cargar un STL (load_stl)")
        data = json.loads(project) if isinstance(project, (str, bytes)) else project
        sess = Session(Project.from_dict(data))
        sess.load(self._stl_path, crown_z=sess.project.crown_z)
        if plane == "simetria":
            pl = Plane.from_normal((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), "simetría")
        else:
            spec = sess.limb(plane)
            if spec is None:
                raise ValueError(tr("web.sin_miembro", name=plane))
            pl = spec.plane
        return {"plano": plane, "name": pl.name, "origin": pl.origin.tolist(), "u": pl.u.tolist(), "v": pl.v.tolist(),
                "normal": pl.normal.tolist(),
                "silueta": [{"exterior": g["exterior"].tolist(), "holes": [h.tolist() for h in g["holes"]]}
                            for g in sess.silhouette(pl)]}

    def demo(self, progress_cb: ProgressCb | None = None, orient: bool | str = False) -> dict:
        """Figura sintética (`afm demo`) con su proyecto de ejemplo."""
        from . import cli
        from .project import demo_project
        from .testfigure import make_doll

        path = os.path.join(self._dir, "muneco.stl")
        make_doll().export(path)
        self._stl_path = path
        return self._run(path, demo_project(), "muneco", progress_cb, orient, cli)

    def _run(self, stl_path: str, project, name: str, progress_cb, orient, cli, flat: float | None = None) -> dict:
        out = os.path.join(self._dir, "salida")
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        keep: dict = {}
        info = cli.run(stl_path, project, out, name, progress=_progress(progress_cb), orient=orient, flat=flat, keep=keep)
        self._last = keep or None          # resultado en memoria para `preview_pose`
        return self._zip_dir(out, progress_cb, info)

    def _zip_dir(self, out: str, progress_cb, info: dict) -> dict:
        _progress(progress_cb)(tr("web.comprimiendo"))
        buf = io.BytesIO()
        names: list[str] = []
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _dirs, files in os.walk(out):
                for fn in sorted(files):
                    full = os.path.join(root, fn)
                    arc = os.path.relpath(full, out).replace(os.sep, "/")       # igual en Windows que dentro del zip
                    z.write(full, arc)
                    names.append(arc)
        shutil.rmtree(out, ignore_errors=True)
        return {"zip": buf.getvalue(), "archivos": sorted(names), "informe": json.loads(json.dumps(info, default=float))}

    def preview_pose(self, angle: float, collisions: bool = True) -> dict:
        """Figura generada con la cadera girada `angle` grados (0 = de pie, `sit_angle` = sentada), para el slider.

        Usa `pipeline.posed_pieces`, la misma composición de giros que la pose sentada del build, sobre el resultado
        en memoria de la última generación. Devuelve por pieza los vértices (float32, xyz) y los índices (uint32)
        en bytes, y con `collisions` el volumen (mm³) en que cada miembro se mete en el torso (> tolerancia = choque).
        """
        import numpy as np

        from . import pipeline as P
        from . import solids as S
        from .head import HEAD_NAME
        from .waist import PELVIS_NAME

        if not self._last:
            raise RuntimeError("primero hay que generar la figura (build) para ver su pose")
        res, params = self._last["res"], self._last["params"]
        angle = float(np.clip(angle, 0.0, params.sit_angle + params.hip_margin))
        posed = P.posed_pieces(res, angle, p=params)
        fixed = {n: res.pieces[n] for n in ("torso", PELVIS_NAME, HEAD_NAME) if n in res.pieces}
        pieces = {**fixed, **posed}
        out: dict = {"angulo": angle, "piezas": {}, "colisiones": {}}
        for name, mf in pieces.items():
            m = S.to_trimesh(mf)
            out["piezas"][name] = {"v": np.asarray(m.vertices, np.float32).tobytes(),
                                   "i": np.asarray(m.faces, np.uint32).tobytes()}
        if collisions:
            body = P.body_ref(res)
            for name, mf in posed.items():
                v = float((mf ^ body).volume())
                if v > P.JOINT_TOL_MM3:
                    out["colisiones"][name] = round(v, 4)
        return out

    def make_test_coupons(self, tipo: str = "hongo", clearances=None, deltas=None, axiales=None,
                          boquilla: float = 0.4, gaps=None, espesores=None) -> dict:
        """Probetas de calibración (§8.11) en un ZIP: mismos archivos que `afm probe` (`probes.probe_files`)."""
        from . import probes

        files, text = probes.probe_files(tipo, clearances=clearances, deltas=deltas, axiales=axiales,
                                         boquilla=boquilla, gaps=gaps, espesores=espesores)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(files):
                z.writestr(name, files[name])
        return {"zip": buf.getvalue(), "archivos": sorted(files), "texto": text}

    def close(self) -> None:
        shutil.rmtree(self._dir, ignore_errors=True)
