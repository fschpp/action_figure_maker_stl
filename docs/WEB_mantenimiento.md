# Mantenimiento de la versión web (Pyodide + GitHub Pages)

Guía para quien tenga que reconstruir los wheels, actualizar Pyodide o entender por qué la página rechaza un STL. Todo lo de aquí sale de los workflows de `.github/workflows/` y de `web/config.js`; si algo difiere, mandan ellos.

## Qué se publica y de dónde sale

| Pieza | Origen | Versión fijada en |
|---|---|---|
| Pyodide (runtime, numpy, scipy, shapely, scikit-image, networkx, pillow, micropip) | CDN jsDelivr | `web/config.js` → `PYODIDE_VERSION` (hoy 314.0.8, Python 3.14) |
| `trimesh`, `python-i18n` (Python puro) | PyPI, con micropip | `web/config.js` → `MICROPIP_PACKAGES` (versiones `==` fijas; `engine_node.mjs` las usa y comprueba) |
| `manifold3d` para Pyodide | wheel propio, Release `manifold3d-pyodide-3.5.5` | `pages.yml`, `manifold-wheel.yml` |
| `fast-simplification` para Pyodide | wheel propio, Release `fast-simplification-pyodide-0.2.0` | `pages.yml`, `web-engine.yml`, `manifold-wheel.yml` (job `verify`), `fastsimp-wheel.yml` |
| Motor `afm` | wheel construido en cada deploy (`scripts/build_web.sh`) | `pyproject.toml` |

`pages.yml` corre en cada push a `main`: baja los dos wheels de sus Releases, ejecuta `scripts/build_web.sh extra` (genera `web/wheels/`, `manifest.json`, `build-info.js`, `version.json`) y publica `web/`. Los wheels propios llevan la versión en el nombre, así que la caché del navegador no los deja viejos.

**Antes de publicar:** `pages.yml` llama a `web-engine.yml` y `deploy` espera su resultado (G4). Ese workflow corre `pytest` (webapi, portabilidad, doradas reales) y el motor completo bajo Pyodide con `engine_node.mjs` más la paridad con el motor nativo; también se activa en cada pull request que toque `src/`, `web/`, `scripts/`, `tools/`, `tests/` o `pyproject.toml`. Usa manifold3d **3.5.5** (el de Pyodide): con 4.0.0 las doradas no coinciden.

## Reconstruir el wheel de manifold3d

1. Actions → **manifold-wheel** → *Run workflow*; en `manifold_version` poné la versión de PyPI (por defecto `3.5.5`).
2. El workflow baja el sdist, parchea el CMake (el upstream excluye los bindings de Python bajo Emscripten), compila con cibuildwheel (`cp314-pyodide_wasm32`, `MANIFOLD_PAR=OFF`), prueba el wheel dentro de Pyodide y lo sube al Release `manifold3d-pyodide-<versión>`.
3. El job `verify` corre el motor completo en Pyodide sobre Node (`web/tests/engine_node.mjs`) y la paridad con el motor nativo (`afm demo`). Si falla, no cambies la versión en `pages.yml`.
4. Si la versión cambió, actualizá el nombre del Release en `pages.yml` y en `manifold-wheel.yml` (job `verify`), `THIRD_PARTY.md` y esta tabla.
5. Si el parche del CMake ya no aplica (los `assert` del workflow lo dicen), el upstream cambió: leé el error y ajustá la cadena que se reemplaza.

## Reconstruir el wheel de fast-simplification

Igual, con el workflow **fastsimp-wheel** (versión por defecto `0.2.0`, Release `fast-simplification-pyodide-<versión>`). Notas del sdist que ya están resueltas en el workflow: `CIBW_ARCHS=wasm32`, `CIBW_TEST_REQUIRES=""` y `CXXFLAGS="-include cstdio"` (nanobind usa `stderr` sin incluir `<cstdio>`). Sin este wheel el torso no se decima en el navegador (120 066 triángulos en lugar de ~24 000).

## Actualizar Pyodide

1. Mirá las notas de la versión nueva y confirmá que sigue siendo Python 3.14 y la etiqueta `pyemscripten_2026_0_wasm32`. Si cambia la versión de Python o la ABI de Emscripten, hay que **recompilar los dos wheels** (cambiar `CIBW_BUILD` y, si hace falta, la etiqueta que espera `scripts/build_web.sh`).
2. Cambiá `PYODIDE_VERSION` en `web/config.js` y la URL del tarball en el job `verify` de `manifold-wheel.yml` (`pyodide-<versión>.tar.bz2`).
3. Corré `manifold-wheel` (para que `verify` pruebe contra la nueva versión) y revisá que pasen `web/tests/engine_node.mjs` y `web/tests/browser_dom.mjs` (workflow `web-browser`).
4. Versiones de numpy/scipy/shapely que trae Pyodide pueden diferir de las del escritorio: corré la paridad (G2) y mirá `THIRD_PARTY.md`.
5. Hacé el deploy y probá en el sitio: «Cargar demo», un STL propio y las probetas, en Chrome y Firefox.

## Límites de mallas grandes

- **Aviso** (`HEAVY_STL_TRIANGLES`, 15 000 triángulos): el STL carga, pero la página avisa que generar puede tardar decenas de minutos y ofrece «Reducir».
- **Rechazo** (`MAX_STL_BYTES` = 75 MB, `MAX_STL_TRIANGLES` = 1 500 000, en `src/afm/webapi.py`; el de bytes se repite en `web/app.js`): un STL binario pesa 84 B + 50 B por triángulo, así que 75 MB ≈ 1,5 M de triángulos. La memoria de WebAssembly (≤ 4 GB por pestaña) no alcanza con holgura porque el STL se copia varias veces (archivo, worker, trimesh, manifold). El mensaje pide reducirlo a ~10 000 triángulos con MeshLab o Blender.
- **Medición** (2026-11-17, `tools/medir_memoria_wasm.mjs`, Pyodide 314.0.8 en Node 22, una malla por proceso, esferas sintéticas cerradas; en un navegador cambia el techo de memoria, no la proporción): cargar cuesta ~0,7 KB de montón de WASM por triángulo y reducir a ~10 000 suma ~0,4 KB por triángulo más.

  | Triángulos | Archivo | Cargar: tiempo / montón WASM | Reducir a 10 000: tiempo / montón WASM | RSS máx. del proceso |
  |---|---|---|---|---|
  | 81 920 | 4 MB | 5,6 s / 187 MB | 0,6 s / 224 MB | 1,1 GB |
  | 327 680 | 16 MB | 7,0 s / 322 MB | 2,3 s / 557 MB | 1,4 GB |
  | 1 310 720 | 63 MB | 13,9 s / 1 016 MB | 8,2 s / 1 628 MB | 2,6 GB |
  | 1 483 520 | 71 MB | 14,5 s / 1 126 MB | 10,6 s / 1 750 MB | 2,6 GB |

  Conclusión: el límite de 1,5 M entra en Node con ~1,75 GB de montón de WASM al reducir, es decir, con poca holgura bajo 2 GB (el techo de algunos navegadores y móviles); en un celular conviene bajarlo. **No medido:** un STL real (las esferas se reducen sin problema), «Generar» con una malla así (no se intenta: el torso se decimaría de todos modos), Safari/móviles.
- **La reducción puede quedarse corta:** `fast_simplification` pedida a 10 000 dejó la esfera UV de 1,48 M en 47 482 triángulos (igual en nativo y con más pasadas; la esfera icosaédrica de 1,31 M sí llegó a 10 000). `decimate_loaded` lo marca (`reduccion_corta`) y avisa en el log con la cifra real.
- Si subís estos límites, medilo antes con un STL real (memoria del worker y tiempo de «Cargar»), y cambiá los dos lugares a la vez; hay un test nativo (`test_load_stl_rejects_files_over_the_browser_limits`) y uno de navegador.

## Galería de catálogos en línea (`web/catalogo/`)

Página estática (D27 de `PLAN_catalogos_online.md`) que lee el `data/index.json` del índice y lo muestra con búsqueda, filtros (tipo, categoría, línea, licencia), orden (descargas, recientes, nombre), ficha con portada, enlace de descarga y el comando para instalar en la app. **No instala nada** y no tiene motor: es HTML + JS puro, sin Pyodide ni three.js.

- **Dónde está el índice:** `web/catalogo/config.js` (`DEFAULT_INDEX`). Está **vacío** a propósito: el repo del índice (D12) y su cuenta los decide D00; mientras tanto la página dice que no hay índice. Para probar con otro: `catalogo/?indice=https://…/data/index.json` (https; http solo en `localhost`). Con `python -m http.server` en la carpeta que contiene `data/index.json` sirve para el desarrollo local.
- **Reglas que copian a la app** (`afm.remoto`): lectura tolerante (claves desconocidas se ignoran; una `schema_version` mayor se rechaza con mensaje), `inaccesible` y bloqueados por `id`/autor se ocultan, un bloqueo por `sha256` es de una versión (no se ofrece su descarga), `descargas: null` ≠ 0 (sin contador va al final), `sha256` del zip obligatorio, solo HTTPS a los hosts de GitHub y al del índice.
- **Seguridad:** el texto del índice entra siempre con `textContent` (nunca HTML); las portadas y la descripción larga solo se cargan **del origen del índice** (el bot reencoda la portada), no del repo del autor; la descripción larga se muestra como texto plano; `referrerPolicy: no-referrer` y `credentials: omit` en cada petición; tope de tamaño de lo que se descarga.
- **«Abrir en la app»** no existe (la app de escritorio no registra un esquema de URL): la ficha da el comando `afm catalogo remoto instalar Autor@id --indice URL` con un botón para copiarlo.
- **Pendiente:** espejar los `.zip` en Pages si D01 mide que los Releases no se pueden bajar desde el navegador por CORS (la galería enlaza hoy a la URL del Release); orden y filtros guardados en la URL; el ayudante de alta (D32) en el repo del índice.
- **Pruebas:** `node web/tests/galeria_node.mjs` (lógica siempre; la interfaz con `jsdom`, que la instala `web-browser.yml` y que se omite con aviso si no está: `npm install --no-save jsdom`) y `node web/tests/galeria_browser.mjs` (Chrome real con `playwright-core`: lista, filtros, ficha, portada, descripción como texto, entradas hostiles, índice caído o de formato futuro, celular y modo oscuro; servidor local con un `index.json` de prueba). Para **probar a mano** en tu navegador: `GALERIA_SERVIR=1 node web/tests/galeria_browser.mjs` imprime la URL.
- **Descarga y CORS:** el botón «Descargar .zip» es un enlace; los assets de Releases no mandan `Access-Control-Allow-Origin` (medido, `docs/MEDIDAS_catalogo_red.md`), así que la galería **no** hace `fetch` de zips. Si algún día se instala dentro del navegador hará falta espejar los zips en Pages.

## Verificación mínima antes de mergear algo web

`node --check web/*.js web/tests/*.mjs`; `pytest tests/test_webapi.py`; `node web/tests/browser_dom.mjs` (Chrome headless; necesita acceso al CDN de three.js o `THREE_DIR`); `engine_node.mjs` lo corre `web-engine.yml`. Navegadores: se probó Chrome y Firefox de escritorio; Safari y móviles no.
