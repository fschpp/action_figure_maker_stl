# Action Figure Maker en el navegador — guía de uso

La versión web hace en tu navegador (sin instalar nada y sin subir tu figura a ningún servidor) lo mismo que el programa de escritorio: convierte el STL de una figura de una sola pieza en una figura **articulada** y deja un ZIP con un STL por pieza, el ensamblado, el informe de validación y el proyecto. La ventana está armada igual que la del escritorio ([`tutorial_gui.md`](tutorial_gui.md)): arriba la barra de acciones, en el centro el visor 3D y a la derecha el **riel de pasos** con el panel del paso elegido.

> **Navegador:** Firefox o Chrome de escritorio. La primera visita baja ≈54 MB (el motor de Python) y queda en la caché; la figura se procesa en tu equipo, así que necesita memoria (una figura pesada puede pasar de 1,5 GB). Si el STL pesa mucho, el panel «Figura» ofrece **Reducir el STL a ~10 000 triángulos**.

## Barra superior

| Botón | Qué hace |
|---|---|
| **Abrir ▾** | *Abrir STL…*, *Abrir proyecto…*, *Figura de demostración*, *Proyecto nuevo (valores por defecto)* y *Armar desde un catálogo…* |
| **↶ ↷** | Deshacer / rehacer lo elegido en el visor (planos, coronilla, frente, siluetas, recortes) y los parámetros cambiados. También **Ctrl+Z**, **Ctrl+Mayús+Z** y **Ctrl+Y** (fuera de los campos de texto, donde Ctrl+Z es del propio campo). Quedan apagados mientras hay un editor 2D abierto o una acción en curso. |
| **Guardar proyecto** | Baja `<nombre del STL>.proyecto` en el mismo formato que el escritorio: el proyecto abierto más lo que marcaste en el visor y los parámetros que cambiaste. |
| **Generar de nuevo** | Aparece junto al aviso de **figura desactualizada**: cualquier cambio (un plano, una silueta, un parámetro, una opción de exportación) deja obsoleto el resultado y hay que generar otra vez. |

**No perder trabajo.** El título de la pestaña lleva el nombre del proyecto (o del STL) y un **\*** cuando hay cambios sin guardar (lo que elegiste en el visor, los parámetros, la altura, las opciones). Si cerrás la pestaña, recargás o abrís otro STL, otro proyecto o uno nuevo con cambios pendientes, el navegador o la página te lo avisan. Además la página **autoguarda la sesión** en tu navegador (cada 30 s y al ocultar la pestaña; incluye el STL, sin subir nada a ningún servidor): si la pestaña se cierra o se descarta por falta de memoria, al volver a abrir el sitio aparece **«Recuperarla / Descartarla»**. Guardar el proyecto o abrir uno nuevo borra el autoguardado. Con las cookies o datos del sitio bloqueados (ventana privada) funciona igual, sin autoguardado.

**Idioma.** El selector de la barra cambia entre **Español**, **English** y **Português**. Al abrir la página se usa el idioma de tu navegador (o el que elegiste antes en este navegador; con `?lang=en` en la dirección se fuerza uno). Cambian los textos de la página y los 49 parámetros (con los mismos nombres y ayudas del programa de escritorio); también los mensajes del registro, los avisos y los errores, y los que arma el motor al generar (si cambiás de idioma con la página abierta, lo que ya está escrito en pantalla se rehace; los mensajes viejos del registro no). **Una excepción:** los pasos del ensamblado que el motor anuncia mientras genera («Separando brazo…», «Validando la figura…», «Exportando las piezas…») salen todavía en español.

**Teclas en el visor.** Mientras marcás puntos: **Retroceso** o **Supr** quita el último punto y **Esc** cancela la selección. **Alt+→** va al siguiente paso pendiente.

Abajo está la **barra de estado**: lo que hay bajo el puntero, la barra de progreso de la acción en curso con **Cancelar**, y el **Registro** (tiempos y avisos del motor; es lo que conviene pegar si algo falla).

## El riel de pasos

Los pasos se marcan con un icono: ○ pendiente, ✓ listo, ⚠ falta algo, ⟳ desactualizado, ▶ para generar. **Siguiente pendiente ›** (arriba del riel, o Alt+→) salta al primer paso que pide atención (parámetros y recortes nunca lo piden). El paso elegido queda en la dirección de la página (`#planos`, …), así que al recargar volvés al mismo lugar.

1. **Figura.** Abrí el STL (o probá con la figura de demostración). Si tenés un proyecto, abrilo también; **con solo el STL se crea un proyecto nuevo con los valores por defecto**, como en el escritorio. *Archivos que cita el proyecto* adjunta la cabeza, la mano o el pie de reemplazo por nombre. Elegí hacia dónde mira la figura (*Frente +Y / −Y*) y, si lleva sombrero u orejas, **Marcar coronilla** (1 clic). **Altura de la figura** (pies–coronilla, de 20 a 400 mm) reescala la figura y sus planos como en el escritorio; se aplica al generar o guardar y se puede deshacer.
2. **Planos.** Con 3 clics sobre la figura: plano de **simetría** (o **Simetría automática (x = 0)**, sin clics, para una figura ya centrada), del **brazo**, de la **pierna**, del **cuello** y de la **cintura**. Con el brazo o la pierna ya elegidos, **Plano del codo / de la rodilla (3 clics)** marca la articulación sobre el miembro, a la altura del codo o la rodilla: al generar, el motor arma la bisagra y parte el miembro en dos (brazo y antebrazo, muslo y pantorrilla), como el escritorio. El **cubo de vista** (arriba a la izquierda del visor) lleva la cámara a una cara con un clic; **Encuadrar** deshace el zoom; *Atenuar una mitad* ayuda a ver los planos. Mientras marcás puntos, una **barra sobre el visor** dice qué estás marcando y cuántos faltan; **Quitar punto** (o Retroceso) borra el último, **Cancelar** (o Esc) abandona y **Más ▾** muestra la ayuda de ese modo. Los puntos se aceptan solos al marcar el último. Abajo, **Planos elegidos** lista cada plano con un ojo para verlo u ocultarlo, un tachito 🗑 para quitarlo (Ctrl+Z lo trae de vuelta) y **Mostrar todos los planos**; solo aparecen los que elegiste en la página, no los que ya traía el proyecto. **Plano del brazo / de la pierna desde la simetría** no pide puntos: el plano se toma del de simetría y el miembro se corta a 12 mm (brazo) o 7 mm (pierna) de él; el campo **Corte a** (de 0,5 a 200 mm) lo cambia, también para los miembros que ya traía el proyecto sobre la simetría. **Cuello y cintura paralelos al piso**: escribí la altura en mm (vacío = la inicial) y tocá *Aplicar*, o tocá *1 clic* y marcá la altura sobre la figura; el plano queda horizontal.
3. **Miembros.** Elegí un miembro y **Abrir el editor**: la silueta se dibuja sobre su plano (*Proponer silueta*, *Empezar desde el contorno* —parte del contorno exterior de la figura sobre ese plano, simplificado—, *Empezar de cero*, *Deshacer*, *Usar esta silueta*). Los miembros sin silueta reciben una propuesta automática al generar. Con el selector **Silueta** también se dibujan la **2.ª** (plano perpendicular, de frente) y la **3.ª** (vista desde arriba, necesita la principal primero): el miembro es lo que queda dentro de todas; cada una se ve con su color.

   **Pasador.** Debajo del editor de siluetas, elegí un miembro (brazo o pierna) y **Abrir el pasador**: se ve de frente la cara donde el miembro se une al torso y un círculo con el vástago. *Clic* o arrastrar pone el centro, las *flechas* lo mueven 0,1 mm (*Mayús*, 1 mm), **El más ancho** lo lleva al punto donde cabe el vástago más grueso y **Posición automática** vuelve a la que propone el programa. El círculo es verde si entra con borde, amarillo si entra justo y rojo si no entra; en rojo aparece **Achicar el pasador**, que propone el más chico que sí entra (cambia los parámetros del hombro o de la cadera: ese pasador es el mismo para todos los brazos o todas las piernas). **Usar este pasador** lo guarda en el proyecto; se deshace con Ctrl+Z. (El imán y el mapa de calor, que miden contra el catálogo, todavía no están.)
4. **Parámetros.** Los 49 parámetros del escritorio (holgura, rebaba, pose sentada, pasadores, clic, rodilla y codo, cintura, mano y pie) en grupos plegables, con búsqueda, ayuda al pasar el puntero y un **↺** por fila. Lo que ya trae el proyecto abierto es la base; en azul quedan marcados los valores distintos del de fábrica. Debajo, **Tipo de articulación por lugar**: un desplegable por lugar (hombro, cadera, codo, rodilla, bíceps, muslo, canilla, tobillo) con «El de siempre» y los tipos que sirven ahí (rótula, clic, hongo, bisagra, giro…); al elegir uno aparecen sus medidas, con ↺. Lo elegido viaja en el proyecto (`params.joints`) y en los perfiles de línea; después de cambiarlo hay que generar de nuevo. La primera vez que se abre la sección se carga el motor, si todavía no estaba.
5. **Recortes.** Recortes manuales (*Restar* o *Unir*) dibujados sobre un plano, con espesor y simetría opcional.
6. **Generar.** El botón **Generar** (tarda de decenas de segundos a varios minutos; **Cancelar** corta a mitad). Al terminar: informe de validación, el **ZIP** para descargar y la **pose** con un deslizador de cadera para revisar colisiones. En **Opciones de exportación**:
   - *Apoyar las piezas en la cama*: sentada, cabeza arriba, listas para el laminador (viene activada, como en el escritorio).
   - *Modificar para imprimir sin soportes*: aplana piernas y cola con un corte horizontal (la altura es el parámetro «Sin soportes») y gira los brazos hasta apoyarlos.
   - *Rellenar los muslos hasta la pelvis*: solo con «sin soportes».
   - *Corregir automáticamente las tolerancias de la cadera*: si las cabezas de los dos pasadores de cadera quedan a menos de la holgura, acorta el vástago (y, si no alcanza, achica la cabeza) y genera de nuevo; el informe dice qué cambió. Queda guardado en el proyecto.
7. **Catálogo** (pestaña aparte). **Armar desde un catálogo**: *Bajar de GitHub* (por defecto `fschpp/action_figures`; admite `dueño/repositorio@rama`) o *la carpeta del catálogo* de tu disco (la que tiene `linea.json`). Elegís la figura, cambiás los colores de la receta si querés y **Armar la figura**; con *3MF para Bambu Studio* sale además el `.3mf` con un color plano por triángulo (cuántos colores como máximo y el área mínima por color). Usa las mismas opciones de exportación que «Generar».
   **Catalogar la figura cortada**: con el STL, el proyecto (con sus planos y siluetas) y un catálogo abierto —o una línea nueva con *Crear catálogo* (nombre y altura)—, *Catalogar esta figura…* muestra los lugares (cabeza, torso, brazo, pierna): vienen marcados los que todavía no salieron de esta figura; si marcás uno que ya está, se tilda solo «versión nueva». *Catalogar* guarda las piezas crudas con sus puertos, con el mismo código del escritorio. El navegador no puede escribir en tu carpeta: bajá **el catálogo en un ZIP** y descomprimilo sobre ella.
8. **Probetas** y **Perfiles** (pasos secundarios). *Probetas de calibración* genera las placas de prueba (hongo, bisagra, clic) con la boquilla elegida. *Perfil de línea* guarda los parámetros del proyecto con un nombre, los aplica a otro proyecto y exporta/importa perfiles (también lee el `linea.json` de un catálogo). Aplicar un perfil reemplaza los parámetros: lo cambiado a mano antes se descarta.

## Un flujo típico

1. Abrí el STL (y, si ya lo tenés, el `.proyecto`). Esperá a que diga «Motor cargado».
2. Marcá coronilla y planos; revisá o dibujá las siluetas de los miembros.
3. Ajustá los parámetros que la línea necesite (o aplicá un perfil).
4. **Guardar proyecto** (así retomás sin repetir nada), **Generar**, mirá el informe y la pose, y bajá el ZIP.

## Qué no está (todavía) en la web

- **Tipo de articulación por lugar** (rótula, giro, etc.): se usan los de siempre o los que traiga el proyecto.
- Los asistentes de **ajustar la altura del corte** y **el clic del brazo** del escritorio.
- **Guardado en una carpeta**: el navegador descarga un ZIP; no escribe en tu disco por su cuenta.
- Safari y móviles no se prueban; el sitio no funciona sin conexión.

## Si algo falla

- Abrí el **Registro** (barra de estado) y copiá su contenido: trae las etapas, los tiempos y el aviso del motor.
- «Out of memory» o la pestaña se recarga: reducí el STL, cerrá otras pestañas pesadas y volvé a intentar.
- La página queda en una versión vieja: **Buscar actualización** (abajo a la derecha) o recargá sin caché (Ctrl+Mayús+R).
