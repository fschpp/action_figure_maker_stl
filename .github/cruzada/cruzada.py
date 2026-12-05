"""Prueba cruzada de catálogos: lo creado en un sistema se instala, se verifica y se arma en el otro.

  python cruzada.py crear DIR                   crea un catálogo con la figura de ejemplo, lo exporta a DIR/paquete.zip
                                                y lo usa en el mismo sistema (DIR/resumen.json es la referencia)
  python cruzada.py usar ZIP DIR                instala ZIP, lo verifica, arma la figura y deja DIR/resumen.json
  python cruzada.py comparar REF.json OTRO.json

Las carpetas, el personaje y el autor llevan espacios, tildes y eñes a propósito."""

import hashlib
import json
import os
import subprocess
import sys
import zipfile

import trimesh

PERSONAJE = "Ñandú José"
AUTOR = "José Núñez"
LINEA = "cruzada-100"
TOL_HOLGURA_MM = 0.015                  # la misma que se aceptó para las pruebas doradas en Windows
TOL_FORMA = 1e-4                        # volumen y área de cada pieza armada, relativo


def afm(*args):
    print("$ afm", *args, flush=True)
    p = subprocess.run([sys.executable, "-m", "afm.cli", *args], capture_output=True)
    salida = (p.stdout + p.stderr).decode("utf-8", errors="replace")
    sys.stdout.buffer.write(salida.encode("utf-8") + b"\n")
    sys.stdout.flush()
    if p.returncode:
        sys.exit(f"FALLA: afm {args[0]} terminó con código {p.returncode}")
    return salida


def sha(datos):
    return hashlib.sha256(datos).hexdigest()


def leer_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def escribir_json(ruta, obj):
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)


def crear(base):
    os.makedirs(base)
    demo = os.path.join(base, "figura de ejemplo")
    cat = os.path.join(base, "catálogo de José")
    afm("demo", "--out", demo)
    afm("catalogo", "crear", cat, "--linea", LINEA, "--altura", "100")
    afm("catalogo", "agregar", cat, os.path.join(demo, "muneco.stl"), os.path.join(demo, "muneco.proyecto"),
        "--prefijo", PERSONAJE)
    ids = {}
    for lugar in ("cabeza", "torso", "brazo", "pierna"):
        hallados = [f for f in os.listdir(os.path.join(cat, "piezas", lugar)) if f.endswith(".pieza.json")]
        assert len(hallados) == 1, (lugar, hallados)
        ids[lugar] = hallados[0][:-len(".pieza.json")]
    os.makedirs(os.path.join(cat, "figuras"), exist_ok=True)
    escribir_json(os.path.join(cat, "figuras", "figura-de-ejemplo.receta.json"), {
        "formato": "afm-receta-1", "personaje": PERSONAJE, "linea": LINEA,
        "lugares": {**ids, "pelvis": None, "mano": None},
        "opciones": {"cintura": False, "clic_hombro": False, "clic_cadera": False, "torso_mirror": True}})
    paquete = os.path.join(base, "paquete.zip")
    afm("catalogo", "exportar", cat, "--linea-completa", "-o", paquete, "--sobrescribir",
        "--autor", AUTOR, "--licencia", "CC0-1.0", "--origen", "propia")
    usar(paquete, os.path.join(base, "uso propio"))
    os.replace(os.path.join(base, "uso propio", "resumen.json"), os.path.join(base, "resumen.json"))


def usar(paquete, base):
    os.makedirs(base)
    destino = os.path.join(base, "catálogo instalado")
    salida = os.path.join(base, "figura armada")
    with zipfile.ZipFile(paquete) as z:
        nombres = [i.orig_filename for i in z.infolist()]
        assert not [n for n in nombres if "\\" in n], f"nombres del paquete con barra invertida: {nombres}"
        entradas = {i.filename: z.read(i) for i in z.infolist()}
    afm("catalogo", "instalar", paquete, "--en", destino, "--si")
    texto = afm("catalogo", "verificar", destino)
    assert "limpio" in texto, "verificar no dijo «limpio»"
    piezas = sorted(n for n in entradas if n.startswith("piezas/"))
    assert len([n for n in piezas if n.endswith(".stl")]) == 4, piezas
    for n in piezas:                                      # lo instalado es, byte a byte, lo que venía en el paquete
        with open(os.path.join(destino, *n.split("/")), "rb") as f:
            assert f.read() == entradas[n], f"{n}: lo instalado difiere del paquete"
    recetas = os.listdir(os.path.join(destino, "figuras"))
    recetas = [f for f in recetas if f.endswith(".receta.json")]
    assert len(recetas) == 1, recetas
    afm("armar", destino, os.path.join(destino, "figuras", recetas[0]), "--out", salida)
    informes = [f for f in os.listdir(salida) if f.endswith("_informe.json")]
    assert len(informes) == 1, os.listdir(salida)
    informe = leer_json(os.path.join(salida, informes[0]))
    val = informe["validacion"]
    assert val["ok"] and not val["problems"], val
    figura = {}
    for f in sorted(os.listdir(os.path.join(salida, "piezas"))):
        if f.endswith(".stl"):
            m = trimesh.load(os.path.join(salida, "piezas", f))
            figura[f] = [float(m.volume), float(m.area)]
    resumen = {"sistema": sys.platform, "paquete": sha(open(paquete, "rb").read()),
               "piezas": {n: sha(entradas[n]) for n in piezas}, "receta": recetas[0],
               "holguras": val["gaps"],
               "avisos": val["avisos"], "figura": figura}
    escribir_json(os.path.join(base, "resumen.json"), resumen)
    print(json.dumps(resumen, ensure_ascii=True, indent=1, sort_keys=True))


def comparar(ruta_ref, ruta_otro):
    ref, otro = leer_json(ruta_ref), leer_json(ruta_otro)
    print(f"referencia: {ref['sistema']} · comparado: {otro['sistema']}")
    fallas = []
    for clave in ("paquete", "piezas", "receta"):
        if ref[clave] != otro[clave]:
            fallas.append(f"{clave}: {ref[clave]} != {otro[clave]}")
    if ref["holguras"].keys() != otro["holguras"].keys():
        fallas.append(f"holguras: {sorted(ref['holguras'])} != {sorted(otro['holguras'])}")
    for k in sorted(ref["holguras"].keys() & otro["holguras"].keys()):
        a, b = ref["holguras"][k], otro["holguras"][k]
        print(f"holgura {k}: {a} / {b}")
        if abs(a - b) > TOL_HOLGURA_MM:
            fallas.append(f"holgura {k}: {a} / {b}")
    if ref["figura"].keys() != otro["figura"].keys():
        fallas.append(f"piezas armadas: {sorted(ref['figura'])} != {sorted(otro['figura'])}")
    for f in sorted(ref["figura"].keys() & otro["figura"].keys()):
        for nombre, a, b in zip(("volumen", "área"), ref["figura"][f], otro["figura"][f]):
            d = abs(a - b) / abs(a)
            print(f"{f} {nombre}: {a:.4f} / {b:.4f} (dif. relativa {d:.1e})")
            if d > TOL_FORMA:
                fallas.append(f"{f} {nombre}: {a} / {b}")
    if fallas:
        sys.exit("FALLA:\n" + "\n".join(fallas))
    print("OK: coinciden")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    {"crear": crear, "usar": usar, "comparar": comparar}[sys.argv[1]](*sys.argv[2:])
