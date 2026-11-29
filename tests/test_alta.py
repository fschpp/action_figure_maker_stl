"""D10 · `afm catalogo paquete enviar`: la carpeta de alta `paquetes/<Autor>@<id>/` y el Pull Request (con `gh` simulado, sin red)."""
import json
import os
import subprocess

import pytest

from afm import alta as AL
from afm import indice as IX
from afm.cli import main
from test_autor import cat, carpeta  # noqa: F401  (fixtures)


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_prepara_la_carpeta_de_alta(carpeta, tmp_path):
    with open(os.path.join(carpeta, "README.md"), "w", encoding="utf-8") as f:
        f.write("# Mi paquete\n\nTexto largo.\n")
    res = AL.prepare_alta(carpeta, str(tmp_path / "salida"))
    assert res.folder == "ana@mi-paquete" and res.archivos == ["meta.json", "descripcion.md", "portada.png"] and not res.avisos
    assert res.path == str(tmp_path / "salida" / "ana@mi-paquete")
    meta = _json(os.path.join(res.path, "meta.json"))
    assert (meta["id"], meta["autor"], meta["github"], meta["licencia"], meta["origen"]) == ("mi-paquete", "ana", "ana/mi-paquete", "CC-BY-4.0", "propia")
    assert open(os.path.join(res.path, "descripcion.md"), encoding="utf-8").read() == "# Mi paquete\n\nTexto largo.\n"
    assert open(os.path.join(res.path, "portada.png"), "rb").read() == open(os.path.join(carpeta, "previews", "portada.png"), "rb").read()
    js = pytest.importorskip("jsonschema")
    js.Draft202012Validator(IX.schema("meta")).validate(meta)


def test_salida_por_defecto_dentro_de_dist_y_no_entra_al_zip(carpeta):
    res = AL.prepare_alta(carpeta)
    assert res.path == os.path.join(os.path.abspath(carpeta), "dist", "alta", "ana@mi-paquete")
    assert os.path.isfile(os.path.join(res.path, "meta.json"))


def test_seguimiento_fijo_y_autor_del_indice(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"), autor="otro", seguimiento="fijo", release_fijo="v1.0.0")
    assert res.folder == "otro@mi-paquete"
    meta = _json(os.path.join(res.path, "meta.json"))
    assert (meta["seguimiento"], meta["release_fijo"]) == ("fijo", "v1.0.0")
    with pytest.raises(AL.AltaError, match="release_fijo"):
        AL.prepare_alta(carpeta, str(tmp_path / "t"), seguimiento="fijo")


def test_sin_github_pide_el_repo(carpeta, tmp_path):
    path = os.path.join(carpeta, "paquete.json")
    data = _json(path)
    data.pop("github")
    data["autores"] = [{"nombre": "Ana"}]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    with pytest.raises(AL.AltaError, match="github"):
        AL.prepare_alta(carpeta, str(tmp_path / "s"))


def test_no_pisa_una_carpeta_con_contenido_y_sobrescribe_solo_lo_suyo(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"))
    with open(os.path.join(res.path, "notas.txt"), "w") as f:
        f.write("mío")
    with pytest.raises(AL.AltaError, match="--sobrescribir"):
        AL.prepare_alta(carpeta, str(tmp_path / "s"))
    os.remove(os.path.join(carpeta, "previews", "portada.png"))
    res2 = AL.prepare_alta(carpeta, str(tmp_path / "s"), overwrite=True, validar=False)
    assert res2.archivos == ["meta.json", "descripcion.md"] and any("portada" in w for w in res2.avisos)
    assert os.path.isfile(os.path.join(res.path, "notas.txt")) and not os.path.exists(os.path.join(res.path, "portada.png"))


def test_la_portada_tiene_tope_de_2_mb(carpeta, tmp_path):
    with open(os.path.join(carpeta, "previews", "portada.png"), "ab") as f:
        f.write(b"\0" * (AL.COVER_MAX_BYTES + 1))
    with pytest.raises(AL.AltaError, match="tope es 2 MB"):
        AL.prepare_alta(carpeta, str(tmp_path / "s"), validar=False)
    assert not os.path.exists(tmp_path / "s")


def test_un_paquete_que_no_pasa_estricto_no_genera_alta(carpeta, tmp_path):
    os.remove(os.path.join(carpeta, "previews", "portada.png"))      # sin portada: estricto falla
    with pytest.raises(AL.AltaError, match="validación estricta"):
        AL.prepare_alta(carpeta, str(tmp_path / "s"))
    assert not os.path.exists(tmp_path / "s")


def test_sin_descripcion_usa_nombre_y_descripcion_del_manifiesto(carpeta, tmp_path):
    os.remove(os.path.join(carpeta, "README.md"))            # estricto lo exige: el índice lo rechazaría; acá solo se prueba el texto de respaldo
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"), validar=False)
    assert open(os.path.join(res.path, "descripcion.md"), encoding="utf-8").read().endswith("Un brazo de prueba.\n")


# ---------------------------------------------------------------------------------------------------- Pull Request

class FakeGh:
    """Registra las llamadas y hace lo que haría `gh repo fork --clone` (una copia del índice con su `.git`)."""

    def __init__(self, fail_on=None, login=""):
        self.calls, self.fail_on, self.login = [], fail_on, login

    def __call__(self, cmd, cwd=None, **kw):
        self.calls.append((cmd, cwd))
        if self.fail_on and cmd[:3] == self.fail_on:
            raise subprocess.CalledProcessError(1, cmd, "", "HTTP 404: no existe\nfalló")
        out = ""
        if cmd[:3] == ["gh", "api", "user"]:
            out = self.login + "\n" if self.login else ""
        elif cmd[:3] in (["gh", "repo", "fork"], ["gh", "repo", "clone"]):
            os.makedirs(os.path.join(cwd, cmd[3].split("/")[1], "paquetes"))
        elif cmd[:2] == ["gh", "pr"]:
            out = "Creating pull request…\nhttps://github.com/idx/indice/pull/7\n"
        return subprocess.CompletedProcess(cmd, 0, out, "")


def test_abre_el_pr_con_gh(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"))
    gh = FakeGh()
    url = AL.open_pr(res, "idx/indice", run=gh, which=lambda n: "/usr/bin/gh")
    assert url == "https://github.com/idx/indice/pull/7"
    cmds = [c for c, _ in gh.calls]
    assert cmds[0][:3] == ["gh", "api", "user"] and cmds[1] == ["gh", "repo", "fork", "idx/indice", "--clone", "--default-branch-only"]
    assert ["git", "checkout", "-b", "alta/ana-mi-paquete-0.1.0"] in cmds and ["git", "push", "-u", "origin", "alta/ana-mi-paquete-0.1.0"] in cmds
    pr = cmds[-1]
    assert pr[:4] == ["gh", "pr", "create", "--repo"] and pr[4] == "idx/indice" and "Alta: ana@mi-paquete 0.1.0" in pr


def test_indice_propio_no_se_bifurca(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"))
    gh = FakeGh(login="IDX")                                                  # mismo usuario que el dueño del índice (sin distinguir mayúsculas)
    url = AL.open_pr(res, "idx/indice", run=gh, which=lambda n: "/usr/bin/gh")
    assert url == "https://github.com/idx/indice/pull/7"
    cmds = [c for c, _ in gh.calls]
    assert ["gh", "repo", "clone", "idx/indice"] in cmds and not any(c[:3] == ["gh", "repo", "fork"] for c in cmds)
    assert ["git", "push", "-u", "origin", "alta/ana-mi-paquete-0.1.0"] in cmds
    pr = cmds[-1]
    assert pr[:4] == ["gh", "pr", "create", "--repo"] and pr[4:7] == ["idx/indice", "--head", "alta/ana-mi-paquete-0.1.0"]


def test_indice_ajeno_o_login_desconocido_se_bifurca(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"))
    for login in ("otra-persona", ""):
        gh = FakeGh(login=login)
        AL.open_pr(res, "idx/indice", run=gh, which=lambda n: "gh")
        cmds = [c for c, _ in gh.calls]
        assert cmds[1][:3] == ["gh", "repo", "fork"] and "--head" not in cmds[-1]


def test_pr_sin_gh_o_con_fallo_de_gh(carpeta, tmp_path):
    res = AL.prepare_alta(carpeta, str(tmp_path / "s"))
    with pytest.raises(AL.AltaError, match="no está instalado"):
        AL.open_pr(res, "idx/indice", run=FakeGh(), which=lambda n: None)
    with pytest.raises(AL.AltaError, match="HTTP 404"):
        AL.open_pr(res, "idx/indice", run=FakeGh(fail_on=["gh", "repo", "fork"]), which=lambda n: "gh")
    with pytest.raises(AL.AltaError, match="owner/repo"):
        AL.open_pr(res, "no es un repo", run=FakeGh(), which=lambda n: "gh")


# ---------------------------------------------------------------------------------------------------- CLI

def test_cli_enviar(carpeta, tmp_path, capsys):
    assert main(["catalogo", "paquete", "enviar", carpeta, "-o", str(tmp_path / "s")]) == 0
    out = capsys.readouterr().out
    assert "ana@mi-paquete" in out and "copiá esa carpeta a paquetes/" in out
    assert os.path.isfile(tmp_path / "s" / "ana@mi-paquete" / "meta.json")
    assert main(["catalogo", "paquete", "enviar", carpeta, "-o", str(tmp_path / "s")]) == 2          # ya existe
    assert "--sobrescribir" in capsys.readouterr().err
    assert main(["catalogo", "paquete", "enviar", carpeta, "-o", str(tmp_path / "s"), "--sobrescribir", "--indice", "mal repo"]) == 2


def test_cli_enviar_con_indice_pide_confirmacion(carpeta, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(AL, "gh_available", lambda *a, **k: True)
    opened = []
    monkeypatch.setattr(AL, "open_pr", lambda res, repo, **k: opened.append((res.folder, repo)) or "https://x/pull/1")
    args = ["catalogo", "paquete", "enviar", carpeta, "-o", str(tmp_path / "s"), "--indice", "idx/indice"]
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    assert main(args) == 0 and opened == [] and "No se abrió nada" in capsys.readouterr().out
    assert main([*args, "--si", "--sobrescribir"]) == 0
    assert opened == [("ana@mi-paquete", "idx/indice")] and "https://x/pull/1" in capsys.readouterr().out


def test_cli_enviar_sin_gh_deja_la_carpeta_lista(carpeta, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(AL, "gh_available", lambda *a, **k: False)
    assert main(["catalogo", "paquete", "enviar", carpeta, "-o", str(tmp_path / "s"), "--indice", "idx/indice"]) == 0
    assert "`gh` no está instalado" in capsys.readouterr().out
