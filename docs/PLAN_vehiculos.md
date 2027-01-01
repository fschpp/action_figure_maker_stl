# Plan: vehículos articulados

Importar el STL de un vehículo hecho de muchas cáscaras, separar lo que se mueve y articularlo al chasis. Se imprime en piezas y
se arma a presión.

## V1 — ruedas, hélices y volantes (hecho)
- Tipo de articulación `split_axle` (`joint_types/split_axle.py`): eje partido en dos uñas con cabeza achaflanada, en el chasis;
  agujero pasante en la rueda; rebaje en la raíz para alargar la parte que flexiona.
- `vehicle.py`: cáscaras, detección de ruedas, reparación sin recortes, armado y exportación.
- CLI:

```
afm vehiculo analizar examples/avion.stl -o vehiculo.json --largo 150   # + vehiculo.ply a color para revisar
afm vehiculo armar vehiculo.json -o salida/
```

### El JSON del vehículo
Cada pieza: `nombre`, `tipo` (`rueda` | `helice` | `volante`), `eje` (`x` | `y` | `z`), `cascaras` (números) y/o
`caja` (`[[x,y,z],[x,y,z]]` en mm: toma las cáscaras que caben enteras), `centro` opcional (`[x,y,z]` mm) y `articulacion`
(`{"tipo": "split_axle", "axle_d": 5, "lip": 0.4, ...}`, los campos de `SplitAxleSpec`). Las ruedas se detectan solas; hélices y
volantes se agregan a mano (`examples/avion_vehiculo.json` trae la hélice).

### Impresión
- Ruedas y hélice salen acostadas (eje vertical).
- El chasis se imprime de pie: la ranura queda horizontal y las capas corren a lo largo de las uñas. El eje es horizontal:
  necesita soporte debajo.
- Los números de `SplitAxleSpec` son de cálculo (deformación ≤ 2 %), **sin probeta física todavía**.

## V2 — puertas
Bisagra de pasador vertical para piezas `puerta`; incluye separar una puerta que no es una cáscara aparte (corte por plano o contorno).

## V3 — interfaz gráfica (hecho, antes que V2)
Incluye el corte por 3 puntos con pasador hongo (`cortes` en el JSON, piezas de tipo `pieza`), que se imprimen armadas.
`afm-gui` → Abrir → «Vehículo…»: abrir STL o JSON, largo impreso, elegir cáscaras con clic, crear ruedas, hélices y volantes,
medidas del eje, armar, ver el resultado y exportar (`gui/vehicle_state.py` sin GTK + `gui/vehicle_window.py`).
Falta: animar el giro y traducir los avisos del motor (hoy salen en español).

## V4 — surcos y pasadores deslizantes (cola de milano)
Elegir una cara, trazar el surco sobre ella y generar la ranura cola de milano más el pasador deslizante (holgura y ángulo
configurables), como otro tipo de unión.

## V1.1 — pendientes
- Probeta `split_axle` en `afm probe`.
- Avisar de paredes finas al escalar (parantes y riostras del avión quedan cerca de 1 mm a 150 mm).
- Cerrar las aristas no-variedad que quedan en chasis con cáscaras que se rozan.
