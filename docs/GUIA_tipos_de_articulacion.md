# Guía: escribir un tipo de articulación

Un tipo es una clase en `src/afm/joint_types/` (internos) o en un plugin de terceros (§5); `ball.py` es el ejemplo más completo y `mushroom.py` el más corto.

## 1. Qué tiene que tener la clase
- `id`, `labels` (es/en/pt), `api_version = API_VERSION`, `slots` (lugares donde se ofrece: `hombro`, `cadera`, `brazo`, `pierna`, `biceps`, `muslo`, `canilla`, `codo`, `rodilla`; `rueda` para vehículos, ver `PLAN_vehiculos.md`).
- `params_cls`: un `@dataclass(frozen=True)` con sus medidas, todas con valor por defecto, en mm absolutos de impresión.
- `default_params(params, slot)`, `requires(jp, params, slot)` → `FaceRequirements` (cuerpo necesario detrás de la cara; la guía de cortes lo usa para ofrecer o descartar el tipo) o `None`, `pin_shift(...)`.
- `build(site: JointSite) -> JointResult`:
  - `pieces["child"]`: la hija con su parte del mecanismo (cuello, bola, vástago…).
  - `cutters["parent"]`: lo que se **resta** al anfitrión (la cavidad con holgura `site.params.clearance`).
  - `motion`: `RevoluteMotion(limb, centro, eje, (a0, a1))` si gira sobre un eje, `ConeMotion(...)` si es una rótula.
  - `warnings` / `report`: avisos y datos para el informe de armado.
- Formulario de parámetros (opcional): los campos numéricos y booleanos del `params_cls` salen solos en `Controller.joint_profile_fields(lugar)` (`joint_types.fields.fields_of`), con rango de 0 a 4 veces el valor por defecto. Para un rango propio, `param_ranges = {campo: (mín, máx, paso)}`. Si lo que se edita no es el `params_cls` (la bisagra recibe un `JointSpec`, pero sus medidas son las de `HingeSpec`), `form_cls` y `form_defaults(params, slot)`. `afm joint-type campos [ids]` muestra cómo queda.
- `test_site()` (opcional): un corte sintético chico donde el tipo debe cumplir todo; sin él se usa uno genérico.

El motor trabaja el lado `+X` y espeja; el tipo no se ocupa del lado izquierdo/derecho.

## 2. Probarlo sin registrarlo
```
afm joint-type check --clase mi_paquete.mi_tipo:MiTipo     # el kit de conformidad, sin tocar REGISTRY
afm joint-type check ball                                  # uno ya registrado
afm joint-type check                                       # todos
afm joint-type list                                        # ids, lugares y parámetros
```
El kit comprueba: determinismo, mallas válidas, giro libre en todo el recorrido (`motion.poses()`), retención (la hija corrida 1 mm en ±X, ±Y, ±Z choca: no sale sola), pared alrededor de la cavidad ≥ `min_wall` (medida por muestreo, con la tolerancia del muestreo), espejo exacto, `requires()` coherente y que el módulo solo importe lo permitido. Sale con código 1 si algo falla.

## 3. Registrarlo
1. Importarlo y sumarlo a `BUILTIN` en `joint_types/__init__.py`.
2. Si se despacha por `mechanism` en un miembro, `pipeline.build` ya lo toma del registro; un tipo que no es un eje devuelve un `ConeMotion` y la validación de recorrido lo recorre por grilla de poses.
3. Pruebas: una `tests/test_joint_<id>.py` con el kit (`failures(check_type(Mi()))`) y una por cada propiedad propia (retención, labio, holgura…).
4. Probeta física: sumar un `tipo` a `probes.py` (`probe_files`), a `afm probe --tipo` y a `profile.probe_cell_*`, como `rotula`.

## 4. Cuidados que ya costaron
- El cuerpo de la hija limita el recorrido más que el mecanismo: medir con `motion_interference` antes de declarar un rango.
- Un relieve en el anfitrión puede desconectar el torso (`torso: N componentes` en la validación).
- Ningún tipo puede asumir que el ángulo de la pose impresa es 90°: una rótula imprime de pie (`print_pose()`).

## 5. Plugins de terceros (nivel N2)
Un tipo puede vivir fuera del repo. Hay dos formas de entregarlo:
- **Paquete de pip** con un entry point del grupo `afm.joint_types` (`[project.entry-points."afm.joint_types"]`, `mio = "mi_paquete:MiTipo"`): el objeto es una clase de tipo, una instancia o una lista.
- **Carpeta de plugins** (`$AFM_PLUGINS` o `~/.config/afm/plugins/`): un `mio.py` (o `mio/__init__.py`) que define `JOINT_TYPES = [MiTipo]`.

**Nada se importa sin aprobación.** `afm joint-type plugins listar` muestra lo encontrado (sin importarlo), su huella sha256 y el estado: `sin_aprobar`, `aprobado`, `cambiado` (el código ya no es el aprobado) o `ausente`. `afm joint-type plugins aprobar <clave>` pide confirmación (`--si` para no preguntar) y guarda la huella en `~/.config/afm/plugins.json` (`$AFM_PLUGINS_CONFIG`); `revocar <clave>` la quita. Desde entonces el CLI y `afm-gui` cargan el plugin al arrancar; si su código cambia deja de cargarse y avisa hasta que se apruebe de nuevo. `afm --sin-plugins` o `AFM_SIN_PLUGINS=1` los apagan; en la versión web no se cargan nunca.

Reglas: no puede reemplazar un tipo interno; entra entero o no entra (si uno de sus tipos falla, no queda ninguno); un plugin roto se avisa y no impide arrancar. El informe de armado trae `plugins` (tipo, clave, origen y sha256) cuando se usó uno, y `compat.recipe_key` suma su versión y huella. Probalo antes con `afm joint-type check --clase`. Un ejemplo completo e instalable: `examples/plugin_hongo_corto/` (`pip install ./examples/plugin_hongo_corto`).

**Desde la ventana.** En Parámetros, bajo «Tipo de articulación por lugar», el botón «Plugins…» abre la lista con el estado de cada uno, su huella y los archivos; «Aprobar…» muestra la huella y pide confirmar, «Revocar» la quita. Aprobar o revocar se aplica al reiniciar la aplicación (no se importa código a mitad de una sesión).

**Límites.** Un plugin aprobado corre con tus permisos y no está aislado: el kit y el control de piezas del motor atajan errores, no código malicioso. El proyecto es GPL-3.0-or-later: un plugin que importa `afm` es obra derivada y tiene que ser compatible con la GPL (no es asesoría legal). Un paquete de catálogo nunca trae código; solo declara `tipos_articulacion` y `instalar` avisa si falta.
