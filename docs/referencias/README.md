# Imágenes de referencia de articulaciones

Las tres imágenes que se usaron como referencia para `PLAN_plugins_articulacion.md` (tipos de articulación). Son de terceros y se guardan solo como referencia de diseño.

| Archivo | Qué es | Qué se tomó de ella |
|---|---|---|
| `action_force_despiece.png` | Despiece «Action Force»: cabeza *ball disc*, torso *butterfly* y *rocker*, hombro y muñeca de disco, bíceps de plano plano, **double pin** en codo y rodilla, cadera y cintura de rótula, tobillo de disco con balancín | Los tipos `swivel` (discos), `ball`/`ball_swivel`, `double_hinge` y la cabeza ball-disc (pendiente: depende del cuello) |
| `dc_anatomy_of_an_action_figure.png` | Infografía «The Anatomy of an Action Figure» (DC Collectibles 101): *ball joint*, *pivot joint*, *hinge joint* y **T-crotch** | `ball`, `swivel` (pivote), `hinge` y `tcrotch` |
| `render_double_pin_pasadores_sueltos.png` | Render de una pierna (rodilla) desarmada: pieza superior con horquilla y agujero, **eslabón azul con dos agujeros** y **dos pasadores amarillos sueltos** (un tercero ya puesto a la altura del tobillo) | Un doble pivote donde **cada pasador amarillo es el eje de una bisagra** y se mete a mano: tipo `pin_hinge` (bisagra con pasador suelto), sola o en `double_hinge` |

## Notas

- **El pasador amarillo** (aclarado el 2026-12-02 al ver el render): no retiene un vástago con ranura, es el **eje de una bisagra**. Un tipo anterior (`disc_pin`: vástago con ranura + pasador cruzado) fue una lectura equivocada de esta imagen: se eliminó y lo reemplaza `pin_hinge`.
- **«Double pin»**: dos bisagras en serie con un eslabón entre ellas (más rango de flexión), como el eslabón de dos agujeros del render. En el despiece «Action Force» aparece rotulado en codo y rodilla.
- La ranura superior de la pieza roja y el agujero de costado del render quedan sin interpretar más allá de lo anterior.
