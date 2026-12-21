# Plan: paridad de la web con la interfaz de escritorio

Repo: https://github.com/fschpp/action_figure_maker_stl
Pedido del dueño (2026-12-13): «fijarse qué otra función de la GUI no existe en la web, hacer una lista de cada función que falta y escribirla en un plan, tiene que ser lo más similar posible».

**Versión:** 2.4 — 2026-12-21 (entrega H4d: simulación del giro del hombro y la cadera), sobre `main` `100bd05`; v2.3 2026-12-20 (entrega H4c: pasador del cuello y de la cintura) sobre `9f9f261`; v2.2 2026-12-20 (entrega H4b: imán y mapa de calor del pasador) sobre `77768ec`; v2.1 2026-12-20 (entrega H4a: pasador del hombro y la cadera sobre su cara de corte) sobre `62e4de2`; v2.0 2026-12-20 (entrega H3d: 2.ª y 3.ª silueta por miembro) sobre `deee524`; v1.9 2026-12-19 (entrega H3c: rodilla y codo con 3 puntos) sobre `feb492d`; v1.8 2026-12-19 (entrega H3b: «Empezar desde el contorno» y tipo de articulación por lugar) sobre `2f13bef`; v1.7 2026-12-19 (entrega H3a: planos paralelos al piso, miembros desde la simetría y «Corte a») sobre `8da21f0`; v1.6 2026-12-18 (entrega H2b: barra contextual del visor y lista de planos) sobre `a3f225a`; v1.5 2026-12-17 (entrega H1b parte 2: idioma de los mensajes del código y del motor) sobre `bbe3163`; v1.4 2026-12-16 (H1b parte 1: textos fijos y parámetros) sobre `2c491c2`; v1.3 2026-12-15 (entrega H2) sobre `b4fbe34`; v1.2 2026-12-15 (entrega H1) sobre `a47a2f8`; v1.1 2026-12-14 (decisiones del dueño y entrega H0) sobre `a2e7ebf`; v1.0 2026-12-13 sobre `aeda4df` (G1–G5 mergeados + guía `tutorial_web.md`).
**Marcas:** **[V]** comprobado en el código o medido en esta revisión · **[I]** inferido, a validar · **[P]** pendiente de decidir o medir.
**Estado:** ✔ la web ya lo tiene · ◐ lo tiene a medias · ✘ no existe en la web.
**Prioridad:** **P0** sin esto la salida de la web difiere de la del escritorio o el flujo no se puede completar · **P1** flujo diario del dueño (héroes de la línea Próceres, color Bambu, Firefox) · **P2** comodidad y parecido · **P3** avanzado o poco usado.
**Esfuerzo [I]:** **S** ≤ 0,5 día · **M** 1–2 días · **L** 3–5 días · **XL** más de una semana. Incluye pruebas.

---

## 1. Resumen

El escritorio tiene **~35 000 líneas de GUI** (`src/afm/gui/`, 61 módulos) y el flujo de 7 pasos de `docs/tutorial_gui.md`. La web ya cubre el flujo principal: abrir STL y proyecto, marcar coronilla, frente y planos de brazo, pierna, cabeza y cintura, siluetas, recortes, los 49 parámetros, generar con las opciones de exportación, armar desde un catálogo con color y 3MF de Bambu, probetas y perfiles, deshacer y guardar proyecto. Esto es lo que **no** existe:

| Área | Funciones del escritorio | ✔ | ◐ | ✘ | Qué pesa más |
|---|---|---|---|---|---|
| Cabecera y ventana (HDR) | 9 | 6 | 2 | 1 | cambios sin guardar, idioma, arrastrar y soltar |
| Figura (FIG) | 9 | 4 | 2 | 3 | altura de la figura, espejo en vivo, voladizos |
| Planos (PLA) | 26 | 10 | 6 | 10 | simetría automática, «Corte a», cabeza/mano/pie estándar |
| Miembros (MIE) | 13 | 7 | 4 | 2 | pasador sobre la cara de corte, 2.ª silueta, silueta automática |
| Parámetros (PAR) | 6 | 3 | 2 | 1 | vista previa de la articulación |
| Recortes (REC) | 4 | 3 | 0 | 1 | recorte de torso asimétrico |
| Generar (GEN) | 9 | 3 | 3 | 3 | corregir tolerancias, altura del corte, clic del brazo, Bambu de una figura |
| Catálogo (CAT) | 30 | 3 | 1 | 26 | catalogar, guía de cortes, administrar, héroe nuevo |
| Color y retoque (COL) | 10 | 1 | 3 | 6 | retocar color, paleta, roles desde FBX |
| Accesorios (ACC) | 12 | 0 | 1 | 11 | agarre, armas, cabalgadura, montura |
| Visor y ayudas (VIS) | 14 | 4 | 9 | 1 | teclado (Intro, flechas, `M`, `H`), Estado clickeable |
| Compartir y extensiones (EXT) | 7 | 2 | 0 | 5 | explorar en línea ya existe aparte; instalar, publicar, plugins |
| **Total** | **149** | **46** | **33** | **70** | |

**Lo que cambia la estimación [V].** De los 61 módulos de `src/afm/gui/`, **42 se importan sin GTK** (probado con `sys.modules["gi"] = None`): `controller`, `session`, `figure_builder`, `catalog_manager`, `catalog_import`, `retouch_session`, `retouch_editor`, `palette_editor`, `roles_wizard`, `hero_wizard`, `weapon_session`, `ride_pick`, `mount_pick`, `import_zip`, `publish`, `installed_packages`, `step_state`, `picking`, `param_meta`, `render`… Solo las ventanas (`*_window.py`, `window.py`, `widgets.py`, `progress_panel`, `param_diagram_view`…) necesitan GTK. Y **`Controller()` se instancia sin GTK** (470 miembros públicos, modo `Mode.VIEW`). O sea: casi toda la *lógica* de lo que falta ya está escrita y probada (`tests/test_gui_*.py`); lo que falta es la *vista* en HTML y el puente al worker. Esa es la base de «lo más parecido posible»: mismo código, no una segunda implementación que se desvíe.

**Lo que NO se resuelve con una ventana nueva.** Abrir un `.proyecto` hecho en el escritorio **ya funciona** con todo lo que el proyecto cita (rodilla, codo, pasadores, cabeza, mano y pie estándar, agarre, armas…): el motor lo genera. Lo que falta en casi todas las filas de abajo es **crear o editar eso desde la página**. Por eso el orden recomendado (§4) pone primero lo que cambia la salida y lo que protege el trabajo, y deja lo de catálogo avanzado para el final.

---

## 2. Principios para «lo más parecido posible»

1. **Misma lógica, otra vista.** Cada función se hace llamando al mismo código que usa el escritorio (`Controller`, `Session`, `figure_builder`, `catalog_manager`…) y no escribiendo otra versión en JavaScript. Excepción: lo que es puro dibujo o puntería (ray-casting del clic, cubo de vista) ya vive en JS y se queda.
2. **Mismos nombres, mismo orden, mismas ayudas.** Los textos salen de `afm.i18n` (`tr()`), no se reescriben: se exportan a un JSON como se hizo con `param_fields.json` (`afm.webparams`) y un test falla si el archivo queda viejo. Así el texto de la web y el del escritorio no se separan, y el idioma sale casi gratis (HDR-7).
3. **Mismo estado.** Cada paso del riel usa `gui/step_state.py` para el ícono (○ ✓ ⚠ ⟳ ▶) y «Siguiente pendiente»; no se calcula aparte.
4. **Mismas teclas.** Retroceso/Supr (deshacer un punto), Esc, Intro (cerrar polígono), flechas del pasador (0,1 mm; Mayús 1 mm), `M` (imán), `H` (mapa de calor), Ctrl+Z/Y. La lista sale de `window._on_key` (§3.VIS).
5. **Lo que el navegador no puede, se dice.** Sin hilos reales ni acceso al disco: «Guardar» sobrescribiendo un archivo no existe en Firefox (solo se descarga); el color FBX pesa decenas de MB; Safari y móviles quedan fuera. Cada fila lo marca.
6. **Nada se promete sin prueba.** Cada entrega lleva su prueba en `tests/test_webapi*.py` (nativa), `browser_dom.mjs` (DOM) y, si toca el motor, `browser_cancel_real.mjs` o `engine_node.mjs` con Pyodide real. Las puertas de comparación nativo/Pyodide (G2b, G2c) se repiten donde cambie la salida.

---

## 3. Inventario, función por función

Cada fila: **función del escritorio** (con el módulo donde vive) · **web hoy** · **prioridad / esfuerzo** · **cómo**. «Motor» = método nuevo de `EngineSession` en `src/afm/webapi.py` + mensaje en `web/engine.js` y `web/worker.js`; «vista» = HTML/JS en `web/`.

### HDR — Cabecera y ventana (`window.py`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| HDR-1 | **Abrir ▾**: Abrir STL, Abrir proyecto, Armar desde catálogo | ✔ (más «Figura de demostración») | — | — |
| HDR-2 | **Deshacer / rehacer** (50 pasos, Ctrl+Z / Ctrl+Mayús+Z / Ctrl+Y) | ✔ (G3) | — | La web guarda fotos de lo elegido cada 250 ms; el escritorio guarda el proyecto entero (`gui/history.py`, 64 MB). Cuando entren acciones que cambian el proyecto (PLA-*, MIE-*), conviene pasar a fotos del `Project` completo como el escritorio. |
| HDR-3 | **Exportar** (genera y guarda las piezas) | ✔ (`#export-top`, ZIP) | — | — |
| HDR-4 | **Guardar** (sobrescribe el proyecto abierto) y **Guardar como** (copia con otro nombre) | ◐ solo baja `<stl>.proyecto` | P2 · S | Pedir el nombre antes de bajar («Guardar como…») y recordar el último. El navegador del dueño (Firefox) **no** tiene File System Access API: sobrescribir en el sitio no es posible; se dice en la ayuda. En Chrome se puede ofrecer con `showSaveFilePicker` **[I]**. |
| HDR-5 | **Título con `*`** y aviso de «cambios sin guardar» al nuevo/abrir/cerrar (`gui/test_gui_dirty`) | ✔ (H2: título `*nombre — …`, `beforeunload`, confirmación al abrir STL/proyecto y «Proyecto nuevo»; «Guardar proyecto» limpia el `*`) | ~~P1 · S~~ | Comparar `edits` + parámetros con lo último guardado (ya existe la «huella» de figura desactualizada); `document.title` con `*`; `beforeunload` y confirmación en «Proyecto nuevo»/«Abrir». Hoy recargar la pestaña pierde todo sin aviso. |
| HDR-6 | **Nuevo** (descarta la figura y vuelve al inicio) | ◐ «Abrir ▾ → Proyecto nuevo» crea un proyecto de valores por defecto, no vuelve al inicio | P2 · S | Botón «Nuevo» propio en la barra; con confirmación de HDR-5. |
| HDR-7 | **Idioma** es/en/pt, cambio en caliente (`afm.i18n`) | ✔ (H1b, partes 1 y 2: selector en la barra; los textos fijos del HTML, los 49 parámetros, todos los mensajes que arma `app.js` y los módulos (registro, avisos, errores, títulos de los botones, cubo de vista, versión) y los avisos, errores y avances que arma el motor en `webapi.py` y `cli.py` salen en el idioma elegido, también al cambiarlo con la página abierta) | — | **Falta, a propósito:** los textos de los pasos del ensamblado (`pipeline.py`, `customize.py`, `meshio.py`…: «Separando brazo…», y en `cli.py` «Validando la figura…», «Exportando las piezas…», «Guardando el proyecto…») siguen en español porque la barra de progreso del escritorio (`progress.py`) los reconoce por su texto; traducirlos pide cambiar antes `progress.py` (ver H1b en §5). |
| HDR-8 | **Arrastrar y soltar** STL, `.proyecto` y zip de catálogo sobre la ventana | ✘ | P2 · S | `dragover/drop` en `#app`; decidir por extensión; el zip va a CAT-13. |
| HDR-9 | **Autoguardado** | ✔ (H2, solo web: `web/sesion.js`, IndexedDB cada 30 s y al ocultar la pestaña; «Recuperarla / Descartarla») | ~~P1 · M~~ | `IndexedDB` con el proyecto + `edits` cada 30 s; al abrir, «Recuperar la sesión anterior». No existe en el escritorio: se agrega porque en el navegador perder la pestaña es más probable. |

### FIG — Figura (`steps/figura.py`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| FIG-1 | Frente hacia +Y / −Y | ✔ | — | — |
| FIG-2 | Marcar coronilla (clic) | ✔ | — | — |
| FIG-3 | **Altura de la figura** («pies–coronilla, mm»; reescala figura y planos, `Session.REF_HEIGHT_RANGE`, `params.ref_height`) | ✔ (H1: `#fig-h` en «Figura», `EngineSession.scale_project`; se deshace; el marco de los puntos del visor usa la altura nueva) | ~~P0 · M~~ | Motor: `set_ref_height(project, mm)` que llame a lo mismo que `win._on_apply_height` (`Session`/`Controller`, reescala planos y siluetas). Vista: campo + «Aplicar» en «Figura». Cambia la medida de **todas** las piezas: un proyecto abierto con otra altura da otra figura si no se ve. |
| FIG-4 | «Trabajar un solo lado» (oculta x<0) | ◐ `#half` «Atenuar una mitad» | P2 · S | Igualar nombre y comportamiento (ocultar, no atenuar) y atarlo a FIG-5. |
| FIG-5 | **Espejo en vivo** (lo que se hace en un lado aparece en el otro en el lado oculto) | ✘ | P1 · L | `Controller.mirror_live` + `Controller` espeja los puntos al elegirlos. La vista ya dibuja planos; hay que pedirle al motor el espejo de cada plano/silueta. Depende de PLA-1 (simetría). |
| FIG-6 | **Ver la figura generada en la pose de cadera** con ángulo 0–180° (`chk_pose`, `spin_pose`) | ◐ `#pose` en «Generar», con su ángulo, después de generar | P2 · S | Moverlo a «Figura» como el escritorio y encenderlo desde ahí. Ya usa `EngineSession.preview_pose`. |
| FIG-7 | **Voladizos de impresión** (rojo, ángulo máx. 10–80°) | ✘ | P2 · M | Calcular en el motor `overhang_faces(mesh, ángulo)` (mismo código que el visor del escritorio, `render.py`) y devolver un arreglo de color por triángulo; `viewer.js` lo pinta. |
| FIG-8 | **Radiografía** (transparencia de la figura para ver planos y pines por dentro) | ✘ | P2 · S | `material.transparent` en `viewer.js` + casilla. Solo vista. |
| FIG-9 | Reducir el STL | ✔ (`#decimate`; extra web) | — | — |

### PLA — Planos (`steps/planos.py`, `plane_panel.py`)

Todas estas son «3 clics en el visor → plano». El clic y el snap a vértice ya existen en la web (`pick-*`); lo que falta es cada modo y su guardado en el proyecto. **El motor ya genera con estos planos si el proyecto los trae**; lo que falta es crearlos.

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| PLA-1 | **Plano de simetría automático** (x = 0) y manual con 3 puntos | ✔ (H1: `#sym-auto` «Simetría automática (x = 0)», más el arreglo del frente −Y en los puntos del visor) | ~~P0 · M~~ | Motor: llamar a `Controller.auto_symmetry` (`btn_sym_auto`) y devolver el plano. Sin esto, cada figura obliga a clavar 3 puntos a mano. |
| PLA-2 | Brazo: 3 puntos | ✔ | — | — |
| PLA-3 | Pierna: 3 puntos | ✔ | — | — |
| PLA-4 | Brazo / pierna **«desde la simetría»** (`btn_arm_sym`, `btn_leg_sym`: el plano nace del de simetría) | ✔ (H3a: «Plano del brazo / de la pierna desde la simetría»; el motor lo arma con `new_limb_on_symmetry`, el mismo miembro que `Session.add_limb_on_symmetry`) | ~~P1 · S~~ | Corte inicial de 12 mm (brazo) y 7 mm (pierna); se cambia con «Corte a» (PLA-12). |
| PLA-5 | Cuello / cabeza: 3 puntos | ✔ | — | — |
| PLA-6 | **Cintura** 3 puntos | ✔ | — | — |
| PLA-7 | Cintura **paralela al piso** (`FLOOR_CUT`, `spin_floor`, flechas, 1 clic) | ◐ (H3a: **cuello y cintura paralelos al piso** con una altura en mm —vacío = la inicial, 82 % y 50 % de la figura— o con 1 clic; rango de 0,5 mm del piso a 0,5 mm de la coronilla) | P2 · S | **Falta:** las flechas ↑/↓ de 0,1 mm (Mayús, 10 veces más) para afinar el plano y que el campo muestre la altura de un plano ya elegido. Va con las flechas de VIS-5. |
| PLA-8 | **Rodilla / codo** con 3 puntos (`JOINT_PLANE`, `btn_knee`, `btn_elbow`) | ✔ (H3c: «Plano de la rodilla / del codo (3 clics)» en el paso «Planos») | ~~P1 · L~~ | Corrección al plan: en el escritorio no es parte del `LimbSpec` sino una `JointSpec` de `project.joints`. Motor: `EngineSession.new_joint(proyecto, miembro, 3 puntos)` = `Session.add_joint` (eje de la bisagra sobre el plano a la pared mínima, con su inclinación); la página guarda los puntos crudos (`edits.jointPts`, historial y lista de planos) y al generar los convierte con el marco de la figura. Toma el primer miembro del tipo sin articulación; **no** quita la articulación que ya trae el proyecto. **Falta:** líneas guía (`start_joint_lines`), eje, altura, inclinación y rango de la articulación (otras filas). |
| PLA-9 | **Codo siguiendo el brazo**: 4 clics de frente (2 líneas) y **guías de costado** (4 clics) (`JOINT_LINES`, `JOINT_SIDE`, `btn_elbow_lines`) | ✘ | P2 · L | Dos modos más de clic; el recálculo de la articulación va al motor (`joint_axis`). |
| PLA-10 | **Eje de la articulación** (un clic fija (y, z) de la bisagra, `JOINT_AXIS`) | ✘ | P3 · S | Un clic; `Controller.set_joint_axis`. |
| PLA-11 | **Pasador de la cabeza y de la cintura**: clic o flechas sobre la cara de corte, imán `M`, mapa de calor `H`, reinicio (`HEAD_PIN`, `WAIST_PIN`) | ✔ (H4c: en «Miembros → Pasador» aparecen **Cuello (cabeza)** y **Cintura** cuando hay plano de cuello o de cintura; la cara de corte se ve de canto con la recta x = 0 punteada —el pasador solo se mueve por ella—, clic o arrastrar se pega a la recta, flechas 0,1 mm (Mayús 1 mm: derecha o arriba = adelante), **El más ancho**, **Posición automática**, y con un catálogo abierto **Imán** (`M`) y **Mapa de calor** (`H`) medidos sobre la recta; el estado dice «Posición elegida: N mm adelante / atrás de la automática») | ~~P1 · L~~ | Motor: `joint_pin_editor(project, lugar)` (= `neck_preview` / `waist_preview` + recta, tramo, punto más ancho) y `pin_aim` con `LinePinAid`. El centro elegido viaja en `project.head.pin_center` / `project.waist.pin_center` (x = 0) y caduca si cambia el plano o se vuelve a marcar el cuello / la cintura. **Falta** lo mismo que MIE-9: el recuadro de la mira y la lista de motivos de «no entra». |
| PLA-12 | **«Corte a (mm del plano de simetría)»** (`spin_cut`, imán, «Corte según el otro lado», «Corte sentado», plano blanco, «Mira del corte») | ◐ (H3a: campo **Corte a (mm del plano de simetría)** para los miembros cuyo plano es el de simetría —los de la página y los que trae el proyecto—, de 0,5 a 200 mm; se dibuja el plano corrido en el visor y se deshace) | P2 · M | **Falta:** imán (`snap_cut`), «Corte según el otro lado», «Corte sentado» y el plano blanco / «mira del corte» (PLA-13): dependen de la cara de corte 2D de H4. |
| PLA-13 | **Mira del corte** (`chk_cut_aim`, `chk_cut_ghost`, `chk_cut_ref`, `dd_cut_ref`: la cinta y el mapa de compatibilidad con el catálogo) | ✘ | P2 · L | Necesita un catálogo cargado (CAT-1); el cálculo ya está en `catalog_ops`/`interface`. |
| PLA-14 | **Cabeza de reemplazo** (`btn_head_stl`, eje arriba `dd_head_up`, giro `spin_head_yaw`, «Quitar la base» con 3 clics, `btn_head_cut`, `btn_head_uncut`, volver a la original) | ◐ el STL entra por «Archivos que cita el proyecto»; no hay cómo orientarlo ni cortarle la base | P1 · L | Motor: `head.py` (ya sin GTK). Vista: eje + giro con vista previa en el visor; `HEAD_CUT_PLANE` es un modo más de 3 clics sobre la cabeza naranja. |
| PLA-15 | **Cabeza: pasador adelante/atrás** y «ajustar» | ✔ (H4c: las flechas mueven el pasador adelante / atrás sobre la recta y **Encuadrar** ajusta la vista a la cara) | ~~P1 · M~~ | Ver PLA-11. |
| PLA-16 | **Mano estándar**: extraer (3 clics en la muñeca), pegar, invertir (der/izq), giro, articulada (`HAND_EXTRACT`, `HAND_PLACE`, `btn_hand_*`, `spin_hand_yaw`) | ◐ la mano estándar entra por «Archivos que cita el proyecto» y la pega el motor | P1 · L | Los dos modos de 3 clics y el guardado de la mano en la carpeta del usuario (`IndexedDB`, no disco). Motor: `figure_builder`/`hands`. |
| PLA-17 | **Pie estándar**: mismo conjunto (`FOOT_EXTRACT`, `FOOT_PLACE`, `btn_foot_*`, `spin_foot_yaw`) | ◐ idem | P1 · M (reusa PLA-16) | Idéntico a la mano. |
| PLA-18 | **Agarre para accesorios** (plano de la empuñadura, centro del taladro, final opcional, barbas, «ver», quitar; `GRIP_PLANE/CENTER/END`) | ✘ | P2 · L | Tres modos de clic; motor: `weapon_session`/`grip`. Ver ACC-1. |
| PLA-19 | **Plano de corte del mango** del arma (`WEAPON_CUT_PLANE`) | ✘ | P3 · M | Ver ACC-3. |
| PLA-20 | **Ajustar cintura y muñeca al patrón** (`btn_cut_match`, `win._on_fit_waist_wrist`) | ✘ | P1 · M | Es el paso que deja la figura compatible con la línea; motor ya existe (`test_catalog_wrist_gui`, `test_catalog_ankle_gui`). Necesita un catálogo (CAT-1). |
| PLA-21 | **Medir choque en pose sentada** | ✘ | P2 · M | Motor: ya lo hace el validador; falta pedirlo sin generar todo y pintar el resultado. |
| PLA-22 | **Lista de planos** del panel (casilla de visibilidad, tachito para borrar, «mostrar todos los planos / pines / contornos») | ◐ (H2b: en el paso «Planos», **Planos elegidos** con ojo, tachito y «Mostrar todos los planos»; quitar un plano se deshace con Ctrl+Z) | P1 · S | **Falta:** los planos que ya trae el proyecto abierto no aparecen (están en el marco de la figura y el visor dibuja en el del STL; hace falta la conversión inversa de `toFigure`); tampoco hay «Mostrar pines / contornos» hasta que existan esas capas (H4). |
| PLA-23 | Ajustar guías de costado | ✘ | P3 · M | Ver PLA-9. |
| PLA-24 | Hacer visibles los planos del proyecto abierto | ✔ | — | — |
| PLA-25 | Frente a la «mira del cuello» y similares | ✘ | P3 · S | Mismo mecanismo que PLA-13. |
| PLA-26 | Panel contextual del plano elegido (`plane_panel.py`: nombre, tipo, grosor, extrusión) | ✘ | P2 · M | Formulario a partir de `LimbSpec.to_dict()` (el motor ya lo devuelve). |

### MIE — Miembros (`steps/miembros.py`, `figure_builder`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| MIE-1 | Editor de silueta 2D (polígono) | ✔ (`#sil-*`) | — | — |
| MIE-2 | **Proponer silueta automática** (`btn_propose`, `autosil.propose_arm/leg`) | ◐ el botón existe (`#sil-propose`) | — | Verificar que usa los mismos márgenes; si no, igualar. |
| MIE-3 | **Subir el borde superior** (`btn_raise`) | ✘ | P2 · S | Un botón que llama `Controller.raise_top`. |
| MIE-4 | **Empezar desde el contorno** (`btn_outline`: la silueta nace del contorno de la figura sobre el plano) | ✔ (H3b: botón «Empezar desde el contorno» del editor de siluetas) | ~~P1 · S~~ | Sin tocar el motor: el editor ya recibe la figura proyectada (`silueta`); `outlineBase` toma el contorno exterior más grande (área > 1 mm²), lo simplifica con Douglas-Peucker a 0,6 mm —como `Controller.use_outline_as_base`— y no deja que la simplificación cruce el contorno. |
| MIE-5 | **Vaciar y redibujar** (`btn_clear_poly`) | ✔ (`#sil-clear`) | — | — |
| MIE-6 | **Cerrar / terminar** el polígono (`btn_close_poly`, `btn_end_poly`, Intro) | ◐ guardar sí; Intro no | P2 · S | Teclas (VIS-5). |
| MIE-7 | **1.ª, 2.ª y 3.ª silueta** por miembro (colores por silueta) | ✔ (H3d: selector «Silueta» junto al de miembro; un color por silueta —ámbar, celeste y violeta, los del escritorio para el primer miembro—) | ~~P1 · M~~ | Motor: `limb_editor(…, which)` (plano de `Session.cross_plane` / `cross2_plane`, polígono actual y propuesta de `propose_silhouette`) y `apply_limb_cut` (= `set_limb_cross` / `set_limb_cross2`: una pierna con plano de costado y 2.ª de frente pasa a principal simétrica, como en el escritorio; respeta el plano en que se dibujó). Marcar de nuevo el plano del miembro descarta sus siluetas. **Falta:** quitar una 2.ª/3.ª silueta que ya trae el proyecto, «Subir el borde superior» (MIE-3) y el color por miembro en el visor. |
| MIE-8 | Vértice: arrastrar y snap a la malla (1,5 mm) | ◐ arrastrar sí; snap no | P2 · S | Snap al borde de la sección al soltar. |
| MIE-9 | **Colocar el pasador** sobre la cara de corte: clic, flechas (0,1 mm; Mayús 1 mm), imán `M`, mapa de calor `H`, «el más ancho», «reiniciar», «achicar» (`btn_pin_*`) | ✔ (H4a: en «Miembros → Pasador» la cara de contacto del hombro o la cadera se ve de frente; clic o arrastrar pone el centro, flechas 0,1 mm (Mayús 1 mm), **El más ancho**, **Posición automática** y **Achicar** —propone el pasador más chico que entra y, al usarlo, cambia los parámetros del hombro o la cadera—; el círculo es verde / amarillo / rojo según el borde que deja. H4b: con un catálogo abierto, el estado dice «Catálogo: torsos 3/4 · brazos 17/21», **Imán** (`M`) lleva el pasador a la mejor posición a ≤ 2 mm y **Mapa de calor** (`H`) pinta la cara con verde / amarillo / rojo según cuántas piezas lo aceptan) | ~~P1 · XL~~ | Motor: `pin_editor` (= `Session.pin_preview` + centro, medidas, punto más ancho y aviso de cruce con el espejo; con catálogo arma además la `PinAid` con `figure` para no contar la misma figura), `pin_aim` (`read`, `snap` = `best_near`, `heat` = `heatmap`; mide con el pasador «achicado» aunque no esté guardado) y `pin_fix` (= `propose_smaller_pin`, solo geometría). El ajuste (margen, nivel) se calcula en la página con la misma fórmula de `limbs.pin_fit`; el centro elegido viaja en `project.limbs[].pin_center`. **Falta:** el recuadro de la mira (caras de las piezas del catálogo superpuestas, `reference_faces`), la lista de motivos de «no entra» (`peor_motivo`) y la simulación del giro (MIE-10). |
| MIE-10 | **Simulación del pasador** (`chk_pin_sim`: dónde roza, margen) | ✔ (H4d: en el editor del pasador del hombro o la cadera, **Simular el giro** talla el hueco con el barrido y muestra, en un visor al costado, el torso o la pelvis tallados y el miembro con su pasador; el deslizador **Flexión mostrada** lo gira dentro del barrido, se pinta en rojo si se mete en el torso y el texto dice cuánto se lleva el hueco, el margen del vástago al borde de la cara y los avisos) | ~~P2 · L~~ | Motor: `pivot_preview(project, name)` (= `Session.joint_preview_job` → `preview_hip` / `preview_shoulder`, con progreso y el «Cancelar» de siempre) y `pivot_flex(flex)` (solo gira el miembro, barato). La simulación usa el pasador que se está colocando, guardado o no, y queda marcada como vieja si se lo mueve. **Falta:** que la simulación se vea sobre la figura entera (el escritorio la muestra junto a ella) y el hueco de la rodilla y el codo (PLA-9/MIE-*, no son del pasador). |
| MIE-11 | **Tamaños de pasador** (vástago, cabeza) | ✔ (los 4 campos en «Parámetros → pasadores»; H4a: «Achicar» del editor los cambia) | — | |
| MIE-12 | **Ver la simulación de la cadera** en el visor | ✘ | P2 · M | Reusa `preview_pose` con el ángulo; falta dibujar la simulación sobre la pierna. |
| MIE-13 | **Pasador por lugar** (cabeza/cintura/cadera/codo/rodilla con su `PinSpec`) | ◐ el de cadera se edita en «Parámetros»; los demás no | P2 · M | Un `PinSpec` por lugar en el formulario (hoy completa solo uno). |

### PAR — Parámetros (`steps/parametros.py`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| PAR-1 | Lista de ~45 parámetros por grupos, búsqueda, ↺ | ✔ (G4) | — | — |
| PAR-2 | **Ayuda al pasar el puntero con diagrama acotado** (`param_diagram.py`, 682 líneas, `param_diagram_view`) | ◐ texto de ayuda sí; el diagrama no | P2 · M | `param_diagram.py` no necesita GTK: dibuja con Cairo/primitivas; renderizar a SVG en el motor o en `param_fields.json` (estático, un SVG por parámetro). |
| PAR-3 | **Tipo de articulación por lugar** (`Params.joints`: bisagra, rótula, giro…) | ✔ (H3b: sección plegable en «Parámetros») | ~~P1 · M~~ | Motor: `EngineSession.joint_profile(params)` (lugares, tipos y campos del panel de escritorio, con rangos y textos en el idioma; los tipos que piden piezas sueltas solo si la línea las permite). Página: un desplegable por lugar («El de siempre» + tipos) y las medidas del tipo con ↺; cambiar de tipo descarta las medidas, un valor igual al de fábrica borra la pisada; entra al historial, al `.proyecto` y a los perfiles de línea. Un tipo del proyecto que la línea no ofrece se ve como «(no disponible)» y se conserva. |
| PAR-4 | **Vista previa de la articulación** (`joint_profile_panel`) | ✘ | P2 · M | Motor: `joint_profile` → malla pequeña; visor chico propio. |
| PAR-5 | **Perfil de línea** (cargar un perfil de parámetros) | ✔ (`#perfiles`) | — | — |
| PAR-6 | **Probetas** con «Usar esta celda» y destino perfil / catálogo / valor por defecto | ◐ genera y baja; no aplica la celda | P1 · M | «Usar esta celda» escribe en `edits.params` (G4 ya tiene el camino); los destinos «catálogo» y «defecto» dependen de CAT-1. |

### REC — Recortes (`steps/recortes.py`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| REC-1 | Recorte por polígono, restar/unir | ✔ | — | — |
| REC-2 | Esfera, caja y cilindro (clic de centro `TRIM_PICK`, tamaño, largo) | ✔ | — | — |
| REC-3 | Plano de simetría (`rc-sym`) | ✔ | — | — |
| REC-4 | **Torso asimétrico** (recortar un solo lado del torso) | ✘ | P2 · S | Casilla que escribe la marca del `TrimSpec`; el motor ya la entiende. |

### GEN — Generar (`steps/generar.py`)

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| GEN-1 | Generar / Generar de nuevo | ✔ | — | — |
| GEN-2 | **Pose con color** (`chk_pose_color`) | ✘ | P2 · S | Pasar el flag a `preview_pose`. |
| GEN-3 | **Corregir tolerancias automáticamente** (`chk_auto_tol`, `auto_fix_tolerances`, vive en `Session.build`) | ✔ (H1: casilla `#opt-autotol` en «Generar»; `cli.run` honra `params.auto_fix_tolerances` y el informe trae `auto_fix`) | ~~P0 · M~~ | La web llama `cli.run` y no pasa por `Session.build`. O se agrega `auto_fix_tolerances` al camino del motor, o `EngineSession.build` usa `Session.build` (que ya se importa sin GTK) — **esa segunda opción reduce la deriva entre web y escritorio** y es el primer paso de H1 (§4). |
| GEN-4 | Opciones de exportación (apoyar en la cama, sin soportes, rellenar muslos) | ✔ (G5) | — | — |
| GEN-5 | **«Ajustar la altura del corte»** (sin soportes): `FLAT_PLANE`, 1 clic o flechas con la figura sentada, vista derecha (`btn_flat_plane`, `btn_flat_click`) | ✘ | P1 · M | Un modo de clic sobre la pose generada + flechas; escribe `Params.flat_depth`. |
| GEN-6 | **«Ajustar el clic del brazo»** | ✘ | P1 · M | Igual idea sobre el brazo: `Controller.arm_click_*`. |
| GEN-7 | **Salida Bambu de una figura** (`chk_bambu`, `chk_bambu_view`, `btn_bambu_auto`, `btn_bambu_export`: colores máx. 1–16, área mín., «elegir automático», vista) | ◐ solo en «Armar desde un catálogo» (F2) | **P1 · M** | La figura del escritorio puede exportar 3MF con color desde «Generar». Pasar `bambu_*` a `cli.run` y mostrar el mismo panel; la lógica de color ya corre bajo Pyodide (G2c). |
| GEN-8 | **Informe de validación** con filas clickeables que llevan al problema | ◐ informe de texto | P2 · M | Cada fila del informe lleva un id de pieza/plano; clic = encuadrar y resaltar. |
| GEN-9 | **Progreso con tiempo estimado y tareas pendientes** (`progress_panel`) | ◐ barra y etapas | P2 · S | Mostrar la etapa actual con la estimación que el motor ya publica. |

### CAT — Catálogo (`steps/catalogo.py`, `catalog_window.py`, `catalog_manager.py`, `catalog_online.py`…)

La web tiene F2/F3 («Armar desde un catálogo», carpeta local o GitHub) y una galería aparte (`web/catalogo/`). El escritorio **administra** catálogos. Importante [I]: sin disco, un catálogo creado o editado en la página vive en `IndexedDB` y se baja como ZIP; «abrir un catálogo» es leer una carpeta (`webkitdirectory`) o ese almacén.

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| CAT-1 | **Abrir un catálogo** (carpeta del cliente, GitHub) para usarlo en todos los pasos | ◐ sirve para armar y para catalogar (H0); falta usarlo en Planos/Parámetros | **P1 · M** | Un catálogo «activo» de la sesión (`EngineSession.add_catalog` ya existe) visible desde Figura, Planos y Parámetros; es la llave de PLA-13, PLA-20, PAR-6, CAT-*. |
| CAT-2 | **Crear catálogo** | ✔ (H0, 2026-12-14) | — | `EngineSession.new_catalog` + «Bajar el catálogo (ZIP)». |
| CAT-3 | **Catalogar esta figura** (`btn_cat_add`) | ✔ (H0, 2026-12-14) | — | `EngineSession.catalog_add` → `Session.catalog_add` del escritorio. Falta la mano/el pie (PLA-16/17) y la miniatura. |
| CAT-4 | **Guía de cortes** («cuánto del catálogo» cabe, `btn_cat_guide`) | ✘ | P2 · M | Motor: `catalog_ops`; vista: tabla. |
| CAT-5 | **Nuevo héroe desde el patrón** (`hero_wizard.py`, asistente de varios pasos) | ✘ | P1 · XL | Asistente multipaso; la lógica está en `hero_wizard.py` (sin GTK, 208 líneas). La vista son ~4 pantallas de formulario. |
| CAT-6 | **Elegir piezas por lugar** con miniaturas (cabeza, torso, brazos, piernas, manos… del catálogo) | ✘ | P1 · L | `figure_builder.py` (1 325 líneas, sin GTK) arma la figura; falta el selector con miniaturas (`thumbnails.py`). Hoy la web solo arma recetas ya hechas. |
| CAT-7 | **Escalas por pieza** | ✘ | P2 · M | Un campo por pieza en CAT-6. |
| CAT-8 | **Comparar proporciones** (`proportions_window.py`) | ✘ | P3 · M | Tabla/ gráfico; el cálculo ya está. |
| CAT-9 | **Administrar el catálogo** (renombrar, borrar, mover piezas, `catalog_manager.py`, 1 256 líneas) | ✘ | P2 · L | Lista de piezas con acciones; requiere CAT-2/3. |
| CAT-10 | **Importar mano / accesorio / arma / pieza suelta** (`catalog_import.py`) | ✘ | P2 · M | Cargar STL → `catalog_import` → pieza. |
| CAT-11 | **Certificar / compatibilidad / capacidad / contrato / matriz / cobertura / explicar acoples** (`catalog_ops.py`, `interface.py`) | ✘ | P2 · L (en conjunto) | Es una familia de reportes: motor devuelve tablas; vista = una pestaña con las tablas. Se puede hacer de a uno. |
| CAT-12 | **Explorar catálogos en línea** | ✔ (`web/catalogo/`, galería aparte) | — | Falta enlazarla dentro del paso (botón «Explorar en línea»). P2 · S |
| CAT-13 | **Importar zip de catálogo** (`import_zip.py`, con confirmación de instalación, `install_confirm`) | ✘ | P1 · M | Soltar un zip (HDR-8); mostrar qué trae y pedir confirmación como el escritorio, antes de copiarlo al almacén. |
| CAT-14 | **Paquetes instalados** (`installed_packages.py`: ver, desinstalar, actualizar) | ✘ | P2 · M | Lista sobre IndexedDB. |
| CAT-15 | **Publicar** (`publish.py`, `publish_window.py`) | ✘ | P3 · L | Armar el zip y las instrucciones; subir a GitHub requiere token (se hace afuera). |
| CAT-16 | **Plugins de articulación** (`plugins_state`, `plugins_window`) | ✘ | **descartado** (2026-12-14) | Ejecutar código de terceros dentro del worker: no se hace. |
| CAT-17…30 | Resto de acciones del menú Catálogo (cargar/guardar piezas, miniaturas de héroes, enlaces con la línea, reglas de compatibilidad por rol, etc.) | ✘ | P3 | Se detallan cuando se haga CAT-1; muchas salen gratis al exponer `catalog_manager`. |

### COL — Color y retoque

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| COL-1 | Color por roles + paleta, 3MF de Bambu en el armado | ✔ (F2) | — | — |
| COL-2 | **Retocar el color** (`retouch_session`, `retouch_editor`, `retouch_toolbox`: pincel, rellenar, exportar, importar, «traer de» otra pieza) | ✘ | P1 · XL | La lógica corre sin GTK. Vista: pintar sobre el visor (raycast ya existe) + paleta; guardar el `.colorrgb.npz`. Es lo más grande de color. |
| COL-3 | **Paleta de la línea** (`palette_editor`, `palette_window`) | ◐ la web elige un color por rol al armar, no edita la paleta | P1 · M | Editor de la paleta (agregar/quitar colores, nombres) que guarda `paleta.json`. |
| COL-4 | **Roles de color desde un FBX** (`roles_wizard.py`, 627 líneas) | ✘ | P3 · XL | Un FBX pesa 25–50 MB y necesita el lector de FBX (no está en el wheel): **no recomendado en la web** salvo que se mida (§1 de F). |
| COL-5 | **Color FBX propio de la cabeza / piezas** | ✘ | P3 · L | Igual que COL-4. |
| COL-6 | **Reemplazo de colores** (`retouch_replace_window`) | ✘ | P2 · M | Tabla de colores origen → destino. |
| COL-7 | **Color de la figura generada en el visor** (colorear el modelo) | ◐ la pose con color existe en armado | P2 · M | `preview_pose` con colores. |
| COL-8 | **Aviso de «piezas sin origen»** en el informe de color | ◐ el informe lo trae | P2 · S | Resaltarlo en la vista. |
| COL-9 | **Vista previa del 3MF de Bambu** (`chk_bambu_view`) | ✘ | P2 · M | Motor: render de cada filamento. |
| COL-10 | **Color en la pose** («ver en color»), exportar color como PNG | ✘ | P3 · S | — |

### ACC — Mano, pie, agarre, armas y cabalgadura

Todo esto vive en `weapon_session.py`, `weapon_sim.py`, `ride_pick.py`, `mount_pick.py`, `mount_preview.py`, `figure_builder.py`. Ninguna función está en la web como edición; **el motor las genera si el proyecto las trae**.

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| ACC-1 | Agarre: taladro en la mano con plano, centro, final, barbas | ✘ | P2 · L | Ver PLA-18. |
| ACC-2 | **Placa de espadas** (`btn_grip_plate`) | ✘ | P3 · M | Un botón; el motor ya lo hace. |
| ACC-3 | **Abrir / importar un arma o accesorio** (`btn_weapon_open`, `ent_weapon_id`, escala, giro, largo, mano, versión, voltear) | ✘ | P2 · L | STL → `weapon_session`; controles de escala y giro con vista previa. |
| ACC-4 | **Guardar el arma / accesorio** en el catálogo (`btn_weapon_save`) | ✘ | P2 · M | Depende de CAT-1/2. |
| ACC-5 | **Accesorios que viajan con la figura** | ✘ | P2 · M | Lista en el proyecto; se pegan al generar. |
| ACC-6 | **Agarre desde el catálogo** (`btn_grip_catalog`, `btn_grip_hand`) | ✘ | P3 · M | Depende de CAT-1. |
| ACC-7 | **Cabalgadura / jinete** (`ride_pick`, 344 líneas) | ✘ | P3 · L | Modo de clic nuevo; lógica ya hecha. |
| ACC-8 | **Montura de armas** (`mount_pick`, `mount_preview`) | ✘ | P3 · L | Ídem. |
| ACC-9 | **Simulación del arma** (`weapon_sim`) | ✘ | P3 · M | Motor, en el worker. |
| ACC-10 | **Mano articulada** | ✘ | P3 · M | Casilla en PLA-16. |
| ACC-11 | **Giro de mano y de pie** (`chk_hand_swivel`, `chk_foot_swivel`) | ◐ en «Parámetros» | — | — |
| ACC-12 | **Volver a la mano / pie / cabeza original** | ✘ | P2 · S | Un botón que borra la referencia del proyecto. |

### VIS — Visor y ayudas

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| VIS-1 | Cubo de vista y «Encuadrar» | ✔ (G2) | — | — |
| VIS-2 | Riel de pasos con íconos y «Siguiente pendiente» | ✔ (H2: botón «Siguiente pendiente ›» y Alt+→, `web/steps.js`) | ~~P1 · S~~ | `step_state.next_pending` → ya hay las reglas en Python; exportarlas o repetirlas en JS con un test que compare. |
| VIS-3 | **Estado clickeable** (la barra de estado salta al próximo paso pendiente) | ✘ | P2 · S | Clic en el mensaje = VIS-2. |
| VIS-4 | **Barra contextual sobre el visor** (`mode_bar.py`: qué se está haciendo, Aceptar/Cancelar, «Más ▾» con ayudas del modo) | ◐ (H2b: barra flotante sobre el visor mientras se marcan puntos: título del modo, «Punto i de n», **Quitar punto**, **Cancelar** y **Más ▾** con la ayuda; se va sola al completar) | P1 · S | **Falta:** «Aceptar» no existe porque en la web los puntos se aceptan al marcar el último; los editores 2D de siluetas y recortes siguen con su propia barra, y modos que todavía no existen (pasador, corte, imán) traerán su barra con H3/H4. |
| VIS-5 | **Teclas**: Retroceso/Supr (quita el último punto), Esc (cancela el modo), Intro (cierra el polígono), flechas (0,1/1 mm) para el pasador, el corte y la altura sin soportes, `M` imán, `H` calor | ◐ (H2: Retroceso/Supr quita el último punto, Esc cancela la selección, Alt+→ siguiente pendiente; faltan Intro, flechas de 0,1/1 mm, `M` y `H`, que dependen de las pantallas del pasador y el corte) | P1 · S | Un `keydown` que despache por el modo activo (como `window._on_key`). |
| VIS-6 | **Snap a vértice** a 1,5 mm al elegir un punto | ◐ clic exacto sobre la malla | P2 · S | `picking.py` ya lo calcula; llevarlo al clic de `viewer.js`. |
| VIS-7 | **Selección de puntos con deshacer punto a punto** | ◐ | P1 · S | Retroceso (VIS-5). |
| VIS-8 | **Ayudas «Más ▾» por modo** (`help_text.py`) | ◐ (H2b: ayuda propia de cada modo de marcar puntos, en es/en/pt; no son los textos de `help_text.py`) | P2 · S | Para igualarlas, exportar `help_text.py` como JSON cuando existan los demás modos. |
| VIS-9 | **Título de la ventana con el nombre del proyecto y `*`** | ✔ (H2, junto con HDR-5) | ~~P1 · S~~ | Con HDR-5. |
| VIS-10 | **Mostrar todos los planos / pines / contornos** (interruptores) | ◐ (H2b: «Mostrar todos los planos» y el ojo de cada plano) | P2 · S | Pines y contornos cuando existan esas capas. |
| VIS-11 | **Vistas: Frente, Atrás, Izquierda, Derecha, Arriba, Abajo** | ✔ | — | — |
| VIS-12 | **Cámara ortográfica / perspectiva** (`camera.py`) | ◐ | P3 · S | Comprobar que el visor tenga el mismo selector. |
| VIS-13 | **Tamaño del visor y paneles redimensionables** | ◐ | P3 · S | — |
| VIS-14 | **Tooltips en cada botón** (el escritorio tiene uno en casi todos) | ◐ | P2 · M | Salen de `tr()` junto con HDR-7. |

### EXT — Compartir y extensiones

| ID | Función | Web hoy | Prio/Esf. | Cómo |
|---|---|---|---|---|
| EXT-1 | Explorar catálogos en línea (buscar, ordenar, instalar) | ✔ (`web/catalogo/`) | — | — |
| EXT-2 | Instalar un catálogo desde la galería directo a la sesión | ✘ | P1 · M | La galería baja el zip; hay que mandarlo al motor (CAT-13). |
| EXT-3 | Importar zip de catálogo | ✘ | P1 · M | CAT-13. |
| EXT-4 | Publicar | ✘ | P3 · L | CAT-15. |
| EXT-5 | Plugins | ✘ | P3 | CAT-16. |
| EXT-6 | Paquetes instalados | ✘ | P2 · M | CAT-14. |
| EXT-7 | Comprobar actualización de la web | ✔ (`#check-update`; extra web) | — | — |

---

## 4. Orden de trabajo propuesto

Cada entrega es un parche `git am` autónomo con sus pruebas, como G1–G5.

**S0 · Prueba de viabilidad (0,5–1 día [I]).** Antes de empezar H1: cargar un STL en `Controller()` bajo Pyodide en Node, ejecutar un modo de 3 clics (`Controller.click` con un rayo, `Mode.SYMMETRY`), leer el plano y el `step_state`, y medir tamaño de importación y tiempo. Decide entre dos caminos:
- **A (recomendado si S0 sale bien): una sesión `Controller` en el worker** y una API genérica `EngineSession.ctrl(name, args)` (lista blanca) que devuelve el estado serializable. La página es solo la vista. Máximo parecido y mínimo código nuevo: todas las filas de §3 son «una llamada + un widget».
- **B: un método de `EngineSession` por función**, como hasta G5. Más código por función pero cada pieza se prueba aislada y no arrastra el estado de GTK del `Controller`.
Se puede mezclar: A para lo que ya es un modo (PLA, MIE, FIG), B para catálogo y color.

**H0 · Catalogar la figura cortada (pedido del dueño, hecho).** Ver §5.

**H1 · Salida igual a la del escritorio (P0, hecho 2026-12-15).** FIG-3 altura de la figura, PLA-1 simetría automática, GEN-3 corregir tolerancias. **Decisión:** en vez de pasar `EngineSession.build` por `Session.build`, la corrección vive en `cli.run` (misma llamada a `P.hip_pin_gap_fix`, mismo texto): así la web y la línea de órdenes la honran igual; `Session.build` del escritorio sigue con su copia. Hallazgo: con «Frente −Y» el motor gira la figura 180° sobre Z antes de usar los planos del proyecto y la web no lo hacía con los puntos elegidos en el visor (planos espejados); corregido en `toFigure`. Es lo único que hoy hace que **la misma figura dé otra pieza** en la web. 3–5 días **[I]**.

**H1b · Idioma (P1, decidido el 2026-12-14; hecho 2026-12-17).** HDR-7. **Parte 1 (2026-12-16):** `web/i18n.js` (`t()`, `applyI18n`, selector; idioma por `?lang=`, lo recordado o el del navegador), JSON por idioma con claves planas, español dentro del HTML, parámetros en los tres idiomas desde los catálogos del escritorio (`param_fields.json` v2). **Parte 2 (2026-12-17):** los ~250 textos que arma el código pasan a `t()`/`tn()` (claves `js.*`; plurales con `.uno`/`.otros`), el worker recibe el idioma (`init` y `set_lang`) y lo aplica al motor (`afm.i18n.set_language`), cuyos mensajes salen de un grupo nuevo `web` en `src/afm/locales/*.json`; el cambio en caliente rehace lo que ya está en pantalla (`sync()`). `i18n_node.mjs` ahora también revisa cada `t("clave")` del código: que exista, que pase las variables del texto y que no sobre ninguna. **Pendiente, a propósito:** los textos de los pasos de `pipeline.py` y afines, que `progress.py` compara por texto (habría que darles un identificador de paso antes de traducirlos). Regla para las pantallas nuevas: todo texto va con `data-i18n` en el HTML o `t("clave")` en el código, con la clave en los tres JSON (las del código llevan el prefijo `js.`); lo que dice el motor, en `locales/*.json` bajo `web.`.

**H2 · No perder trabajo y teclas (P1, hecho 2026-12-15; VIS-4 y PLA-22 salieron en H2b, 2026-12-18).** HDR-5 cambios sin guardar, HDR-9 autoguardado, VIS-5 teclas, VIS-2 «Siguiente pendiente», VIS-9 ✔. **H2b (2026-12-18)**: VIS-4 barra contextual sobre el visor (`web/modebar.js`: modo, avance, Quitar punto, Cancelar, Más ▾) y PLA-22 lista de planos elegidos con ojo y tachito, VIS-8/VIS-10 a medias (ver sus filas). El visor avisa cada cambio de la selección (`onPickChange`) y la barra solo dibuja ese estado; la lista sale de `edits`, así que deshacer y rehacer la mantienen al día. Detalle: lo «perdible» es lo elegido en la página (planos, siluetas, recortes, parámetros, altura, casilla de tolerancias); lo que ya traía el proyecto abierto no. El autoguardado guarda también el STL (aparte, solo cuando cambia) para poder recuperar los puntos del visor, que son coordenadas de ese STL.

**H3 · Planos que faltan (P1).** **H3a (2026-12-19): PLA-4, PLA-7 y PLA-12 hechos en lo esencial (ver sus filas).** **H3b (2026-12-19): MIE-4 y PAR-3 hechos (ver sus filas).** **H3c (2026-12-19): PLA-8 hecho (ver su fila).** **H3d (2026-12-20): MIE-7 hecho en lo esencial (ver su fila).** Con eso termina H3. 6–9 días.

**H4 · Pasadores (P1, la entrega más grande).** MIE-9 (cara de corte 2D con imán, calor y flechas) + PLA-11/15 (cabeza y cintura) + MIE-10. 8–12 días. **H4a (2026-12-20): MIE-9 sin imán ni calor y MIE-11 hechos (ver sus filas).** **H4b (2026-12-20): imán `M` y mapa de calor `H` con el catálogo abierto hechos (MIE-9 ✔).** **H4d (2026-12-21): MIE-10 (simulación del giro del hombro y la cadera) hecha.** **H4c (2026-12-20): PLA-11/15 (pasador del cuello y de la cintura sobre su recta, con imán y mapa de calor) hechos.** **H4 completa** (quedan del pasador solo el recuadro de la mira y los motivos de «no entra»).

**H5 · Cabeza, mano y pie (P1).** PLA-14, PLA-16, PLA-17, ACC-12, GEN-5 y GEN-6 (alturas y clic), GEN-7 (Bambu de una figura). 6–9 días.

**H6 · Catálogo y color de uso diario (P1).** CAT-1, CAT-3, CAT-6, CAT-13/EXT-2, COL-3, PLA-20, PAR-6. 8–12 días.

**H7 · Héroe nuevo y retoque (P1).** CAT-5 asistente, COL-2 retocar. 10–15 días.

**H8 · Parecido fino (P2).** FIG-4/5/6/7/8, PAR-2/4, VIS-3/6/8/10, HDR-4, HDR-6, HDR-8. 8–12 días.

**H9 · Avanzado (P3, solo si el dueño lo pide).** ACC-*, CAT-8/15, EXT-4, PLA-9/10/23. Cada uno se estima aparte. COL-4/5 (FBX) se mide primero (§5.2); CAT-16/EXT-5 (plugins) están descartados.

**Total orientativo [I]:** unas **9–13 semanas** de trabajo para P0 y P1 completos (H1–H7) y otras 2–3 para P2; la mayor incertidumbre es H4 (pasadores) y H7 (retoque).

## 5. Decisiones del dueño (2026-12-14)

1. **Lo prioritario es «catalogar una figura que corté».** Pasa a ser la **primera entrega, H0** (antes de H1): CAT-2 (crear catálogo) y CAT-3 (catalogar esta figura), con el catálogo abierto desde carpeta o GitHub (CAT-1 en su forma mínima: el mismo catálogo sirve para armar y para catalogar). Después sigue lo que hace falta para que esa figura cortada llegue completa: PLA-1 simetría automática, FIG-3 altura, PLA-12 «Corte a», PLA-20 ajustar cintura y muñeca al patrón, CAT-4 guía de cortes y CAT-6 elegir piezas por lugar.
2. **El color FBX (COL-4, COL-5) NO se descarta.** Queda como P2 con una condición: medir antes cuánto pesa el lector de FBX bajo Pyodide y la memoria que pide (§1 de la fase F ya estimó 25–50 MB por FBX); si no entra en el navegador del dueño (Firefox, 15 GB de RAM), se ofrece solo en el escritorio con un mensaje claro.
3. **Los plugins de articulación (CAT-16, EXT-5) se descartan** en la web: ejecutar código de terceros dentro del worker no se hace. La página debe decirlo si un catálogo los trae.
4. **El idioma sí importa:** HDR-7 pasa de P3 a **P1**. Para no traducir dos veces, la infraestructura (textos exportados de `afm.i18n` a un JSON generado, `t()` en el JS) se hace **antes** de las pantallas grandes (H4 pasadores, H7 retoque) y las pantallas nuevas ya nacen con `data-i18n`; las existentes se pasan en una entrega propia (H1b).
5. Falta: probar en su Firefox lo de G1–G5, la guía `tutorial_web.md` y la entrega H0.

### Entrega H0 — Catalogar la figura cortada (hecha en la rama `web_v`)

- **Motor** (`src/afm/webapi.py`): `new_catalog` (línea vacía en el disco en memoria), `catalog_add_options` y `catalog_add` (llaman al mismo `Session.catalog_add` del escritorio: `extract_all` + `Catalog.add_piece`; mismos duplicados, «versión nueva» y avisos), `catalog_changed`/`catalog_read` (la página trae lo que el motor creó, así sobrevive a «Cancelar»), `catalog_zip` (el catálogo con lo catalogado, para bajarlo) y `catalog_info` ahora lista las piezas.
- **Página** (`web/catalogar.js`, `web/app.js`, panel «Catálogo»): sección «Catalogar la figura cortada» con «Crear catálogo», «Catalogar esta figura…» (casillas por lugar, nota de cabeza de reemplazo, «versión nueva» que se marca sola), resultado y «Bajar el catálogo (ZIP)». El catálogo que se abre arriba (carpeta o GitHub) es el mismo.
- **Límites conocidos:** la web no escribe en la carpeta del catálogo (el navegador no puede): el ZIP se descomprime a mano sobre la carpeta; catalogar carga la figura dos veces (opciones y guardado), unos segundos de más; con la mano o el pie de la figura el escritorio también saca la mano/el pie (PLA-16/17 todavía no están: salen en la pieza «brazo»/«pierna» como en el proyecto).
- **Pruebas:** `tests/test_webapi_catalogo.py` (+6, nativas), `web/tests/catalogar_node.mjs` (7), un paso nuevo de `browser_dom.mjs` (crear, elegir, versión nueva, ZIP, «Cancelar» con reenvío) y una corrida con Pyodide real.

## 6. Cómo se hizo este inventario

- Recorrido de `docs/tutorial_gui.md` (secciones 1–12 y «Lo que falta»), de `src/afm/gui/window.py` (cabecera, atajos `_on_key`), de `steps/{figura,planos,miembros,parametros,recortes,generar,catalogo,rail}.py` (widgets y claves `tr()`), del encabezado de cada módulo de `src/afm/gui/` y de `controller.Mode`.
- Web: `web/index.html` (ids), `web/app.js`, `src/afm/webapi.py` (métodos: `load_stl`, `decimate_loaded`, `figure_frame`, `new_project`, `new_limb`, `new_head`, `new_waist`, `add_files`, `add_catalog`, `catalog_info`, `armar`, `project_files`, `build`, `limb_editor`, `trim_editor`, `demo`, `preview_pose`, `make_test_coupons`, `close`).
- Importabilidad sin GTK: `sys.modules["gi"] = None` + `importlib.import_module` por módulo: 42 de 61 importan; `Controller()` se instancia. **No** se comprobó que el `Controller` corra completo bajo Pyodide ni cuánto pesa: es lo que mide S0.
- Los conteos de la tabla del §1 salen de las filas del §3; las filas «CAT-17…30» agrupan funciones de menú que se detallarán al hacer CAT-1 **[I]**.
- Estimaciones de esfuerzo: por tamaño del módulo del escritorio y por el costo real de G1–G5; no medidas **[I]**.
