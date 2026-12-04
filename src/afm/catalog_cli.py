"""Subcomando `afm catalogo …` (plan de piezas intercambiables, §5). La lógica vive en `catalog.py`; acá solo argumentos y texto."""
from __future__ import annotations

import os
import re
import sys

from . import catalog_ops as OPS
from . import parts as P
from .catalog import Catalog, CatalogError, default_root
from .certify import PLACE_OF_TIPO
from .i18n import tr
from .interface import ContractError
from .paquete import PaqueteError
from .ports import PortError, port_class, port_from_points
from .recipe import RecipeError


def add_parsers(sub) -> None:
    c = sub.add_parser("catalogo", help="catálogo de piezas de una línea (crear, listar, verificar, importar-mano, taladrar-mano, agregar, agregar-stl, guardar-montura, cortar-muneca, cortar-tobillo, usos, eliminar, estado, compat, certificar, matriz, cobertura, contrato, capacidad, paleta, color, color-girar, retoque, exportar, instalar, paquete, remoto, referencia)")
    cs = c.add_subparsers(dest="catcmd", required=True)

    def root(p):
        p.add_argument("ruta", nargs="?", default=None,
                       help="directorio del catálogo de la línea (por defecto $AFM_CATALOGO o ~/.local/share/afm/catalogos/<línea>)")

    a = cs.add_parser("crear", help="crear el catálogo de una línea (linea.json con el perfil de parámetros)")
    root(a)
    a.add_argument("--linea", required=True, help="nombre de la línea (p. ej. proceres-130)")
    a.add_argument("--altura", type=float, required=True, help="altura de figura de la línea (mm, pies → coronilla)")
    a.add_argument("--boquilla", type=float, default=0.4)
    a.add_argument("--perfil", default=None, help="nombre de un perfil guardado (~/.config/afm/perfiles) como parámetros de la línea")
    a = cs.add_parser("listar", help="piezas del catálogo (la última versión de cada id)")
    root(a)
    a.add_argument("--tipo", default=None, choices=P.TYPES)
    a.add_argument("--etiqueta", default=None, choices=P.TAGS)
    a.add_argument("--estado", default=None, choices=P.STATES)
    a.add_argument("--todas-las-versiones", action="store_true")
    a.add_argument("--compatible-con", default=None, metavar="REF", help="solo piezas que se acoplan con REF (compatibilidad barata, por metadatos)")
    a = cs.add_parser("explicar", help="por qué una pieza se acopla (o no) con cada otra: puertos, radios y, por cada par, nivel, IoU, escalón y motivos")
    root(a)
    a.add_argument("ref", metavar="REF", help="pieza a explicar (id@versión)")
    a.add_argument("--con", default=None, metavar="TIPO", help="solo contra piezas de este tipo (p. ej. torso_sup)")
    a = cs.add_parser("verificar", help="formato, hash, mallas cerradas, puertos, caras y altura de cada pieza")
    root(a)
    a = cs.add_parser("usos", help="recetas (y .proyecto) que usan una pieza, para saber qué figuras regenerar al cambiarla")
    root(a)
    a.add_argument("ref", metavar="ID")
    a.add_argument("--buscar", action="append", default=[], metavar="DIR", help="carpeta con .proyecto donde buscar también (repetible)")
    a = cs.add_parser("eliminar", help="eliminar del catálogo una o más versiones de pieza (<id>@<n>); van a la papelera y `restaurar` las recupera")
    root(a)
    a.add_argument("refs", nargs="+", metavar="ID@N")
    a.add_argument("--buscar", action="append", default=[], metavar="DIR",
                   help="carpeta con .proyecto donde buscar también quién la usa (repetible; no recursiva)")
    a.add_argument("--si", action="store_true", help="no pedir confirmación")
    a = cs.add_parser("restaurar", help="recuperar de la papelera lo último que se eliminó (o el lote --lote)")
    root(a)
    a.add_argument("--lote", default=None, metavar="ID", help="lote de la papelera (por defecto el último)")
    a = cs.add_parser("importar-mano", help="importar una mano estándar afm-mano-1 (la de `afm extraer-mano`) como pieza")
    root(a)
    a.add_argument("stl")
    a.add_argument("--id", default=None)
    a.add_argument("--nueva-version", action="store_true", help="si el id ya existe, guardar la versión siguiente")
    a = cs.add_parser("taladrar-mano", help="taladrar el agarre de armas en una mano que ya está en el catálogo y guardarla como versión nueva (la más reciente si no se da REF)")
    root(a)
    a.add_argument("--mano", default=None, metavar="REF", help="id o id@versión de la mano (por defecto la más reciente)")
    a.add_argument("--taladro", type=float, default=None, help="Ø del agujero en el puño (mm); por defecto 2,4")
    a.add_argument("--vastago", type=float, default=None, help="Ø de la empuñadura (mm); por defecto 2,0")
    a.add_argument("--ranura", type=float, default=None, help="ancho de la ranura entre lengüetas (mm); por defecto 0,5")
    a.add_argument("--largo-lengueta", type=float, default=None, help="largo de la lengüeta (mm); por defecto 8,0")
    a = cs.add_parser("importar-arma", help="importar un STL cualquiera como arma de la línea: lo escala, le corta el mango por un plano y le pone la empuñadura dentada que encaja en la mano con agarre del catálogo")
    root(a)
    a.add_argument("stl", help="STL del arma, en cualquier orientación y unidad")
    a.add_argument("--corte", metavar="X,Y,Z;X,Y,Z;X,Y,Z", required=True,
                   help="3 puntos del plano de corte, en coordenadas del STL original (sin escalar), separados por «;» y con el signo igual "
                        "(--corte=-3,0,1;...) para que un primer número negativo no se tome por opción; el lado hacia el que apunta la normal "
                        "(1→2 × 1→3) se descarta: es el mango")
    g = a.add_mutually_exclusive_group()
    g.add_argument("--escala", type=float, help="factor sobre las unidades del STL")
    g.add_argument("--largo", type=float, help="largo (mm) de la dimensión mayor del arma; por defecto 0,40 × la altura de la línea")
    a.add_argument("--invertir", action="store_true", help="descartar el otro lado del plano")
    a.add_argument("--giro", type=float, default=None, help="giro (°) sobre el eje de la empuñadura; por defecto el que deja el arma más baja")
    a.add_argument("--mano", default=None, help="mano con agarre para la que se arma (por defecto, la más reciente con agarre)")
    a.add_argument("--id", default=None)
    a.add_argument("--descripcion", default="")
    a.add_argument("--nueva-version", action="store_true")
    a = cs.add_parser("importar-accesorio", help="importar un accesorio (arma, herramienta…) con empuñadura dentada como pieza «accesorio»: STL en el marco del accesorio + los datos de su agarre")
    root(a)
    a.add_argument("stl", help="STL cerrado: eje de la empuñadura = +X, origen en la cara de la guarda que mira a la mano (ver props.py)")
    a.add_argument("--id", default=None)
    a.add_argument("--largo-canal", type=float, required=True, help="largo del canal de la mano para el que se diseñó la empuñadura (mm; está en el .mano.json de la mano con agarre)")
    a.add_argument("--taladro", type=float, default=2.4, help="Ø del taladro de la mano (mm)")
    a.add_argument("--vastago", type=float, default=2.0)
    a.add_argument("--ranura", type=float, default=0.5)
    a.add_argument("--largo-lengueta", type=float, default=8.0)
    a.add_argument("--dentado", type=float, default=2.9)
    a.add_argument("--juego", type=float, default=0.4, help="juego axial entre el hombro del dentado y la cara de salida (mm)")
    a.add_argument("--descripcion", default="")
    a.add_argument("--nueva-version", action="store_true")
    a = cs.add_parser("guardar-montura", help="guardar una montura de arma como pieza: hornea el puente en la malla cruda de un torso, torso_sup o pelvis y lo guarda como pieza nueva (usarla pide torso_mirror = false)")
    root(a)
    a.add_argument("--receta", default=None, help="receta (.receta.json) con la montura; la pieza base sale de ella y se escribe la receta nueva (--receta-salida)")
    a.add_argument("--montura", type=int, default=1, help="número de la montura de la receta, desde 1 (por defecto 1)")
    a.add_argument("--receta-salida", default=None, help="dónde escribir la receta que usa la pieza nueva (por defecto <receta>.conmontura.json)")
    a.add_argument("--base", metavar="ID", default=None, help="sin receta: pieza base «id@versión» (torso, torso_sup o pelvis)")
    a.add_argument("--arma", default=None, help="sin receta: accesorio «id@versión» que se engancha")
    a.add_argument("--lugar", default="pelvis", choices=("pelvis", "torso"))
    a.add_argument("--lado", default="izq", choices=("izq", "der"))
    a.add_argument("--tipo", default="lazo", choices=("lazo", "clip", "cuna"))
    a.add_argument("--ancla", metavar="X,Y,Z", default=None, help="sin receta: punto sobre la superficie de la pieza (mm); con signo igual (--ancla=-23,0,38) si empieza con «-»")
    a.add_argument("--direccion", metavar="X,Y,Z", default="0,0,-1", help="sin receta: eje del arma, empuñadura → punta (por defecto 0,0,-1: punta hacia abajo)")
    a.add_argument("--holgura", type=float, default=0.25, help="sin receta: juego hoja–hueco (mm)")
    a.add_argument("--pared", type=float, default=None, help="sin receta: espesor del puente (mm; por defecto la pared mínima de la línea)")
    a.add_argument("--estaciones", type=int, default=1, choices=(1, 2))
    a.add_argument("--id", default=None, help="id de la pieza nueva (por defecto <base>-con-<arma>; si la base ya trae montura, versión nueva de la misma)")
    a.add_argument("--nombre", default="")
    a.add_argument("--descripcion", default="")
    a.add_argument("--nueva-version", action="store_true")
    a = cs.add_parser("agregar-stl", help="agregar una pieza suelta: STL cerrado + 3 puntos por puerto sobre su cara de unión")
    root(a)
    a.add_argument("stl")
    a.add_argument("--tipo", required=True, choices=P.TYPES)
    a.add_argument("--puerto", nargs=10, action="append", required=True, metavar=("NOMBRE", "x1", "y1", "z1", "x2", "y2", "z2", "x3", "y3", "z3"),
                   help="NOMBRE x1 y1 z1 x2 y2 z2 x3 y3 z3 (repetible). El punto 1 fija el giro; el rol sale del tipo de pieza")
    a.add_argument("--id", default=None)
    a.add_argument("--altura", type=float, default=None, help="altura de la figura de origen (mm); por defecto la de la línea")
    a.add_argument("--lado", default="izq", choices=P.SIDES)
    a.add_argument("--no-espejable", action="store_true")
    a.add_argument("--descripcion", default="")
    a.add_argument("--figura", default="", help="figura de origen (texto, para el índice)")
    a.add_argument("--etiqueta", action="append", default=[], choices=P.TAGS)
    a.add_argument("--nueva-version", action="store_true")
    a = cs.add_parser("agregar", help="extraer las piezas crudas de una figura ya configurada (STL + .proyecto) y guardarlas con sus puertos")
    root(a)
    a.add_argument("stl")
    a.add_argument("proyecto")
    a.add_argument("--lugares", default="todos", help="todos o una lista separada por comas de: cabeza, torso, brazo, pierna, mano, pie")
    a.add_argument("--prefijo", default=None, help="nombre del personaje para los ids (p. ej. guemes → pierna-guemes-01); por defecto el del STL")
    a.add_argument("--muneca", type=float, nargs=9, default=None, metavar="N",
                   help="x1 y1 z1 x2 y2 z2 x3 y3 z3 de la muñeca izquierda (marco de trabajo): el brazo sale sin mano y la mano como pieza aparte")
    a.add_argument("--muneca-invertir", action="store_true", help="la mano es el lado grande del corte de muñeca")
    a.add_argument("--tobillo", type=float, nargs=9, default=None, metavar="N",
                   help="x1 y1 z1 x2 y2 z2 x3 y3 z3 del tobillo izquierdo (marco de trabajo): la pierna sale sin pie (puerto «tobillo») y el pie como pieza aparte")
    a.add_argument("--tobillo-invertir", action="store_true", help="el pie es el lado grande del corte de tobillo")
    a.add_argument("--etiqueta", action="append", default=[], choices=P.TAGS, help="estandar / propia (se aplica a todas las piezas)")
    a.add_argument("--nueva-version", action="store_true", help="si un id ya existe, guardar la versión siguiente")
    a = cs.add_parser("cortar-muneca", help="cortarle la mano a un brazo que ya está en el catálogo: guarda una versión nueva del brazo sin mano (puerto «muneca») y la mano como pieza aparte")
    root(a)
    a.add_argument("ref", metavar="BRAZO", help="id o id@n del brazo con la mano pegada (el original no se toca)")
    a.add_argument("--muneca", type=float, nargs=9, required=True, metavar="N",
                   help="x1 y1 z1 x2 y2 z2 x3 y3 z3 de la muñeca, en el marco de la pieza (el mismo de `agregar --muneca`); el punto 1 fija el giro: "
                        "marcalo siempre en el mismo lugar (p. ej. el lado del pulgar). Con signo igual (--muneca=-3 …) si el primer número es negativo")
    a.add_argument("--muneca-invertir", action="store_true", help="la mano es el lado grande del corte")
    a.add_argument("--mano-id", default=None, help="id de la mano (por defecto mano-<resto del id del brazo>)")
    a.add_argument("--mano-nueva-version", action="store_true", help="si el id de la mano ya existe, guardar la versión siguiente")
    a = cs.add_parser("cortar-tobillo", help="cortarle el pie a una pierna que ya está en el catálogo: guarda una versión nueva de la pierna sin pie (puerto «tobillo») y el pie como pieza aparte")
    root(a)
    a.add_argument("ref", metavar="PIERNA", help="id o id@n de la pierna con el pie pegado (la original no se toca)")
    a.add_argument("--tobillo", type=float, nargs=9, required=True, metavar="N",
                   help="x1 y1 z1 x2 y2 z2 x3 y3 z3 del tobillo, en el marco de la pieza; el punto 1 fija el giro: marcalo siempre en el mismo "
                        "lugar (p. ej. el lado interno del tobillo). Con signo igual (--tobillo=-3 …) si el primer número es negativo")
    a.add_argument("--tobillo-invertir", action="store_true", help="el pie es el lado grande del corte")
    a.add_argument("--pie-id", default=None, help="id del pie (por defecto pie-<resto del id de la pierna>)")
    a.add_argument("--pie-nueva-version", action="store_true", help="si el id del pie ya existe, guardar la versión siguiente")
    a = cs.add_parser("compat", help="compatibilidad completa (build + validate) de las recetas del catálogo; el resultado queda en compat.json")
    root(a)
    a.add_argument("--receta", action="append", default=[], metavar="ARCHIVO",
                   help="receta afm-receta-1 a validar (repetible); sin esta opción, las de <catálogo>/figuras y <catálogo>/recetas")
    a.add_argument("--forzar", action="store_true", help="volver a armar aunque compat.json ya tenga el resultado de esta combinación")
    a = cs.add_parser("certificar", help="certifica piezas (brazo, pierna, cabeza, pelvis, mano): las arma de verdad en un panel de torsos del catálogo (propio + menor/mediana/mayor capacidad)")
    root(a)
    a.add_argument("refs", nargs="*", metavar="ID", help="piezas a certificar (por defecto, todas las certificables)")
    a.add_argument("--estado", action="store_true", help="solo mostrar el estado de la certificación guardada, sin armar nada")
    a.add_argument("--forzar", action="store_true", help="volver a armar aunque compat.json ya tenga el resultado")
    a = cs.add_parser("matriz", help="informe COMPATIBILIDAD.md: matriz barata del catálogo y resultados completos guardados")
    root(a)
    a.add_argument("--out", default=None, metavar="ARCHIVO", help="dónde escribirlo (por defecto <catálogo>/COMPATIBILIDAD.md)")
    a.add_argument("--completa", action="store_true", help="antes de escribirlo, validar (con caché) todas las recetas del catálogo")
    a = cs.add_parser("cobertura", help="cuántas piezas del catálogo aceptan cada puerto de una pieza (compatibilidad barata, por metadatos)")
    root(a)
    a.add_argument("ref", metavar="ID")
    a.add_argument("--todas", action="store_true", help="listar también las piezas con resultado ok")
    a = cs.add_parser("contrato", help="contrato de interfaz de la línea (talles de cara y posición por clase de puerto): ver, calibrar desde el catálogo o validar")
    root(a)
    g = a.add_mutually_exclusive_group()
    g.add_argument("--ver", action="store_true", help="mostrar el contrato guardado y el talle de cada pieza (por defecto)")
    g.add_argument("--calibrar", action="store_true", help="proponer el contrato agrupando los radios de los enchufes del catálogo")
    g.add_argument("--validar", action="store_true", help="comprobar la coherencia del contrato y etiquetar todas las piezas")
    g.add_argument("--quitar", action="store_true", help="borrar el contrato de linea.json")
    a.add_argument("--guardar", action="store_true", help="con --calibrar: escribir la propuesta en linea.json (sin esto solo se muestra)")
    a.add_argument("--tolerancia", type=float, default=None, metavar="MM", help="con --calibrar: tolerancia del radio de un talle (por defecto 0,4 mm)")
    a.add_argument("--metrica", choices=("equivalente", "inscrito"), default="equivalente",
                   help="con --calibrar: con qué radio de la cara se agrupan los talles (equivalente = el de la misma área, por defecto; inscrito = el mayor círculo que entra)")
    a = cs.add_parser("capacidad", help="capacidad del anfitrión (profundidad detrás de la cara y cabezas enfrentadas) de las tomas con pasador: medirla sobre el STL de piezas ya catalogadas")
    root(a)
    a.add_argument("refs", nargs="*", metavar="ID", help="piezas (id o id@n); por defecto las tomas de todo el catálogo")
    a.add_argument("--escribir", action="store_true", help="guardar lo medido en el .pieza.json (no toca el STL, el hash ni la versión); sin esto solo se muestra")
    a = cs.add_parser("paleta", help=tr("paleta_cli.ayuda"))
    ps = a.add_subparsers(dest="palcmd", required=True)
    b = ps.add_parser("ver", help=tr("paleta_cli.ayuda_ver"))
    root(b)
    b = ps.add_parser("agregar", help=tr("paleta_cli.ayuda_agregar"))
    root(b)
    b.add_argument("rol", metavar="ROL", help=tr("paleta_cli.ayuda_rol"))
    b.add_argument("hex", metavar="#RRGGBB")
    b.add_argument("--nombre", default=None, help=tr("paleta_cli.ayuda_nombre"))
    b.add_argument("--ancla", action="append", default=[], metavar="#RRGGBB", help=tr("paleta_cli.ayuda_ancla"))
    b = ps.add_parser("color", help=tr("paleta_cli.ayuda_color"))
    root(b)
    b.add_argument("rol", metavar="ROL")
    b.add_argument("hex", metavar="#RRGGBB")
    b = ps.add_parser("renombrar", help=tr("paleta_cli.ayuda_renombrar"))
    root(b)
    b.add_argument("rol", metavar="ROL")
    b.add_argument("nombre")
    b = ps.add_parser("quitar", help=tr("paleta_cli.ayuda_quitar"))
    root(b)
    b.add_argument("rol", metavar="ROL")
    b = ps.add_parser("importar", help=tr("paleta_cli.ayuda_importar"))
    root(b)
    b.add_argument("archivo", metavar="ARCHIVO.json")
    b = ps.add_parser("exportar", help=tr("paleta_cli.ayuda_exportar"))
    root(b)
    b.add_argument("archivo", metavar="ARCHIVO.json")
    a = cs.add_parser("color", help=tr("color_cli.ayuda"))
    root(a)
    a.add_argument("ref", metavar="REF", help=tr("color_cli.ayuda_ref"))
    a.add_argument("--fbx", required=True, metavar="ARCHIVO.fbx", help=tr("color_cli.ayuda_fbx"))
    a.add_argument("--roles", default=None, metavar="ASIGNACION.json", help=tr("color_cli.ayuda_roles"))
    a.add_argument("--rgb", action="store_true", help=tr("color_cli.ayuda_rgb"))
    a.add_argument("--k", type=int, default=None, help=tr("color_cli.ayuda_k"))
    a.add_argument("--sombreado", action="store_true", help=tr("color_cli.ayuda_sombreado"))
    a.add_argument("--similitud", default=None, metavar="SIMILITUD.json", help=tr("color_cli.ayuda_similitud"))
    a = cs.add_parser("color-girar", help=tr("color_cli.girar_ayuda"))
    root(a)
    a.add_argument("ref", metavar="REF", help=tr("color_cli.girar_ayuda_ref"))
    a.add_argument("--fbx", default=None, metavar="ARCHIVO.fbx", help=tr("color_cli.girar_ayuda_fbx"))
    a.add_argument("--grados", type=float, default=180.0, metavar="GRADOS", help=tr("color_cli.girar_ayuda_grados"))
    a = cs.add_parser("retoque", help=tr("retoque_cli.ayuda"))
    root(a)
    a.add_argument("ref", metavar="REF", help=tr("retoque_cli.ayuda_ref"))
    g = a.add_mutually_exclusive_group()
    g.add_argument("--exportar", metavar="ARCHIVO.json", help=tr("retoque_cli.ayuda_exportar"))
    g.add_argument("--importar", metavar="ARCHIVO.json", help=tr("retoque_cli.ayuda_importar"))
    g.add_argument("--copiar-de", dest="copiar_de", metavar="REF2", help=tr("retoque_cli.ayuda_copiar_de"))
    g.add_argument("--borrar", action="store_true", help=tr("retoque_cli.ayuda_borrar"))
    a.add_argument("--espejar", action="store_true", help=tr("retoque_cli.ayuda_espejar"))
    a = cs.add_parser("estado", help="cambiar el estado de una pieza (borrador, validada, impresa)")
    root(a)
    a.add_argument("ref", metavar="ID")
    a.add_argument("nuevo", choices=P.STATES)
    from . import paquete_cli
    paquete_cli.add_parsers(cs, root)            # exportar (D03); los demás subcomandos de paquetes cuelgan de ahí
    from . import remoto_cli
    remoto_cli.add_parsers(cs)                   # D14: remoto buscar|ver|versiones|instalar|actualizar
    from . import coleccion_cli
    coleccion_cli.add_parsers(cs)                # D34: coleccion comprobar (CK402 contra el índice, para el CI)
    from . import bloqueos_cli
    bloqueos_cli.add_parsers(cs)                 # D24: bloqueados validar|comprobar|retirar (lo que usa el CI del índice)
    from . import salud_cli
    salud_cli.add_parsers(cs)                    # D31: salud chequear|descargas|puerta|estado (strikes, puerta de releases y descargas del índice)
    from . import referencias_cli
    referencias_cli.add_parsers(cs, root)        # D26: referencia listar|importar|quitar (archivos que aporta la persona a un paquete «por referencia»)


def _open(args) -> Catalog:
    if args.ruta:
        return Catalog.open(args.ruta)
    env = os.environ.get("AFM_CATALOGO")
    if not env:
        raise CatalogError("falta la ruta del catálogo (o definí AFM_CATALOGO)")
    return Catalog.open(env)


def _print_coverage(cat: Catalog, ref: str, all_fits: bool = False) -> None:
    """Cobertura de cada puerto de `ref` contra el resto del catálogo (plan de compatibilidad, N0)."""
    for line in OPS.coverage_lines(cat, ref, all_fits):
        print(line)


def _print_import(res) -> int:
    """Imprime lo de una importación como siempre: la primera línea, los avisos y el resto (en el arma y el accesorio, los avisos van
    antes de «se sujeta / sirve en …»)."""
    head, rest = res.lines[:1], res.lines[1:]
    if res.meta is not None and "arma" in (res.meta.mecanismo or {}):    # el arma imprime sus medidas antes de los avisos
        head, rest = res.lines[:2], res.lines[2:]
    for ln in head:
        print(ln)
    for w in res.warnings:
        print("AVISO:", w)
    for ln in rest:
        print(ln)
    return 0


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "pieza"


def _run_capacity(cat, args) -> int:
    """`afm catalogo capacidad RUTA [ID …] [--escribir]`: ver `catalog_ops.measure_capacity`."""
    OPS.measure_capacity(cat.root, args.refs or None, args.escribir, emit=print)
    return 0


def _run_contract(cat, args) -> int:
    if args.calibrar:
        tol = args.tolerancia if args.tolerancia is not None else 0.4
        prop = OPS.propose_contract(cat, tol, args.metrica)
        for line in prop.lines:
            print(line)
        if not args.guardar:
            print("(no se guardó nada; repetir con --guardar para escribirla en linea.json)")
            return 1 if prop.problems else 0
        if prop.problems:
            print("No se guarda: la propuesta tiene problemas.", file=sys.stderr)
            return 1
        digest = OPS.save_contract(cat, prop.contract)
        print(f"Contrato guardado en {cat.root}/linea.json (huella {digest})")
        return 0
    if args.quitar:
        print("Contrato borrado de linea.json" if OPS.clear_contract(cat) else "La línea no tenía contrato")
        return 0
    try:
        contract = cat.contract()
    except (ContractError, KeyError, ValueError, TypeError) as exc:
        print(f"ERROR: contrato ilegible: {exc}", file=sys.stderr)
        return 2
    if contract is None:
        print("La línea no tiene contrato de interfaz (usar `afm catalogo contrato --calibrar --guardar`)")
        return 1 if args.validar else 0
    lines, probs = OPS.contract_view(cat)
    for line in lines:
        print(line)
    if args.validar:
        print("Contrato " + ("coherente" if not probs else f"con {len(probs)} problema(s)"))
    return 1 if probs else 0


def _explicar(cat, ref: str, tipo: str | None = None) -> int:
    """`afm catalogo explicar REF`: ver `catalog_ops.explain_lines`."""
    try:
        lines = OPS.explain_lines(cat, ref, tipo)
    except CatalogError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return 0


def _run_palette(cat: Catalog, args) -> int:
    """`afm catalogo paleta ver|agregar|color|renombrar|quitar|importar|exportar` (T39). Solo toca `paleta.json`; ninguna pieza se reescribe."""
    cmd = args.palcmd
    if cmd == "ver":
        pal = cat.palette()
        if pal is None or not pal.roles:
            print(tr("paleta_cli.sin_paleta", line=cat.name))
            return 0
        print(tr("paleta_cli.titulo", line=cat.name, n=len(pal.roles)))
        for r in pal.roles:
            anchors = ", ".join(r.anclas) if r.anclas else "-"
            print(tr("paleta_cli.fila", id=r.id, hex=r.hex, nombre=r.nombre, n=len(cat.palette_usage(r.id)), anclas=anchors))
        return 0
    if cmd == "agregar":
        cat.add_role(args.rol, args.hex, args.nombre, args.ancla)
        print(tr("paleta_cli.agregado", id=args.rol, hex=cat.palette().hex_of(args.rol)))
        return 0
    if cmd == "color":
        before = cat._palette_or_raise().hex_of(args.rol) if args.rol in cat._palette_or_raise().ids() else None
        pal = cat.set_role_color(args.rol, args.hex)
        print(tr("paleta_cli.color", id=args.rol, antes=before, despues=pal.hex_of(args.rol), n=len(cat.palette_usage(args.rol))))
        return 0
    if cmd == "renombrar":
        cat.rename_role(args.rol, args.nombre)
        print(tr("paleta_cli.renombrado", id=args.rol, nombre=args.nombre))
        return 0
    if cmd == "quitar":
        cat.delete_role(args.rol)
        print(tr("paleta_cli.quitado", id=args.rol))
        return 0
    if cmd == "importar":
        pal = cat.import_palette(args.archivo)
        print(tr("paleta_cli.importada", path=args.archivo, n=len(pal.roles)))
        return 0
    if cmd == "exportar":
        print(tr("paleta_cli.exportada", path=cat.export_palette(args.archivo)))
        return 0
    return 2


def _run_color(cat: Catalog, args) -> int:
    """`afm catalogo color RUTA REF --fbx F --roles A.json [--k N] [--similitud S.json]` (T42): guarda una **versión nueva** de la pieza `REF` (misma
    malla y mismos puertos) con el color del FBX reducido a roles de la paleta de la línea. `A.json` es `{cluster: rol | null}` sobre los clusters
    que propone `colorroles.propose` con `--k` (la ventana de T47 lo arma sola). Para una pieza recortada de una figura, `S.json` es la 4×4
    FBX → figura entera; sin ella se alinea por momentos, que solo sirve con una pieza completa (plan §5.7).

    `--rgb` (en lugar de `--roles`): guarda el FBX ENTERO como color de la pieza (modo `rgb`, T35): el aspecto de la pantalla principal, sin recoloreo por
    paleta. No pide paleta. Con `--similitud` no se alinea; sin ella, en una cabeza la cara del FBX tiene que quedar del lado del frente."""
    import json

    from .colorroles import RolesError, build_package, propose
    from .fbxio import FbxError, load_textured

    if getattr(args, "rgb", False):
        return _run_color_rgb(cat, args)
    if not args.roles:
        raise CatalogError(tr("color_cli.elegir_modo"))
    pal = cat.palette()
    if pal is None:
        raise CatalogError(tr("color_cli.sin_paleta", line=cat.name))
    try:
        with open(args.roles, encoding="utf-8") as f:
            raw = json.load(f)
        assign = {int(k): (None if v in (None, "") else str(v)) for k, v in raw.items()}
        sim = None
        if args.similitud:
            with open(args.similitud, encoding="utf-8") as f:
                sim = json.load(f)
            sim = sim.get("similitud", sim) if isinstance(sim, dict) else sim
    except (OSError, ValueError, AttributeError) as exc:
        raise CatalogError(tr("color_cli.json_malo", error=exc)) from exc
    try:
        tm = load_textured(args.fbx)
        prop = propose(tm, pal, k=args.k or 10)
        origen = {"nombre": os.path.basename(args.fbx), "sha256": P.sha256_file(args.fbx)}
        pkg = build_package(tm, prop, assign, origen=origen, shade=bool(getattr(args, "sombreado", False)))
    except (FbxError, RolesError, OSError) as exc:
        raise CatalogError(tr("color_cli.no_sirve", error=exc)) from exc
    meta, mesh = cat.load(args.ref)
    new, warns = cat.add_piece(mesh, P.PieceMeta.from_dict(meta.to_dict()), new_version=True, color_roles=pkg, similarity=sim)
    for w in warns:
        print(f"AVISO: {w}")
    print(tr("color_cli.listo", ref=new.ref, antes=meta.ref, roles=", ".join(new.color["roles"]), kb=os.path.getsize(cat.color_file(new.ref)) // 1024))
    return 0


def _run_color_rgb(cat: Catalog, args) -> int:
    """`afm catalogo color RUTA REF --fbx F --rgb [--similitud S.json]`: ver `_run_color`. Guarda una versión nueva de `REF` con el FBX entero."""
    import json

    if args.roles or args.sombreado or args.k is not None:
        raise CatalogError(tr("color_cli.rgb_no_mezcla"))
    sim = None
    if args.similitud:
        try:
            with open(args.similitud, encoding="utf-8") as f:
                sim = json.load(f)
            sim = sim.get("similitud", sim) if isinstance(sim, dict) else sim
        except (OSError, ValueError, AttributeError) as exc:
            raise CatalogError(tr("color_cli.json_malo", error=exc)) from exc
    meta, mesh = cat.load(args.ref)
    new, warns = cat.add_piece(mesh, P.PieceMeta.from_dict(meta.to_dict()), new_version=True, color_fbx=args.fbx, similarity=sim)
    for w in warns:
        print(f"AVISO: {w}")
    print(tr("color_cli.listo_rgb", ref=new.ref, antes=meta.ref, mb=f"{os.path.getsize(cat.color_file(new.ref)) / 1048576:.1f}"))
    return 0


def _run_retouch(cat: Catalog, args) -> int:
    """`afm catalogo retoque RUTA REF [--exportar A.json | --importar A.json | --copiar-de REF2 | --borrar] [--espejar]` (R03b): sin opciones, resume el
    retoque de la pieza; con `--exportar` lo copia a un archivo `afm-retoque-1`/`-2`; con `--importar` lo reemplaza por el de un archivo y con
    `--copiar-de` por el de otra pieza del catálogo (p. ej. su par del otro lado, o la versión anterior de la misma pieza); `--espejar` refleja en X
    lo que se trae (del lado izquierdo al derecho). Los roles tienen que estar en la paleta de la línea; con `--borrar` lo quita. Las pinceladas
    se hacen en la ventana de Catálogo (R07), no acá. Un retoque no cambia el estado (`validada`/`impresa`) de la pieza."""
    from .retouch import Retouch, RetouchError

    ref = cat.meta(args.ref).ref
    if args.espejar and not (args.importar or args.copiar_de):
        raise CatalogError(tr("retoque_cli.espejar_solo"))
    if args.borrar:
        cat.set_retouch(ref, None)
        print(tr("retoque_cli.borrado", ref=ref))
        return 0
    if args.importar or args.copiar_de:
        src_ref = None
        if args.copiar_de:
            src_ref = cat.meta(args.copiar_de).ref
            rt = cat.retouch(src_ref)
            if rt is None:
                raise CatalogError(tr("retoque_cli.sin_retoque", ref=src_ref))
        else:
            try:
                rt = Retouch.load(args.importar)
            except RetouchError as exc:
                raise CatalogError(tr("retoque_cli.no_sirve", error=exc)) from exc
        if args.espejar:
            rt = rt.mirrored()
        cat.set_retouch(ref, rt)
        key = "retoque_cli.copiado" if src_ref else "retoque_cli.importado"
        print(tr(key, ref=ref, n=len(rt), roles=", ".join(rt.roles_used()) or "-", origen=src_ref or "", espejo=tr("retoque_cli.espejado") if args.espejar else ""))
        return 0
    rt = cat.retouch(ref)
    if args.exportar:
        if rt is None:
            raise CatalogError(tr("retoque_cli.sin_retoque", ref=ref))
        print(tr("retoque_cli.exportado", ref=ref, n=len(rt), path=rt.save(args.exportar)))
        return 0
    if rt is None:
        print(tr("retoque_cli.sin_retoque", ref=ref))
    else:
        print(tr("retoque_cli.resumen", ref=ref, n=len(rt), roles=", ".join(rt.roles_used()) or "-", borrador=sum(1 for s in rt.strokes if s.rol is None)))
    return 0


def run_catalogo(args) -> int:
    try:
        return _run(args)
    except (CatalogError, P.PieceError, PortError, RecipeError, ContractError, PaqueteError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def _run(args) -> int:
    cmd = args.catcmd
    if cmd == "crear":
        from .profile import default_for_nozzle, load_profile
        params = load_profile(args.perfil) if args.perfil else default_for_nozzle(args.boquilla)
        path = args.ruta or default_root(args.linea)
        cat = Catalog.create(path, args.linea, args.altura, args.boquilla, params)
        print(f"Catálogo «{cat.name}» creado en {cat.root} (altura {cat.height_mm:g} mm, holgura {cat.params.clearance:g} mm)")
        return 0
    if cmd == "paquete":                       # D04: trabaja sobre un .zip, no necesita catálogo
        from .paquete_cli import run_paquete
        return run_paquete(args)
    if cmd == "remoto":                        # D14: habla con un índice; el destino es --en o la ruta de la línea
        from .remoto_cli import run_remoto
        return run_remoto(args)
    if cmd == "coleccion":                     # D34: trabaja sobre un zip y un index.json, no necesita catálogo
        from .coleccion_cli import run_coleccion
        return run_coleccion(args)
    if cmd == "salud":                         # D31: trabaja sobre el index.json y `.salud/`, no necesita catálogo
        from .salud_cli import run_salud
        return run_salud(args)
    if cmd == "bloqueados":                    # D24: trabaja sobre archivos, no necesita catálogo
        from .bloqueos_cli import run_bloqueados
        return run_bloqueados(args)
    if cmd == "instalar":                      # D06: el destino es --en o la ruta de la línea del paquete; no usa `ruta`
        from .paquete_cli import run_instalar
        return run_instalar(args)
    cat = _open(args)
    if cmd == "referencia":                    # D26
        from .referencias_cli import run_referencia
        return run_referencia(cat, args)
    if cmd == "exportar":
        from .paquete_cli import run_exportar
        return run_exportar(cat, args)
    if cmd == "paleta":
        return _run_palette(cat, args)
    if cmd == "color":
        return _run_color(cat, args)
    if cmd == "color-girar":
        return _print_import(OPS.turn_color(cat, args.ref, args.fbx, degrees=args.grados))
    if cmd == "retoque":
        return _run_retouch(cat, args)
    if cmd == "explicar":
        return _explicar(cat, args.ref, args.con)
    if cmd == "listar":
        metas = cat.list(args.tipo, args.etiqueta, args.estado, args.todas_las_versiones)
        if args.compatible_con:
            keep = {}
            for other, na, nb, c in cat.compatible_with(args.compatible_con):
                keep.setdefault(other.id, []).append((na, nb, c))
            for other, c in cat.compatible_grips(args.compatible_con):
                keep.setdefault(other.id, []).append(("agarre", "agarre", c))
            metas = [m for m in metas if m.id in keep]
        if not metas:
            print("(sin piezas)")
        from .guide import contract_of
        from .interface import label_piece

        contract = contract_of(cat)
        for m in metas:
            print(f"{m.ref:<28} {m.tipo:<10} {m.estado:<9} {','.join(m.etiquetas) or '-':<8} puertos: {', '.join(m.puertos)}")
            if contract is not None:                       # talle de cada puerto de clase dura (o «fuera» si no cae en ninguno)
                labs = label_piece(contract, m)
                if labs:
                    print("    talle: " + ", ".join(f"{n} {lab.talle or 'fuera'}" + ("" if lab.x_ok is not False and lab.eje_ok is not False else "*")
                                                  for n, lab in labs.items()) + ("   (* fuera de la posición o del eje del contrato)" if any(
                                                      l.x_ok is False or l.eje_ok is False for l in labs.values()) else ""))
            if m.tipo in PLACE_OF_TIPO:             # brazo, pierna, cabeza, pelvis y mano (antes faltaban las dos últimas)
                from .certify import status
                print("    " + status(cat, m.ref)["texto"])
            if args.compatible_con:
                for na, nb, c in keep[m.id]:
                    det = (f"IoU {c.iou:.2f}, escalón {c.escalon_mm:.2f} mm" if c.iou is not None else
                           f"holgura {c.margenes_mm['holgura_radial']:.2f} mm/lado, interferencia {c.margenes_mm['interferencia']:.2f} mm/lado"
                           if na == "agarre" else "sin cara")
                    print(f"    {args.compatible_con}:{na} ↔ {nb}: {c.nivel} ({det})" + "".join(f"\n      aviso: {x}" for x in c.avisos))
        return 0
    if cmd == "verificar":
        res = OPS.verify(cat)
        for line in res.lines:
            print(line)
        return 0 if res.ok else 1
    if cmd == "contrato":
        return _run_contract(cat, args)
    if cmd == "capacidad":
        return _run_capacity(cat, args)
    if cmd == "usos":
        uses = cat.usages(args.ref, args.buscar)
        if not uses:
            print(f"«{args.ref}» no la usa ninguna figura")
        for u in uses:
            print(f"{u['archivo']}: lugar «{u['lugar']}» → {u['pieza']}")
        return 0
    if cmd == "eliminar":
        metas = [cat.meta(r) for r in args.refs]            # falla antes de borrar nada si alguna no existe
        for r in args.refs:
            if "@" not in r:
                raise CatalogError(f"«{r}»: para eliminar hay que indicar la versión (<id>@<n>)")
        for m in metas:
            uses = cat.usages(m.ref, args.buscar, recursive=False)
            print(f"{m.ref:<28} {m.tipo:<10} origen: {m.origen.get('figura') or m.origen.get('nota') or '—'}")
            for u in uses:
                print(f"    la usa: {u['archivo']} (lugar «{u['lugar']}»)")
        if not args.si:
            if not sys.stdin.isatty():
                raise CatalogError("falta confirmar: agregá --si para eliminar sin preguntar")
            if input(f"¿Eliminar {len(metas)} pieza(s) del catálogo «{cat.name}»? Quedan en la papelera del catálogo y se recuperan con `restaurar` [s/N] ").strip().lower() not in ("s", "si", "sí", "y", "yes"):
                print("No se eliminó nada.")
                return 1
        res = cat.delete_pieces(args.refs)
        for ref in res.refs:
            print(f"Eliminada {ref}")
        for e in res.errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 0 if not res.errors else 2
    if cmd == "restaurar":
        restored, errors = cat.restore_deleted(args.lote)
        for m in restored:
            print(f"Recuperada {m.ref}")
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 0 if not errors else 2
    if cmd == "importar-arma":
        from . import weapon as WP
        try:
            res = OPS.import_weapon(cat, args.stl, OPS.parse_cut_points(args.corte), scale=args.escala, length=args.largo, flip=args.invertir,
                                    roll=args.giro, hand=args.mano, piece_id=args.id, description=args.descripcion,
                                    new_version=args.nueva_version)
        except (WP.WeaponError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        return _print_import(res)
    if cmd == "importar-accesorio":
        res = OPS.import_accessory(cat, args.stl, args.largo_canal, bore_d=args.taladro, shaft_d=args.vastago, slit_w=args.ranura,
                                   finger_len=args.largo_lengueta, barb_d=args.dentado, play=args.juego, piece_id=args.id,
                                   description=args.descripcion, new_version=args.nueva_version)
        return _print_import(res)
    if cmd == "guardar-montura":
        from . import mount_bake as MB
        from .mount import MountError, MountSpec
        from .recipe import Recipe, RecipeError

        try:
            if args.receta:
                recipe = Recipe.load(args.receta)
                res, new_recipe = MB.bake_from_recipe(cat, recipe, args.montura, piece_id=args.id, new_version=args.nueva_version,
                                                      description=args.descripcion, name=args.nombre)
                out = args.receta_salida or (args.receta[:-5] if args.receta.endswith(".json") else args.receta) + ".conmontura.json"
                new_recipe.save(out)
                res.lines.append(f"Receta nueva: {out} (usa {res.ref}, sin esa montura y con torso_mirror = false)")
            else:
                if not (args.base and args.arma and args.ancla):
                    raise MountError("sin receta hacen falta --base, --arma y --ancla (o pasá --receta)")
                vec = lambda t: tuple(float(x) for x in t.split(","))
                spec = MountSpec(arma=args.arma, lugar=args.lugar, ancla=vec(args.ancla), direccion=vec(args.direccion), lado=args.lado,
                                 tipo=args.tipo, holgura=args.holgura, pared=args.pared, estaciones=args.estaciones)
                res = MB.bake_mount(cat, args.base, spec, piece_id=args.id, new_version=args.nueva_version,
                                    description=args.descripcion, name=args.nombre)
        except (MountError, RecipeError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        return _print_import(res)
    if cmd == "taladrar-mano":
        from .hand import HandError
        from .props import GripError

        try:
            return _print_import(OPS.drill_hand(cat, args.mano, bore_d=args.taladro, shaft_d=args.vastago, slit_w=args.ranura, finger_len=args.largo_lengueta))
        except (GripError, HandError, CatalogError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if cmd == "importar-mano":
        return _print_import(OPS.import_hand(cat, args.stl, args.id, args.nueva_version))
    if cmd == "agregar-stl":
        ports = {item[0]: (item[1:4], item[4:7], item[7:10]) for item in args.puerto}
        res = OPS.add_loose_piece(cat, args.stl, args.tipo, ports, piece_id=args.id, height=args.altura, side=args.lado,
                                  mirrorable=not args.no_espejable, description=args.descripcion, figure=args.figura,
                                  tags=args.etiqueta, new_version=args.nueva_version)
        return _print_import(res)
    if cmd == "agregar":
        from .extract import ExtractError, extract_all, load_body
        from .project import Project

        project = Project.load(args.proyecto)
        places = None if args.lugares == "todos" else [x.strip() for x in args.lugares.split(",") if x.strip()]
        prefix = _slug(args.prefijo or os.path.splitext(os.path.basename(args.stl))[0])
        body, _rep = load_body(args.stl, project, progress=print)
        try:
            res = extract_all(body, project, prefix, places, args.muneca, args.muneca_invertir,
                              figure=os.path.basename(args.stl), project_name=os.path.basename(args.proyecto),
                              ankle_points=args.tobillo, invert_ankle=args.tobillo_invertir)
        except ExtractError as exc:
            raise CatalogError(str(exc)) from exc
        if abs(project.params.clearance - cat.params.clearance) > 1e-9:
            print(f"AVISO: la holgura del proyecto ({project.params.clearance:g} mm) difiere de la de la línea ({cat.params.clearance:g} mm): "
                  "al armar manda la de la línea")
        for w in res.warnings:
            print("AVISO:", w)
        if not res.pieces:
            raise CatalogError("no se extrajo ninguna pieza")
        for e in res.pieces:
            e.meta.etiquetas = list(args.etiqueta)
            meta, warns = cat.add_piece(e.mesh, e.meta, args.nueva_version)
            print(f"{meta.ref:<28} {meta.tipo:<10} {meta.volumen_mm3:>9.0f} mm³  puertos: {', '.join(meta.puertos)}")
            for w in warns:
                print("AVISO:", w)
            _print_coverage(cat, meta.ref)
        return 0
    if cmd == "cortar-muneca":
        res = cat.cut_wrist(args.ref, args.muneca, args.muneca_invertir, args.mano_id, args.mano_nueva_version)
        print(f"Brazo sin mano: {res.arm.ref} (desde {res.from_ref}; {res.arm.volumen_mm3:.0f} mm³; puertos: {', '.join(res.arm.puertos)})")
        print(f"Mano: {res.hand.ref} (muñeca Ø{2 * res.wrist_radius_mm:.2f} mm, {res.hand.volumen_mm3:.0f} mm³)")
        for w in res.warnings:
            print("AVISO:", w)
        print(f"Las recetas que usan {res.from_ref} siguen armando igual; para usar la mano separada, apuntalas a {res.arm.ref} y poné {res.hand.id} en el lugar «mano».")
        return 0
    if cmd == "cortar-tobillo":
        res = cat.cut_ankle(args.ref, args.tobillo, args.tobillo_invertir, args.pie_id, args.pie_nueva_version)
        print(f"Pierna sin pie: {res.arm.ref} (desde {res.from_ref}; {res.arm.volumen_mm3:.0f} mm³; puertos: {', '.join(res.arm.puertos)})")
        print(f"Pie: {res.hand.ref} (tobillo Ø{2 * res.wrist_radius_mm:.2f} mm, {res.hand.volumen_mm3:.0f} mm³)")
        for w in res.warnings:
            print("AVISO:", w)
        print(f"Las recetas que usan {res.from_ref} siguen armando igual; para usar el pie separado, apuntalas a {res.arm.ref} y poné {res.hand.id} en el lugar «pie».")
        return 0
    if cmd == "compat":
        from . import compat
        from .recipe import Recipe

        if args.receta:
            results = []
            for path in args.receta:
                res = compat.check(Recipe.load(path), cat.root, args.forzar, print)
                res["receta"] = path
                results.append(res)
        else:
            results = compat.check_all(cat, args.forzar, print)
        if not results:
            print("(no hay recetas: pasá --receta ARCHIVO o guardalas en <catálogo>/figuras)")
        for line in OPS.format_compat(results):
            print(line)
        return 0 if all(r.get("ok") for r in results) else 1
    if cmd == "certificar":
        return _run_certify(args, cat)
    if cmd == "matriz":
        from . import compat

        results = compat.check_all(cat, False, print) if args.completa else None
        print(f"Escrito {compat.write_matrix(cat, args.out, results)}")
        return 0
    if cmd == "cobertura":
        _print_coverage(cat, args.ref, args.todas)
        return 0
    if cmd == "estado":
        m = cat.set_state(args.ref, args.nuevo)
        print(f"{m.ref}: {m.estado}")
        return 0
    return 2


# ------------------------------------------------------------------ afm guia
def add_guia_parser(sub) -> None:
    g = sub.add_parser("guia", help="medir los cortes de una figura (hombro, cadera, cuello) y cuánto del catálogo los acepta, sin generar nada")
    g.add_argument("stl")
    g.add_argument("proyecto")
    g.add_argument("--catalogo", default=None, metavar="RUTA",
                   help="catálogo de la línea (por defecto $AFM_CATALOGO; sin catálogo solo se miden los cortes)")
    g.add_argument("--excluir-figura", default=None, metavar="NOMBRE",
                   help="ignorar las piezas del catálogo que vienen de esta figura (por defecto el nombre del STL: una figura siempre encaja con sus piezas)")
    g.add_argument("--todas", action="store_true", help="listar también las piezas con resultado ok")
    g.add_argument("--ajustar", action="store_true",
                   help="probar desplazar el plano de corte de cada miembro «outward» y decir cuál da más cobertura del catálogo (pide --catalogo)")
    g.add_argument("--estandar", action="store_true",
                   help="ajustar el radio del recorte de cada miembro al talle más cercano del contrato de la línea (con --guardar, lo deja en el proyecto)")
    g.add_argument("--rango", type=float, default=2.0, metavar="MM", help="con --ajustar: hasta cuántos mm a cada lado (2)")
    g.add_argument("--paso", type=float, default=0.25, metavar="MM", help="con --ajustar: de a cuántos mm (0,25)")
    g.add_argument("--guardar", default=None, metavar="SALIDA.proyecto",
                   help="con --ajustar: guardar el proyecto con los mejores desplazamientos (si alguno mejora)")


def run_guia(args) -> int:
    """`afm guia STL PROYECTO [--catalogo RUTA]`: mide cada corte de la figura y su cobertura del catálogo."""
    from .extract import load_body
    from .guide import format_measure, measure_cuts
    from .project import Project

    try:
        root = args.catalogo or os.environ.get("AFM_CATALOGO")
        cat = Catalog.open(root) if root else None
        project = Project.load(args.proyecto)
        body, _rep = load_body(args.stl, project, progress=print)
        fig = args.excluir_figura if args.excluir_figura is not None else os.path.basename(args.stl)
        cuts = measure_cuts(project, body, cat, exclude_figure=fig)
    except (CatalogError, P.PieceError, PortError, RecipeError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if cat is None:
        print("(sin catálogo: solo se miden los cortes; pasá --catalogo RUTA o definí AFM_CATALOGO para ver la cobertura)")
    if not cuts:
        print("El proyecto no define miembros ni cuello: no hay cortes que medir.")
        return 0
    for m in cuts:
        for line in format_measure(m, args.todas):
            print(line)
    if args.guardar and not (args.ajustar or args.estandar):
        print("ERROR: --guardar va con --ajustar o --estandar", file=sys.stderr)
        return 2
    if args.estandar:
        return _run_estandar(args, project, body, cat)
    if args.ajustar:
        return _run_ajuste(args, project, body, cat, fig)
    return 0


def _run_estandar(args, project, body, cat) -> int:
    """`afm guia … --estandar [--guardar SALIDA]`: lleva la cara de cada miembro a un talle del contrato (`guide.fit_cut`)."""
    from .guide import apply_fit, contract_of, fit_cut, format_fit_cut

    contract = contract_of(cat) if cat is not None else None
    if contract is None:
        print("ERROR: --estandar necesita un catálogo con contrato de interfaz (`afm catalogo contrato … --calibrar --guardar`)", file=sys.stderr)
        return 2
    results = fit_cut(project, body, contract)
    print()
    for r in results:
        for line in format_fit_cut(r):
            print(line)
    if args.guardar:
        if apply_fit(project, results):
            project.save(args.guardar)
            print(f"\nProyecto ajustado guardado en {args.guardar}")
        else:
            print("\nNada que guardar: ningún corte cambió.")
    return 0


def _run_certify(args, cat) -> int:
    """`afm catalogo certificar RUTA [ID…] [--estado] [--forzar]`: certificación de piezas (plan de compatibilidad, Fase 6)."""
    rep = OPS.certify_pieces(cat.root, args.refs or None, args.forzar, args.estado, progress=print, emit=print)
    return 1 if rep.bad else 0


def _run_ajuste(args, project, body, cat, fig) -> int:
    """`afm guia … --ajustar [--guardar SALIDA]`: barrido del desplazamiento del corte de cada miembro (plan de compatibilidad, Fase 4)."""
    from .guide import apply_cut_offset, format_scan, scan_cut_offset

    if cat is None:
        print("ERROR: --ajustar necesita un catálogo (--catalogo RUTA o $AFM_CATALOGO)", file=sys.stderr)
        return 2
    changed = 0
    for lugar in ("brazo", "pierna"):
        scan = scan_cut_offset(project, body, cat, lugar, args.rango, args.paso, exclude_figure=fig)
        print()
        for line in format_scan(scan):
            print(line)
        changed += apply_cut_offset(project, scan) if args.guardar else 0
    if args.guardar:
        if changed:
            project.save(args.guardar)
            print(f"\nProyecto con el ajuste guardado en {args.guardar}")
        else:
            print("\nNada que guardar: ningún desplazamiento mejora el corte actual.")
    return 0
