# Plan v3: versión web de `action_figure_maker_stl` (Pyodide + GitHub Pages)

Repo: https://github.com/fschpp/action_figure_maker_stl
Objetivo (sin cambios): abrir una URL de GitHub Pages, cargar un STL y descargar la figura articulada (print-in-place) sin instalar nada y sin servidor. El STL nunca sale del navegador.

**Versión:** 3.0 — 2026-12-08, sobre `main` `32eed41`.
**Marcas:** **[V]** comprobado en el código o medido en esta revisión · **[R]** tomado de las notas del repo, sin volver a comprobar · **[I]** inferido, a validar · **[P]** pendiente de medir o decidir.

> **Qué cambió respecto de la v2.** La v2 era un plan para portar; el port ya existe y `main` se publica en cada push. La v3 es un plan para **terminarlo**: parte de lo medido sobre las figuras de `examples/`, ordena lo que falta por prioridad y le pone criterio de aceptación a cada paso. La v2 queda en el historial (`git show 32eed41:docs/PLAN_port_pyodide.md`).

---

## 1. Resumen

El motor corre bajo Pyodide y la demo sale idéntica a la de escritorio. Falta cerrar esto:

| Prioridad | Problema | Efecto hoy | Fase |
|---|---|---|---|
| P0 | El sitio se publica sin probar el motor | Un cambio que rompa la web llega al sitio sin aviso | A |
| P0 | Hay figuras que no pasan la validación de holgura (Belgrano y Egon, también en escritorio) | La figura se informa con problemas | B (✔ en la rama `web_holgura_compact`) |
| P0 | Tiempo con articulaciones (G3) | Sucre tardó 1307 s en el navegador (16/11) **[R]** | C |
| P1 | Proyectos de escritorio que usan archivos externos | Error con texto de la línea de comandos, o color ignorado sin aviso | D |
| P1 | Primera carga pesada y versiones sin fijar | ≈54 MB de Pyodide y paquetes; `trimesh` sin versión | E |

**Estado al 2026-12-13 (main 826fb6d).** Hecho y mergeado: A (CI antes de publicar, G4), B (holgura), C (velocidad de articulaciones y «Cancelar»), D1 y D2 (archivos que cita el proyecto, mano y pie estándar), E salvo el tamaño de la primera carga, y la fase F de catálogo y color (F1, F2, F3 y las puertas G2b y G2c). Lo que queda no depende de más código sino de ver el sitio funcionando donde corre:
- **Con el navegador del dueño (Firefox):** armar Sucre con color desde «Bajar de GitHub» (tiempo y memoria; ~1,8 GB de heap WASM) y una figura real con mano estándar de punta a punta. Nada de esto se vio en Firefox: el sandbox solo tiene Chrome y no llega a GitHub.
- **En GitHub:** el resultado de los jobs `figuras`, `color` y los dos de «Cancelar» (Chrome y Firefox); mientras no se vean estables siguen con `continue-on-error`.
- **E, primera carga (≈54 MB contra los 35 MB de la aceptación):** cargar scikit-image bajo demanda ya no rinde: el color (la función que más se usa ahora) y `swept_offset` lo necesitan, así que solo movería la descarga de lugar. Reducirlo de verdad pide sacar `networkx` con sus dependencias (≈20 MB menos medido) y es una decisión de tamaño contra riesgo, no un defecto.
- **Sin decidir:** editor de rodilla y codo en la página, impresión sin soportes, Safari y móviles, modo offline (§7).

Orden: A → B → C → D1 → E, unos 4–10 días de trabajo **[I]**. Las funciones de escritorio que faltan (fase F) esperan una decisión de alcance (§7).

---

## 2. Estado comprobado

### 2.1 Hitos de la v2

| Hito o puerta | Estado | Nota |
|---|---|---|
| Fase 0 (línea base) | Hecha en lo esencial | La suite completa en Python 3.14 nunca terminó de correrse |
| G0 (motor en 3.14 con las versiones de Pyodide) | Parcial | Ver 2.2; no corre en CI |
| G1 (`manifold3d` en el navegador) | ✔ | Plan A: wheel propio 3.5.5; el Plan B ya no hace falta |
| Fase 2 (aislar el motor) | ✔ con una salvedad | `webapi._fill_silhouettes` importa `afm.gui.session` (que no usa GTK) **[V]** |
| G2 (demo: escritorio = web) | ✔ revalidada | 7 STL, Δ volumen 0,000 %, Δ caja 0,000 mm **[V]** |
| M1 (generar en el navegador) | ✔ salvo G3 | |
| M2 (visor y planos) | ✔ | |
| M3 (editores, probetas, perfiles) | ✔ salvo i18n | |
| Despliegue y pulido | Parcial | Pages, límites de malla y `WEB_mantenimiento.md` hechos; Chrome y Firefox probados **[R]**; Safari y móviles no |

### 2.2 Pruebas corridas en esta revisión **[V]**

| Prueba | Resultado |
|---|---|
| `pytest tests/test_webapi.py` (Python 3.14) | 18/18 |
| `afm demo` bajo Pyodide 314.0.8 (Node 22) | 28,7 s; igual al nativo |
| `web/tests/browser_dom.mjs` (36 pasos, motor simulado), galería y pruebas Node de la interfaz | pasan |
| `web/tests/engine_node.mjs` | **falla 1 chequeo**: espera solo `probetas.stl` y `.txt`, y el ZIP trae además `.3mf` y `.json` (desde `0d421b7`, 25/11) |
| 19 archivos de pruebas del motor, con las versiones de Pyodide | 183 pasan, 6 se saltan, 1 falla (`test_probes`: falta `lxml`) |
| `test_golden` completo (`AFM_GOLDEN_FULL=1`) | falla `belgrano` |

**No comprobado:** el sitio publicado (esta revisión no tuvo acceso a `github.io` ni a jsDelivr), el motor en Firefox o Safari, y la figura Sucre (no está en el repo).

---

## 3. Figuras reales

Medido en un contenedor Linux de 2 CPU (no en una PC de escritorio), por el mismo camino que usa la página (`EngineSession`). **[V]**

| Figura (`examples/`) | Triángulos | Estanca | Pyodide (Node) | Montón WASM | Nativo | Validación |
|---|---|---|---|---|---|---|
| Güemes | 10 684 | sí | 54,5 s | 322 MB | 10,0 s | pasa; igual a la dorada |
| Belgrano | 10 638 | sí | 39,8 s | 387 MB | 8,8 s | **falla** en los dos: 0,448 mm |
| Mickey | 6 447 | no | 40,3 s | 269 MB | 7,2 s | pasa; en Pyodide dos holguras difieren ≈0,01 mm de la dorada |
| Azurduy | 10 890 | no | 60,4 s | 322 MB | 8,3 s | **falla solo en Pyodide**: 0,448 mm |
| Egon (`.proyecto` real, con cabeza) | 23 772 | sí | 190,6 s | 464 MB | 38,8 s | **falla** en los dos: brazo izquierdo 0,447 mm; además brazo derecho 0,424 mm en Pyodide y cabeza 0,443 mm en nativo |

- El validador (`pipeline.validate`) acepta hasta el 90 % de la holgura pedida: 0,45 mm para 0,5 mm.
- La memoria no es hoy el límite que temía la v2: montón de WASM ≤ 464 MB (la memoria total de la pestaña no se midió).
- Las holguras de Mickey en Pyodide son las mismas que `PROGRESS.md` anota para Windows. La falla de Azurduy no se explica por la falta de `pymeshfix`: bloqueándolo en nativo, sigue pasando. Causa: **[P]**.

---

## 4. Fases

### A. Red de seguridad antes de publicar (P0, 0,5–1 día **[I]**)

Va primero porque protege los cambios de B y C.

**Hoy [V]:**
- `pages.yml` publica cada push a `main`; antes solo corre dos pruebas de JavaScript (`version_node`, `galeria_node`).
- La única prueba del motor dentro de Pyodide es el job `verify` de `manifold-wheel.yml`, que se dispara a mano. Por eso `engine_node.mjs` está rota desde el 25/11 sin que nada avise.
- `web-browser.yml` solo se activa con cambios en `web/` y usa un motor simulado.
- Ningún workflow corre `pytest` en los push a `main`: la suite en Linux solo está dentro de `windows-suite.yml` (rama `windows_msys2` o a mano).

**Hacer:**
1. Corregir la expectativa de `engine_node.mjs`.
2. Mover el job `verify` a un workflow reutilizable (`web-engine.yml`: `workflow_call`, `pull_request` y push) que se active con cambios en `src/`, `web/`, `scripts/` y `pyproject.toml`.
3. En `pages.yml`, que `deploy` dependa de ese job.
4. Un job Linux en Python 3.14 con las versiones de Pyodide: `test_webapi`, `test_engine_portability` y `test_golden` con `AFM_GOLDEN_FULL=1` (Belgrano ya no es `xfail`: arreglado en la fase B). Agregar `lxml` al extra `dev`.
5. Borrar el comentario viejo de `pages.yml` («Pages todavía no está habilitado»).

**Aceptación:** un commit que rompa el motor en Pyodide no llega a Pages; `engine_node.mjs` en verde en `main`.

### B. Holgura de Belgrano y Egon (P0, 0,5–2 días **[I]**)

**Ya anotado [R]:** `PROGRESS.md` tiene pendiente decidir Belgrano («tolerancia del chequeo o `compact`»), con un `git bisect` que apunta a `f3319dd` (17/11, `S.compact`, entró como «WIP sin verificar»).

**Lo que agrega esta revisión [V]:**
- La causa es la **re-soldadura** que hace `solids.compact` (`to_manifold(to_trimesh(mf))`), no `simplify` ni la decimación: soldar sin simplificar ya la reproduce.
- En Belgrano se compacta el torso (127 844 → 51 658 triángulos) y la holgura con el brazo baja de 0,4772 a 0,4481 mm, con el volumen casi igual.
- Egon también falla hoy, en nativo y en Pyodide.
- Sin compactar, Belgrano y Egon pasan en nativo (tardando entre 15 % y 55 % más).
- **Quitar la compactación no alcanza para la web:** sin ella, Azurduy en Pyodide da «torso: 2 componentes», y Belgrano tarda 75,6 s en vez de 39,8 s.

**Propuesta [I]:**
1. Que `compact` se verifique contra las piezas vecinas, como ya hace `_decimate_keeping_clearance`: medir `min_gap` antes y después.
2. Si la holgura bajó, volver a restar la cavidad al torso compactado (un booleano) y medir otra vez; si no alcanza, quedarse con la pieza sin compactar.
3. Probar la ida y vuelta en doble precisión: no se separó si pesa la unión de vértices o el redondeo a `float32`.

No conviene aflojar el umbral: Egon obligaría a bajarlo de 0,45 a unos 0,42 mm.

**Resultado (2026-12-09, rama `web_holgura_compact`) [V]:** la causa real era `trimesh.merge_vertices` dentro de `to_manifold(to_trimesh(mf))`, y la pieza afectada era el **torso** (el brazo mide 2 134 triángulos): unía vértices que coinciden en posición pero son distintos en la malla, y el torso de Belgrano ganaba 0,024 mm³ y su holgura con el brazo bajaba de 0,4772 a 0,4481 mm (no era `simplify`, ni `float32`). Arreglo: `solids._rebuild_exact` vuelve a armar el Manifold desde su propia malla (`to_mesh()`), sin unir ni mover vértices; con `simplify(1e-3)` la holgura queda idéntica (0,47722) y el torso baja igual a ~51 650 triángulos. `compact` además devuelve la pieza original si cambia la cantidad de componentes (Egon: una punta de 0,1 mm³ quedaba suelta). No hizo falta la propuesta 2 (volver a restar la cavidad) ni aflojar el umbral.
- Belgrano pasa (la dorada ya no es `xfail`; su tolerancia de holgura es 0,01 mm porque ahora el torso sí se decima dentro del límite de 0,02 mm de `_decimate_keeping_clearance`: baja hasta 0,0062 mm). Con la reconstrucción vieja la prueba dorada vuelve a fallar.
- Egon pasa en nativo: holguras ≥ 0,4772 mm. Sucre: `brazo_der` 0,4483 → 0,4675. Sigue sin validar por las paredes del bulón de codo (0,66 mm) y rodilla (0,69 mm) < 0,8 mm, que es un tema de diseño. En Pyodide, Sucre completa en 209,9 s (por el puente de la página, cabeza adjunta, CPU sin otra carga).
- **Velocidad de las articulaciones (rama `web_velocidad_dilatar`).** El log del Firefox del dueño (Dell Latitude 5320, sitio publicado) dio **373,6 s** para Sucre; rodilla 106 s y codo 119 s eran el 60 %. Causa: la suma de Minkowski de `dilate_anisotropic` y de `solids.dilate` deja ~5 veces más triángulos de los que la forma necesita, y el barrido une ~20 copias rotadas de esa malla (500 000 triángulos de salida). `Manifold.simplify()` sin tolerancia (solo quita vértices redundantes, no mueve la forma) la deja en ~170 000 y la unión pasa de 9,7 s a 2,9 s en nativo. Mismo proyecto de Sucre (con `tongue_t` 2,0) por el puente en Pyodide: 255 s → **176 s** (rodilla 57 → 32 s, codo 91 → 38 s). Con simplificar con tolerancia (0,01 mm) se gana otro tercio pero la holgura cambia 0,004 mm: no se hizo.
- **Paridad de la reparación de mallas (rama `web_reparar_sin_meshfix`).** El segundo log del dueño (sitio publicado con la velocidad ya incluida) dio 508,6 s, con la cabeza al «0 %» del cuello (escala ×57) y la cabeza flotando sobre el torso en la vista previa. Causa: **Pyodide no tiene `pymeshfix`**, así que `meshio.repair` pasaba directo a la voxelización, que dejaba una cabeza de 130 000 triángulos y 3410 mm³ (nativo: 16 000 y 2735 mm³, 73 %). Se reprodujo en nativo desactivando `_meshfix`. La cabeza de Sucre tiene 4 bordes abiertos (36, 14, 14 y 5 vértices) y 27 aristas de 3 o 4 caras. Arreglo: `meshio._pyfix` (quita la cara que sobra de las aristas de 3 caras, separa pellizcos y cierra los bordes con la triangulación de menor área) entre `pymeshfix` y la voxelización; mismo criterio de volumen (≤ 2 %). Bajo Pyodide la cabeza da 2733,49 mm³ (igual al nativo sin `pymeshfix`), 73 % y el torso 8153,85 mm³ (antes 8314); total 164,6 s. Esto es lo que la puerta G2b (cinco figuras reales, mismo veredicto) debía atrapar: ninguna figura de las pruebas tenía una malla abierta que `pymeshfix` tuviera que arreglar.
- **Calibración en el log (rama `web_calibracion`).** Los logs del Firefox del dueño dieron 373,6 s, 508,6 s y 583,4 s con código cada vez más rápido: en Node, tres generaciones seguidas dan 157, 151 y 145 s. Para no adivinar, «Generar» y la demo escriben «Calibración antes/después» (numpy, bucle de Python, memoria WASM, hilos), con la referencia de Node. Si la calibración sale 4 veces peor que la referencia, el equipo iba lento; si es normal y la generación tarda, es el código.

**Aceptación:** las cinco figuras pasan en nativo y en Pyodide; `test_golden` completo en verde (una dorada se regenera solo si la diferencia queda explicada).

### C. Tiempo de generación, G3 (P0, 2–5 días **[I]**, la de mayor incertidumbre)

El criterio único de la v2 («≤ 60 s con una figura real») mezcla casos muy distintos. Propuesta, **medida en el navegador real (Firefox ESR)** y no en CI:

| Puerta | Caso | Meta | Hoy |
|---|---|---|---|
| G3a | sin articulaciones, ≤ 12 000 triángulos | ≤ 60 s | 40–60 s en Node **[V]**; en Firefox **[P]** |
| G3b | rodilla + codo + cintura (tipo Sucre) | ≤ 300 s, a confirmar | 1307 s (16/11) **[R]** |
| Memoria | cualquiera | ≤ 1,5 GB | montón WASM ≤ 464 MB **[V]**; total **[P]** |

**Dónde se va el tiempo [V]** (muñeco de la demo + rodilla, codo y cintura: 22,2 s en nativo, 92,8 s en Pyodide):
- sumas de Minkowski (`solids.dilate`, `joints.dilate_anisotropic`): 36 s, ≈39 %;
- `joints.rod_extent`: 15 s, ≈16 %;
- por etapa: codo 27,7 s, validación 18,8 s, rodilla 12,8 s, cintura 7,8 s.

**Hacer, en este orden:**
1. **`rod_extent`.** Hoy hace un booleano cada 0,25 mm (hasta 30 mm por lado). Un prototipo con un booleano largo por lado, que confirma desde la primera rodaja dudosa, dio los mismos valores y bajó de 1,4–1,5 s a 0,01–0,03 s por llamada en nativo **[V, solo 2 llamadas]**. Falta probar el caso que devuelve `None` y el parámetro `above`.
2. **Botón «Cancelar».** ✔ hecho en la rama `web_cancelar` (2026-12-10): termina el worker, rechaza lo pendiente y crea uno nuevo; la acción siguiente vuelve a iniciar el motor y a cargarle el STL y los adjuntos. Cubierto por `browser_dom.mjs` (con motor simulado; falta probarlo con Pyodide real en un navegador).
3. **Volver a medir Sucre** con el sitio actual: el último log es anterior a la compactación y a los plugins de articulación.
4. **Minkowski.** Los operandos son chicos (380–1 000 triángulos), pero cada llamada cuesta 0,5–1,8 s en nativo. Probar menos segmentos de esfera u otra forma de dilatar esos sólidos, comparando con las doradas **[P]**.
5. **Validación y exportación de Sucre** (559 s y 321 s **[R]**): perfilar chequeo por chequeo y buscar de dónde salen las piezas de cientos de miles de triángulos antes del tope de exportación.
6. **Silueta automática.** Con `belgrano_lq_rsized.stl`, la del brazo tarda 48 s en nativo (0,4 s con la versión segmentada) **[V]**. Es el camino normal al marcar un miembro con 3 puntos: medirlo en Pyodide **[P]**.

**Aceptación:** el caso de prueba baja de 93 s a ≤ 80 s sin cambiar las doradas; Sucre medido de nuevo; «Cancelar» cubierto por `browser_dom.mjs`.

### D. Proyectos de escritorio en la web (P1)

Probado con `EngineSession` **[V]**:

| El `.proyecto` usa | En la web hoy |
|---|---|
| color por roles | error: falta `figura.roles.npz` |
| color desde un FBX (`color.source_path`) | **se ignora sin aviso** |
| pieza de catálogo (`parts`) | error que pide `--catalogo RUTA` |
| mano estándar (`hand`) | error: la ruta del escritorio no existe |
| cabeza de reemplazo (`head.replacement_path`) | ídem |
| accesorio de catálogo (`accesorios`) | error: la carpeta no es un catálogo |

Además, la página no tiene editor de rodilla y codo (funcionan si el `.proyecto` los trae), ni impresión sin soportes, ni color **[V]**.

- **D1 (0,5 día [I]):** al abrir el proyecto, decir en la página qué no admite la versión web, con un caso en `test_webapi.py` por fila. **Aceptación:** ningún caso termina en un mensaje de línea de comandos ni ignora el color en silencio.
- **D2 (3–6 días [I], solo si el alcance lo pide):** adjuntar los archivos referidos (un ZIP con el proyecto y sus recursos) y reescribir las rutas en memoria.
- **Estado (2026-12-09, rama `web_archivos_ref`): D1 y D2 hechos.** Elegido el alcance «flujo completo». En vez de un ZIP, la página tiene un selector «Archivos que cita el proyecto» y adjunta por nombre de archivo (`EngineSession.add_files`, `project_files`; espejo en `web/refs.js`). Cubre `head.replacement_path`, `hand.path` y `foot.path` (con su `.mano.json`, opcional). `parts` y `accesorios` **bloquean** con un mensaje (cambiarían la figura y la web no tiene el catálogo); el color (`color`, `replacement_color_path`) se quita y **avisa**. Sucre con su cabeza adjunta: 241 s en Pyodide/Node. Falta medir en Firefox.
- **Mano y pie adjuntos bajo Pyodide (2026-12-11).** ✔ `web/tests/engine_node.mjs`: el pie estándar se extrae dentro de Pyodide (922,1 mm³, igual al nativo), se adjunta con su `.mano.json` y el muñeco se genera con unión «solape» (45 s) y «giro» (74 s): valida, una sola componente por pieza y volúmenes iguales al nativo (Δ 0,00 %); el pie «giro» queda libre y cautivo. Sin el archivo adjunto el error dice cuál adjuntar. La mano no se puede cortar en el muñeco (el brazo cuelga pegado al torso y el plano parte el cuerpo por la mitad), así que se prueba `apply_hand` con la figura de brazos horizontales de `tests/test_hand_place.py`: extraer, guardar, pegar en otro modelo, estanca y soldada (mano 554,5 mm³, cuerpo 20 067,9 mm³, igual al nativo). Falta una figura real con mano estándar de punta a punta en la página.

### E. Primera carga y versiones (P1, 0,5–1 día **[I]**)

- Primera visita **[V, tamaño de los archivos]**: núcleo de Pyodide 13,5 MB + 22 paquetes 40,9 MB. El `networkx` de Pyodide arrastra matplotlib y fontTools; scikit-image (9,5 MB) solo hace falta para `swept_offset` y el color.
- Sin scikit-image, e instalando `networkx` sin sus dependencias: 6 paquetes, 20,1 MB, y la demo sale idéntica **[V]**. Falta cargar scikit-image bajo demanda.
- `trimesh` y `python-i18n` se instalan desde PyPI **sin versión** (`web/config.js`), y `trimesh` publicó 8 versiones desde junio **[V]**. Fijarlas: hoy una publicación ajena puede romper el sitio sin ningún commit.
- `THIRD_PARTY.md`: el sitio distribuye `fast-simplification` (MIT), que solo figura en la sección de Windows.

**Aceptación:** primera carga ≤ 35 MB, con la demo y las cinco figuras sin cambios; versiones fijas.

### F. Funciones de escritorio que faltan (P2, después de decidir el alcance)

Editor de rodilla y codo, impresión sin soportes, color, catálogo, i18n de la página, Safari y móviles, modo offline. Se estiman cuando se sepa cuáles entran.

**Catálogo y color (decidido 2026-12-11).** El dueño necesita el color y el 3MF de Bambu; su catálogo vive en `fschpp/action_figures` (paquete `heroes-america-wave-1`, línea `proceres-127`, ~25 MB con sus `.colorrgb.npz`) y el índice en `fschpp/afm-catalog-index` (solo metadatos; los zips van en Releases). Dijo que la web podría leer el catálogo de una carpeta del cliente.

*Hallazgo que abarata todo:* el catálogo es una carpeta (`linea.json`, `paleta.json`, `piezas/`, `figuras/` o `recetas/`) y `afm armar` arma la figura de una receta leyendo solo del disco, con color (roles + paleta, o los `.colorrgb.npz`) y 3MF de Bambu. Los módulos de color usan solo numpy, zlib y Pillow, que Pyodide ya trae; no hace falta FBX (los 25–50 MB de FBX son de otro camino, el de color desde textura, que Sucre no usa). Portar es copiar la carpeta al disco en memoria y correr el mismo motor.

- **F1 ✔ (motor, 2026-12-11, rama `web_k`).** `EngineSession.add_catalog / catalog_info / armar` y el puente `addCatalog / catalogInfo / armar` en `web/engine.js`. Un único arreglo de WebAssembly: en 32 bits `np.repeat` no acepta contadores de 64 bits (`colorsrc.py`, `colorwarp.py`, `colorbake.py`). Pruebas: `tests/test_webapi_catalogo.py` (13, nativas), `engine_node.mjs` (catálogo de ejemplo del repo bajo Pyodide) y la puerta **G2c**.
- **G2c ✔ (local).** `tools/g2c_color.py` + `tools/g2c_color.mjs`: Sucre desde la receta del catálogo real, con 3MF de Bambu, nativo contra Pyodide: mismos 58 archivos, mismos 8 colores del 3MF (Δ de área ≤ 0,21 puntos), Δ volumen ≤ 0,028 %, mismo veredicto. Costo bajo Pyodide en Node: 325–343 s (113 s en nativo), **1,8 GB de memoria WASM**, 54 MB de salida sin comprimir (zip de 15,4 MB). Job `color` de `web-engine.yml` (no bloqueante hasta verlo estable en GitHub).
- **F2 ✔ (UI, 2026-12-12, rama `web_l`).** Sección «Armar desde un catálogo» de la página: `<input webkitdirectory>` (anda en Firefox), lista de figuras (recetas de `figuras/` y `recetas/`), un selector de color por rol de la paleta (parte del color de la receta, `paleta_override`, y manda solo lo que el usuario cambió), opciones del 3MF de Bambu (colores máx. 1–16, área mín. 0–100 %) y descarga del ZIP. Lógica pura en `web/armar.js` (`web/tests/armar_node.mjs`, 8 pruebas); `catalog_info` devuelve también los roles de `paleta.json`; mensajes `add_catalog` (por lotes de ≤ 16 MB) y `armar` en el worker. Solo viajan al motor json, stl y npz (nada de `.git`, vistas previas ni README); archivos de más de 75 MB se saltean con aviso y el catálogo entero se limita a 300 MB. «Cancelar» mata el worker y la próxima vez se reenvía todo el catálogo. Pruebas de DOM en `browser_dom.mjs` (paso nuevo, motor simulado) y el job de CI de `armar_node.mjs`. Sin vista de pose (necesita el flujo de STL).
- **F3 ✔ (2026-12-12, rama `web_m`).** Campo «Repositorio de GitHub» (por defecto `fschpp/action_figures`; acepta `dueño/repo[@rama]` y URLs de github.com) y botón «Bajar de GitHub» en la sección de armado. `web/github.js`: lista los archivos con la API (`api.github.com/repos/…/git/trees/<rama>?recursive=1`; sin sesión son 60 pedidos por hora por red, uno o dos por catálogo) y baja solo lo que usa el motor de `raw.githubusercontent.com` (CORS abierto; los zips de Releases no lo tienen), de a 6. Valida nombres, rechaza árboles cortados, catálogos de más de 300 MB y archivos de Git LFS, y comprueba el tamaño de cada archivo. Mensajes claros para repositorio inexistente, límite de pedidos y falta de red. Pruebas: `web/tests/github_node.mjs` (11, con `fetch` falso) y un paso nuevo de `browser_dom.mjs` con GitHub simulado. **Sin ver contra GitHub real** (el sandbox no llega a esas direcciones). Sigue sin tocar la galería (`catalogo/`), que apunta a los zips.
- **Riesgos de F.** Memoria: 1,8 GB de heap WASM para Sucre; el tope de WebAssembly de 32 bits es 4 GB, pero una pestaña con 2 GB es frágil en equipos justos: medir en el Firefox del dueño y, si hace falta, bajar `MAX_SAMPLES` o el `texel_mm`. Tiempo: ~3× el nativo, como el resto del motor. La receta de Sucre del catálogo **no valida** ni en nativo con este motor (caderas a 0,90 mm < 1,00 mm, paredes del bulón del codo 0,65 mm, cintura con interpenetración): es un tema del catálogo/línea, no del port; la puerta compara que Pyodide dé lo mismo que nativo, también en el veredicto.

### G. Interfaz parecida a la del escritorio (pedido el 2026-12-13)

> **Lista completa de lo que falta (2026-12-14):** [`PLAN_paridad_web_escritorio.md`](PLAN_paridad_web_escritorio.md) — 149 funciones del escritorio, 26 ya en la web, con prioridad, esfuerzo y orden de trabajo (H1–H9). Lo que esta sección dejó «fuera» (tipo de articulación por lugar, corregir tolerancias, altura del corte, clic del brazo…) está ahí con su fila.

El dueño pidió que la interfaz y la usabilidad de la web se parezcan al programa de escritorio (`docs/tutorial_gui.md`). Alcance elegido: **armazón del escritorio + cubo de vista + deshacer/rehacer + abrir/guardar proyecto**, con «Catálogo» como paso aparte (probetas y perfiles quedan como pasos secundarios del riel). Tres entregas:

- **G1 ✔ (armazón, 2026-12-13, rama `web_o`).** Barra superior (menú «Abrir ▾» con STL, proyecto, demo y catálogo; «Exportar» = el ZIP generado), visor a la izquierda (el editor de siluetas y el de recortes ocupan su lugar mientras están abiertos), barra lateral con el **riel de pasos** (Figura, Planos, Miembros, Recortes, Generar · Catálogo, Probetas, Perfiles) con los íconos de estado del escritorio (○ pendiente, ✓ listo, ⚠ falta algo, ⟳ desactualizado, ▶ listo para generar) y barra de estado abajo (mensaje del visor, progreso, «Cancelar», registro plegable, versión). El paso queda en la dirección (`#planos`), el aviso amarillo «La figura generada quedó desactualizada» con «Generar de nuevo» sale de comparar lo pedido ahora con lo pedido en la última generación. Mismos ids y mismas funciones: nada nuevo en el motor. Pruebas: `browser_dom.mjs` (41 pasos; un ayudante abre el paso de cada control como lo haría una persona y un paso nuevo prueba el armazón) y `browser_cancel_real.mjs`. No hay un paso «Parámetros» (la web no edita parámetros; los perfiles cubren ese lugar).
- **G2 ✔ (cubo de vista y «Encuadrar», 2026-12-13, rama `web_p`).** Cubo CSS 3D en la esquina del visor (`web/viewcube.js`): gira con la cámara (el visor entrega sus ejes con `cameraBasis()` y avisa con `onCamera`), un clic en una cara lleva a esa vista (agrega «Abajo») y «Encuadrar» (`fit()` en `viewer.js`) recentra la figura y vuelve el zoom sin cambiar la dirección. Los botones de vista de antes quedan en un plegable «Vistas (sin cubo)» para teclado y pantallas táctiles. Matemática pura probada en `web/tests/viewcube_node.mjs` (6) y un paso nuevo de `browser_dom.mjs` (gira con el ratón, clic en una cara, zoom con la rueda y «Encuadrar» devuelve la misma imagen; 42 pasos). El STL «pesado» del stub tarda ahora 1,5 s: el visor más grande dibuja por software y hacía perder la carrera de la prueba.
- **Guía de uso de la web ✔ (2026-12-13, rama `web_t`).** `docs/tutorial_web.md`: barra superior, riel de pasos, flujo típico, qué no está todavía respecto del escritorio y qué hacer si algo falla; enlazada desde el README. Sobre la primera carga (≈54 MB): se decidió **no** sacar `networkx` por su cuenta (tamaño contra riesgo en rutas de trimesh que no se probaron con las figuras del dueño) y cargarlo en segundo plano casi no gana; queda como decisión del dueño.
- **G5 ✔ (opciones de exportación de «Generar», 2026-12-13, rama `web_s`).** El «Generar» del escritorio tiene «Opciones de exportación» y la web no las ofrecía: exportaba siempre sin orientar (de pie), mientras que el escritorio trae **«Apoyar las piezas en la cama»** activada por defecto. Ahora `EngineSession.build(…, orient, flat, fill_hip)` y `armar(…, orient, flat, fill_hip)` pasan esas opciones a `cli.run`/`run_armar` (el corte de «sin soportes» es `Params.flat_depth`, ya editable en «Parámetros → Sin soportes»), el puente (`engine.js`, `worker.js`) las lleva y el panel «Generar» tiene tres casillas como las del escritorio: apoyar en la cama (activa), imprimir sin soportes (solo con la anterior) y rellenar los muslos (solo con «sin soportes»). Valen también para «Armar desde un catálogo»; cambiarlas deja la figura desactualizada (cambia el ZIP). **Cambio de comportamiento:** la web ahora exporta por defecto apoyada en la cama, igual que el escritorio (desmarcar la casilla da la salida de antes). Pruebas: `tests/test_webapi.py` (+1: orient y flat llegan al export del motor), `browser_dom.mjs` 45 pasos (paso nuevo), `browser_cancel_real.mjs` 4 ✓ con Pyodide real (ya con la orientación activa). Quedan fuera: «Corregir tolerancias automáticamente» (vive en `Session.build`, no en `cli.run` que usa la web), «Ajustar la altura del corte» con vista y «Ajustar el clic del brazo».
- **G4 ✔ (paso «Parámetros», 2026-12-13, rama `web_r`).** Faltaba el paso del escritorio con los ~45 parámetros (holgura, rebaba, pose sentada, pasadores, clic, rodilla/codo, cintura, mano y pie). `afm.webparams` genera `web/param_fields.json` (49 campos con etiqueta, ayuda, grupo, rango, paso y valor por defecto, tomados de `gui.controller.PARAM_FIELDS` y `gui.param_meta`, que no dependen de GTK); `tests/test_webparams.py` falla si el archivo queda desactualizado (`python -m afm.webparams` lo regenera). La página lo lee como archivo estático, así que el formulario funciona sin cargar Pyodide: nueve grupos plegables como en el escritorio, búsqueda por palabras sin acentos, ↺ por fila y «Restablecer todos». Los cambios (`edits.params`) entran al historial de deshacer, a la huella de «figura desactualizada», a «Guardar proyecto» y a «Generar»; `web/params.js` (`withParams`) los escribe en `project.params` completando los pasadores con sus cuatro medidas. Lo que el proyecto abierto ya trae es la base (no cuenta como cambio); aplicar un perfil descarta los cambios hechos a mano. Pruebas: `web/tests/params_node.mjs` (9), `tests/test_webparams.py` (3), `tests/test_webapi.py` (+1: el motor usa lo que escribe la página), `browser_dom.mjs` 44 pasos y `browser_cancel_real.mjs` 4 ✓. Quedan fuera (también sin decidir): el «tipo de articulación por lugar» (`Params.joints`) y la vista previa de la articulación.
- **G3 ✔ (deshacer/rehacer, abrir y guardar proyecto, 2026-12-13, rama `web_q`).** Barra superior con ↶ ↷ (también Ctrl+Z, Ctrl+Mayús+Z y Ctrl+Y fuera de los campos): el historial toma una foto de lo elegido en el visor (planos, coronilla, frente, siluetas, recortes) cada 250 ms y rehacer/deshacer vuelve a dibujar los planos; se desactivan con un editor 2D abierto o una acción en curso. «Guardar proyecto» baja `<stl>.proyecto` en el formato del escritorio (el proyecto abierto más lo elegido en el visor). Como en el escritorio, con solo el STL se crea un **proyecto nuevo** con los valores por defecto (`EngineSession.new_project`), también desde «Abrir ▾ → Proyecto nuevo»; abrir un proyecto o un STL borra lo elegido y el historial. Pruebas: `tests/test_webapi.py` (+2, 26 ✓), `browser_dom.mjs` 43 pasos (paso nuevo de G3; tres pasos viejos adaptados a «el STL solo alcanza»), `browser_cancel_real.mjs` 4 ✓ con Pyodide real; con el motor real y sin proyecto la figura sin miembros se genera en 1,5 s.

---

## 5. Puertas

| Puerta | Criterio | Estado |
|---|---|---|
| G0 | motor y doradas en 3.14 con las versiones de Pyodide, en CI | parcial (fase A) |
| G1 | `manifold3d` opera en el navegador | ✔ |
| G2 | demo: Pyodide = nativo | ✔ |
| **G2b** (nueva) | cinco figuras reales: mismo veredicto en Pyodide y en nativo, Δ volumen ≤ 0,2 % (el presupuesto de decimación del motor; ver abajo) y Δ holgura ≤ 0,015 mm (la tolerancia ya aceptada para Windows) | ✔ `tools/g2b_figuras.py` + `.mjs`: Güemes, Belgrano, Mickey, Azurduy y Egon; falta verlo correr en GitHub (job `figuras`, no bloqueante) |
| **G2c** (nueva) | figura desde un catálogo real con color y 3MF de Bambu: mismos archivos, mismo veredicto, Δ volumen ≤ 0,2 %, mismos colores del 3MF con Δ de área ≤ 1 punto | ✔ `tools/g2c_color.py` + `.mjs` con Sucre y `fschpp/action_figures`; falta verlo correr en GitHub (job `color`, no bloqueante) |
| G3a / G3b | fase C | [P] / ✘ |
| **G4** (nueva) | no se publica sin las pruebas del motor en verde | ✔ en la rama `web_ci_antes_deploy` (`web-engine.yml`); falta verlo correr en GitHub |

**G2b: resultados y por qué 0,2 %.** Güemes 55,8 s, Belgrano 49,2 s, Mickey 39,1 s, Azurduy 51,0 s y Egon 191,2 s bajo Pyodide en Node (heap WASM 269–387 MB). Las cinco dan el mismo veredicto (`ok`, problemas, piezas y componentes) que en nativo. Δ volumen: Güemes 0,000 %, Belgrano 0,029 %, Mickey 0,000 %, Azurduy 0,000 %, Egon 0,140 %; Δ holgura máxima 0,0102 mm (Mickey). El 0,1 % original fallaba solo en Egon: su torso se decimó distinto (103 778 triángulos en nativo contra 42 374 en Pyodide), porque `compact` y `cap_export_triangles` aceptan hasta 0,2 % de cambio de volumen y cada plataforma decide por separado en piezas grandes. Por eso el criterio pasó a 0,2 %: es el presupuesto del propio motor, no una holgura nueva.

---

## 6. Riesgos

| # | Riesgo | Mitigación |
|---|---|---|
| R1 | Corregir `compact` mueve las doradas | regenerarlas solo con la diferencia explicada |
| R2 | El navegador es bastante más lento que Node o el nativo (Sucre, «Validando»: ×9 sobre el nativo **[R]**) | medir G3 siempre en el navegador real |
| R3 | Una versión nueva en PyPI o una caída del CDN rompe el sitio | fijar versiones; valorar servir todos los wheels desde Pages |
| R4 | Pyodide 315 (hoy en alfa) cambia Python o la ABI | no actualizar hasta que sea estable; recompilar los dos wheels |
| R5 | `manifold3d` y `fast-simplification` siguen sin wheel Pyodide en PyPI | mantener los propios |
| R6 | El navegador descarta la pestaña o se queda sin memoria en una generación larga | fase C; aviso en la página mientras genera |
| R7 | Safari y móviles con menos memoria | escritorio primero |

---

## 7. Preguntas abiertas

1. **[P]** ¿La web es para el flujo completo de las figuras propias o una demo pública? Decide D2 y F.
2. **[P]** ¿Qué funciones de escritorio tienen que estar en la web, y en qué orden?
3. **[P]** ¿Cuánto es aceptable esperar por una figura con articulaciones? (meta de G3b)
4. **[P]** Para la fase C: el STL y el `.proyecto` de Sucre, o un log actual de la página.
5. **[P]** ¿Hace falta modo offline?

---

## 8. Cómo se comprobó

- Código, workflows y notas de `main` `32eed41`.
- Contenedor Linux de 2 CPU: Node 22 con el release oficial de Pyodide 314.0.8 y los wheels propios de los Releases; Python 3.14 con las versiones de Pyodide; Chromium sin ventana para la interfaz.
- PyPI (versiones de `trimesh`, `manifold3d` y `fast-simplification`) y releases de Pyodide: 314.0.8 sigue siendo la última estable.

## Apéndice: fallas fuera del port (también afectan al escritorio) **[V]**

- Fallan tres pruebas de color: `test_color_cases::test_catalog_piece_is_sin_origen_and_gray`, `test_color_cases::test_report_lists_sin_origen_pieces` y `test_color_catalog_head::test_head_fbx_that_does_not_fit_is_reported_and_the_head_stays_flat`. Las dos primeras empiezan a fallar con `f0da0c5` (4/12); la tercera ya estaba anotada en `PROGRESS.md` antes de ese commit.
- `test_probes::test_probe_files_ship_stl_3mf_table_and_manifest` necesita `lxml`, que no está en el extra `dev`.
