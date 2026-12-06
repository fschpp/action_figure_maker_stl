"""Salud del índice, puerta de releases y descargas (plan de catálogos en línea, §5.5 y D31).

Es lo que el bot del repo del índice (D12) llama cada 6 horas y en cada push; vive acá, sin red propia, para probarse y para que el repo del índice
sea solo guiones finos (igual que `bloqueos.py`, D24). La red se **inyecta** (`api`, `head`): `salud_cli.py` pone la real y las pruebas, un doble.

Tres piezas, todas con estado en `.salud/` del repo del índice:

* **Salud con tolerancia** (`.salud/estado.json`). Un control fallido (repo, Release o zip que no responden) suma un *strike*; recién tras `umbral`
  seguidos (D-13, por defecto 4 ≈ un día a 6 h) la entrada pasa a `update_check: "inaccesible"`: se oculta en «Explorar» pero **se queda en el
  índice**, y un solo control bueno la vuelve a `ok` y borra los strikes. `aplicar` nunca quita una entrada: quitar una carpeta es una decisión humana.
* **Puerta de releases** (mismo archivo). Lo que el bot adopta **sin Pull Request** (un Release nuevo) pasa por la validación estricta; si falla no
  entra: la entrada conserva su última versión buena (`puerta.version`) y su `update_check` dice `error: …`.
* **Descargas** (`.salud/descargas.json`). Dato generado, nunca enviado por el autor: `total`, `reciente`, `ventana_dias` y `as_of`. **`None`, no 0**,
  cuando no hay contador (fuente fija, o Releases sin ningún `.zip` subido: los zips autogenerados del código no cuentan). El historial guarda el
  **máximo visto por tag**: GitHub reinicia el contador si se borra y se vuelve a subir un asset, y la API pagina, así que sin historial el total
  podría bajar. Con él, **ningún total retrocede**.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .catalog import CatalogError

STATE_FORMAT = "afm-salud-1"
DOWNLOADS_FORMAT = "afm-descargas-1"
STATE_FILE = os.path.join(".salud", "estado.json")
DOWNLOADS_FILE = os.path.join(".salud", "descargas.json")
DEFAULT_STRIKES = 4                      # D-13 [P]: cada 6 h ⇒ ≈ un día antes de ocultar
WINDOW_DAYS = 30                         # ventana de «reciente»
MAX_SAMPLES = 400                        # tope del historial de muestras por entrada (una cada 6 h ≈ 100 días)
MAX_REASON = 160
OK_STATUS = range(200, 400)              # HEAD/GET de un asset: 2xx o 3xx (las redirecciones ya las sigue `head`)


class SaludError(CatalogError):
    """Archivo de estado ilegible, o la red falló de un modo que no es «el paquete está caído» (p. ej. sin token y con el tope de la API agotado)."""


# ------------------------------------------------------------------------------------------------------------------------------ tiempo

def _parse(ahora) -> datetime:
    if ahora is None:
        return datetime.now(timezone.utc)
    if isinstance(ahora, datetime):
        return ahora if ahora.tzinfo else ahora.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(ahora).replace("Z", "+00:00"))
    except ValueError as exc:
        raise SaludError(f"fecha inválida: «{ahora}» (se espera ISO 8601, p. ej. 2026-11-29T12:00:00Z)") from exc
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------------------------------------------------- estado en disco

def _read(path: str, fmt: str) -> dict:
    """Lee un archivo de estado. Ausente ⇒ vacío. Ilegible o de otro formato ⇒ `SaludError`: empezar de cero **borraría los strikes y el máximo
    visto de cada tag**, justo lo que este módulo existe para conservar."""
    if not os.path.exists(path):
        return {"format": fmt, "entradas": {}}
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SaludError(f"no se pudo leer {path}: {exc}") from exc
    if not isinstance(d, dict) or d.get("format") != fmt or not isinstance(d.get("entradas"), dict):
        raise SaludError(f"{path} no es un archivo «{fmt}»")
    return d


def _write(path: str, d: dict) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".salud-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def leer_estado(path: str) -> dict:
    return _read(path, STATE_FORMAT)


def guardar_estado(path: str, estado: dict) -> None:
    _write(path, estado)


def leer_historial(path: str) -> dict:
    return _read(path, DOWNLOADS_FORMAT)


def guardar_historial(path: str, hist: dict) -> None:
    _write(path, hist)


def _entrada(estado: dict, folder: str) -> dict:
    e = estado["entradas"].setdefault(folder, {})
    e.setdefault("strikes", 0)
    e.setdefault("inaccesible", False)
    return e


# ------------------------------------------------------------------------------------------------------------------------------- salud

def registrar(estado: dict, folder: str, ok: bool, motivo: str = "", *, ahora=None, umbral: int = DEFAULT_STRIKES) -> str:
    """Anota un control. Devuelve `"ok"`, `"strike"` (falló pero sigue visible) o `"inaccesible"`.

    Un control bueno **siempre** limpia: strikes en 0 y `inaccesible` en falso (se recupera solo). Uno malo suma un strike; al llegar a `umbral`
    seguidos la entrada queda inaccesible y sigue así hasta el próximo control bueno."""
    if umbral < 1:
        raise SaludError("el umbral de strikes debe ser 1 o más")
    e = _entrada(estado, folder)
    t = _iso(_parse(ahora))
    e["ultimo_chequeo"] = t
    if ok:
        e.update(strikes=0, inaccesible=False, ultimo_ok=t, ultimo_error="")
        return "ok"
    e["strikes"] = int(e["strikes"]) + 1
    e["ultimo_error"] = (motivo or "no responde")[:MAX_REASON]
    if e["strikes"] >= umbral:
        e["inaccesible"] = True
    return "inaccesible" if e["inaccesible"] else "strike"


@dataclass
class Chequeo:
    ok: bool
    motivo: str = ""
    releases: list | None = None          # la respuesta de Releases, para contar descargas sin una segunda petición; None si no hubo


def chequear_entrada(entry: dict, *, api, head) -> Chequeo:
    """¿Responden el repo, el Release y el zip de la **última versión** de la entrada?

    `api(github) -> list[dict]`: los Releases del repo en la forma de la API de GitHub (`tag_name`, `draft`, `assets[{name, download_count,
    browser_download_url}]`); lanza `OSError` si el repo no responde. `head(url) -> int`: el estado HTTP final del zip; lanza `OSError` si no
    hay conexión. Un fallo de red es un control fallido, no una excepción: es lo que cuenta como strike."""
    latest = entry.get("latest") or {}
    zip_ = latest.get("zip") or {}
    url = zip_.get("url", "")
    fuente = entry.get("fuente")
    if isinstance(fuente, dict) and fuente.get("tipo") == "url":      # listado sin seguimiento: solo se mira que el zip siga ahí
        return _chequear_zip(head, fuente.get("url") or url, None)
    github = entry.get("github", "")
    if not github:
        return Chequeo(False, "la entrada no tiene `github` ni `fuente`: no hay a dónde preguntar")
    try:
        releases = api(github)
    except OSError as exc:
        return Chequeo(False, f"el repo {github} no responde: {exc}")
    if not isinstance(releases, list):
        return Chequeo(False, f"el repo {github} devolvió algo que no es una lista de Releases")
    tag = latest.get("tag", "")
    rel = next((r for r in releases if isinstance(r, dict) and not r.get("draft") and r.get("tag_name") == tag), None)
    if rel is None:
        return Chequeo(False, f"el Release {tag or '(sin tag)'} de {github} ya no existe", releases)
    nombre = zip_.get("nombre", "")
    asset = next((a for a in rel.get("assets") or [] if isinstance(a, dict) and a.get("name") == nombre), None)
    if asset is None:
        return Chequeo(False, f"el Release {tag} de {github} ya no tiene «{nombre}»", releases)
    return _chequear_zip(head, url or asset.get("browser_download_url", ""), releases)


def _chequear_zip(head, url: str, releases) -> Chequeo:
    if not url:
        return Chequeo(False, "la entrada no dice dónde está el zip", releases)
    try:
        status = head(url)
    except OSError as exc:
        return Chequeo(False, f"el zip no responde: {exc}", releases)
    if status not in OK_STATUS:
        return Chequeo(False, f"el zip responde HTTP {status}", releases)
    return Chequeo(True, "", releases)


def update_check_de(estado: dict, folder: str, actual: str = "ok") -> str:
    """El `update_check` que corresponde dado el estado: `inaccesible` si lo está; `ok` si **estaba** inaccesible y se recuperó; si no, el que ya
    tenía (p. ej. el `error: …` de la puerta, que no es cosa de la salud)."""
    e = estado["entradas"].get(folder) or {}
    if e.get("inaccesible"):
        return "inaccesible"
    return "ok" if actual == "inaccesible" else (actual or "ok")


def aplicar(indice: dict, estado: dict) -> dict:
    """Copia del `index.json` con el `update_check` puesto según el estado. **Nunca agrega ni quita entradas** (se comprueba): quitar una carpeta
    del índice es siempre una decisión humana (Pull Request), no un efecto de que el repo del autor esté caído."""
    out = copy.deepcopy(indice)
    paquetes = out.get("paquetes")
    if not isinstance(paquetes, list):
        raise SaludError("el índice no tiene «paquetes»")
    for e in paquetes:
        e["update_check"] = update_check_de(estado, e.get("folder", ""), e.get("update_check", "ok"))
    if len(out["paquetes"]) != len(indice["paquetes"]):                 # no puede pasar; si pasa, que no se publique
        raise SaludError("aplicar cambió la cantidad de entradas del índice")
    return out


# ------------------------------------------------------------------------------------------------------------------------------ descargas

def _count(n) -> int:
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0


def _tag_downloads(release: dict) -> int | None:
    """Descargas de los `.zip` **subidos** a un Release, o `None` si no subió ninguno (no hay contador: los zips autogenerados del código no están
    en `assets`)."""
    zips = [a for a in release.get("assets") or [] if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".zip")]
    return sum(_count(a.get("download_count")) for a in zips) if zips else None


def contar_descargas(hist: dict, folder: str, releases: list | None, *, ahora=None, ventana: int = WINDOW_DAYS) -> dict | None:
    """Actualiza el historial de `folder` con la respuesta de Releases y devuelve el bloque `descargas` del índice.

    * `total`: suma, por tag, del **máximo visto** de descargas de sus `.zip`. Un tag que sale de la página de la API, o un asset re-subido con el
      contador en cero, no hacen bajar el total.
    * `reciente`: lo ganado desde la muestra más vieja que tenga al menos `ventana` días (si todavía no hay una tan vieja, desde la primera) y
      `ventana_dias` dice cuánto duró de verdad esa ventana: al principio el historial es corto.
    * `None` si nunca hubo un contador (fuente fija, Releases sin `.zip`).
    * `releases=None` (la API no contestó) no agrega muestra ni toca los tags: devuelve lo último que se sabía."""
    t = _parse(ahora)
    e = hist["entradas"].setdefault(folder, {})
    tags = e.setdefault("tags", {})
    muestras = e.setdefault("muestras", [])
    if releases is not None:
        for r in releases:
            if not isinstance(r, dict) or r.get("draft") or not r.get("tag_name"):
                continue
            n = _tag_downloads(r)
            if n is None:
                continue
            prev = tags.get(r["tag_name"], {})
            tags[r["tag_name"]] = {"max": max(_count(prev.get("max")), n), "visto": _iso(t)}
    if not tags:
        return None
    total = sum(_count(v.get("max")) for v in tags.values())
    corte = t - timedelta(days=ventana)
    previas = [m for m in muestras if _parse(m["as_of"]) < t] if releases is not None else list(muestras)
    viejas = [m for m in previas if _parse(m["as_of"]) <= corte]
    base = max(viejas, key=lambda m: _parse(m["as_of"])) if viejas else (min(previas, key=lambda m: _parse(m["as_of"])) if previas else None)
    if releases is not None:
        muestras[:] = [m for m in muestras if _parse(m["as_of"]) != t]
        muestras.append({"as_of": _iso(t), "total": total})
        if base is not None:                                          # lo anterior a la base ya no sirve
            muestras[:] = [m for m in muestras if _parse(m["as_of"]) >= _parse(base["as_of"])]
        del muestras[:-MAX_SAMPLES]
    if base is None:
        return {"total": total, "reciente": 0, "ventana_dias": 0, "as_of": _iso(t)}
    return {"total": total, "reciente": max(0, total - _count(base.get("total"))),
            "ventana_dias": max(0, int((t - _parse(base["as_of"])).total_seconds() // 86400)), "as_of": _iso(t)}


# --------------------------------------------------------------------------------------------------------------------------- puerta

@dataclass
class Puerta:
    adopta: bool
    version: str                                     # lo que queda como última versión buena
    update_check: str                                # `ok` o `error: …`
    hallazgos: list = field(default_factory=list)


def puerta(estado: dict, folder: str, zip_path: str, *, version: str, validar=None, ahora=None) -> Puerta:
    """La puerta de releases: ¿entra este zip al índice? Aplica la misma validación estricta que corre el workflow del autor.

    Si pasa, se anota como última versión buena (con su `sha256`). Si no, **no se toca** la última buena: la entrada conserva esa versión y su
    `update_check` dice `error: …` con el primer motivo. `validar(zip) -> (ok, [str])` se inyecta; por defecto, `validate_package(estricto=True)`."""
    if validar is None:
        validar = _validar_estricto
    ok, hallazgos = validar(zip_path)
    e = _entrada(estado, folder)
    if ok:
        from .parts import sha256_file
        e["puerta"] = {"version": version, "sha256": sha256_file(zip_path), "fecha": _iso(_parse(ahora))}
        return Puerta(True, version, "ok", list(hallazgos))
    motivo = (hallazgos[0] if hallazgos else "no pasó la validación estricta").replace("\n", " ")
    return Puerta(False, (e.get("puerta") or {}).get("version", ""), f"error: {motivo}"[:MAX_REASON + 7], list(hallazgos))


def _validar_estricto(zip_path: str):
    from .validar import validate_package
    from .ziplector import ZipError

    try:
        res = validate_package(zip_path, estricto=True)
    except ZipError as exc:
        return False, [str(exc)]
    return res.ok, [str(f) for f in res.errors]


def ultima_buena(estado: dict, folder: str) -> str:
    """La última versión que pasó la puerta (vacío si ninguna)."""
    return ((estado["entradas"].get(folder) or {}).get("puerta") or {}).get("version", "")


# ------------------------------------------------------------------------------------------------------------------ una corrida entera

@dataclass
class Resumen:
    ok: list = field(default_factory=list)
    strikes: dict = field(default_factory=dict)       # folder → (strikes, motivo): fallaron pero siguen visibles
    inaccesibles: dict = field(default_factory=dict)  # folder → motivo
    recuperadas: list = field(default_factory=list)   # estaban inaccesibles y volvieron

    @property
    def limpio(self) -> bool:
        return not self.strikes and not self.inaccesibles


def chequear_indice(indice: dict, estado: dict, hist: dict | None = None, *, api, head, ahora=None, umbral: int = DEFAULT_STRIKES):
    """Un control de todo el índice: salud de cada entrada, descargas (de la **misma** respuesta de Releases) y `update_check`.

    Devuelve `(indice_nuevo, Resumen)`. Muta `estado` e `hist` (el que llama los guarda). No quita entradas."""
    out = aplicar(indice, estado)                     # parte de lo que ya se sabía (una entrada inaccesible sigue así hasta un control bueno)
    resumen = Resumen()
    for e in out["paquetes"]:
        folder = e.get("folder", "")
        habia = bool((estado["entradas"].get(folder) or {}).get("inaccesible"))
        chk = chequear_entrada(e, api=api, head=head)
        res = registrar(estado, folder, chk.ok, chk.motivo, ahora=ahora, umbral=umbral)
        if hist is not None:
            fuente = isinstance(e.get("fuente"), dict) and e["fuente"].get("tipo") == "url"
            e["descargas"] = None if fuente else contar_descargas(hist, folder, chk.releases, ahora=ahora)
        e["update_check"] = update_check_de(estado, folder, e.get("update_check", "ok"))
        if res == "ok":
            resumen.ok.append(folder)
            if habia:
                resumen.recuperadas.append(folder)
        elif res == "strike":
            resumen.strikes[folder] = (estado["entradas"][folder]["strikes"], chk.motivo)
        else:
            resumen.inaccesibles[folder] = chk.motivo
    return out, resumen
