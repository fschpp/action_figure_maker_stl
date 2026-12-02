# Action Figure Maker

**English** · [Español](README.es.md)

Turn a single-piece STL of a figure into a **jointed action figure that prints already assembled** — no glue, no screws.
Arms, legs, neck and waist move on printed pins, in the style of the 1980s Kenner figures.

Desktop app for Linux (Python + GTK4). [Try the online version](https://fschpp.github.io/action_figure_maker_stl/).

## Install

**Flatpak (easiest, nothing else to install).** Download the `.flatpak` for your computer from the
[Releases](https://github.com/fschpp/action_figure_maker_stl/releases) page, then:

```bash
flatpak install --user ActionFigureMaker-x86_64.flatpak
flatpak run io.github.fschpp.ActionFigureMaker
```

**Debian / Ubuntu:**

```bash
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 libgl1 libegl1
./packaging/instalar.sh
```

This adds *Action Figure Maker* to your application menu.

## Use

1. Open the app (`afm-gui`) and load your figure's STL file.
2. Mark where the arms, legs, neck and waist are cut.
3. Generate and export. You get STL files ready to print, in a single print.

Step-by-step guide (Spanish): [`docs/tutorial_gui.md`](docs/tutorial_gui.md) · One-page summary: [`docs/manual_corto.md`](docs/manual_corto.md)

The interface speaks English, Spanish and Portuguese. Switch it with the language button at the top, or start with `afm-gui --lang en`.

## More

* Command line, parts catalogs, weapons and accessories: [`docs/referencia_motor.md`](docs/referencia_motor.md) (Spanish)
* Project status: [`PROGRESS.md`](PROGRESS.md) · Design notes: [`docs/`](docs/)
* Developers: `pip install -e ".[dev]"` then `pytest`

## License

GPL-3.0-or-later (see `LICENSE`). Uses manifold3d (Apache-2.0), three.js (MIT) and Pyodide (MPL-2.0).
