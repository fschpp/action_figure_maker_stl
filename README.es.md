# Action Figure Maker

[English](README.md) · **Español**

Convierte el STL de una figura de una sola pieza en una **figura articulada que se imprime ya armada**, sin pegamento ni tornillos.
Brazos, piernas, cuello y cintura se mueven sobre pasadores impresos, al estilo de las Kenner de los 80.

Aplicación de escritorio para Linux (Python + GTK4).

## Instalación

**Flatpak (lo más fácil, no hay que instalar nada más).** Bajá el `.flatpak` para tu computadora desde la página de
[Releases](https://github.com/fschpp/action_figure_maker_stl/releases) y:

```bash
flatpak install --user ActionFigureMaker-x86_64.flatpak
flatpak run io.github.fschpp.ActionFigureMaker
```

**Windows 10 / 11 (64 bits, beta).** Bajá `ActionFigureMaker-Setup-x86_64.exe` (se instala para tu usuario, sin permisos de
administrador) o `ActionFigureMaker-portable-x86_64.zip` (descomprimí y abrí `ActionFigureMaker.exe`) desde la página de
[Releases](https://github.com/fschpp/action_figure_maker_stl/releases); no hay que instalar nada más. Windows SmartScreen va a
avisar de «editor desconocido» porque el instalador no está firmado: elegí *Más información* → *Ejecutar de todas formas*.
Podés verificar la descarga con `SHA256SUMS`. Sin placa de video con OpenGL 3.3 (máquinas virtuales, escritorio remoto) la app
pasa sola a un modo por software, más lento. Detalles y límites conocidos: `docs/PLAN_windows_msys2.md`.

**Debian / Ubuntu:**

```bash
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 libgl1 libegl1
./packaging/instalar.sh
```

Esto agrega *Action Figure Maker* al menú de aplicaciones.

## Uso

1. Abrí la aplicación (`afm-gui`) y cargá el STL de tu figura.
2. Marcá dónde se cortan los brazos, las piernas, el cuello y la cintura.
3. Generá y exportá: obtenés los STL listos para imprimir, en una sola impresión.

Guía paso a paso: [`docs/tutorial_gui.md`](docs/tutorial_gui.md) · Resumen de una página: [`docs/manual_corto.md`](docs/manual_corto.md)

La interfaz está en español, inglés y portugués. Se cambia con el botón de idioma de la cabecera, o con `afm-gui --lang es`.

## Más

* Línea de comandos, catálogos de piezas, armas y accesorios: [`docs/referencia_motor.md`](docs/referencia_motor.md)
* Estado del proyecto: [`PROGRESS.md`](PROGRESS.md) · Notas de diseño: [`docs/`](docs/)
* Desarrollo: `pip install -e ".[dev]"` y `pytest`

## Licencia

GPL-3.0-or-later (ver `LICENSE`). Usa manifold3d (Apache-2.0), three.js (MIT) y Pyodide (MPL-2.0).

## Vehículos (en desarrollo)

Separa las ruedas de un STL armado en varias cáscaras y las une al chasis con un eje partido a presión:
`afm vehiculo analizar auto.stl -o auto.json` y `afm vehiculo armar auto.json -o salida/`. Detalles en
[`docs/PLAN_vehiculos.md`](docs/PLAN_vehiculos.md).
