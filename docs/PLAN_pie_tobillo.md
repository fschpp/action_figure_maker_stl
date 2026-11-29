# Plan: el pie y el tobillo «como la mano»

_2026-11-27 · solo plan, sin código del motor. Base: `main` **88f0f39** de `fschpp/action_figure_maker_stl`. Responde a P7 de `PLAN_plugins_articulacion.md` (§4.2, §7): **el cliente dijo que el pie puede cortarse como se hace con la mano.** Leído a mano: `hand.py`, `pipeline.py` (mano: líneas ~146–240, 358, 383, 945, 1003–1060, 1419), `parts.py`, `extract.py`, `catalog.py` (`cut_wrist`), `ports.py`, `interface.py`. Contado con `grep` (sin distinguir mayúsculas)._

Marcas: **[V]** verificado en el código · **[I]** inferencia o estimación a validar · **[P]** pendiente de decidir con el cliente.

## 1. Qué hace hoy la mano [V]

La mano **no es un tipo de articulación**: es una función completa, de punta a punta.

| Capa | Qué hay |
|---|---|
| Corte | `WristFrame` (plano de 3 puntos: centro, eje hacia la mano, referencia de giro); `split_at_wrist` separa «la mano» (el lado de menor volumen, o el otro con `invert`) del resto |
| Pieza estándar | Una mano compartida por la línea (`.stl` + `.mano.json`, `afm-mano-1`), en un marco local con la cara plana en z = 0; **no se reescala** |
| Unión | `HandSpec.join`: `solape` (la mano se hunde `overlap` mm y queda soldada) o `giro` (pieza aparte con un pasador de hongo que `fit_hand_pin` **achica solo** hasta que entra con `min_wall`, y una cavidad en el brazo) |
| Motor | `pipeline.build` pega la mano **antes** de cortar los miembros (`apply_hand`) o, en un brazo de catálogo con puerto `muneca`, dentro del bucle de miembros (`attach_hand`); `BuildResult.hand`; pieza `mano_izq/der`; validación `_validate_hand` (pasador que entra, giro libre de 360°, mano cautiva al tirar 1 mm) |
| Catálogo | Clase de puerto `muneca` (`ports.PORT_CLASSES`), tipo de pieza `mano` (`parts.py:47`), `Catalog.cut_wrist` (parte un brazo en brazo sin mano + mano), contrato duro de talles (`interface.HARD_CLASSES`) |
| CLI y GUI | `afm extraer-mano`, `--mano`, `afm catalogo agregar --muneca`; ventanas de la mano en la GUI |

Cuánto está cableado (referencias a «hand/mano/muneca/wrist» por archivo, `grep -ci`): `gui/controller.py` 138 + 152, `pipeline.py` 92 + 50, `props.py` 84 + 81 (accesorios), `hand.py` 83 + 88, `gui/session.py` 55, `catalog.py` 34 + 35, `cli.py` 31 + 61. Tests propios: `test_hand.py`, `test_hand_place.py`, `test_gui_hand.py`, `test_gui_hand_place.py`, `test_catalog_drill_hand.py`.

**Consecuencia:** copiar eso para el pie es una función entera, no un cambio de registro de tipos.

## 2. Dos caminos

| | **A. Tobillo como articulación de la pierna** | **B. Pie estándar compartido (la mano, repetida)** |
|---|---|---|
| Idea | El plano del tobillo parte la pierna en canilla + pie, con un pasador de giro: es el tipo `swivel` en el lugar `tobillo` | Una pieza `pie` estándar por línea (`.stl` + `.pie.json`), pegada en el plano del tobillo del modelo, con `solape` o `giro` |
| Se apoya en | Fase 3 del plan de plugins (varias articulaciones por miembro: rodilla + tobillo) | Generalizar `hand.py` a «extremidad» y hacer en `pipeline`, catálogo, CLI y GUI lo que hoy hay para la mano |
| El pie | Es parte de la figura de origen (se imprime como viene) | Es intercambiable entre figuras de la línea |
| Esfuerzo [I] | **bajo–medio**: añadir `tobillo` a los `slots` de `swivel`, la clase de puerto, y esperar a la Fase 3 | **alto**: 19–30 días (ver §3) |
| Riesgo | Que el pie no quede plano en la cama (pose de impresión) | Tocar el camino de la mano que hoy funciona (R2 del plan de plugins) |

**Recomendación [I]:** A primero. Entra en la Fase 3 sin trabajo extra de diseño, da un tobillo que gira y se imprime, y no bloquea B: el plano de 3 puntos y el corte son los mismos. B se hace después si el cliente quiere pies **intercambiables** entre figuras de la línea (es lo que justifica la pieza estándar).

## 3. Cómo sería B, por etapas [I]

1. **Extremidad (sin cambiar una salida).** `HandSpec` pasa a `EndSpec(kind = "mano" | "pie")`; `HandSpec` queda como alias de `kind="mano"` y `to_dict` solo escribe `kind` si no es «mano» (mismo patrón de «se escribe solo si se usa» de `Params.joints`). `WristFrame`, `split_at_wrist`, `attach_hand` y `fit_hand_pin` reciben el nombre y el pasador base. Criterio: `tools/golden.py comparar todos` idéntico. **4–6 d.**
   > **Hecha 2026-11-29.** `hand.py`: `EndSpec` (con `kind`), `HandSpec = EndSpec`, `END_KINDS`/`end_words`/`end_pin`, y `WristFrame.from_points`, `split_at_wrist`, `fit_hand_pin` y `attach_hand` reciben la extremidad. `Params.foot_pin` todavía no existe (etapa 3): el pie usa `hand_pin` mientras tanto. Golden idéntico (muneco, guemes, mickey, guemes_fbx); belgrano ya difería antes (ver `PROGRESS.md`). `tests/test_end_spec.py` (8).
2. **Pipeline.** `BuildResult.hand` pasa a un diccionario de extremidades (con `hand` como propiedad de lectura); el bucle de miembros pega la mano en el brazo y el pie en la pierna; `_validate_hand` → `_validate_end`; pose de impresión con la planta apoyada. **4–6 d.**
   > **Hecha 2026-11-29 (sin la pose de impresión con la planta apoyada).** `BuildResult.ends` (dict por tipo) con `hand`/`foot` como propiedades de lectura; `build(..., foot=EndSpec)` pega el pie en el lado +X y en el −X (torso sin espejar), lo suelda a la pierna (`solape`) o lo deja como pieza aparte `pie_izq/der` con pasador (`giro`), con la cobertura y la cavidad medidas sobre las piernas; `_validate_hand` pasa a validar cada extremidad (`validate(...)['pie']`) con los mismos criterios y los textos del pie. `pie` y una articulación de tobillo cuya pieza distal se llame «pie» chocan: `build` lo rechaza. Solo con el plano del tobillo del modelo (sin pie de catálogo hasta la etapa 4). `tests/test_end_pipeline.py` (7).
3. **Parámetros y registro.** `Params.foot_pin` (por defecto más robusto que `hand_pin` **[P]**) y el lugar `tobillo` para el tipo `mushroom`, con `fit` automático como la mano. **1–2 d.**
   > **Hecha 2026-11-29.** `Params.foot_pin` = `PinSpec(4.0, 3.2, 6.1, 1.6)` (`hand_pin` × 4/3 **[I]**: confirmar con probeta); no se escribe en `to_dict` mientras sea el valor por defecto. `end_pin(p, "pie")` lo usa y `mushroom` admite `tobillo`. Falta mostrarlo en la GUI (etapa 6).
4. **Catálogo.** Clase de puerto `tobillo`, tipo de pieza `pie` (reglas de `parts.py`), `Catalog.cut_ankle` (el equivalente de `cut_wrist`), `extract`, contrato de talles (`HARD_CLASSES`), `capacity`/`ports` para la compatibilidad, claves es/en/pt. **5–8 d.**
   > **Parcial, 2026-11-29.** Hecho: `Catalog.cut_ankle` (`plan_ankle_cut`, `default_foot_id`) y `afm catalogo cortar-tobillo`, sobre el mismo cuerpo que `cut_wrist` (`_plan_end_cut` + `END_CUTS`). Falta: contrato de talles (`HARD_CLASSES`), `capacity`/`ports`, `agregar --tobillo`, claves es/en/pt y probar una receta con pierna sin pie + pieza `pie`. `tests/test_cut_ankle.py` (6).
5. **CLI.** `afm extraer-pie`, `--pie`, `catalogo agregar --tobillo`. **1–2 d.**
   > **Hecha 2026-11-29 (sin `catalogo agregar --tobillo`, que va con la etapa 4).** `Project.foot` (se escribe solo si hay y fuerza la versión 2), `afm extraer-pie` y `afm build --pie`, `--pie-puntos`, `--pie-giro`, `--pie-invertir`, `--pie-union`, `--pie-solape`. Con piezas de catálogo se rechaza. `tests/test_end_cli.py` (6).
6. **GUI.** Ventanas del pie espejo de las de la mano (la GUI GTK no se puede probar en el entorno de desarrollo, R6). **6–10 d.**
   > **Hecha 2026-11-29 (sin pie de catálogo ni corte del tobillo en la pestaña del catálogo, que van con la etapa 4).** `Session` y `Controller` con el flujo de la mano espejado (modos `FOOT_EXTRACT` / `FOOT_PLACE`, 3 clics en el tobillo; ajustar giro, lado y unión; `figure_without_ends()` con mano y pie a la vez), `foot_pin` en Parámetros (grupo «Pie articulado») y su diagrama, sección «Pie estándar» en Planos y claves es/en/pt. La ventana GTK no se probó (R6). `tests/test_gui_foot.py`.

Total B: 21–34 d si se suma todo; 19–30 d con los solapes habituales. Las etapas 1–3 y 5 (motor y CLI, sin catálogo ni GUI) son un primer hito usable: **10–16 d**.

## 4. Lo que se mantiene del plan de plugins

- El corte sigue siendo un plano (`ContactFace`/`PortFrame`): el tobillo es un lugar más.
- Un pie de catálogo con pasador es el tipo `mushroom` con el pasador ajustado (`fit_*_pin`): no hace falta un tipo nuevo, sí el lugar `tobillo` en los `slots`.
- `offer()` y la guía de cortes lo listarán solos una vez que el lugar exista.
- La probeta del tobillo reutiliza la del hongo (`afm probe --tipo hongo`) con un pasador fino.

## 5. Preguntas para el cliente **[P]**

> **Respondida 2026-11-29: A y después B.** El camino A ya arma en el motor (rodilla + tobillo `swivel` en la pierna del muñeco: muslo / canilla / pie, sin problemas de validación; `tests/test_joint_ankle_chain.py`). B queda para después de A. Sin probeta del tobillo por ahora: la impresora del cliente está rota.


1. **¿A, B o A y después B?** ¿Los pies tienen que ser **intercambiables** entre figuras de la línea (como las manos) o alcanza con que el tobillo gire en cada figura?
2. **¿El pie gira libre (360°) o solo flexiona (planta)?** Un pasador normal al plano gira libre como la mano; si debe balancear adelante/atrás, es una bisagra de rango corto (`hinge`) o una rótula.
3. **¿La planta tiene que quedar apoyada y la figura de pie?** Un tobillo que gira libre deja el pie rotar hacia los lados: ¿se acepta, o hace falta un tope (clic con `detent`)?
4. **Altura de la línea:** ¿los pies estándar se miden a la misma altura de figura que las manos (130 mm, `LINE_HEIGHT_MM`)?

## 6. Qué no se verificó
Ninguna estimación de días [I]; que un pie imprima de pie sobre el pasador (hace falta una probeta); la GUI; los dorados de las figuras reales (necesitan sus STL).
