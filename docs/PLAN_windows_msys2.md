# Plan: Action Figure Maker nativo para Windows (MSYS2), sin configuración para el usuario

- **Fecha:** 2026-12-03
- **Base revisada:** `main`, commit `d99b637`
- **Estado:** propuesta. **No se compiló ni se probó nada en Windows.** Lo comprobado se indica en cada sección.

## 0. Resumen

El usuario descarga `ActionFigureMaker-Setup-x86_64.exe`, lo instala sin permisos de administrador y abre la app desde el menú Inicio. No instala WSL, MSYS2, Python ni GTK.

La cadena es: **MSYS2 UCRT64 (solo en GitHub Actions) → PyInstaller en modo carpeta → Inno Setup → Release de GitHub**.

Es viable en cuanto a dependencias: casi todas tienen paquete en MSYS2. Los riesgos principales son dos:

1. Compilar `fast-simplification`, que no tiene paquete y **cambia la geometría** si falta.
2. El visor OpenGL de GTK4 en Windows.

La Fase 0 resuelve el primero y da una primera señal del segundo. Si falla, está el plan B (§8).

## 1. Objetivo y alcance

**Criterios de éxito de la v1**
- Se instala y se abre en un Windows 10 22H2 x64 limpio, sin ningún paso manual aparte del instalador.
- Cargar STL, marcar planos, ajustar siluetas, generar y exportar dan resultados equivalentes a Linux (pruebas doradas dentro de tolerancia).
- Funciona sin conexión, salvo los catálogos en línea.
- Funciona con rutas que tengan espacios, acentos y eñes (`C:\Users\José Núñez\...`).
- Un catálogo creado en Linux se abre en Windows y viceversa.
- Desinstalar no borra los proyectos ni los catálogos del usuario.

**Fuera de alcance en la v1:** Windows ARM64, firma digital, actualización automática, Microsoft Store, incluir `git` y `gh` para publicar paquetes, plugins instalados con `pip`.

## 2. Dependencias

Verificado contra las recetas de [msys2/MINGW-packages](https://github.com/msys2/MINGW-packages) (commit `2e790b1`, 2026-12-03) y PyPI. Nombres con el prefijo `mingw-w64-ucrt-x86_64-`.

| Dependencia | Origen | Versión | Nota |
|---|---|---|---|
| Python | `python` | 3.14.x | |
| GTK4 | `gtk4` | 4.24.2 | |
| PyGObject / pycairo | `python-gobject` / `python-cairo` | 3.58.1 / 1.29.2 | |
| Íconos | `adwaita-icon-theme` | 51.0 | |
| numpy, scipy, pillow | `python-numpy`, `python-scipy`, `python-pillow` | 2.5.5 / 1.18.1 / 13.0.0 | |
| trimesh, shapely, networkx, scikit-image | `python-<nombre>` | 5.2.2 / 2.2.0 / 3.7 / 0.26.0 | |
| moderngl, glcontext | `python-moderngl`, `python-glcontext` | 5.13.0 / 3.2.0 | |
| **manifold3d** | `manifold` + `tbb` | 3.4.1 | La receta compila con `-DMANIFOLD_PYBIND=ON`, así que trae el módulo de Python. `tbb` conviene pedirlo explícito: figura solo como dependencia de compilación |
| mapbox_earcut | `mapbox-earcut` | 1.0.3 | PyPI va por 2.1.0 |
| python-i18n | PyPI | 0.3.9 | Python puro; lee las traducciones en UTF-8 |
| **fast-simplification** | **compilar desde PyPI** | 0.2.0 | Sin paquete y sin ruedas MinGW. Obligatoria |
| **pymeshfix** | **compilar desde PyPI** | 0.18.1 | Sin paquete y sin ruedas MinGW. Declara Python `<3.15` |
| PyInstaller | `pyinstaller` | 6.22.3 | |

**Consecuencia para `pip`:** instalar la app y lo compilado con `--no-deps`. Si no, `pip` puede intentar bajar o compilar otra vez lo que ya instaló `pacman`.

### 2.1 Prueba hecha en Linux con las versiones de MSYS2

`tests/test_golden.py` (figura `muneco`), Python 3.13, en una copia del repo:

| Combinación | Resultado |
|---|---|
| manifold3d 3.4.1 + mapbox_earcut 1.0.3 | pasa |
| manifold3d 3.4.1 + mapbox_earcut 2.1.0 | pasa |
| sin `pymeshfix` (con 3.4.1 / 1.0.3) | pasa |
| **sin `fast_simplification`** | **falla: holgura «cabeza» 0,4705 → 0,4772** |

- `fast-simplification` es **obligatoria** para tener paridad, aunque el código la importe de forma opcional.
- `pymeshfix` es el reparador de mallas rotas. Esta figura no lo ejercita: que pase sin él no prueba que sea prescindible. Si no compila, la v1 puede salir sin él solo con un aviso claro.
- Las otras 6 pruebas del archivo se saltearon. La suite completa no se corrió.
- `fast-simplification` 0.2.0 y `pymeshfix` 0.18.1 se construyen desde su código fuente en Linux. Eso no dice nada sobre MinGW, que se prueba en la Fase 0.

## 3. Hallazgos en el código

Revisión estática; ninguno se reprodujo en Windows.

| # | Dónde | Problema | Cambio propuesto | Prioridad |
|---|---|---|---|---|
| H1 | `gui/render.py:515` | `create_standalone_context(backend="egl")` fijo: las vistas previas fuera de pantalla probablemente fallen | Pasar `backend="egl"` solo fuera de `win32`. Probar que el contexto fuera de pantalla no rompa el del visor principal | Alta |
| H2 | `gui/window.py:259` y `:1042` | El visor pide GL 3.3 (`#version 330`) y usa `moderngl.create_context()`. Si GTK entrega EGL/GLES, es esperable que falle | Forzar OpenGL de escritorio por WGL: `GDK_DISABLE=egl,gles-api` al arrancar y `set_allowed_apis(Gdk.GLAPI.GL)` | Alta |
| H3 | 31 llamadas en 11 archivos (12 en `catalog.py`) | Texto sin `encoding=`: en Windows se usa la página de códigos local. Los catálogos con acentos dejarían de ser intercambiables con Linux | Agregar `encoding="utf-8"` y una prueba que corra con `-X warn_default_encoding` | Alta |
| H4 | Escrituras de JSON en modo texto | Windows escribe `CRLF`; los archivos difieren byte a byte entre sistemas | `newline="\n"` en fichas, líneas, proyectos y manifiestos | Media |
| H5 | No hay `.gitattributes` | El checkout en Windows puede convertir finales de línea y alterar archivos con huella (SHA-256) o referencias doradas | Agregar `* text=auto eol=lf` y `*.stl binary` | Alta (antes de la Fase 0) |
| H6 | `papelera.py` | Implementa la papelera de freedesktop. En Windows movería todo a una carpeta que el Explorador no muestra como papelera | Rama `win32` con la Papelera de reciclaje (`SHFileOperationW` por `ctypes`, con `FOF_ALLOWUNDO`). Si falla, no borrar | Alta |
| H7 | `catalog.py`, `profile.py`, `remoto.py`, `gui/settings.py`, `gui/thumbnails.py`, `joint_types/plugins.py` | Rutas estilo Linux (`~/.config`, `~/.local/share`, `~/.cache`) | Todas respetan `XDG_*`: definirlas al arrancar apuntando a `%LOCALAPPDATA%\ActionFigureMaker\` | Media |
| H8 | `gui/controller.py:4630` | La guarda contra borrar la raíz compara con `os.sep`, que no cubre `C:\` | Rechazar si `os.path.dirname(real) == real` | Media |
| H9 | `alta.py`, `gui/publish.py` | Publicar depende de `git` y `gh`; la salida se decodifica con la codificación local | `encoding="utf-8"` y `CREATE_NO_WINDOW`. Sin esas herramientas, mostrar el camino manual | Baja |
| H10 | `remoto.py` (HTTPS con `urllib`) | El paquete congelado puede no encontrar certificados | Incluir `ca-certificates`, definir `SSL_CERT_FILE` y probar descargas en un equipo limpio | Media |
| H11 | `joint_types/plugins.py` | Los plugins por *entry point* no se pueden instalar sin `pip` | Soportar solo la carpeta de plugins; incluir completos `afm.joint_types` y la biblioteca estándar que puedan usar. Documentarlo | Baja |
| H12 | Python de MSYS2 | Usa `/` como separador si existe la variable `MSYSTEM`, y `\` si no (parche `0030-mingw-prefer-unix-sep...`). El CI no se comporta igual que la app instalada | Correr las pruebas también con `env -u MSYSTEM` | Alta |

**A favor:** no encontré imports exclusivos de POSIX (`fcntl`, `pwd`, `termios`) ni uso de `multiprocessing`; la app ya arranca con `Gio.ApplicationFlags.NON_UNIQUE`; los identificadores de piezas son en minúsculas, así que no chocan por el sistema de archivos insensible a mayúsculas.

## 4. Diseño del empaquetado

### 4.1 Archivos nuevos

```
.gitattributes
packaging/windows/
  afm_gui.py              # entrada de la interfaz
  afm_cli.py              # entrada de la línea de comandos
  arranque.py             # runtime hook de PyInstaller
  afm.spec
  instalador.iss          # Inno Setup
  afm.ico
  LICENCIAS/              # textos de terceros (se completa en el CI)
.github/workflows/windows-factibilidad.yml
.github/workflows/windows-release.yml
```

### 4.2 Arranque (`arranque.py`, borrador)

```python
import os
import sys

if sys.platform == "win32":
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ActionFigureMaker")
    for var, sub in (("XDG_DATA_HOME", "datos"), ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache")):
        os.environ.setdefault(var, os.path.join(base, sub))
    os.environ.setdefault("GDK_DISABLE", "egl,gles-api")          # H2: a validar en la Fase 2
    ca = os.path.join(getattr(sys, "_MEIPASS", ""), "certs", "ca-bundle.crt")
    if os.path.isfile(ca):
        os.environ.setdefault("SSL_CERT_FILE", ca)
    if sys.stdout is None or sys.stderr is None:                  # ejecutable sin consola
        os.makedirs(base, exist_ok=True)
        log = open(os.path.join(base, "afm.log"), "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
```

El modo UTF-8 no se puede activar desde acá porque ya es tarde. Por eso H3 se corrige en el código, y además conviene activarlo en las opciones del intérprete dentro del `.spec`.

### 4.3 PyInstaller (`afm.spec`)

- Modo **carpeta** (`onedir`): arranca más rápido que un único archivo y es más fácil de diagnosticar.
- Dos ejecutables sobre la misma carpeta: `ActionFigureMaker.exe` (sin consola) y `afm.exe` (consola).
- Datos: `afm/locales/*.json`, `afm/schemas/*.json`, certificados, licencias.
- GTK: fijar la versión 4.0 en la configuración de los *hooks* de `gi`; comprobar que viajen *typelibs*, esquemas GSettings compilados, cargadores de imágenes e íconos Adwaita.
- Imports que quizá haya que declarar: `manifold3d` (instalado por CMake, probablemente sin metadatos de `pip`), `mapbox_earcut`, `fast_simplification`, `pymeshfix`, `moderngl`, el contexto WGL de `glcontext`, submódulos de `scipy` y `skimage`.

### 4.4 Instalador (Inno Setup)

- Instalación por usuario: `PrivilegesRequired=lowest`, destino `{localappdata}\Programs\ActionFigureMaker`.
- Acceso en el menú Inicio; el de escritorio, opcional.
- Opcional: asociar `.proyecto` con la app.
- El desinstalador borra el programa y la caché; **no** borra catálogos, proyectos ni configuración.
- Además, publicar un `.zip` portable.
- Inno Setup no está en MSYS2: el workflow lo instala aparte. Alternativa dentro de MSYS2: NSIS 3.13.

## 5. Fases

Tamaño relativo: S (chica), M (media), L (grande). No son estimaciones de calendario.

### Fase 0: factibilidad (S). Puerta de decisión

- [ ] Rama `windows_msys2` con `.gitattributes` (H5).
- [ ] Subir el workflow de abajo y correrlo.
- [ ] Anotar en `PROGRESS.md` qué compiló, qué falló y los registros.

```yaml
name: windows-factibilidad
on:
  workflow_dispatch: {}
  push: { branches: [windows_msys2] }
jobs:
  msys2:
    runs-on: windows-2022
    defaults:
      run: { shell: "msys2 {0}" }
    steps:
      - name: Sin conversión de finales de línea
        shell: pwsh
        run: git config --global core.autocrlf false
      - uses: actions/checkout@v4
      - uses: msys2/setup-msys2@v2
        with:
          msystem: UCRT64
          update: true
          install: >-
            mingw-w64-ucrt-x86_64-python
            mingw-w64-ucrt-x86_64-python-pip
            mingw-w64-ucrt-x86_64-python-setuptools
            mingw-w64-ucrt-x86_64-python-wheel
            mingw-w64-ucrt-x86_64-gtk4
            mingw-w64-ucrt-x86_64-adwaita-icon-theme
            mingw-w64-ucrt-x86_64-python-gobject
            mingw-w64-ucrt-x86_64-python-cairo
            mingw-w64-ucrt-x86_64-python-numpy
            mingw-w64-ucrt-x86_64-python-scipy
            mingw-w64-ucrt-x86_64-python-pillow
            mingw-w64-ucrt-x86_64-python-trimesh
            mingw-w64-ucrt-x86_64-python-shapely
            mingw-w64-ucrt-x86_64-python-networkx
            mingw-w64-ucrt-x86_64-python-scikit-image
            mingw-w64-ucrt-x86_64-python-moderngl
            mingw-w64-ucrt-x86_64-python-glcontext
            mingw-w64-ucrt-x86_64-manifold
            mingw-w64-ucrt-x86_64-tbb
            mingw-w64-ucrt-x86_64-mapbox-earcut
            mingw-w64-ucrt-x86_64-gcc
            mingw-w64-ucrt-x86_64-cmake
            mingw-w64-ucrt-x86_64-ninja
            mingw-w64-ucrt-x86_64-nanobind
            mingw-w64-ucrt-x86_64-python-build
            mingw-w64-ucrt-x86_64-python-scikit-build-core
            mingw-w64-ucrt-x86_64-python-setuptools-scm
            mingw-w64-ucrt-x86_64-python-pytest
      - name: Entorno virtual sobre los paquetes de pacman
        run: python -m venv --system-site-packages .venv
      - name: Compilar fast-simplification (obligatoria)
        env:
          CXXFLAGS: "-include cstdio"
        run: |
          source .venv/bin/activate
          python -m pip install --no-deps --no-build-isolation fast-simplification==0.2.0
      - name: Compilar pymeshfix
        id: meshfix
        continue-on-error: true
        run: |
          source .venv/bin/activate
          python -m pip install --no-deps --no-build-isolation pymeshfix==0.18.1
      - name: Instalar python-i18n y la app
        run: |
          source .venv/bin/activate
          python -m pip install --no-deps python-i18n==0.3.9
          python -m pip install --no-deps --no-build-isolation .
      - name: Importar todo
        run: |
          source .venv/bin/activate
          python -c "import gi; gi.require_version('Gtk','4.0'); from gi.repository import Gtk; import cairo, numpy, scipy, PIL, trimesh, shapely, networkx, skimage, moderngl, manifold3d, mapbox_earcut, fast_simplification, i18n, afm; print('OK')"
      - name: Pruebas doradas
        env: { PYTHONUTF8: "1" }
        run: |
          source .venv/bin/activate
          python -m pytest -q tests/test_golden.py
          env -u MSYSTEM python -m pytest -q tests/test_golden.py
```

`CXXFLAGS="-include cstdio"` viene del arreglo que ya usa `fastsimp-wheel.yml` para otra plataforma; puede no hacer falta acá.

**Salida:** todo importa y las pruebas doradas pasan en los dos modos. Si `fast-simplification` no compila después de un intento razonable de parches, pasar al plan B.

### Fase 1: motor en Windows (M)

- [ ] H3 y H4: codificación y finales de línea.
- [ ] H6, H7, H8: papelera, rutas, guarda de borrado.
- [ ] Correr la suite completa del motor en el CI y clasificar fallas (prueba que asume Linux, o error real).
- [ ] Prueba cruzada: catálogo creado en Linux, verificado en Windows, y al revés.

**Salida:** suite del motor en verde; los salteos tienen motivo escrito. Linux sigue pasando.

### Fase 2: interfaz y OpenGL (M a L)

- [ ] H1 y H2.
- [ ] Abrir la ventana en una PC o máquina virtual con Windows 10 y revisar: visor, selección con clic, editor de siluetas, vistas previas del catálogo, retoque de color, diálogos de archivos, escalado al 125 % y 150 %.
- [ ] Probar con GPU Intel y, si se puede, AMD o NVIDIA.
- [ ] Equipos sin OpenGL 3.3 (máquina virtual, escritorio remoto): decidir entre un mensaje claro o un modo de compatibilidad con Mesa (`mingw-w64-ucrt-x86_64-mesa`, que compila `llvmpipe` y `d3d12`).

**Salida:** flujo completo STL → exportación en una PC real.

El runner de GitHub no sirve como prueba del visor: hace falta una máquina con Windows. Hay un [reporte en GTK](https://discourse.gnome.org/t/gtk-win32-egl-backend-never-sets-the-egl-native-window-gl-renderer-presents-nothing-regression-since-4-20/39590) (4.24.1) de que el camino EGL en Windows no muestra nada; es otra razón para validar H2.

### Fase 3: congelado con PyInstaller (M)

- [ ] `arranque.py`, `afm.spec`, entradas e ícono.
- [ ] En el CI, ejecutar `afm.exe --help` y una generación de la figura de prueba **sin** `/ucrt64/bin` en el `PATH`.
- [ ] Revisar que no queden dependencias de DLL externas.
- [ ] Medir el tamaño de la carpeta y del instalador, y el tiempo de arranque.

**Salida:** la carpeta copiada a un Windows limpio funciona.

### Fase 4: instalador y publicación (S)

- [ ] `instalador.iss`.
- [ ] `windows-release.yml`, disparado con las mismas etiquetas `v*`, que adjunte `.exe`, `.zip` y `SHA256SUMS` al Release. Separado de `flatpak-release.yml` para que una falla de Windows no frene el Flatpak; resolver quién crea el Release para evitar carreras.
- [ ] Guardar la lista de versiones de paquetes (`pacman -Q`) de cada build. MSYS2 es de actualización continua: sin ese registro no se puede reconstruir ni diagnosticar.
- [ ] README: sección Windows, incluido el aviso de SmartScreen.

### Fase 5: aceptación (S). Ver §6.

## 6. Pruebas de aceptación (Windows 10 limpio)

- [ ] Instalar con un usuario sin permisos de administrador.
- [ ] Abrir desde el menú Inicio, sin ventana de consola.
- [ ] Usuario de Windows con acentos y espacios.
- [ ] Cargar un STL desde `Documentos` y desde otra unidad.
- [ ] Marcar planos, editar una silueta, generar, exportar, y abrir el resultado en el laminador.
- [ ] Guardar el proyecto, cerrar, reabrir.
- [ ] Cambiar entre español, inglés y portugués.
- [ ] Instalar un catálogo en línea (HTTPS) y armar una figura.
- [ ] Eliminar un catálogo y recuperarlo desde la Papelera de reciclaje.
- [ ] Cortar la red y repetir el flujo local.
- [ ] Actualizar sobre una versión anterior y desinstalar: los datos del usuario siguen.

## 7. Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| `fast-simplification` no compila con MinGW | Sin paridad de geometría | Fase 0; parches propios; plan B |
| `pymeshfix` no compila, o MSYS2 pasa a Python 3.15 | Sin reparador de mallas rotas | Aviso en la v1; plan B |
| El visor 3D falla en ciertos equipos | La app no sirve ahí | H2; modo Mesa; mensaje claro |
| MSYS2 actualiza paquetes y rompe el build | Releases frenados | Registrar versiones, guardar los paquetes usados, probar el build periódicamente |
| Resultados distintos entre Windows y Linux | Catálogos incompatibles | Pruebas doradas y prueba cruzada |
| SmartScreen o antivirus marcan el ejecutable | El usuario desconfía o no puede instalar | Documentar, publicar SHA-256, evaluar firma |
| Faltan DLL o datos de GTK en el paquete | No arranca en equipos limpios | Fase 3 sin MSYS2 en el `PATH`; prueba en máquina limpia |

## 8. Alternativas

**Plan B: CPython oficial + ruedas de PyPI + GTK de [gvsbuild](https://github.com/wingtk/Gvsbuild).**
- A favor: `manifold3d`, `fast-simplification`, `pymeshfix` y `mapbox_earcut` publican ruedas `win_amd64` en PyPI (consultado hoy), así que no habría que compilarlas. Falta confirmar que cubran la versión de Python elegida.
- A favor: gvsbuild entrega GTK4 con ruedas de PyGObject y pycairo.
- En contra: gvsbuild avisa que sus binarios se entregan «tal cual» y recomienda compilar los propios para distribuir.
- Los cambios de §3 (salvo H12) y las fases 1 a 5 y las pruebas de §6 valen igual.

**Recomendación:** seguir con MSYS2, como se pidió, pero ponerle un límite a la Fase 0. Si compilar se complica, cambiar al plan B antes de invertir en parches.

**Plan C: la versión web (`web/`, Pyodide).** No requiere instalar nada, pero no equivale a la app de escritorio y habría que revisar su estado de publicación y qué funciones le faltan.

## 9. Licencias

El proyecto es GPL-3.0-or-later. Al distribuir binarios hay que:
- incluir los textos de licencia de todo lo empaquetado (GTK y compañía, Python, bibliotecas científicas);
- indicar dónde está el código fuente correspondiente a cada build;
- completar `THIRD_PARTY.md`: `mapbox_earcut`, `fast-simplification` y `pymeshfix` figuran sin verificar. En el código fuente de `pymeshfix` 0.18.1, el archivo `LICENSE` es GPL v3 y el clasificador de `pyproject.toml` dice Affero GPL v3: **aclararlo antes de distribuir**.

Esto no es asesoramiento legal.

## 10. Decisiones pendientes

| Decisión | Valor por defecto propuesto |
|---|---|
| ¿Windows 11 también es objetivo? | Sí, probar ambos; el mínimo es Windows 10 22H2 x64 |
| ¿Inno Setup o NSIS? | Inno Setup |
| ¿La v1 puede salir sin `pymeshfix`? | Sí, con aviso |
| ¿Incluir `afm.exe` (línea de comandos)? | Sí |
| ¿Firmar el instalador? | No en la v1 |
| ¿Quién prueba en hardware real? | A definir; sin esa persona la Fase 2 no se puede cerrar |
