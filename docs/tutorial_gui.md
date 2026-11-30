# Tutorial: interfaz gráfica (`afm-gui`)

Guía de uso de la ventana de escritorio. Cubre lo que la interfaz hace hoy (Fase 2: visor y planos).
Lo que todavía no está en la ventana se explica al final, en [Lo que falta](#lo-que-falta-en-la-interfaz).

> Primera versión, escrita a partir del código. Si algo no se comporta como acá se describe, avisá
> y se corrige el tutorial o el programa.

## 1. Abrir la aplicación

Con el entorno virtual activado (ver el README):

```bash
afm-gui                     # ventana vacía
afm-gui figura.stl          # abre directamente un STL
afm-gui figura.proyecto     # abre un proyecto guardado
afm-gui figura.proyecto --stl nueva/ruta/figura.stl   # si el STL cambió de lugar
```

## 2. La ventana

```
┌───────────────────────────────────────────────────────────────┐
│ * Action Figure Maker — figura.stl                            │
│ [Abrir ▾] [↶][↷]                        [Exportar] [Guardar]  │
├──────────────────────────────────────────┬────────────────────┤
│                              [cubo]      │ Planos del proyecto│
│            visor 3D          [Encuadrar] │ ✓ Figura  │ ▾ Sección │
│                                          │ ⚠ Planos  │   ▸ Sub…  │
├──────────────────────────────────────────┴────────────────────┤
│ Estado (2 líneas; clic = ir al próximo paso pendiente)        │
└───────────────────────────────────────────────────────────────┘
```

* **Barra superior:** **Abrir ▾** (STL, proyecto o «Armar desde catálogo…»), deshacer / rehacer (Ctrl+Z,
  Ctrl+Mayús+Z), **Exportar** y **Guardar**. Un `*` al comienzo del título indica cambios sin guardar.
* **Visor 3D** (izquierda): la figura y los planos, con el **cubo de vista** arriba a la derecha.
* **Barra lateral** (derecha): arriba la **lista de planos** (siempre visible) y debajo el **riel de pasos**
  (Figura → Planos → Miembros → Parámetros → Recortes → Generar, y Catálogo aparte) con un ícono de estado por
  paso: ○ pendiente · ✓ listo · ⚠ falta algo · ⟳ desactualizado · ▶ listo para generar. Cada paso tiene
  **secciones y subsecciones plegables** (clic en el título). Al empezar una tarea (por ejemplo dibujar una
  silueta o colocar un pasador) la barra salta sola al paso con los controles de esa tarea.
* **Aviso amarillo:** si cambiás algo después de generar, aparece «La figura generada quedó desactualizada»
  con el botón **Generar de nuevo**.
* **Estado** (al pie de la ventana, a todo lo ancho): mensajes del programa y lo que falta definir; un clic
  ahí salta al próximo paso pendiente. Durante una tarea larga muestra el progreso y un botón **Cancelar**.
* **Título de la ventana:** muestra el nombre del archivo, el `*` de cambios sin guardar y, mientras hay una
  selección en curso, qué se está haciendo (por ejemplo «plano de simetría»).

### Glosario

| Palabra | Qué es |
|---|---|
| **Plano** | Superficie plana que se define con 3 puntos (simetría, brazo, pierna…); se ve en la lista de planos. |
| **Sección** | El corte de la figura por un plano: lo que se ve al mirar «de canto» el plano; también cada bloque plegable de un paso. |
| **Silueta** | El contorno que se dibuja sobre un plano para recortar un miembro (1.ª silueta; la 2.ª silueta es la silueta vista de costado). |
| **Pasador** | La pieza que une dos partes (hombro, cadera, cuello, cintura); las bisagras de rodilla y codo usan **eje**. |
| **Mira** | La vista asistida (cinta de color y mapa de calor) para comprobar si un corte o un pasador es compatible. |

## 3. Moverse por el visor

| Acción | Cómo |
|---|---|
| Orbitar | Arrastrar con el botón izquierdo |
| Desplazar (pan) | Arrastrar con el botón medio o el derecho, o **Mayús** + arrastrar con el izquierdo |
| Zoom | Rueda del ratón |
| Elegir un punto | **Clic corto** con el botón izquierdo (solo cuando hay una selección en curso, ver §5) |
| Vistas rápidas | **Cubo de vista** (arriba a la derecha): clic en una cara = Frente / Espalda / Izq. / Der. / Arriba / Abajo; clic en una arista = vista a 45°; clic en un vértice = vista isométrica. Arrastrar el cubo también orbita |
| Volver a encuadrar | Botón **Encuadrar** bajo el cubo |

Un arrastre de menos de unos pocos píxeles cuenta como clic. Si querés orbitar y te marca un punto
sin querer, arrastrá un poco más.

## 4. Preparar la figura

### 4.1 Abrir el STL

**Abrir STL…** y elegí el archivo. La figura se repara si hace falta, se apoya en z = 0 y se escala
para que mida **100 mm** de los pies al punto más alto. El panel **Estado** muestra avisos (por
ejemplo, que la coronilla no se indicó y se usó el punto más alto).

### 4.2 Frente hacia +Y / −Y

La herramienta espera que la figura mire hacia **+Y**. Para saber si es así, hacé clic en la cara **Frente** del
cubo de vista: mira la figura desde +Y.

* Si ves a la figura **de cara**, dejá **+Y**.
* Si ves la **espalda**, la figura mira hacia −Y: elegí **−Y** en «Frente hacia».

> **Ojo:** cambiar «Frente hacia» **borra la simetría y todos los planos** de los miembros, porque
> dependen de la orientación. Hacelo antes que nada.

### 4.3 Marcar la coronilla (opcional)

Si la figura lleva sombrero, orejas o algo que sobresale de la cabeza, el «punto más alto» no es la
coronilla y la escala sale mal (la figura debe medir 100 mm de los pies a la **coronilla**).

1. Apretá **Marcar coronilla (clic)**.
2. Hacé clic en el punto más alto de la cabeza **sin** el sombrero.
3. La figura se reescala para que esa altura valga 100 mm y se reencuadra la cámara.

La coronilla **solo se puede marcar antes** de definir la simetría y los miembros, porque cambia la
escala y rompería los planos ya creados. Si ya los definiste, el panel Estado lo avisa; quitá
primero los planos.

## 5. Elegir 3 puntos (cómo funcionan los planos)

Los planos se definen con **3 puntos sobre la figura**, como en Onshape. El proceso es el mismo para
todos:

1. Apretás el botón del plano que querés. El panel **Estado** dice qué hacer.
2. Hacés clic en 3 puntos de la figura. Cada punto se marca en rojo en el visor.
3. Al tercer clic se crea el plano.

Detalles útiles:

* Los puntos **se ajustan al vértice más cercano** si hay uno a menos de 1,5 mm del clic, así que
  podés apuntar a esquinas y vértices de la malla con precisión.
* **Retroceso (Backspace)** deshace el último punto.
* **Esc** cancela la selección.
* Si los 3 puntos están alineados no definen un plano: el Estado lo avisa y empezás de nuevo.
* Si el clic no toca la figura, no se cuenta.

## 6. Plano de simetría

Es el plano que parte la figura en izquierda y derecha. Se trabaja un solo lado (el de x positivo) y
el otro se espeja.

**Opción rápida:** **Simetría automática (x = 0)**. La normalización ya centra la figura en X, así
que en figuras casi simétricas alcanza con esto.

**Opción manual:** **Plano de simetría (3 puntos)** y elegí 3 puntos sobre la **línea central**, por
ejemplo 2 en la espalda y 1 en el pecho. El plano tiene que ser **vertical**; si no lo es, se
rechaza con un aviso.

Al definirlo, la figura se gira y se desplaza para que ese plano quede en **x = 0** (el plano
aparece en naranja) y se habilitan el resto de los controles.

## 7. Planos de brazo y pierna

Una vez definida la simetría:

* **Agregar plano de brazo (3 puntos)**
* **Agregar plano de pierna (3 puntos)**

Cada uno pide 3 puntos y crea un miembro con nombre propio: `brazo`, `pierna`, y si agregás más,
`brazo 2`, `pierna 2`, etc. Es el plano **sobre el que se dibujará la silueta** del miembro.

El plano es **el que definen tus 3 puntos**, sea cual sea su orientación: no se valida contra ninguna
dirección. Lo normal es apoyarlos sobre una cara chata del STL (la del hombro, o la de «corte al
medio» para la pierna), con vértices que no estén alineados. La vista es **ortográfica** (sin
perspectiva), así que lo que se ve en pantalla no se agranda ni se achica según la distancia y las
vistas Frente/Izquierda/Arriba se pueden usar para ubicar los puntos con precisión. Los planos de brazo
se dibujan en azul y los de pierna en verde.

Si el programa responde «No sirve: los 3 puntos son colineales», cambiá uno de los clics a un vértice
que no esté sobre la recta de los otros dos.

### 7.1 Dibujar la silueta del miembro

La silueta es el polígono que separa el brazo o la pierna del resto del cuerpo. Se dibuja **sobre el
plano del miembro**, así que primero ponete en la vista **Frente** (cubo de vista) (el plano se tiene que ver de cara).

1. En **Planos**, apretá **Dibujar silueta** (o **Editar silueta**) en la segunda línea de la fila del miembro. Aparece, en gris, el
   **contorno de la figura proyectado sobre ese plano** (solo el lado de trabajo, x ≥ 0): es la guía para
   calcar encima.
2. **Clic = vértice.** El clic no busca la malla: cae sobre el plano del miembro. Poné los vértices
   rodeando el miembro, **del lado del torso por donde querés que se corte** (ahí quedará la cara de
   contacto del pasador).
3. **Cerrar:** clic sobre el primer vértice, **Intro** o **Cerrar polígono**. Hacen falta al menos 3.
   Retroceso deshace el último vértice mientras dibujás.
4. Ya cerrado, cada cambio **se guarda en el proyecto al instante**:
   * clic cerca de un vértice lo **elige** (se ve en rojo) y el **siguiente clic en el plano lo mueve**;
     un clic en el mismo vértice lo suelta;
   * clic sobre un **borde** agrega un vértice ahí;
   * con un vértice elegido, **Retroceso** (o Supr) lo borra (mínimo 3).
5. **Empezar desde el contorno de la figura** carga el contorno exterior más grande como polígono base
   (simplificado a ~0,6 mm) para que lo recortes moviendo y borrando vértices.
   **Vaciar y redibujar** lo borra. **Esc** o **Terminar edición** sale del modo.
   Para sacar la silueta guardada de un miembro, apretá la **✕** que está al lado de **Editar silueta** en su fila de la lista
   de planos (el tacho de la derecha quita el plano entero): el miembro vuelve a figurar como pendiente y la 2.ª silueta no se toca.

   **Ver la cadera mientras dibujás (solo piernas).** Con la silueta de una pierna cerrada y guardada, el botón
   **Ver simulación** de la barra del visor dibuja al costado de la figura la cadera: el muslo con su pasador y el
   hueco que talla el barrido en la pelvis. **Flexión mostrada** gira el muslo (0° de pie; los grados de la pose
   sentada para verlo sentado). Cada vez que la silueta (o la 2.ª silueta) se guarda, la simulación se recalcula
   sola, así que se ve cómo cambia el hueco al subir o bajar vértices de la cadera. Si no se puede calcular
   (silueta sin cerrar o inválida), la barra dice por qué. Es la misma simulación que ya ofrecen la rodilla y el
   codo; al terminar la edición vuelve la figura entera.

6. **Proponer silueta automática** reemplaza el borrador por la que calcula el programa a partir de cortes
   horizontales de la figura. Funciona con **el plano que hayas elegido**, sea cual sea su orientación: el
   programa decide qué parte del cuerpo es el miembro y la proyecta sobre tu plano a lo largo de su normal.
   Con el plano lateral del hombro (normal ≈ X) el brazo queda dibujado **visto de costado**, de la mano
   al hombro; con el plano «corte al medio» la pierna queda vista de frente: columna hasta la entrepierna
   más un trozo de cadera (x > 7 mm, 10 mm hacia arriba). Es un **punto de partida**: revisala y mové los
   vértices que haga falta. Avisa si el miembro no queda separado del tronco en ningún tramo (entonces hay
   que dibujarla a mano). **Dónde queda el corte del brazo lo decide la posición de tu plano** (la losa sale
   hacia +X desde él); el programa no lo mueve.
   **Con abrigo o faldón largo** (Belgrano, Azurduy) la pierna propuesta arranca en el borde de la prenda,
   unos 8 mm más abajo que la cadera real: subí los vértices de la cadera a mano.

Si el polígono **se cruza consigo mismo** (un «moño») o queda sin área, el Estado lo avisa y **no se
guarda** hasta que lo corrijas. Si el plano se ve de canto desde la vista actual, el clic no agrega
nada y el Estado te pide girar la cámara. Las siluetas ya guardadas se dibujan en amarillo; el ojo de la
lista de planos las muestra u oculta junto con su plano. «Pendiente» deja de listar al miembro cuando
tiene su silueta.

### 7.1b La 2.ª silueta (frente + costado)

Con **un solo plano** el miembro no siempre queda bien cortado. Es lo mismo que en el tutorial de Onshape: el brazo
de Mickey necesita **dos** recortes (el plano de costado del hombro y, sobre su cara, un sketch de frente que deja
afuera el torso), y la pierna necesita su silueta de frente. Si con el plano de costado de la pierna ves que **parte
del muslo queda pegado al torso** (el torso arranca mucho más abajo que la cadera, el pasador sobresale, las dos
piernas se pisan en x = 0), te falta la 2.ª silueta.

1. En la lista de planos, el botón **Dibujar 2.ª silueta** (o **Editar 2.ª silueta**) de la segunda línea del miembro abre el dibujo de su 2.ª silueta. La cámara se pone de
   frente al plano **frontal** (el que divide la figura en atrás/adelante, perpendicular al plano del miembro). Si el
   plano del miembro ya fuera frontal, la 2.ª silueta sería de costado.
2. Se dibuja igual que la silueta (clic, cerrar, mover vértices, **Proponer silueta automática**). Lo que
   dibujes es **lo que cubre al miembro visto de frente**:
   * **pierna**: la columna del muslo desde la simetría (x = 0) hasta el pie, más el **escalón de la cadera**
     (el borde vertical del escalón, a x ≈ 7 mm, es la cara donde va el pasador);
   * **brazo**: el brazo con la mano y un pedacito del hombro; lo que queda del torso se deja afuera.
3. El miembro es **lo que queda dentro de las dos siluetas** (la de costado/del plano y la de frente). El contorno
   de la 2.ª silueta se ve en **cian**; el de la silueta del plano, en amarillo. La **✕** al lado de **Editar 2.ª silueta** la quita.
4. **La altura de la cadera no la limita la 2.ª silueta.** Su borde superior (el techo del escalón) fija hasta dónde
   llega la cara de contacto y, con ella, la altura del hueco y del pasador: si queda más bajo que la silueta
   de costado, el pasador no puede subir. Con la 2.ª silueta abierto, **«Subir el borde superior hasta la otra
   silueta»** lleva ese borde a la altura máxima de la silueta de costado (la propuesta automática ya lo hace);
   desde ahí la altura la marca la silueta de costado, y también podés mover a mano los dos vértices del techo.
5. En una **pierna** con plano de costado, al guardar la 2.ª silueta el programa deja de limitar la silueta de costado
   a «hacia afuera desde el plano» y la hace atravesar todo el cuerpo: la cara de la cadera la fija el escalón de
   frente. En un **brazo** no cambia nada: el plano de costado sigue marcando dónde se separa del torso.

### 7.2 Colocar el pasador (brazo y cadera)

El pasador tipo hongo va sobre la **cara de corte** del miembro: la cara plana que queda donde la silueta lo
separa del torso. Si no hacés nada, el programa lo centra solo (en el círculo más grande que entra en esa cara;
en la pierna lo sube un tercio de ese radio hacia el torso). Cuando esa posición no te sirve, podés **elegirla
vos sobre la propia cara**:

1. El miembro tiene que tener su silueta. En la lista de **Planos**, apretá el marcador
   (**Colocar el pasador sobre la cara de corte**) de ese miembro. Puede tardar unos segundos: se corta solo ese
   miembro para encontrar la cara.
2. La cámara se pone **de frente a la cara de corte** y se **recorta el torso** que la tapa (solo en pantalla).
   La cara se ve en azul con su contorno en blanco, y se dibujan:
   * el **círculo naranja**: el vástago del pasador (Ø de hombro o de cadera, según el miembro);
   * el **círculo amarillo**: la cabeza del hongo, para que veas cuánto ocupa;
   * el **punto rojo**: el centro actual; el **punto verde** aparece cuando ya moviste el pasador y marca dónde
     lo habría puesto el programa.
3. **Clic sobre la cara** = el pasador se mueve ahí. El clic cae sobre el plano de corte, no sobre la malla, y
   se puede elegir **cualquier punto**, incluso con el centro fuera de la cara (el Estado lo anota); solo se rechaza si el vástago ni roza la cara (quedaría suelto).
   Las **flechas** lo ajustan de a 0,1 mm (con **Mayús**, 1 mm), siempre vistas de frente.
4. El Estado informa cada vez el **margen entre el vástago y el borde de la cara**: avisa si el vástago
   **sobresale** de la cara o queda con menos de `min_wall` (1,2 mm) de pared.
5. **Volver a la posición automática** descarta lo elegido. **Mirar la cara de frente** vuelve la cámara a su
   lugar si orbitaste. **Esc** o **Terminar colocación del pasador** sale del modo y **conserva** lo elegido.

Lo que elegís se guarda en el proyecto (`pin_center` del miembro) y se usa al **generar**. Un punto naranja
marca en el visor los pasadores elegidos a mano. Cualquier cambio invalida el resultado: hay que generar de nuevo.
Si después **cambiás la silueta**, la cara de corte puede moverse: volvé a abrir el modo y revisá el pasador.
Al generar, el informe (`pin_margin_mm`) y la validación repiten el aviso si el vástago no entra en la cara.

En la **pierna**, el recorte redondeado del extremo de cadera sigue siendo el automático; mover el pasador no lo cambia.

**Plano de costado = cara de corte.** Si apoyás el plano de un miembro en una cara chata de costado (normal paralela a X, por
ejemplo la cara interna del muslo o la del hombro), ese plano es él mismo la cara donde va el pasador, y la silueta se extruye
**hacia afuera** (también en las piernas). Con una extrusión simétrica el plano atravesaría la pierna y la «cara de contacto» saldría
chica y equivocada: el asistente avisa si la cara es menor que el vástago. Los proyectos guardados con ese defecto se corrigen solos al
abrir el modo pasador (y se descarta el pasador elegido sobre la cara equivocada).

**Plano de trabajo del pasador.** (Los marcadores —borde, silueta, vástago, cabeza y centro— se dibujan siempre por encima de la geometría, así no quedan tapados.) Al entrar al modo pasador de un miembro que ya existe (de brazo o de pierna) el programa arma
internamente un plano **paralelo al de simetría**, puesto en el corte de ese miembro (la cara de contacto), y la cámara lo mira de frente.
No aparece en la lista de planos ni agrega ningún miembro: es solo la vista de trabajo. Sobre él se dibuja, en amarillo, la **silueta que
ya dibujaste** como referencia: si su plano es de costado se ve el contorno entero; si es frontal, se ve su proyección (el tramo de altura
que cubre). El clic y las flechas fijan el pasador sobre ese plano.

**Corte desplazado.** Si el plano de un miembro está sobre el de simetría (x = 0), el corte real va desplazado hacia afuera; el control
**Corte a (mm del plano de simetría)** fija ese desplazamiento para el miembro activo. En la **pierna** el valor por defecto es **7 mm**
(calibrado con Güemes, Belgrano y Azurduy con la figura a 100 mm); en el **brazo** hay que indicarlo (la cara del hombro de Güemes está
a ≈ 9,7 mm). Cambiar el desplazamiento mueve la cara de contacto, así que descarta el pasador elegido y, si estás en el modo pasador,
vuelve a calcular la cara. Ese plano no puede ser el de simetría con desplazamiento 0: esa cara es el corte de la mitad.
**Feedback en el visor:** el plano de la lista (el de color) es donde se dibuja la silueta y no se mueve; el corte real se ve como un **plano blanco** aparte, en x = «Corte a», que sigue al valor del control. Solo aparece en brazos y piernas sobre la simetría con extrusión «outward».

**Alcance del pasador.** Si la cara está muy cerca del plano de simetría, el pasador de un lado y el del espejo se cruzan (Güemes:
caras a ±5,28 mm, pasadores de 6,6 mm). Al entrar al modo, el Estado agrega «Aviso: cruza con el del otro lado por X mm» (una sola vez: no depende de dónde pongas el pasador sobre la cara). Se arregla acortando el pasador
(`shaft_len` / `head_h` de `hip_pin`: 2,2 + 1,65 mm alcanzan) o eligiendo un plano más hacia afuera.

### 7.2b Parámetros, perfil de línea y probetas
En la barra lateral, antes de «Generar», está la sección **Parámetros**: holgura miembro–cavidad, rebaba, ángulo de pose sentada y margen del límite de cadera, y las medidas de los pasadores de hombro y de cadera (Ø y largo del vástago, Ø y alto de la cabeza). Cualquier cambio invalida la figura generada: hay que **Generar** de nuevo (aparece el aviso «desactualizada» con el botón «Generar de nuevo»).

Cómo se usa la lista (son unos 45 parámetros, en grupos plegables: Generales, hombro, cadera, clic, rodilla / codo, cintura y mano articulada):

- **Buscador** arriba: escribí una o más palabras (sin importar mayúsculas ni acentos, p. ej. «vastago cadera»); los grupos con resultados se abren solos.
- **En negrita** los valores que cambiaste respecto del por defecto; al lado aparece **↺** para volver al valor por defecto (el tooltip lo dice) y **«Restaurar todos»** vuelve todos juntos (se puede deshacer con Ctrl+Z).
- Lo que es sí / no («Torso espejado», «mecanismo de clic», bulón con cuello, bastago pasante) es un **interruptor**, no un número.
- Pasá el puntero sobre el nombre del parámetro: aparece un cuadro flotante (como en Bambu Studio) con qué hace, qué pasa si lo subís o lo bajás, su rango, el valor por defecto y el actual, y el dibujo acotado con ese parámetro resaltado.

- **Tipo de articulación por lugar** (sección plegable de «Parámetros»): una fila por lugar (hombro, cadera, codo, rodilla, bíceps, muslo, canilla, tobillo) con una lista de tipos. «El de siempre» deja lo de antes (hongo, o clic si está activado); en hombro y cadera se puede elegir **Rótula**, en el tobillo **Giro (pivote)**, hongo o clic. Al elegir un tipo aparecen debajo sus medidas (mm): el botón ↺ de cada una vuelve al valor del tipo, y la línea de abajo resume lo que el perfil fija. Todo se guarda con el perfil de línea y obliga a **Generar** de nuevo. Bíceps, muslo y canilla solo fijan las medidas del giro: el giro en sí se crea al cortar el miembro (ver `examples/muneco_giro.py`). Antes de usar la rótula en una figura real, imprimí la probeta (`afm probe --tipo rotula`).
- **Perfil de línea:** escribí un nombre y **Guardar** para dejar estos parámetros en `~/.config/afm/perfiles/`; en la próxima figura elegí el perfil y **Cargar**. Las siluetas y los planos no se tocan.
- **Probetas:** elegí el pasador (cadera, hombro o la bisagra de rodilla/codo) y **Generar probetas de articulación…**. En la carpeta quedan:
  `probetas.stl` (la placa), `probetas.3mf` (la misma placa con **un objeto con nombre por celda**: en Bambu Studio / Orca la lista de objetos dice
  «#7: holgura 0.4 mm, vástago Ø4.1 mm»), `probetas.txt` (la tabla) y `probetas.json` (lo que lee el programa para el paso siguiente).
  **Cada celda lleva su número en relieve** delante del bloque (se lee desde arriba, igual que en la cama del laminador) y es el mismo número
  de la tabla. La pieza que hay que mover termina en un **mango en T** (hongo) o en una **palanca** (bisagra): se agarra con dos dedos y
  gira sin necesidad de pinzas. La bisagra se imprime con el yugo apoyado en la cama y la palanca hacia arriba, sin soportes; la palanca gira hacia el frente (el lado del número), de 0° a 90°.
  Imprimilas y probalas; con la mejor, en la misma sección: **elegí su número** en «Resultado de la prueba» → **Usar esta celda** (pasa la holgura y el Ø
  de vástago —o el bulón y la holgura axial— a los parámetros) → guardá el perfil. Si cerraste el programa mientras se imprimía, **Cargar una tirada
  anterior (probetas.json)…** vuelve a poner la tabla y la lista. Lo mismo por consola: `afm probe-resultado out/probetas/probetas.json 7 --perfil mi_linea`.
  Ojo: la holgura radial es una sola para toda la figura, así que la de la bisagra y la del hongo se pisan; probá cada una y quedate con la más justa que gire en todas.
  **Llevar la celda a otros lados:** al apretar **Usar esta celda** se abre un diálogo con los valores que fija esa celda (p. ej.
  `clearance = 0.4`, `shoulder_pin.shaft_d = 4.3`) y tres destinos opcionales; solo se escriben esos valores, lo demás de cada destino queda como estaba:
  · **Perfil de línea** (`~/.config/afm/perfiles/`): si el perfil ya existe se le cambian solo esos valores; si no, se crea con los de la figura abierta.
  · **Línea de un catálogo** (`linea.json`): es lo que usa «Armar figura desde catálogo» y toda figura armada con piezas de ese catálogo. Las piezas
    son crudas (cavidades y pasadores se rehacen en cada armado), así que no hay que volver a cortar nada; si cambió el vástago o la holgura, conviene
    `afm catalogo capacidad RUTA --escribir` para volver a medir las tomas. Se ofrece el catálogo abierto y los recordados.
  · **Valores por defecto de la aplicación** (`~/.config/afm/defecto.json`): las figuras y los catálogos nuevos arrancan con estos valores y el botón de
    restaurar de cada parámetro vuelve a ellos. «Olvidar los valores por defecto propios» (en Perfil de línea) vuelve a los de fábrica.
  Lo mismo por consola: `afm probe-resultado out/probetas/probetas.json 7 --perfil mi_linea --catalogo RUTA --defecto` (todos los destinos son opcionales, hace falta al menos uno).

### 7.2c Rodilla y codo (bisagras)

Después de dibujar la silueta de una pierna o de un brazo (y colocar su pasador de cadera u hombro) se puede
partir el miembro en dos con una bisagra print-in-place: lengüeta en ranura con dos bulones cortos, como la
figura de referencia. La pierna queda en **muslo + pantorrilla** y el brazo en **brazo + antebrazo**.

1. **«Agregar rodilla a una pierna (3 puntos)»** (o **«Agregar codo a un brazo (3 puntos)»**): elegí 3 puntos sobre la
   figura a la altura donde se dobla. **No hace falta que los 3 clics estén a la misma altura**: el plano puede quedar
   inclinado (un brazo que cuelga en diagonal se corta con un plano perpendicular a él) mientras no pase de 60° de la
   horizontal. Lo de arriba es el muslo / brazo. Aparece una fila amarilla («Rodilla» / «Codo») en la lista de planos y
   una línea amarilla con el eje. No confundas este botón con **«Agregar plano del cuello / cabeza»**, que está justo
   arriba: ese crea la fila «Cabeza (cuello)».
   **Alternativa para un brazo que sigue un trayecto: «Agregar codo siguiendo el brazo (2 líneas, de frente)».** Poné
   la vista «Frente» y hacé 4 clics sobre el centro del miembro: (1) arriba, en el centro del brazo; (2) en el codo, donde
   se dobla; (3) en el codo otra vez, en el mismo lugar; (4) abajo, en el centro del antebrazo. Son dos líneas: brazo
   (1→2) y antebrazo (3→4), y solo cuentan x y z. El corte pasa por el codo y sigue la **bisectriz** de las dos, así las
   piezas encajan a ras al estirar el miembro; el eje queda perpendicular a esa bisectriz y **sube desde el codo por la
   línea del brazo**, no en vertical, para quedar centrado. Mientras elegís, las dos líneas se ven **por delante de la figura** (la geometría no las tapa): la del brazo en
   **cian** (con el ángulo en el Estado apenas hay 2 puntos) y la del antebrazo en **magenta**, con un punto blanco en el
   codo. Al terminar quedan dibujadas junto al plano amarillo para que compruebes que siguen el miembro; si no te
   convencen, quitá la fila «Codo» (⊗) y repetí. El Estado informa cuánto se abre cada línea y la inclinación
   resultante. Funciona igual con la pierna (muslo y pantorrilla) desde el controlador; en la ventana por ahora solo
   hay botón para el codo. Esta forma solo mira la vista de frente: un quiebre de costado (adelante/atrás) no entra en
   las líneas. Como de frente se clickea la **cara delantera** del miembro, los 4 puntos se **centran solos en
   profundidad** (dos rayos a lo largo de Y); mirá las guías en la vista **«Costado»**: deben quedar dentro del brazo. Si
   no, usá el botón **«Ajustar guías de costado»** de la fila del codo (icono de espejo): 4 clics en el mismo orden (arriba
   del brazo, codo, codo, abajo del antebrazo) sobre el centro del miembro; se toman altura y profundidad de cada clic (la
   posición en X queda) y se recalculan el corte y el eje.
2. **Eje:** arranca a unos 3,2 mm del plano hacia arriba (lo mínimo para dejar pared alrededor del bulón), verticalmente
   sobre el centro de los 3 puntos, **inclinado como el plano** (el Estado dice cuántos grados). Con el botón del
   **marcador** de la fila hacé clic sobre el costado de la figura, en el centro de la bisagra: se toman la altura y la
   profundidad del clic (la posición en X se conserva: el eje atraviesa el miembro). El eje debe quedar al menos 0,5 mm
   arriba del plano.
3. **Los tres números de la fila:** flexión mínima (negativa = hiperextensión), flexión máxima e **inclinación del
   eje vista de frente** (° alrededor de Y; 0 = a lo largo de X; positiva = el eje sube hacia +X). Un brazo que cuelga
   en diagonal hacia afuera pide una inclinación positiva, y es lo que usa la figura de referencia: ≈ 14° en la rodilla
   y ≈ 9,5° en el codo. Normalmente no hace falta tocarla: ya sale del plano. Por defecto la rodilla va de 0° a 90° (la
   pantorrilla va hacia atrás) y el codo de −10° a 90° (el antebrazo va hacia adelante). **El tope no es una pieza
   aparte:** es el material del muslo / brazo que queda sin tallar fuera de ese rango.
4. **Lengüeta con cuello recto (por defecto):** vista a lo largo del eje, la lengüeta es una «U» invertida: lados rectos
   (ancho = 2 × radio) que bajan hasta el cuerpo y punta redonda alrededor del eje. Antes era un disco que solo tocaba
   el cuerpo en una cuerda corta (débil, y con un voladizo redondo que pedía soportes). En «Parámetros», «cuello recto» =
   0 vuelve al disco.
5. **Bastago pasante (por defecto):** la lengüeta del antebrazo lleva **un bastago soldado** que cruza un orificio del
   brazo y lo sujeta; las puntas quedan **ciegas** dentro del brazo, con `Pared tras el bastago` (1,2 mm) de material hacia
   afuera (0 = orificio abierto de lado a lado). Si el brazo se afina junto al eje (por ejemplo, pegado al torso), el
   bastago se acorta de ese lado para que alrededor del orificio quede pared; el Estado avisa. En «Parámetros»,
   «bastago pasante» = 0 vuelve a los dos bulones cortos de antes.
6. **Bisagra en figuras delgadas:** en «Parámetros» están el **Ø del bulón**, el **largo del bulón**, el **espesor de la
   lengüeta** y el **radio de la lengüeta** de rodilla/codo. Con un brazo de unos 8 mm (Güemes) la bisagra por defecto
   deja la pared del bulón en menos de 0,8 mm (no se imprime): probá Ø bulón 2,0 (el mínimo), largo 1,0, lengüeta 2,0 y
   radio 3,0. Cambiarlos invalida la figura: hay que generar de nuevo.
7. **Generar figura:** el informe de validación revisa el giro libre dentro del rango, el tope fuera de él, la holgura,
   que la pieza no se pueda sacar, la pared alrededor de los bulones y el recorrido de toda la cadena (cadera × rodilla)
   contra el torso y las demás piezas. La **pose sentada en vivo** (§7.5) ya muestra la pierna con su rodilla.
8. **Probetas:** en «Perfil de línea» elegí «Bisagra de rodilla / codo» y «Generar probetas de articulación…».

Una articulación por miembro. Quitar el miembro (o la fila amarilla) la quita. En un brazo, el motor **talla en el
torso** el barrido del antebrazo al flexionar el codo; el informe trae `torso_tallado_mm3` con el material quitado (0 si
el brazo cuelga separado del torso). *(Esta parte de la ventana no se pudo probar con GTK real; la lógica sí tiene tests.)*

#### Vista previa de la articulación (sin generar la figura)

El hueco de una rodilla o un codo se lleva material del miembro (y, en un brazo, del torso): cuánto depende de la **altura
del eje sobre el plano**, de la **inclinación del plano** (de frente y de costado) y del **rango de flexión**. Para verlo
mientras ajustás, sin esperar a «Generar figura», usá la pestaña **Parámetros → «Vista previa de la articulación»**:

1. Elegí la articulación y marcá **«Ver solo la articulación»**. Se arma solo esa bisagra (el miembro recortado a una caja de
   ±28 mm alrededor del eje) y se oculta la figura: proximal tallado en beige, distal en celeste y el eje en rojo.
2. Movés **«Altura del eje sobre el plano»** (el eje sube o baja en vertical), **«Inclinación del plano de costado»**
   (o **«Enderezar»**: el plano queda recto, el eje no se mueve y conserva su altura) y el rango de flexión (fila de la
   articulación en la lista de planos). Se recalcula sola en segundo plano (unos segundos); mientras tanto se ve el último
   resultado.
3. **«Flexión mostrada»** gira la pieza distal a ese ángulo sin recalcular el hueco.
4. El texto de abajo dice cuántos mm³ (y qué % del brazo) se llevó el hueco, la altura del eje, el radio de la lengüeta y los
   avisos (por ejemplo, poca pared alrededor del bulón). Si no se puede (eje a menos de 0,5 mm del plano…) dice por qué.

La vista previa usa el mismo motor que la figura final, con un paso de barrido más grueso (10°), así que la forma del hueco
es la que va a salir salvo el escalón del paso. Si el miembro es una **pieza de catálogo** (p. ej. el brazo de Güemes en
Belgrano) se coloca en el lugar del miembro del modelo igual que al generar, y la articulación es la del proyecto. No tiene en
cuenta el pasador del hombro ni la mano, y se niega con piezas escaladas. *(La ventana se probó con GTK real bajo Xvfb; la
lógica tiene tests en `tests/test_joint_preview.py`.)*

**Figura armada desde el catálogo** («Armar desde catálogo» / «Armar y exportar»; también el `.proyecto` que escribe, que se
abre sin STL): el proyecto no trae rodilla ni codo propios, vienen dentro de las piezas del catálogo (`meta.articulaciones`).
La lista muestra las de las piezas elegidas, ya colocadas en la figura, y la vista previa las arma igual. Son **de solo
lectura**: el eje, el plano y el rango son los de la pieza catalogada (la altura, la inclinación y «Enderezar» quedan
deshabilitados, y el texto lo avisa); lo que sí se puede es girar la **flexión mostrada** y leer cuánto material se lleva el
hueco y los avisos. Para cambiarlos, reajustá la articulación de la pieza en **Administrar catálogo → «Reajustar articulación…»**
(abajo) y elegí la versión nueva en la figura. Si las piezas elegidas no traen articulación, el texto dice que no hay nada que
previsualizar.

**Reajustar la articulación de una pieza del catálogo.** Una pieza del catálogo guarda su articulación (eje, plano, rango) en
`meta.articulaciones`. Para cambiarla sin volver al proyecto con el que se catalogó: **Administrar catálogo…** → elegí UN brazo o
UNA pierna que traiga articulación → **«Reajustar articulación…»** (también hay un botón «Reajustar la articulación de esta pieza…»
en la pestaña Catálogo, en la fila de un brazo o pierna elegidos, que abre la ventana con la pieza ya elegida). Se ve la pieza **sola**,
en su propio marco, con la misma vista previa de arriba:

1. **Altura del eje**, **inclinación del eje (de frente)**, **inclinación del plano (de costado)** (o **«Enderezar el plano»**) y el **rango**
   de flexión: al moverlos se recalcula el hueco en segundo plano (un cuarto de segundo después del último cambio) y el texto dice
   cuántos mm³ se lleva y los avisos. Un valor que no sirve (eje a menos de 0,5 mm del plano…) vuelve al anterior y explica por qué.
2. **«Mover el eje con un clic»** muestra la pieza entera: un clic sobre su costado pone el eje ahí (se toman la altura y la profundidad
   del clic; la x no cambia). **«Flexión mostrada»** gira el distal sin recalcular. **«Restablecer»** vuelve a la articulación guardada.
3. **«Guardar versión nueva»**: la malla y los puertos son los mismos; la versión nueva (`id@n+1`, en estado *borrador*) trae la articulación
   reajustada. La versión original **no se toca**: las recetas y figuras que la fijan por `id@n` siguen armando igual. Después elegí la versión
   nueva en el lugar de la figura (o dejá el lugar sin versión fija para que tome la última).

Lo que **no** se ve acá: el barrido del codo tallando el torso de una figura (depende del torso con el que se arme) ni los pasadores de
hombro / cadera. Revisá la figura armada antes de imprimir. La función no cambia la compatibilidad de los puertos (cintura, hombro, cadera,
muñeca); igual, `afm catalogo cobertura` antes y después sale de la misma pieza. *(La ventana no se pudo probar con GTK real; la lógica tiene
tests en `tests/test_joint_retune.py`.)*

### 7.2d Mecanismo de clic (hombro y cadera)

Además del hongo, el hombro y la cadera pueden llevar un **clic print-in-place**: un disco con 4 muescas en el miembro y
dos lengüetas impresas en el torso (arriba y abajo) cuya punta cae en las muescas. Plan: `docs/PLAN_mecanismo_clic_hombro_cadera.md`.

* **Activarlo:** en «Parámetros», «Hombro: mecanismo de clic» y/o «Cadera: mecanismo de clic» encendidos (CLI: perfil `clic_0.4` /
  `clic_0.8`, ver `afm.profile.detent_profile`; o `mechanism: "detent"` en el miembro del `.proyecto`). Con 0 todo sigue como antes.
* **Hombro:** gira libre 360° y hace clic cada 90°, desde el ángulo de la pose impresa («Clic: ángulo del brazo al imprimir»,
  10° por defecto → clics a 10°, 100°, 190°, 280°). **Cadera:** clics a 0° y 90° (la pose sentada); el tope sigue siendo el del barrido.
* **Medidas** (`Clic: …`): disco, profundidad de muesca, lengüeta, holguras. Son estimaciones: **imprimí primero las probetas**
  (`afm probe --tipo clic --boquilla 0.4`, una placa de 3×3 por holgura de punta) y anotá cuál hace clic sin fundirse.
* **Informe:** `validacion.detent.<miembro>` trae deformación de la lengüeta (≤ 1 %), par estimado, juego angular, pared sobre la
  lengüeta, tabla de clics y el **giro libre** (ángulos que no tocan otra pieza; los clics inalcanzables se informan como descartados).
* Si el torso no da el largo de lengüeta pedido (cadera de Güemes: ≈ 7 mm) el motor la acorta y baja la profundidad de la muesca para seguir en ε ≤ 1 %, y lo avisa.
* Límites: la cara de contacto tiene que ser perpendicular a X; las lengüetas son horizontales solo con la figura apoyada en la
  pose de la vista previa (`--orient`); «sin soportes» no gira los brazos con clic.

### 7.2e Cintura (giro a los costados)

Corta el torso por un plano de **3 puntos** a la altura de la cintura y une las dos mitades con un **pasador de hongo robusto**
(misma tecnología que el hombro y el cuello, pero más grueso). Lo de arriba (pecho, brazos, cabeza) gira a derecha e izquierda
sobre la pelvis; las piernas quedan con la pelvis. Código: `src/afm/waist.py`.

* **Agregar:** botón «Agregar cintura: cortar el torso y girar a los costados (3 puntos)» → 3 clics a la altura de la cintura
  (2 a cada lado y 1 adelante o atrás). Hace falta el plano de simetría. El plano se **simetriza** (la normal se proyecta sobre
  x = 0) y **no tiene que ser horizontal**: el eje de giro es su normal, así que un plano inclinado inclina el giro. Se rechaza un
  plano casi vertical. Aparece la fila «Cintura (giro)» (casilla y tachito, como los demás planos).
* **Piezas:** `torso` pasa a ser el **pecho** (arriba) y aparece **`pelvis`** (abajo, con el pasador). Entre las dos caras queda
  una holgura de `clearance` (0,5 mm) sobre la normal, así que **ningún giro puede hacerlas chocar entre sí**; lo que sí puede
  chocar es lo que cuelga del pecho (brazos) contra la pelvis y las piernas.
* **Pasador robusto** (`Params.waist_pin`; «Cintura: …» en Parámetros): vástago Ø6 (hombro: 4,1), cabeza Ø10 × 3 (relación 1,67),
  vástago de 3 mm → **pared de 2 mm detrás de la cabeza** (`largo − 2·holgura`; hombro ≈ 1,5 mm). Sale de la **pelvis hacia
  arriba** para que, impresa sentada y con la cabeza arriba, la cavidad del pecho quede techada por un puente corto y no haya una
  cabeza flotando en el aire (`pin_on="upper"` en el `.proyecto` lo invierte).
* **Se adapta a la cintura:** el pasador va en el centro del círculo inscrito de la cara del corte; si la cabeza no entra con
  `min_wall` (1,2 mm) de pared a cada lado, se achican los diámetros (misma relación) y el informe lo dice (`pin_reducido`);
  si la cara es demasiado angosta para un pasador de ≥ 40 % del pedido, falla con un mensaje claro. Con un `pin` propio y
  `auto = false` en el `.proyecto` no se toca nada y la validación avisa si el pasador sobresale de la piel.
* **Validación** (`validacion.cintura`): Ø de vástago ≥ `min_pin_d`, pared tras la cabeza ≥ `min_wall`, relación cabeza/vástago
  ≥ 1,6, pasador dentro de la piel, holgura pecho–pelvis, **pasador cautivo** (separar las mitades 1 mm choca con el labio) y
  **giro libre**: pecho, cabeza y brazos giran hasta `Cintura: giro libre a cada lado a validar` (45° por defecto, `waist_twist`;
  `twist_deg` en el `.proyecto` por figura) sin chocar con la pelvis ni las piernas, cada 5°. Si el pecho o la cabeza chocan antes se informa el
  ángulo máximo a cada lado y qué piezas se tocan: bajá el giro, o subí el plano para que los brazos no bajen de la cintura.
  Si lo que se toca son **miembros contra miembros** (antebrazo contra muslo), solo es un **aviso**: la figura se imprime sentada, pero
  se usa parada y con los brazos separados, y ahí no se tocan (`giro_libre.hasta_grados_sin_miembros` da el ángulo sin contar esos).
* **Imprimir:** con «sin soportes» la cola de la pelvis es lo que se aplana (el corte plano usa la pieza más baja del torso).
  La vista de pose muestra pecho y pelvis.
* **Límites:** un solo pasador central, así que es una articulación de giro (no de flexión); si imprimís en PLA y la zona del
  pasador es angosta, subí `waist_pin.shaft_len` / `shaft_d` antes de achicar la cabeza. Sin probetas todavía: las medidas son una
  estimación (el hongo del hombro engrosado) y hay que calibrarlas imprimiendo; falta una probeta específica de cintura.

### 7.2f Mano estándar (extraer y pegar)

Una línea de figuras comparte **una sola mano** (un STL). Se extrae una vez de una figura y se pega en las demás; la mano
**no se reescala** (mm reales), así todas son idénticas. Código: `src/afm/hand.py`. Ambos pasos usan un plano de muñeca de
**3 puntos**; el **punto 1 es la referencia de giro**: marcalo siempre en el mismo lugar anatómico (p. ej. el lado del pulgar)
y la mano queda orientada igual en todos los modelos sin tocar grados.

* **Extraer** (sección «Mano estándar»): «Extraer mano estándar…» → 3 clics en la muñeca **izquierda**. Se corta la mano (verde);
  si salió el lado equivocado, «Invertir lado»; «Guardar mano estándar…» escribe el STL y un `.mano.json` con las medidas.
  Por consola: `afm extraer-mano figura.stl proyecto.proyecto --puntos x1 y1 z1 x2 y2 z2 x3 y3 z3`.
  Del plano solo cuenta la pieza conectada que toca el corte en la muñeca (el plano es infinito y también cortaría piernas).
* **Pegar en otro modelo:** «Mano de reemplazo (STL)…» → elegí la mano estándar y marcá 3 puntos en la muñeca **de este modelo**
  (vale cualquiera de los dos brazos; el otro sale por espejo). Se descarta la mano original y la estándar se ve en **turquesa**.
  Controles: «Invertir lado de la mano del modelo», «Giro de la mano (°)» y «Volver a la mano original». Hace falta el plano de
  simetría. Por consola: `afm build … --mano STL --mano-puntos x1 y1 z1 … [--mano-giro G] [--mano-invertir] [--mano-solape MM]`.
* **Unión:** la base de la mano se hunde `solape` (0,5 mm) en el brazo, así la unión es un volumen y no un simple contacto de caras;
  centroide con centroide. La mano viaja con el brazo (o con el antebrazo si hay codo), así que **la silueta del brazo tiene que
  incluirla**: «Generar figura» avisa si menos del 98 % queda dentro del corte.
* **Avisos:** escalón si el radio de muñeca del modelo y el de la mano difieren más de 1 mm; mano de tamaño muy distinto al de la
  original del modelo (plano mal puesto); figura de otra altura que la de origen de la mano. El pegado se guarda en el `.proyecto`
  (`hand`); los proyectos viejos cargan igual. Si el STL de la mano se mueve o se borra, el proyecto abre y «Generar» avisa.
* **Mano articulada (gira libre):** marcá «Mano articulada (pieza aparte, gira libre dentro del brazo)». La mano deja de soldarse:
  sale como pieza `mano_izq` / `mano_der` con un **pasador de hongo** que entra en una cavidad del brazo (del antebrazo si hay
  codo) y gira libre alrededor del eje de la muñeca, sin poder salirse. Por consola: `--mano-union giro`. Parámetros en
  «Pasadores»: `hand_pin` (vástago Ø, largo del vástago, cabeza Ø, alto de cabeza; por defecto 3,0 / 2,4 / 4,6 / 1,2 mm).
  Si el brazo es fino, los diámetros se **achican solos** (hasta 0,4 de escala) para que la cavidad deje `min_wall` de pared;
  el informe y el mensaje dicen el vástago final, y `validate` rechaza un vástago < 2,0 mm (no se imprime) o una mano que no gira
  libre, no queda atrapada o toca el brazo.
* **Qué plano elegir para articular:** el pasador necesita pared. En Güemes real (muñeca de ≈ 2,7–3,8 mm de radio) un plano
  horizontal alto de z≈52 solo deja un vástago de Ø1,2–1,35 mm (no imprimible); un plano **perpendicular al eje del antebrazo**
  (que está inclinado ≈ 4°) a z≈53 deja Ø2,1 mm con los parámetros por defecto y Ø2,85 mm con holgura 0,3 y pared 0,8.
  Conviene marcar los 3 puntos **sobre el antebrazo, perpendiculares a su eje**, un poco más arriba de la muñeca más fina.
* **Límites:** sin articular, la unión es solo por solape. Si el modelo tiene la mano soldada a otra parte del cuerpo (apoyada en
  el muslo), esa parte viaja con ella. La mano articulada no está probada en GTK real ni impresa.


### 7.2g Agarre para accesorios (armas con lengüetas)

Sección «Agarre para accesorios» (plegada por defecto). Sirve para que un arma se sujete en el puño sin pegamento: la
empuñadura lleva dos lengüetas con un dentado que se cierran al entrar por el puño y se abren al salir. Código: `src/afm/props.py`.

1. «Taladrar una mano estándar (STL)…» → elegí la mano. El programa busca el canal que dejan los dedos con la palma y lo taladra al
   Ø pedido (hasta un minuto; la ventana sigue viva). Con la mano de Güemes, 2,4 mm es casi el máximo: con más se abre el anillo.
2. El texto de la sección muestra el canal natural, el largo, la pared mínima del anillo, cuánto del contorno apoya el hombro del
   dentado (con menos de 270° se avisa: el agarre es más flojo que con un tubo completo) y, por cada dentado, la interferencia y la
   deformación de la lengüeta (ε; PLA ≈ 1 % máximo).
3. «Guardar mano con agarre…» escribe el STL y su `.mano.json` (con el eje y el Ø del agujero); se pega con «Mano de reemplazo (STL)…».
4. «Guardar placa de espadas de prueba…» escribe una placa con una espada por cada Ø de dentado, acostadas y con fondo plano. Imprimila
   (PETG de preferencia) y quedate con el dentado que sujeta sin romper la lengüeta.

5. Con la mano con agarre ya pegada en la figura (`.mano.json` con la clave «agarre»), la casilla «Ver una espada de prueba en la mano
   pegada de la figura» dibuja una espada en el puño (gris claro, solo en una mano, sin espejo) con el dentado del medio de la lista y
   el vástago, ranura y lengüeta actuales: sirve para comprobar la orientación antes de imprimir. Si la mano pegada no tiene agarre, o
   la lengüeta no entra en el canal, el texto de la sección lo dice.

6. En la ventana «Catálogo» las manos con agarre y los accesorios se ven como cualquier pieza (tipo «mano» y «accesorio»); la ficha
   muestra el agarre. Cargarlas se hace por consola: `afm agarre … --catalogo RUTA` (mano taladrada + espada de prueba) o
   `afm catalogo importar-accesorio` (un arma propia), y `afm catalogo listar RUTA --compatible-con <pieza>` dice cuáles se sujetan.

7. En «Armar desde catálogo…», la sección «Accesorios que acompañan a la figura» lista los accesorios del catálogo con una casilla cada uno,
   marcados según la mano elegida (ok / aviso / no se sujeta / sin datos de agarre). Los que tildes salen al exportar como STL aparte en
   `piezas/` (listos para imprimir) y figuran en la lista de piezas y el informe; la figura ensamblada no los lleva. Se guardan en la receta
   (`accesorios`) y «Abrir receta…» los vuelve a cargar.

8. **Armas propias.** Con el catálogo de la línea abierto (tiene que tener una mano con agarre), sección «Arma (accesorio)»:
   «Importar un arma (STL)…» muestra el arma a escala (largo sugerido 0,40 × la altura de la línea; se ajusta con «Largo» o «Escala»).
   «Elegir plano de corte del mango (3 clics)» pide 3 puntos sobre el mango: se descarta el lado hacia el que apunta la normal («Invertir…» lo
   cambia) y el programa pega la empuñadura dentada de la línea en el centro de la sección de corte. El resultado se ve en gris claro encima del
   arma original (translúcida); el texto da dimensiones, porcentaje conservado y avisos (sección de corte que no rodea el vástago; vástago por
   encima de la cama → soporte). «Guardar el arma en el catálogo» la deja como pieza «accesorio»; «Volver a la figura» devuelve el visor.
9. **Que viaje con la figura.** Sección «Accesorios que viajan con la figura»: tildá los accesorios (cada uno dice si se sujeta en la mano pegada).
   Al exportar salen en `piezas/<figura>_<id>.stl` y dentro de `<figura>_ensamblada.stl`, a la derecha de la figura. Se guardan en el `.proyecto`.

Si cambiás el Ø del taladro después de taladrar, hay que volver a taladrar para guardar la mano (la placa usa el taladro ya hecho).
Por consola: `afm agarre mano.stl --out out/agarre`.

### 7.3 Generar y exportar

Con la simetría definida y cada miembro con su silueta, el Estado deja de listar pendientes y se puede:

1. **Generar figura:** construye torso, brazos y piernas (cavidades, pasadores, barrido de cadera,
   espejado) y valida el resultado. **Tarda** (de decenas de segundos a varios minutos según la figura); la
   ventana sigue viva, el progreso aparece en el Estado y la barra lateral queda bloqueada hasta terminar.
2. Al terminar, el Estado resume la validación: piezas, **holgura mínima** contra el objetivo, recorrido
   libre de la cadera y avisos del soldado. Si hay **problemas** (interpenetración, holgura corta,
   interferencia en el giro) los lista.
3. **Exportar:** elegís una carpeta y se escriben `*_ensamblada.stl`, un STL por pieza en
   `piezas/`, el informe `*_informe.json` y el proyecto. Con la casilla **Apoyar las piezas
   en la cama** todas se exportan **tal como se ven en «Ver la figura generada en la pose de cadera»** (sentada, cabeza
   arriba, sin darla vuelta), solo bajadas hasta z = 0 y con la misma transformación, para que sigan ensambladas en el
   laminador. Con **«Modificar para imprimir sin soportes»** (debajo de esa casilla), antes de exportar se corta con un
   plano horizontal a **1 mm sobre el punto más bajo de la cola** (valor en la fila «Corte con la cama de impresión: altura sobre
   la cola» de **Generar › Impresión sin soportes**) para que **piernas y cola queden chatas**, y los **brazos giran hacia adelante** sobre el pasador del hombro
   lo justo para que su punto más bajo apoye en ese plano (un brazo que cuelga sube al girar). El torso se talla con el
   barrido del brazo para que gire libre. No se tocan los brazos; la cabeza tampoco. El Estado informa el corte, el giro
   (por ejemplo, 23°) y los avisos (choques, piezas partidas, aristas no variedad). Cuanto más corte, más base plana pero
   más material quitado de las piernas. En la línea de comandos: `afm build … --sin-soportes [MM]`. Para **ver y fijar la
   altura del corte**, con la figura generada, el botón **«Ajustar la altura del corte»** muestra la figura **sentada y de
   costado (vista Derecha)**, como en «Ver la figura generada en la pose de cadera», con el plano horizontal dibujado:
   un **clic** a la altura que querés (se toma solo la altura), o **↑ ↓** (Mayús = 1 mm), fijan los mm sobre la cola; Esc
   termina. El rango es el de esa fila (0,2–6 mm) y ajustarlo no obliga a generar de nuevo. La vista de la pose
   y el marcado de voladizos todavía no muestran el resultado del corte (piernas aplanadas, brazos girados). Los **voladizos** (casilla de la barra lateral) usan esa misma orientación: con la figura generada se pintan
   en rojo sobre la vista de la pose de cadera (si estaba apagada, se enciende sola; una pieza que interfiere se
   marca en magenta mientras estén los voladizos); sin generar, sobre la figura de frente, cabeza arriba. En la línea de
   comandos, `--orient` hace lo mismo y `--orient-auto` conserva la orientación de menor voladizo (puede dar vuelta la
   figura).

Cualquier cambio posterior (una silueta, un plano, la simetría) **invalida el resultado**: hay que
generar de nuevo antes de exportar.

### 7.4 Recortes manuales

Para los ajustes propios de cada figura (la «esfera panza» de Mickey, una cola, un faldón que estorba) hay **una sola herramienta**, la misma para todos los casos: una forma → extrusión → **restar** o **unir** sobre una pieza. En la barra lateral, sección **Recortes manuales**:

1. Elegí la **Pieza** (el torso o un miembro), la **Forma** y la **Operación** (restar / unir).
2. **Polígono:** «Dibujar polígono / colocar con clic» pasa a la vista de costado sobre el **plano de simetría**; clic = vértice, cerrá con un clic en el primero o con Intro (igual que una silueta, §7.1: clic en un vértice y otro clic lo mueve, clic sobre un borde agrega uno, Retroceso borra). **Extrusión (mm)** es el espesor: el polígono se extruye hacia ambos lados del plano.
3. **Esfera, caja o cilindro:** elegí el **Radio / arista** y hacé clic en la figura donde va el centro (el clic del lado −X se pasa al +X). La esfera y el cilindro usan ese radio (el cilindro tiene el eje en X y el largo de la **Extrusión**); la caja es un cubo de esa arista.
4. El recorte aparece en la lista (rojo = restar, verde = unir, también dibujado en el visor): el lápiz edita los vértices de un polígono, la flecha cambia entre restar y unir, el tachito lo quita.

**Torso asimétrico.** Por defecto el torso sale del lado +X y su espejo, así que lo que solo tiene un lado (la banda cruzada, las condecoraciones) se pierde en el otro. Si la figura necesita respetar ese diseño, en **Parámetros** poné **«Torso espejado»** en 0 y **Generar**: el lado −X del torso sale del lado −X real del STL (con la cabeza cortada y la mano estándar igual que en +X), tallado con los mismos barridos de los miembros; brazos y piernas siguen siendo espejo. Ojo: como los barridos salen del lado +X, los brazos del STL deberían ser parecidos entre sí; los recortes del torso se aplican igual a los dos lados.

Los recortes se aplican al **lado de trabajo (+X)** antes del espejado, así que salen iguales en los dos lados, y se guardan en el `.proyecto`. Cambiar o quitar uno invalida la figura generada. Ojo: un recorte **tiene que llegar a la superficie** de la pieza; si queda totalmente adentro deja un hueco cerrado y el programa lo descarta (no hay ningún efecto). Para ver el resultado hay que **Generar** de nuevo.

### 7.5 Pose sentada en vivo (y colisiones)

Después de **Generar**, la casilla **Ver la figura generada en la pose de cadera** (sección «Espejo y pose sentada») reemplaza el visor por las piezas armadas: el torso con sus cavidades y los cuatro miembros (los de la derecha son el espejo de los de la izquierda). El **Ángulo de cadera** gira las piernas sobre el eje del pasador: 0° = de pie, 90° = sentada (arranca en el ángulo de la pose sentada de los parámetros).

* Las piezas que **chocan con el torso o entre sí** a ese ángulo se pintan de **rojo** y el Estado dice cuáles y por cuántos mm³.
* El Estado avisa cuando el ángulo pasa del **límite de cadera** tallado en el torso (ángulo de la pose sentada + margen): más allá de ahí es normal que la pierna choque; si choca *antes* de ese límite, hay un problema de silueta o de pasador.
* Cualquier edición invalida la figura generada y la vista previa se cierra; generá de nuevo para volver a verla.

### 7.6 Piezas de catálogo (varias figuras con las mismas piezas)

Una **línea** de figuras comparte un catálogo: una carpeta con las piezas ya cortadas (cabeza, torso, brazo, pierna, mano, accesorios) para combinarlas entre figuras. Todo se hace en la pestaña **Catálogo**, sección «Piezas de catálogo».

1. **Crear o abrir el catálogo.** «Crear catálogo de la línea (carpeta nueva)…» pide el nombre y la **altura de figura** de la línea (de los pies a la coronilla) y deja la carpeta abierta; si ya existe, «Abrir catálogo de la línea (carpeta)…». Se reabre solo al cargar una figura que lo usó; «Olvidar el catálogo recordado» lo cierra sin tocar nada.
2. **Catalogar esta figura…** guarda las piezas crudas de la figura abierta, con los planos y siluetas que ya definiste. Elegís qué lugares subir y si van como **versión nueva** (las figuras que ya usaban la anterior siguen con ella: una pieza catalogada no se modifica). Escalá antes la figura a la altura de la línea con «Escalar la figura a la altura de la línea».
3. **Guía de cortes…** mide la cara de cada corte (hombro, cadera, cuello) **sin generar nada** y cuenta cuántas piezas del catálogo la aceptan. Para cada corte muestra el radio equivalente y el inscrito, la posición lateral `x` y el margen del pasador. Después, dos coberturas: **como enchufe** (la pieza de esta figura puesta en los torsos de otras) y **como toma** (el torso de esta figura recibiendo piezas de otras). Cada una dice «compatible con N de M piezas», cuántas son ok pleno y cuántas avisos, y las que no son ok, con el motivo. Con `calibracion.json` en la carpeta agrega la probabilidad **esperada** de que la compatibilidad completa también pase. «Volver a medir» repite la medición.
3a. **Nuevo héroe desde el patrón…** crea el proyecto de un héroe nuevo a partir del proyecto de una figura patrón que ya funciona (p. ej. Güemes). Es un asistente de tres pasos: **1. El héroe** (STL y dónde guardar; por defecto, junto al STL), **2. El patrón** (el proyecto de la figura de referencia) y **3. Resumen** (lo que se va a hacer y, solo si hace falta, la altura de la coronilla en unidades del STL si lleva sombrero o plumas, y la entrepierna en mm si lleva abrigo largo). «Siguiente» avisa qué falta antes de avanzar. Copia cintura, cuello, rodillas, codos, muñeca, pasadores y parámetros, y vuelve a dibujar las siluetas de brazos y piernas sobre la malla del héroe (no copia recortes, piezas de catálogo ni escalas del patrón). Lo hace en segundo plano, abre el proyecto y muestra una imagen de frente y de costado con los planos dibujados: si alguno no cae donde debe, corregilo en Planos o en el editor de siluetas. Es lo mismo que `afm desde-patron`. Después se usa «Ajustar cintura y muñeca al patrón…» (punto siguiente).
3b. **Ajustar cintura y muñeca al patrón…** (pestaña Catálogo, con el catálogo abierto) es para un héroe nuevo que reutiliza la pelvis y la mano de la figura patrón (p. ej. Güemes). Compara el radio de la cara de la cintura y de la muñeca de esta figura con las de la pelvis y la mano del catálogo y propone cuánto mover cada plano. Si el catálogo tiene más de una pelvis o mano, elegí cuál en las listas. «Medir» repite el cálculo, «Aplicar» mueve los planos (después revisalos en el visor; Planos → Cintura / Mano sigue funcionando para retocarlos) y el texto dice la escala que aún sobra (el contrato de la cintura admite ±10 %). Con la casilla «escalar también la pelvis del patrón», «Aplicar» escribe además la escala de la pieza «pelvis» (la inversa de la que sobra en el héroe) cuando entra en ese tope; la mano no se reescala, así que en la muñeca solo se mueve el plano. Es lo mismo que `afm ajustar-cintura-muneca`. Necesita los 3 puntos de la muñeca definidos en la figura y que el catálogo tenga una pelvis (cintura) y una mano.
4. **Elegir las piezas.** En «Pieza de cada lugar» elegís «la del modelo» o una pieza del catálogo. «Generar figura» la pone en el puerto del modelo, sin escalarla, y la fila dice cómo acopla: **ok**, **aviso** o **no**, con el IoU y el escalón entre las caras. «Revisar las piezas elegidas» lo mide sin generar y las dibuja ya colocadas (verde = ok, ámbar = aviso, rojo = no); «Ver por qué» superpone las dos caras. «Armar figura desde catálogo (sin STL)…» arma una figura nueva solo con piezas del catálogo.
5. **Administrar catálogo…** lista todas las versiones de pieza con vista previa y permite eliminar una o varias; los lugares que usaban una pieza borrada vuelven a la del modelo. Con un brazo o una pierna elegidos también permite **«Cortar la mano…»** y **«Reajustar articulación…»** (ver «Vista previa de la articulación»).

   **Retocar el color de una pieza.** Si la clasificación automática por roles dejó manchas (botones, medallas, cuello), elegí UNA pieza con color por roles
   y apretá **«Retocar color…»**. Elegí un **rol** de la paleta de la línea y un **radio** (mm reales de la pieza) y arrastrá sobre la pieza para pintar;
   **Borrar** devuelve lo pintado al rol original. **Mayús + arrastre** gira la vista, el botón derecho la mueve y la rueda acerca. **Deshacer / Rehacer**
   (Ctrl+Z / Ctrl+Mayús+Z) actúan por trazo; **Ver resultado** muestra el color real sin guardar; **Aplicar** guarda el retoque en el catálogo y
   **Descartar retoques** vuelve a lo guardado. El retoque pertenece a la versión de la pieza (`id@n`): toda figura que la use lo hereda, y si cambiás el
   color de un rol en la paleta también cambia lo retocado. Una versión nueva de la pieza no hereda el retoque. No se retocan las piezas de color RGB
   (FBX entero). También hay `afm catalogo retoque` para exportar, importar o borrar el retoque desde la terminal.

   **Rellenar región.** Junto a «Pintar» y «Borrar» hay un botón **«Rellenar»**: un clic pinta con el rol elegido toda la región conectada que tiene el mismo
   color que el punto (una mancha suelta, un botón, una medalla) sin pasar a otra región ni atravesar una solapa fina. **«Alcance»** (mm) limita hasta dónde
   llega desde el clic; cambiar de rol no saca del modo Rellenar. Tras el clic la ventana muestra el color real (no se ven centros de pincel). Si la región
   es más grande que el alcance, solo se pinta lo que cae dentro.

   **Pasar el retoque a otra pieza.** En el panel, **«Exportar…»** guarda las pinceladas actuales en un archivo, **«Importar…»** suma las de un archivo y
   **«Traer de»** suma el retoque de otra pieza o versión del catálogo (por ejemplo, de la versión anterior de la misma pieza, que no hereda el retoque). Con la
   casilla **«Espejar»** marcada, lo que se trae se refleja en X: sirve para llevar el retoque de una pieza izquierda a su par derecho cuando se catalogaron por
   separado (si la derecha sale espejada de la izquierda al armar, no hace falta). Lo traído se suma como un solo paso: Ctrl+Z lo quita entero; recién
   «Aplicar» lo guarda. En la terminal: `afm catalogo retoque LINEA REF --copiar-de REF2 [--espejar]` o `--importar ARCHIVO.json [--espejar]` (reemplazan el
   retoque de la pieza). Los archivos con rellenos son `afm-retoque-2`; los demás siguen siendo `afm-retoque-1`.

   Retocar el color **no** cambia el estado de la pieza: una pieza `validada` o `impresa` sigue como estaba.

   **Los comandos de `afm catalogo` también están en esta ventana** (hacen lo mismo que en la consola; el resultado sale en el panel **«Informe»**, con «Copiar» y «Guardar…»):

   | Consola | En la ventana |
   |---|---|
   | `listar [--estado] [--etiqueta] [--todas-las-versiones]` | la lista, con los filtros de tipo, estado y etiqueta y la casilla «solo la última versión»; cada fila de una pieza certificable dice su certificación |
   | `verificar` | **Catálogo ▾ → Verificar el catálogo** |
   | `contrato --ver` | **Catálogo ▾ → Ver el contrato de la línea** |
   | `certificar ID…` / `--forzar` | **Certificar** (y la casilla «forzar») sobre las piezas elegidas; con varias elegidas certifica todas |
   | `certificar` / `--estado` / `--forzar` | **Catálogo ▾ → Certificar todas las piezas**, **Estado de la certificación (todas)** (no arma nada) y **… de nuevo (forzar)** |
   | `cobertura ID`, `explicar ID` | **Cobertura** y **Explicar acoples** de la pieza elegida |
   | `compat [--forzar]` | **Catálogo ▾ → Compatibilidad de las recetas** |
   | `matriz [--completa]` | **Catálogo ▾ → Escribir COMPATIBILIDAD.md** |
   | `capacidad [ID…] [--escribir]` | **Capacidad** (pieza elegida, no guarda) y **Catálogo ▾ → Medir la capacidad de las tomas (todas)** / **Medir y guardar la capacidad…** (pide confirmación) |
   | `contrato --calibrar [--guardar]`, `--quitar` | **Catálogo ▾ → Calibrar el contrato (propuesta)**, **Guardar la propuesta del contrato…** y **Borrar el contrato de la línea…** (las dos últimas piden confirmación; guardar solo si la propuesta no tiene problemas) |
   | `importar-mano`, `importar-accesorio`, `importar-arma`, `agregar-stl` | **Importar ▾ → Mano estándar… / Accesorio… / Arma… / Pieza suelta…**: un formulario con el STL y los mismos parámetros que la consola; la importación corre en segundo plano (no se cancela) y deja elegida la pieza nueva |
   | `eliminar`, `restaurar`, `cortar-muneca`, `usos`, `estado` | **Eliminar…**, **Recuperar lo eliminado** (el último grupo), **Cortar la mano…**, «Se usa en» de la ficha y **Estado → Aplicar a las elegidas** |

   Certificar y la compatibilidad **arman de verdad** y tardan (minutos por anfitrión; lo ya armado y sin cambios sale del caché): corren en segundo plano, con barra de progreso y **Cancelar**. Cancelar corta en cuanto el motor informa progreso; lo que ya se certificó queda guardado. Mientras corre no se puede eliminar ni cortar nada (una sola tarea a la vez). Al terminar, la certificación de cada fila se actualiza («certificada 1/1», «vencida», «sin certificar»). Siguen solo en consola: `restaurar --lote ID` y la tolerancia / métrica de `contrato --calibrar` (la ventana usa 0,4 mm y radio equivalente). En los formularios de **Arma** y **Pieza suelta** los 3 puntos (del plano de corte; de cada puerto) se **escriben** como X,Y,Z sobre el STL, igual que en la consola (decimales con punto); elegirlos con clics sobre una vista previa del STL queda pendiente.

**Qué significa cada resultado.** «No» = esa pieza no se acopla (la cara no alcanza para el pasador con pared, no hay cuerpo suficiente detrás de la toma, las cabezas de la cadera se cruzan, o en la pose sentada el brazo choca con la pierna). «Aviso» = acopla, pero con poco margen o con un escalón visible entre las caras; si el aviso es solo de aspecto, la guía lo marca «(solo aspecto)». Si la guía dice **«N piezas sin la capacidad del anfitrión medida»**, esas tomas se catalogaron antes de que se midiera cuánto cuerpo hay detrás de la cara y esa parte no se juzgó: se arregla con `afm catalogo capacidad RUTA --escribir`.

**Contrato de la línea (talles).** Para que las piezas de distintas figuras sean intercambiables conviene que sus cortes caigan en pocos **talles** (radios de cara) y a la misma posición. Eso se define con la consola (la ventana lo muestra en la Guía, en la línea «contrato de la línea», y marca «← AJUSTAR el corte» si el corte queda fuera):

```bash
afm catalogo contrato RUTA --calibrar            # propone los talles agrupando los radios de las piezas del catálogo (no escribe nada)
afm catalogo contrato RUTA --calibrar --guardar  # …y los guarda en linea.json
afm catalogo contrato RUTA --ver                 # el contrato y el talle de cada pieza (también en «afm catalogo listar»)
afm catalogo capacidad RUTA --escribir           # mide el cuerpo que hay detrás de cada toma, en las piezas ya catalogadas
afm catalogo cobertura RUTA ID                   # lo mismo que la Guía, para una pieza ya catalogada
afm catalogo verificar RUTA                      # coherencia del catálogo, del contrato y piezas «fuera de contrato»
```

Sin contrato todo funciona igual; el contrato solo agrega la etiqueta de talle y los avisos de «fuera de contrato». El detalle de cada comando está en el [`README.md`](../README.md) y el diseño en [`PLAN_compatibilidad_cortes_catalogo.md`](PLAN_compatibilidad_cortes_catalogo.md).

### 7.7 Mira asistida: ver si un corte o un pasador es compatible sin armar la figura

Con un **catálogo abierto** (sección «Piezas de catálogo»), al armar una figura nueva para agregarla al catálogo el programa puede decirte,
mientras elegís, cuánto del catálogo aceptaría ese corte. Es lo mismo que mide la «Guía de cortes», pero en el momento del clic y sin
generar nada: solo compara los metadatos de los puertos (clase, caras, pared del pasador, escalón). Se mide en las dos direcciones: la
pieza que saldría de esta figura contra las tomas del catálogo («torsos 3/4») y el torso de esta figura contra los enchufes del
catálogo («brazos 17/21», «cabezas 1/1», «pelvis 2/3»).

**Cómo leer el color.** Verde: lo aceptan casi todas las piezas (80 % o más, contando «ok» y «aviso»). Amarillo: una parte. Rojo: ninguna,
o el pasador no entra en la cara. Gris: no hay piezas con el puerto opuesto para comparar. Es un nivel N0: **informado, no garantizado**.
Ni el IoU ni el escalón predicen del todo si «Generar» va a pasar la validación, y la mira **no mide el choque en la pose sentada**
(eso sigue en la Guía de cortes y, para el corte de un miembro, en el botón «Medir choque en pose sentada»).

| Qué elegís | Cómo se ve | Teclas / botones |
|---|---|---|
| **Pasador de hombro / cadera** (modo pasador, §7.2) | Fantasma del pasador (vástago y cabeza) coloreado bajo el cursor, contador y pared en la barra de Estado («Mira: torsos 3/4 · brazos 17/21 · pared 2,1 mm»), recuadro con la cara del corte y el contorno de las caras del catálogo encima (se ve el desajuste y la pared que queda) | **M** = imán (mejor posición a ±2 mm); **H** = mapa de calor de toda la cara; flechas = 0,1 mm (Mayús 1 mm) |
| **Corte lateral de un miembro** («Corte a (mm del plano de simetría)») | Casilla «Mira del corte»: sección coloreada y una cinta de puntos verde / amarillo / rojo de ±3 mm a lo largo del eje de contacto; punto blanco = mejor posición | **M** (fuera del modo pasador) o «Ir a la mejor posición del corte»; «Medir choque en pose sentada» (en un hilo) |
| **Pasador del cuello y de la cintura** (vista de costado) | Igual que el del hombro, pero el pasador solo se desliza adelante / atrás por la recta x = 0 de la cara: el mapa de calor y el imán barren esa recta | **M**, **H** y flechas, como arriba |
| **Plano del cuello y de la cintura** | Sección coloreada y cinta de ±4 mm cada 0,5 mm a lo largo de la **normal** del plano (con la inclinación que dieron los 3 puntos); recuadro de la sección | «Mirar este plano», «−0,5 mm» / «+0,5 mm» e «Imán del plano» en la sección del plano |

Detalles que conviene saber:

* El centro del puerto que se cataloga es el del pasador elegido, por eso **dónde hagas clic cambia la compatibilidad**. En el cuello es
  siempre el del pasador; en la cintura, el del pasador **solo si lo elegiste** (si no, sigue siendo el centroide de la cara, para no
  mover los puertos de las piezas ya catalogadas).
* Deslizar el plano del cuello o de la cintura (botones ±0,5 mm o imán) **descarta el pasador elegido**: la cara cambia y hay que volver
  a revisarlo. Con una cabeza de reemplazo, el cuello se mide con la cabeza ORIGINAL del modelo (la de reemplazo se escala a esa base).
* El imán de un miembro solo mueve la distancia al plano de simetría; no toca la inclinación del plano.
* Sin catálogo abierto, o con un catálogo sin piezas con ese puerto, la mira dice «sin catálogo para comparar»; el pasador y los planos
  se eligen igual que siempre.

### 7.8 Color propio de la cabeza y de las piezas de catálogo (FBX)

Además del FBX de la figura entera (**Parámetros › Color**), la cabeza reemplazada y las piezas de catálogo pueden traer **su propio FBX con textura**. Los STL no cambian: el color sale en `piezas_color/` (OBJ+MTL+PNG por pieza) y en `<nombre>_ensamblada.glb`.

**Estado de la interfaz:** hoy estos dos usos se configuran fuera de la ventana (todavía no hay botón «Color de la cabeza (FBX)» ni «Agregar color (FBX)»; son parte pendiente de T34/T35).

* **Cabeza importada suelta.** En el `.proyecto`, dentro de `head`, además de `replacement_path` (el STL de la cabeza) se agrega `replacement_color_path` (su FBX) y, si querés que avise cuando el archivo cambie, `replacement_color_sha256`. La pieza `cabeza` sale con el color de **ese** FBX y el resto con el de la figura. Si el FBX falta o cambió, la cabeza sale con el color de la figura y se avisa; la exportación no se corta.
* **Una cabeza que termina en el mentón (sin cuello plano).** El programa mide la base de la cabeza nueva para escalarla al cuello: si la base es la punta del mentón, la cabeza sale del tamaño del FBX (≈ 105 mm en vez de ≈ 25 mm). Definí el **plano de corte de la base** (`replacement_cut_points`, 3 puntos en coordenadas del STL de la cabeza) a la altura de la mandíbula. Revisá hacia dónde mira: si la cara queda del lado de la espalda, cambiá `replacement_yaw` en 180°.
* **Pieza de catálogo con color.** Al catalogarla con `Catalog.add_piece(..., color_fbx=ruta)` el FBX se alinea con la malla y se guarda junto al STL (si no calza, no se escribe nada). Las piezas sin FBX siguen saliendo en color plano gris y el informe las marca «sin origen».
* **Armar desde el catálogo** (`afm armar`) pasa solo las piezas que traen color; no hace falta ningún FBX de figura.

Para comparar: `python tools/render_head_compare.py --fbx cabeza.fbx --glb salida/figura_ensamblada.glb --escala K --corte-y Y --out comparar.png` dibuja la fuente (arriba) y la pieza horneada (abajo) en tres vistas. `K` es `color.cabeza.escala` del informe de `afm build`.

## 8. Lista de planos

Debajo de los botones aparece la lista de planos creados: **Simetría**, uno por cada miembro, la **cabeza** (cuello), la **cintura** y las articulaciones.

* Arriba de la lista hay tres **interruptores generales**: **Mostrar todos los planos**, **Mostrar todos los pines de
  articulación** (las marcas de los pasadores de hombro, cadera y cuello y los ejes de las bisagras de rodilla y codo)
  y **Mostrar todos los contornos** (las siluetas de los miembros, 1.º y 2.ª silueta, y los recortes manuales). Sirven
  para despejar la vista de una vez; también ocultan lo que se ve en el espejo en vivo. Se combinan con la casilla de
  cada plano: algo se ve solo si los dos lo permiten, y volver a activar un interruptor no revive lo que ocultaste a
  mano. Los pines y contornos que estás editando en ese momento se ven siempre.
* La **casilla** muestra u oculta el plano en el visor.
* El **tachito** lo quita. Quitar la **Simetría** quita también todos los miembros, porque dependen
  de ella.

## 9. Trabajar un solo lado y espejo en vivo

Con la simetría definida, **Trabajar un solo lado (oculta x < 0)** esconde la mitad izquierda de
la figura para ver mejor el lado en el que se trabaja. Es solo una ayuda visual.

**Espejo en vivo** (sección «Espejo y pose sentada») muestra en ese lado oculto el reflejo de lo que
hacés en el lado +X, con un tinte azul para distinguirlo: la figura, las siluetas y la 2.ª silueta (también
el polígono mientras lo dibujás), los pasadores elegidos y los recortes. Es lo que va a salir al generar,
que construye un solo lado y lo espeja. Al activarlo se pasa a trabajar un solo lado; si volvés a ver
los dos lados se apaga. Durante la colocación del pasador no se dibuja (el plano de recorte ocupa ese lugar).

## 10. Guardar y reabrir

* **Guardar** escribe un archivo `.proyecto` (JSON) con la simetría, los planos, la
  coronilla, el frente y los parámetros, más la ruta absoluta del STL de origen.
* **Abrir ▾ › Abrir proyecto…** lo recarga. Si el STL ya no está en esa ruta, la aplicación lo avisa; abrilo
  desde la terminal con `afm-gui proyecto.proyecto --stl nueva/ruta.stl`.

## 11. Recetas rápidas

**Figura nueva que ya mira al frente y viene centrada**

1. Abrir STL → Frente: verificar que se ve de cara (si no, −Y).
2. Marcar coronilla (si lleva sombrero).
3. Simetría automática.
4. Agregar plano de brazo → 3 clics. Agregar plano de pierna → 3 clics.
5. Guardar proyecto.

**Figura levemente girada o descentrada**

1. Abrir STL → Frente.
2. Plano de simetría (3 puntos) sobre la línea central, en lugar de la automática.
3. Seguir desde el paso 4 de la receta anterior.

## 12. Si algo no anda

| Síntoma | Causa y arreglo |
|---|---|
| `afm-gui` dice «Faltan dependencias… No module named 'gi'» | El entorno virtual se creó con un Python distinto del de `python3-gi`. Recrearlo con `/usr/bin/python3 -m venv --system-site-packages .venv` |
| `Namespace Gtk not available` | Falta `gir1.2-gtk-4.0` (Debian/Ubuntu: `sudo apt install gir1.2-gtk-4.0`) |
| Error de OpenGL al abrir | Hace falta OpenGL 3.3 o superior: revisá el driver de video y `libgl1` |
| «El clic no tocó la figura» | El clic cayó en el fondo; apuntá sobre la malla |
| «No sirve: …» al elegir 3 puntos | Puntos alineados (no hacen un plano) o, en la simetría, plano no vertical |
| Al dibujar la silueta el clic no agrega vértices («El plano se ve de canto…») | La cámara mira el plano de canto: usá la vista Frente o girá hasta verlo de cara |
| «…la silueta se cruza consigo mismo… no se guardó» | Mové o borrá el vértice que hace el cruce; mientras no sea válido, el proyecto conserva la silueta anterior |
| «No se puede colocar el pasador de …: dibujá primero la silueta» | El miembro todavía no tiene silueta (§7.1), o la silueta no deja una cara de contacto plana |
| «No se movió: el vástago no toca la cara de contacto…» | El clic cayó a más de un diámetro del borde de la cara azul; acercalo (si el centro queda apenas fuera, se acepta y el Estado lo anota) |
| El Estado dice que el vástago sobresale de la cara | La cara es más angosta que el vástago: movelo hacia la parte más ancha, achicá el vástago (`shoulder_pin` / `hip_pin` en los parámetros) o corré la silueta para que la cara quede más ancha |
| «…el polígono se cruza consigo mismo: corregilo (no se guardó el recorte)» | Igual que con las siluetas: mové o borrá el vértice que hace el cruce |
| Un recorte no cambia nada al generar | Quedó totalmente dentro de la pieza (hueco cerrado, se descarta): llevalo hasta la superficie, o revisá que la pieza elegida sea la que lo contiene |
| La pose sentada no se puede ver | Primero hay que generar la figura; si se edita algo después hay que generar de nuevo |
| La coronilla no se deja marcar | Ya hay simetría o miembros; quitalos primero |
| La figura se ve de espaldas en «Frente» | Cambiar «Frente hacia» a −Y (borra los planos) |

## Lo que falta en la interfaz

Esta versión de la ventana **define planos, dibuja las siluetas, coloca los pasadores, hace recortes manuales, genera la figura,
la muestra en la pose de cadera con sus colisiones, exporta las piezas y guarda el proyecto** (también puede mostrar los
**voladizos** de impresión en rojo sobre la figura entera, o sobre la pose de cadera si ya está generada, con la casilla de la barra lateral). Todavía no:

* ofrece un control gráfico para el recorte redondeado de la cadera (se cambia con `cap_*` en el proyecto);
* acierta solo la altura de la cadera cuando hay abrigo o faldón largo (la silueta propuesta se corrige a mano);
* muestra los voladizos sobre las piezas ya cortadas una por una (sí sobre la pose de cadera generada), ni la pose sentada **sin** haber generado antes;
* detecta solo las láminas finas / rebabas de la malla (se quitan con un recorte).

La línea de comandos sigue disponible (útil para procesar sin ventana):

```bash
afm build figura.stl figura.proyecto --out out/figura --orient
```

Instalación y resumen de una página: [`manual_corto.md`](manual_corto.md). El orden previsto para lo que sigue está en [`PROGRESS.md`](../PROGRESS.md).


### Miniaturas en la pestaña Catálogo
Cada lugar (cabeza, torso, pelvis, brazos, piernas, manos) muestra una miniatura de frente de la pieza elegida. Se dibujan en segundo plano y quedan guardadas en la carpeta de caché del usuario (`~/.cache/afm/miniaturas`), así que la segunda vez aparecen al instante. Con «(la del modelo)» el hueco queda vacío.


### La barra sobre el visor
Cuando activás una herramienta que usa el visor (plano de 3 puntos, dibujar silueta o recorte, colocar pasador, eje de bisagra, altura del corte con la cama de impresión…), arriba al centro del visor aparece una barra con el nombre de la herramienta, **qué hace cada clic y las teclas** (Intro cierra el polígono, Retroceso quita el último punto, Esc sale, M imán y H calor en los pasadores) y los botones del modo: *Quitar último*, *Cerrar polígono*, *Cancelar* / *Terminar*, *Imán* y *Calor*. Se oculta sola al volver a «ver».


### Ayudas con «Más ▾»
Los recuadros de ayuda de los paneles muestran solo las primeras oraciones (menos de ~200 caracteres); el resto está detrás del botón **Más ▾** de cada recuadro. Mientras dibujás o colocás algo, la barra sobre el visor te recuerda los clics y las teclas.
