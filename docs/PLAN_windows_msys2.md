# Plan: Action Figure Maker nativo para Windows (MSYS2), sin configuración para el usuario

- **Fecha:** 2026-12-03
- **Base revisada:** `main`, commit `d99b637`
- **Estado:** Fase 0 superada; Fase 1 sin fallas propias de Windows en las pruebas que corren; **Fase 3 adelantada: hay un `.zip` portable de prueba** (2026-12-05, rama `windows_msys2`). **Falta probarlo en una PC con Windows 10** (Fase 2). No está publicado.

## 0. Resumen

El usuario descarga `ActionFigureMaker-Setup-x86_64.exe`, lo instala sin permisos de administrador y abre la app desde el menú Inicio. No instala WSL, MSYS2, Python ni GTK.

La cadena es: **MSYS2 UCRT64 (solo en GitHub Actions) → PyInstaller en modo carpeta → Inno Setup → Release de GitHub**.

Es viable en cuanto a dependencias: casi todas tienen paquete en MSYS2. Hay que compilar tres: `fast-simplification` y `pymeshfix` (sin paquete) y `manifold3d` (el paquete de MSYS2 **cambia la geometría**, ver §2.2). Las tres compilan.

Quedan abiertos:

1. El visor OpenGL de GTK4 en Windows, que necesita una máquina real.
2. Diferencias chicas de geometría entre Windows y Linux (holguras de piernas, hasta 0,012 mm): aparecen en cualquier Windows, no las causa MSYS2. **Aceptadas** el 2026-12-03; los catálogos se intercambian bien (§5, Fase 1).
3. La suite completa tiene fallas que no son de Windows (§5, Fase 1).

El plan B (§8) queda de reserva.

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
| **manifold3d** | **compilar desde PyPI** | 3.5.5 | El paquete `manifold` de MSYS2 es 3.4.1 y cambia resultados (§2.2). Lo compila `packaging/windows/compilar_manifold.sh` con `tbb`, `clipper2` y `nanobind` de `pacman`. `tbb` hay que pedirlo explícito: también hace falta al ejecutar |
| mapbox_earcut | `mapbox-earcut` | 1.0.3 | PyPI va por 2.1.0 |
| python-i18n | PyPI | 0.3.9 | Python puro; lee las traducciones en UTF-8 |
| **fast-simplification** | **compilar desde PyPI** | 0.2.0 | Sin paquete y sin ruedas MinGW. Obligatoria |
| **pymeshfix** | **compilar desde PyPI, con parche** | 0.18.1 | Sin paquete y sin ruedas MinGW. GCC rechaza 3 conversiones de puntero a `long int` en `src/io.cpp`: las corrige `packaging/windows/compilar_pymeshfix.sh`. Declara Python `<3.15` |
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
- Las otras 6 pruebas del archivo se saltearon.
- `fast-simplification` 0.2.0 y `pymeshfix` 0.18.1 se construyen desde su código fuente en Linux. El resultado con MinGW está en §5, Fase 0.
- **Esta prueba se quedó corta:** que el muñeco pase con 3.4.1 no alcanzaba para dar por buena esa versión (§2.2).

### 2.2 Versión de `manifold3d`

Comparación en Linux (2026-12-03) con 15 pruebas sensibles a la versión: las 12 de `packaging/windows/pruebas_paridad.txt`, las dos de Belgrano y una de cabeza y cuello.

| manifold3d | mapbox_earcut | Resultado |
|---|---|---|
| 3.2.1 y 3.3.2 | 1.0.3 | pasan 3; fallan 7 y hay 5 errores |
| 3.4.1 | 1.0.3 o 2.1.0 | pasan 2; fallan 13 |
| 3.5.0 a 3.5.4 | 1.0.3 | pasan 12; fallan 3 |
| 3.5.5 | 1.0.3 o 2.1.0 | pasan 12; fallan 3 |

- **Se fija 3.5.5** en Windows: pasa las 12 de paridad en Linux y es la misma versión que usa la versión web (`pages.yml`).
- Las 3 que fallan con 3.5.x son `test_belgrano_end_to_end`, la dorada de `belgrano` y `test_head_neck_ref[-24.0]`, con los mismos valores en Linux y en Windows. La figura Belgrano **no valida**: `brazo_der: holgura mínima 0.448 mm < 0.500 mm`.
- Ninguna versión probada pasa las 15: la dorada de `belgrano` falla con todas. No se averiguó con qué entorno se capturó.
- **No es un problema de Windows.** `pyproject.toml` pide `manifold3d>=3.0` sin tope y el Flatpak instala desde PyPI: es de esperar que un build nuevo tome 3.5.5. No se comprobó construyendo el Flatpak.

## 3. Hallazgos en el código

Revisión estática, completada con la suite completa en Windows. ✅ = corregido en la rama `windows_msys2`; la columna «Cambio» dice lo que se propuso.

| # | Dónde | Problema | Cambio propuesto | Prioridad |
|---|---|---|---|---|
| H1 ✅ | `gui/render.py:515` | `create_standalone_context(backend="egl")` fijo: las vistas previas fuera de pantalla probablemente fallen | Pasar `backend="egl"` solo fuera de `win32`. Probar que el contexto fuera de pantalla no rompa el del visor principal | Alta |
| H2 (hecho, falta probar en una PC) | `gui/window.py:259` y `:1042` | El visor pide GL 3.3 (`#version 330`) y usa `moderngl.create_context()`. Si GTK entrega EGL/GLES, es esperable que falle | Forzar OpenGL de escritorio por WGL: `GDK_DISABLE=egl,gles-api` al arrancar y `set_allowed_apis(Gdk.GLAPI.GL)` | Alta |
| H3 ✅ | 31 llamadas en 11 archivos (12 en `catalog.py`) | Texto sin `encoding=`: en Windows se usa la página de códigos local. Los catálogos con acentos dejarían de ser intercambiables con Linux | Agregar `encoding="utf-8"` y una prueba que corra con `-X warn_default_encoding` | Alta |
| H4 ✅ | Escrituras de JSON en modo texto | Windows escribe `CRLF`; los archivos difieren byte a byte entre sistemas | `newline="\n"` en fichas, líneas, proyectos y manifiestos | Media |
| H5 ✅ | No había `.gitattributes` (agregado) | El checkout en Windows puede convertir finales de línea y alterar archivos con huella (SHA-256) o referencias doradas | Agregar `* text=auto eol=lf` y `*.stl binary` | Alta (antes de la Fase 0) |
| H6 ✅ | `papelera.py` | Implementa la papelera de freedesktop. En Windows movería todo a una carpeta que el Explorador no muestra como papelera | Rama `win32` con la Papelera de reciclaje (`SHFileOperationW` por `ctypes`, con `FOF_ALLOWUNDO`). Si falla, no borrar | Alta |
| H7 ✅ | `catalog.py`, `profile.py`, `remoto.py`, `gui/settings.py`, `gui/thumbnails.py`, `joint_types/plugins.py` | Rutas estilo Linux (`~/.config`, `~/.local/share`, `~/.cache`) | Todas respetan `XDG_*`: definirlas al arrancar apuntando a `%LOCALAPPDATA%\ActionFigureMaker\`. Hecho en `packaging/windows/arranque.py`; falta engancharlo en el `.spec` (Fase 3) | Media |
| H8 ✅ | `gui/controller.py:4630` | La guarda contra borrar la raíz compara con `os.sep`, que no cubre `C:\` | Rechazar si `os.path.dirname(real) == real` | Media |
| H9 | `alta.py`, `gui/publish.py` | Publicar depende de `git` y `gh`; la salida se decodifica con la codificación local | `encoding="utf-8"` y `CREATE_NO_WINDOW`. Sin esas herramientas, mostrar el camino manual | Baja |
| H10 | `remoto.py` (HTTPS con `urllib`) | El paquete congelado puede no encontrar certificados | Incluir `ca-certificates`, definir `SSL_CERT_FILE` y probar descargas en un equipo limpio | Media |
| H11 | `joint_types/plugins.py` | Los plugins por *entry point* no se pueden instalar sin `pip` | Soportar solo la carpeta de plugins; incluir completos `afm.joint_types` y la biblioteca estándar que puedan usar. Documentarlo | Baja |
| H12 | Python de MSYS2 | Usa `/` como separador si existe la variable `MSYSTEM`, y `\` si no (parche `0030-mingw-prefer-unix-sep...`). El CI no se comporta igual que la app instalada | Correr las pruebas también desde `pwsh` sin `MSYSTEM`. Dentro de la consola MSYS2, `env -u MSYSTEM` **no** cambia el separador | Alta |
| H13 ✅ | `tests/test_color_cli.py`, `tests/test_weapon_travels.py`, `tests/test_mount_report.py`, `tests/test_instalar_heredado.py` | Usaban `con` como nombre, reservado en Windows | Renombrado en las pruebas. Queda sin revisar si la app puede crear nombres reservados a partir de texto del usuario | Media |
| H14 ✅ | `cli.py` | Con la salida redirigida a un archivo o a otro programa, Windows usa la página de códigos local y un «→» hacía fallar el comando (reproducido en Linux forzando `cp1252`) | En Windows, pasar la salida a UTF-8 salvo que esté definido `PYTHONIOENCODING` | Media |
| H15 ✅ | `ziplector.py`, `webapi.py`, `papelera.py` | `zipfile` convierte `\` en `/` al leer en Windows; algunas rutas internas se guardaban con el separador del sistema | Revisar el nombre original en el lector; guardar siempre con `/` | Media |
| H16 ✅ | `limbs.py` | Pasador automático en una cara alargada y simétrica: ante el empate, Windows elegía el extremo opuesto al de Linux | Desempate estable: queda en el centroide. **Cambia ese caso también en Linux** | Media |

**A favor:** no encontré imports exclusivos de POSIX (`fcntl`, `pwd`, `termios`) ni uso de `multiprocessing`; la app ya arranca con `Gio.ApplicationFlags.NON_UNIQUE`; los identificadores de piezas son en minúsculas, así que no chocan por el sistema de archivos insensible a mayúsculas.

## 4. Diseño del empaquetado

### 4.1 Archivos nuevos

```
.gitattributes
packaging/windows/
  afm_gui.py              # entrada de la interfaz
  afm_cli.py              # entrada de la línea de comandos
  arranque.py             # runtime hook de PyInstaller (ya está)
  afm.spec
  instalador.iss          # Inno Setup
  afm.ico
  LICENCIAS/              # textos de terceros (se completa en el CI)
packaging/windows/compilar_manifold.sh         # ya está
packaging/windows/compilar_pymeshfix.sh        # ya está
packaging/windows/pruebas_paridad.txt          # ya está
.github/workflows/windows-factibilidad.yml     # ya está
.github/workflows/windows-suite.yml            # ya está
.github/workflows/windows-cruzada.yml          # ya está
.github/cruzada/cruzada.py                     # ya está
.github/workflows/windows-release.yml
```

### 4.2 Arranque (`arranque.py`)

Escrito en [`packaging/windows/arranque.py`](../packaging/windows/arranque.py): en Windows apunta `XDG_DATA_HOME`, `XDG_CONFIG_HOME` y `XDG_CACHE_HOME` a `%LOCALAPPDATA%\ActionFigureMaker\`, define `GDK_DISABLE=egl,gles-api` (H2, a validar), usa los certificados del paquete si están y, sin consola, manda `stdout` y `stderr` a `afm.log`.

El modo UTF-8 no se puede activar desde ahí porque ya es tarde. Por eso H3 se corrige en el código, y además conviene activarlo en las opciones del intérprete dentro del `.spec`.

### 4.3 PyInstaller (`afm.spec`)

- Modo **carpeta** (`onedir`): arranca más rápido que un único archivo y es más fácil de diagnosticar.
- Dos ejecutables sobre la misma carpeta: `ActionFigureMaker.exe` (sin consola) y `afm.exe` (consola).
- Datos: `afm/locales/*.json`, `afm/schemas/*.json`, certificados, licencias.
- GTK: fijar la versión 4.0 en la configuración de los *hooks* de `gi`; comprobar que viajen *typelibs*, esquemas GSettings compilados, cargadores de imágenes e íconos Adwaita.
- Imports que quizá haya que declarar: `manifold3d` (extensión compilada), `mapbox_earcut`, `fast_simplification`, `pymeshfix`, `moderngl`, el contexto WGL de `glcontext`, submódulos de `scipy` y `skimage`.

### 4.4 Instalador (Inno Setup)

- Instalación por usuario: `PrivilegesRequired=lowest`, destino `{localappdata}\Programs\ActionFigureMaker`.
- Acceso en el menú Inicio; el de escritorio, opcional.
- Opcional: asociar `.proyecto` con la app.
- El desinstalador borra el programa y la caché; **no** borra catálogos, proyectos ni configuración.
- Además, publicar un `.zip` portable.
- Inno Setup no está en MSYS2: el workflow lo instala aparte. Alternativa dentro de MSYS2: NSIS 3.13.

## 5. Fases

Tamaño relativo: S (chica), M (media), L (grande). No son estimaciones de calendario.

### Fase 0: factibilidad (S). Puerta de decisión: **superada**

- [x] Rama `windows_msys2` con `.gitattributes` (H5).
- [x] Workflow [`windows-factibilidad.yml`](../.github/workflows/windows-factibilidad.yml) corriendo en `windows-2022`.
- [x] Resultado anotado acá y en `PROGRESS.md`.
- Última corrida de `windows-factibilidad.yml` ([47236676259](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47236676259), commit `cd57a10`): en verde; paridad 8 pasan, y las 4 diferencias conocidas fallan en el paso informativo.

**Resultado** ([corrida 47180737534](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47180737534), commit `184847e`, Python 3.14.10, GCC 16.2.0, GTK 4.24.2):

| Prueba | Resultado |
|---|---|
| Compilar `fast-simplification` 0.2.0 | compila sin parches (con `CXXFLAGS="-include cstdio"`; no se probó sin eso) |
| Compilar `pymeshfix` 0.18.1 | falla sin parche (corrida 47117408148); compila con él |
| Importar todas las dependencias | bien |
| Pruebas doradas, consola MSYS2 | 4 pasan, 6 salteadas |
| Reparación de mallas (`test_repair_meshfix.py`) | pasa |
| Doradas + reparación desde `pwsh`, sin `MSYSTEM` (separador `\`) | 5 pasan, 6 salteadas |

Las 6 salteadas son las figuras reales y la prueba lenta; las figuras reales se activan en `windows-suite.yml` con `AFM_GOLDEN_FULL=1`.

**Decisión:** seguir con MSYS2.

### Fase 1: motor en Windows (M)

- [x] H3 y H4: codificación y finales de línea (`tests/test_texto_utf8.py` lo exige en todo el código).
- [x] H6, H7, H8: papelera de reciclaje (solo en discos fijos), rutas, guarda de borrado.
- [x] Correr la suite completa en el CI, en Windows y en una referencia Linux (`windows-suite.yml`), y separar las fallas propias de Windows.
- [x] Fijar `manifold3d` 3.5.5 y compilarlo en Windows.
- [x] Averiguar si las diferencias de geometría que quedan vienen de MSYS2: no.
- [x] H13 a H16 y el resto de las fallas propias de Windows (quedan 2 pruebas de tiempo, abajo).
- [x] Decidir cómo tratar las 4 diferencias de geometría: aceptadas.
- [x] Prueba cruzada: catálogo creado en Linux, verificado en Windows, y al revés.

**Salida:** suite del motor en verde; los salteos tienen motivo escrito. Linux sigue pasando.

#### Línea base de la suite completa

| | manifold3d 3.4.1 ([corrida 47182218739](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47182218739)) | manifold3d 3.5.5 ([corrida 47192285150](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47192285150), commit `89a45ef`) |
|---|---|---|
| Windows | 58 fallan, 3723 pasan, 97 salteadas, 3 errores | 51 fallan, 3730 pasan, 97 salteadas, 3 errores |
| Linux | 47 fallan, 3816 pasan, 29 salteadas | 34 fallan, 3829 pasan, 29 salteadas |

Además hay 1 `xfail` en cada corrida. Con 3.5.5, contando fallas y errores:

| Grupo | Cantidad | Detalle |
|---|---|---|
| En los dos sistemas | 30 | No son de Windows. Entre ellas: 10 de `test_publish`, las 3 de Belgrano y cabeza (§2.2), 3 de agarre en `test_gui_controller`, y `test_probes` porque falta `lxml` en el CI. No se revisó si fallan también en el equipo de desarrollo |
| Solo Linux | 4 | 2 porque falta `matplotlib` en el CI; `test_gui_language` y `test_gui_plane_list_scroll` |
| Solo Windows: carpeta `con` | 5 | H13 |
| Solo Windows: geometría | 4 | ver abajo |
| Solo Windows: resto | 15 | `test_gui_pin` (3), `test_packaging` (2, prueban el instalador de Linux), `test_papelera` y `test_gui_controller` de la papelera (H6), `test_exportar` (README, H4 probable), `test_carpetas`, `test_instalar_heredado` (`PermissionError`), `test_autor` (falta `yaml` en el CI), `test_webapi` (orden de una lista), `test_ziplector` (`a\\b.json`), `test_guide`, `test_pin_aid`. Faltan analizar una por una |

#### Diferencias de geometría que quedan

| Prueba | Linux (referencia) | Windows |
|---|---|---|
| Dorada `guemes`, holgura `pierna_der` | 0,4620 | 0,4716 |
| Dorada `mickey`, holgura `pierna_der` / `pierna_izq` | 0,4624 / 0,4624 | 0,4728 / 0,4742 |
| `test_color_cli` (2 pruebas): bytes de `muneco_torso.stl` | `1ad8bb4aa9db535a` | `fc0701b8cc915023` |

- La tolerancia dorada de holgura es 0,005 mm; la diferencia máxima es 0,012 mm. Los volúmenes de las piezas quedan dentro de ±0,01 % y la validación no cambia. La dorada del muñeco pasa.
- [Corrida de diagnóstico 47234628640](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47234628640): **la misma salida** en tres armados de Windows: MSYS2 con el Clipper2 de `pacman`, MSYS2 con el Clipper2 que fija `manifold3d`, y CPython 3.12 de python.org con las ruedas de PyPI.
- Conclusión: es una diferencia entre Windows y Linux, no de MSYS2 ni de la compilación propia. **La causa no está identificada.**
- **Decisión (2026-12-03): se aceptan.** En Windows la dorada admite 0,015 mm de holgura; `test_color_cli` compara el torso y el ensamblado por volumen y área (1e-4 relativo) y no por bytes.
- Los bytes del torso en Windows **no son estables entre corridas** (8 exportaciones dentro de un mismo proceso salieron iguales; entre máquinas del CI, no). La forma coincide con la de Linux.
- `test_guide` tiene una rama para Windows. Con el corte a −1 mm la cara del brazo tiene un triángulo con un vértice a 0,024 mm del plano (la tolerancia de cara es 0,001 mm): en Linux se mide media cara (margen −2,02 mm) y en Windows la cara entera (+0,15 mm). **Es una medida que depende de la triangulación, también en Linux**; no se cambió.

#### Prueba cruzada de catálogos

[`windows-cruzada.yml`](../.github/workflows/windows-cruzada.yml) ([corrida 47530652114](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47530652114), commit `135766b`): Linux crea un catálogo, Windows lo usa y crea otro, Linux usa el de Windows. Carpetas, personaje y autor llevan espacios, tildes y eñes; en Windows se corre sin `MSYSTEM` ni `PYTHONUTF8`.

| Comprobación | Resultado en los dos sentidos |
|---|---|
| Instalar el paquete y `catalogo verificar` | bien, «limpio»; lo instalado es byte a byte lo del paquete |
| Armar la figura de la receta | valida |
| Holguras mínimas | iguales (4 decimales) |
| Volumen y área de las piezas armadas | iguales, salvo el torso: 1,8e-6 y 6,2e-6 relativos |
| STL de las 4 piezas: catálogo creado en Linux contra creado en Windows | idénticos byte a byte |
| Fichas `.pieza.json` | cambia solo el orden de los vértices de los polígonos de las caras (mismos valores) |

**Alcance:** se probó solo con la figura sintética (`afm demo`), no con las figuras reales, que son las que muestran las diferencias de holgura.

#### Suite completa después de las correcciones

**Última corrida:** [47557841729](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47557841729), commit `9b9d307` (con `main` en `ab435ae`). **Ninguna falla es solo de Windows.**

| | Fallan | Pasan | Salteadas |
|---|---|---|---|
| Windows | 32 | 3779 | 103 |
| Linux | 34 y 4 errores | 3861 | 30 |

Además, 1 `xfail` en cada una. Las 32 de Windows también fallan en Linux; las 6 de más en Linux son `test_gui_joint_tilt_live` (4) y `test_gui_plane_list_scroll` (2). En la misma versión pasaron `windows-factibilidad.yml` (47557841734) y la prueba cruzada (47557841731). Las dos pruebas de tiempo que fallaron antes en Windows pasaron esta vez: son intermitentes.

**Falta para cerrar la fase:** Windows saltea 73 pruebas más que Linux y no están todas explicadas. Al menos las de ventana real no corren en Windows porque exigen `DISPLAY` o `WAYLAND_DISPLAY`. La suite ahora imprime el motivo de cada salteo (`-rs`).

Corrida anterior:

[Corrida 47472806982](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47472806982), commit `68ba6b9` (con `main` en `f0da0c5`):

| | Fallan | Pasan | Salteadas |
|---|---|---|---|
| Windows | 35 | 3768 | 103 |
| Linux | 34 y 4 errores | 3853 | 30 |

Además, 1 `xfail` en cada una.

| Grupo | Cantidad | Detalle |
|---|---|---|
| En los dos sistemas | 32 | No son de Windows |
| Solo Linux | 6 | `test_gui_joint_tilt_live` (4) y `test_gui_plane_list_scroll` (2) |
| Solo Windows: error de la prueba | 1 | La de color con FBX; corregida en `c8426c7` |
| Solo Windows: límites de tiempo | 2 | `test_two_angle_sweep_fallback` (6,84 s contra 6) y `test_recolor_under_one_second…[relleno_extend]` (1,15 s contra 1). La primera ya había fallado en Linux. No se aflojaron los límites |

De las 38 fallas de Linux se repitieron las pruebas en el entorno de esta sesión sobre `main` (`f0da0c5`) y sobre la rama: **el resultado es idéntico** (30 fallan en las dos y 8 pasan en las dos: las 6 «solo Linux», `test_gui_language` y `test_import_zip`, que solo se ven en el CI). No apareció ninguna falla introducida por la rama.

### Fase 2: interfaz y OpenGL (M a L)

- [ ] H1 y H2.
- [ ] Abrir la ventana en una PC o máquina virtual con Windows 10 y revisar: visor, selección con clic, editor de siluetas, vistas previas del catálogo, retoque de color, diálogos de archivos, escalado al 125 % y 150 %.
- [ ] Probar con GPU Intel y, si se puede, AMD o NVIDIA.
- [x] Equipos sin OpenGL 3.3 (máquina virtual, escritorio remoto): **modo compatible con Mesa** (2026-12-05). `arranque.py` sondea en otro proceso (`afm sonda-gl`) y, si el OpenGL de Windows no alcanza, carga Mesa `llvmpipe` desde `_internal\mesa`; `AFM_OPENGL=software|sistema` lo fuerza. Probado en el CI ([corrida 47590461442](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47590461442)): visor y vista previa dibujan y la app instalada lo usa. Mesa ocupa 177 MB; el instalador pasa de 106 a 142 MB. Mesa se instala después de congelar (si no, PyInstaller la mete suelta). Falta: probarlo en la VM del usuario, la rama «del sistema» con una placa real y los textos de licencia (revisar `mesa\licencias`).
- **Coma decimal (corregido):** en la VM del usuario (español) el visor abría pero no mostraba el STL (`KeyError: 'u_view_rot'`). Con Mesa en Windows el compilador de GLSL usa la configuración regional que adopta GTK: «0.5» se lee 0.0. Reproducido y corregido en el CI ([corrida 47596066451](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47596066451)): los *shaders* se compilan con `LC_NUMERIC=C`.
- **Flujo completo confirmado por el usuario** (2026-12-05 23:38, VM Windows 10, modo compatible): cargar el STL de Güemes, marcar planos y siluetas, generar y exportar (ensamblada + 5 piezas) «hizo todo bien». Sin confirmar todavía: abrir el resultado en el laminador, guardar y reabrir el proyecto, catálogos y vistas previas, y una PC con placa gráfica real.
- Visto en la captura del usuario, sin corregir: la ventana es más ancha que la pantalla de la VM y queda cortada a la derecha.
- Prueba del usuario sin el modo compatible (VM QEMU/KVM, Windows 10 19045): instala, abre e importa todo; visor y vista previa fallan con `wglCreateContextAttribsARB not found`.

**Salida:** flujo completo STL → exportación en una PC real.

El runner de GitHub no sirve como prueba del visor: hace falta una máquina con Windows. Hay un [reporte en GTK](https://discourse.gnome.org/t/gtk-win32-egl-backend-never-sets-the-egl-native-window-gl-renderer-presents-nothing-regression-since-4-20/39590) (4.24.1) de que el camino EGL en Windows no muestra nada; es otra razón para validar H2.

### Fase 3: congelado con PyInstaller (M)

- [x] `arranque.py`, `afm.spec`, entradas e ícono (`afm.ico`, generado desde el SVG del proyecto).
- [x] En el CI, ejecutar `afm.exe` y una generación de la figura de prueba **sin** `/ucrt64/bin` en el `PATH`.

**Paquete de prueba** ([`windows-portable.yml`](../.github/workflows/windows-portable.yml), [corrida 47570092869](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47570092869), commit `5b9e6cb`): 308 MB descomprimido, 149 MB el artefacto. En una carpeta con espacios y acentos y sin MSYS2 en el `PATH`: importan todas las dependencias, `afm demo` valida con las mismas holguras que Linux y la ventana abre. El runner no tiene OpenGL 3.3, así que ahí visor y vista previa fallan; con Mesa por software (`llvmpipe`, OpenGL 4.6) **los dos dibujan**. `afm diagnostico` (`diagnostico.cmd`) deja ese informe en la PC de prueba.
- [ ] Revisar que no queden dependencias de DLL externas.
- [ ] Medir el tamaño de la carpeta y del instalador, y el tiempo de arranque.

**Salida:** la carpeta copiada a un Windows limpio funciona.

### Fase 4: instalador y publicación (S)

- [x] `instalador.iss` (por usuario; asociación `.proyecto` opcional). Probado en el CI ([corrida 47586374284](https://github.com/fschpp/action_figure_maker_stl/actions/runs/47586374284)): instala en silencio, crea el acceso del menú Inicio, `afm demo` y la ventana andan desde lo instalado, y al desinstalar quedan los datos del usuario y se borra la caché. 101 MB. No se probó actualizar sobre una versión anterior ni un usuario sin permisos de administrador.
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
| Una versión nueva de GCC o de las librerías rompe la compilación de `manifold3d`, `fast-simplification` o `pymeshfix` | Releases frenados | Versiones y hash fijos; parches propios; plan B |
| MSYS2 pasa a Python 3.15 y `pymeshfix` no lo admite | Sin reparador de mallas rotas | Aviso en la v1; plan B |
| El visor 3D falla en ciertos equipos | La app no sirve ahí | H2; modo Mesa; mensaje claro |
| MSYS2 actualiza paquetes y rompe el build | Releases frenados | Registrar versiones, guardar los paquetes usados, probar el build periódicamente |
| Resultados distintos entre Windows y Linux (observado: §5, Fase 1) | Una misma receta da piezas apenas distintas; si algo compara huellas de piezas generadas, no coincidirán | Aceptado, con tolerancia propia en las pruebas y prueba cruzada de catálogos en el CI |
| Una versión nueva de `manifold3d` cambia la geometría | Piezas distintas o figuras que no validan | Versión fija y pruebas de paridad antes de subirla |
| SmartScreen o antivirus marcan el ejecutable | El usuario desconfía o no puede instalar | Documentar, publicar SHA-256, evaluar firma |
| Faltan DLL o datos de GTK en el paquete | No arranca en equipos limpios | Fase 3 sin MSYS2 en el `PATH`; prueba en máquina limpia |

## 8. Alternativas

**Plan B: CPython oficial + ruedas de PyPI + GTK de [gvsbuild](https://github.com/wingtk/Gvsbuild).**
- A favor: `manifold3d`, `fast-simplification`, `pymeshfix` y `mapbox_earcut` publican ruedas `win_amd64` en PyPI (consultado hoy), así que no habría que compilarlas. Falta confirmar que cubran la versión de Python elegida.
- A favor: gvsbuild entrega GTK4 con ruedas de PyGObject y pycairo.
- No mejora la paridad: con las ruedas de PyPI en Windows salen las mismas 4 diferencias de geometría que con MSYS2 (§5).
- En contra: gvsbuild avisa que sus binarios se entregan «tal cual» y recomienda compilar los propios para distribuir.
- Los cambios de §3 (salvo H12) y las fases 1 a 5 y las pruebas de §6 valen igual.

**Recomendación:** seguir con MSYS2. Hizo falta un solo parche chico (`pymeshfix`) y la geometría coincide con la de las ruedas oficiales de Windows en las pruebas de paridad. El plan B queda para el caso de que el visor o el empaquetado no salgan.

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
| ~~¿Se aceptan en Windows las 4 diferencias de geometría (hasta 0,012 mm)?~~ | **Decidido (2026-12-03): sí** |
| Belgrano no valida con `manifold3d` 3.5.x (también en Linux): ¿se ajusta la figura, la prueba o la versión? | Revisarlo en `main`, fuera de este plan |
| ¿Windows 11 también es objetivo? | Sí, probar ambos; el mínimo es Windows 10 22H2 x64 |
| ¿Inno Setup o NSIS? | Inno Setup |
| ¿La v1 puede salir sin `pymeshfix`? | No hace falta: compila con el parche. Solo si una versión futura deja de compilar, salir con aviso |
| ¿Incluir `afm.exe` (línea de comandos)? | Sí |
| ¿Firmar el instalador? | No en la v1 |
| ¿Quién prueba en hardware real? | A definir; sin esa persona la Fase 2 no se puede cerrar |


## Estado de la publicación (2026-12-06)
- Release beta `windows-v0.2.3-beta.1` (pre-release) publicado desde `windows-portable.yml` con `publicar=true`: instalador, zip portable y `SHA256SUMS`. La etiqueta no empieza con «v» para no disparar `flatpak-release.yml`; no se creó `windows-release.yml` aparte (el release sale del mismo flujo que ya pasó todas las pruebas con ese commit).
- Sin firmar: SmartScreen avisa (documentado en README y notas del release).
- Pendiente: probar en PC con placa real, usuario sin administrador y actualización; aclarar la licencia de pymeshfix; fusionar `windows_msys2` en `main`.

## Cómo publicar una versión (2026-12-06)
`git tag v0.2.5 && git push origin v0.2.5` dispara dos flujos a la vez sobre la misma etiqueta:
- `flatpak-release.yml`: crea o actualiza el Release con los `.flatpak` y el texto del Release.
- `windows-portable.yml`: construye, corre todas las pruebas (incluido instalar/usar/desinstalar) y, si pasan, sube `ActionFigureMaker-Setup-x86_64.exe`, el `.zip` portable y `SHA256SUMS` al mismo Release (lo crea si todavía no existe y reintenta si el otro lo crea al mismo tiempo). La versión del instalador sale de la etiqueta.
- Tarda ~25 min en Windows: los archivos aparecen más tarde que los del Flatpak. Si Windows falla, el Flatpak igual se publica; se reintenta con «Re-run» o a mano con `publicar=true` y una etiqueta sin «v».
- Una etiqueta que no empiece con «v» (por ejemplo `windows-v0.2.3-beta.2`) publica solo Windows, como pre-release, solo a mano desde Actions.
