# action_figure_maker_stl

[Español](README.md) · **English**

Desktop application (Python + GTK4) that takes a single-piece STL (a 10 cm figure) and returns a
**jointed, seated figure assembled in a single print** (print-in-place), in the style of the 1980s
Kenner figures: a one-piece torso, with arms and legs trapped in cavities over mushroom-head pins.

[Online version](https://fschpp.github.io/action_figure_maker_stl/)

Design documentation (Spanish): [`docs/PLAN_herramienta_stl_articulable.md`](docs/PLAN_herramienta_stl_articulable.md).
Reference manual process (Onshape, Spanish): [`docs/tutorial_onshape.md`](docs/tutorial_onshape.md).

## Status

See [`PROGRESS.md`](PROGRESS.md).

## Installation (use)

### Flatpak (no dependencies)

Download the `.flatpak` for your architecture from the [Releases](https://github.com/fschpp/action_figure_maker_stl/releases) page:

```bash
flatpak install --user ActionFigureMaker-x86_64.flatpak
flatpak run io.github.fschpp.ActionFigureMaker
```

It needs Flatpak and Flathub (for the GNOME runtime). Command line: `flatpak run --command=afm io.github.fschpp.ActionFigureMaker --help`.

### Debian / Ubuntu and derivatives, with GTK4 from apt

```bash
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 libgl1 libegl1
./packaging/instalar.sh
```

This puts the program in the application menu and `afm-gui` / `afm` in `~/.local/bin`. One-page summary (Spanish): [`docs/manual_corto.md`](docs/manual_corto.md).

## Installation (development)

```bash
pip install -e ".[dev]"
pytest
```

## Graphical interface

```bash
afm-gui [figure.stl | project.proyecto]
```

Usage guide (Spanish): [`docs/tutorial_gui.md`](docs/tutorial_gui.md).

### Interface language (es / en / pt)

The interface is available in Spanish, English and Portuguese (using [`python-i18n`](https://pypi.org/project/python-i18n/)). Change it
from the language button in the header bar (the window is rebuilt without losing the figure); the choice is remembered for the next
launch. You can also use `afm-gui --lang en` or the `AFM_LANG=pt` environment variable; with neither, the system language is used.
Priority order: `--lang` > `AFM_LANG` > the one chosen in the window > the system language > Spanish.

The strings live in `src/afm/locales/{es,en,pt}.json` (nested keys; `%{var}` for variables). Spanish is the source and fallback language.
To add a string: create the key in `es.json`, translate it in `en.json` and `pt.json`, and use
`tr("section.key", var=...)` (or `lz("section.key")` for module-level constants, which are translated when displayed with `loc()`).
`tests/test_i18n.py` checks that the three languages have the same keys and variables.

## Usage (engine, no interface)

```bash
afm demo --out out/demo            # generates a synthetic figure and articulates it
afm build figure.stl project.json --out out/figure
```

Accessories for the standard hand (swords, rifles… with a toothed grip that fits into the fist without glue; `src/afm/props.py`):

```bash
afm agarre out/hand/hand.stl --out out/grip        # drills the fist and generates a test sword plate with 3 tooth sizes
# options: --taladro 2.4 --vastago 2.0 --ranura 0.5 --largo-lengueta 8 --dentados 2.7,2.9,3.1
# writes <hand>_agarre.stl (+ .mano.json with the axis and the bore Ø), <hand>_espadas_prueba.stl (lying flat, flat bottom) and a .json report
afm agarre out/hand/hand.stl --catalogo PATH --id-mano mano-guemes-agarre-01 --id-accesorio espada-prueba-01   # also saves it in the catalog
afm catalogo importar-accesorio PATH sword.stl --largo-canal 10.1 --taladro 2.4 --dentado 2.9                  # a custom weapon with its grip
afm catalogo listar PATH --compatible-con mano-guemes-agarre-01    # which accessories hold in that hand (and vice versa)
```

Custom weapons (any STL → a line weapon, with the grip already known to fit; `src/afm/weapon.py`):

```bash
# 1) scale (--largo MM or --escala F; default 0.40 × the line height) and 2) cut the original handle with a 3-point plane
#    (coordinates of the original STL; written with = so a negative first number isn't taken for an option) and add the grip
afm catalogo importar-arma PATH excalibur.stl --corte=44,0,0;44,1,0;44,0,1 --largo 51 --id excalibur-01
# 3) it becomes an "accessory" piece of the line (with the most recent grip-ready hand in the catalog; --mano REF for another one)
afm catalogo listar PATH --tipo accesorio
# 4) it travels with the figure: a recipe with "accesorios": ["excalibur-01"] (afm armar) or the main window's project
```

In the main window: the "Weapon (accessory)" section (import the STL, length/scale, cutting plane with 3 clicks, flip side, rotation, save to the
open catalog) and the "Accessories that travel with the figure" section (checkboxes with the catalog's accessories). On export, the weapon is written
as a separate STL in `piezas/<figure>_<id>.stl` (lying down, ready to print) and ALSO inside `<figure>_ensamblada.stl`, to the right of the figure and at
the height of its bed, with 10 mm of separation; it is not placed in the fist. `.proyecto` files and recipes store it as a reference to the catalog (path + id@version + sha256).

Did the weapon come out too small or too big? Size simulation (`src/afm/weapon_fit.py`, nothing printed): in the window, the "Weapon (accessory)" summary
adds how far it sticks out of the standard hand's fist (and how much of the figure's height it takes up), the guard in front of the fist, whether it touches the hand and whether it comes out
crooked; a mount's preview adds how much of the height the sheathed weapon takes up, how high above the floor the tip ends up, how far it rises above
the head and whether it collides with the limbs on that side. These are indicative warnings (a line sword is ≈ 0.40 × the height): they block nothing. From the
command line:

```bash
afm simular-arma PATH excalibur-01 [--mano REF] [--out folder]   # --out writes arma_en_mano.stl (hand and weapon together) to look at in the viewer
```

In the catalog, the grip-ready hand is a `mano` (hand) piece and the weapon is an `accesorio` (accessory) piece; the grip (bore Ø, channel, shaft, teeth…) goes in
`mecanismo.agarre` of each one, and `afm catalogo verificar` checks it. Compatibility is cheap (metadata only): bore Ø, shaft,
retaining tooth, tab deformation, tooth shoulder against the channel length and bearing outline.

Parts catalog of a line (plan `docs/PLAN_piezas_intercambiables_catalogo.md`, phases 0–2):

```bash
afm catalogo crear ~/catalogs/proceres-130 --linea proceres-130 --altura 130
afm catalogo importar-mano ~/catalogs/proceres-130 out/hand/hand.stl   # standard hand from `afm extraer-mano`
afm catalogo agregar-stl PATH leg.stl --tipo pierna --puerto cadera x1 y1 z1 x2 y2 z2 x3 y3 z3
# catalog arm with the hand attached → a new version without the hand ("muneca" port) + a separate "mano" piece (the original is untouched):
afm catalogo cortar-muneca PATH brazo-guemes-01 --muneca x1 y1 z1 x2 y2 z2 x3 y3 z3   # point 1 = thumb side
# in the GUI: "Manage catalog" → pick the arm → "Cut the hand…" → 3 clicks on the wrist in the preview (the 1st on the thumb side);
# in the preview: dragging rotates, the wheel (or − / +) zooms in and out, the right button pans, "3/4 view" resets.
# the hand is shown in green ("Flip side" if it is reversed), pick the hand's id and "Save". The original arm is untouched.
afm catalogo listar PATH [--tipo mano] [--compatible-con brazo-01]
afm catalogo verificar PATH
# in the GUI: "Assemble from catalog…" builds a new figure from catalog parts, without opening an STL (equivalent to `afm armar` with a recipe).
# "Assemble and export" (and `afm armar`) also writes `<figure>.proyecto`: it opens in the main window WITHOUT the STL (the base body comes from the
# line's catalog and the figure is shown in parts); if the catalog moved folders, the window asks where it is.
# Long tasks (assemble, generate, export, open STL) show a bar with percentage, pending tasks and estimated time.
# Accessories that accompany the figure: the recipe accepts "accesorios": ["espada-prueba-01@1"] (catalog `accesorio` pieces; in the GUI,
# the "Accessories that accompany the figure" section of "Assemble from catalog"). `afm armar` writes them separately in piezas/<figure>_<id>.stl (lying on the
# bed, real mm), adds them to <figure>_lista_de_piezas.{json,md} and to the report with their compatibility with the figure's hand; they do NOT go in the
# assembly or in the fist. An accessory that "doesn't hold" in that hand (no bore, or a different Ø) still accompanies it, with a warning.
afm catalogo eliminar PATH pierna-belgrano-01@1 brazo-belgrano-01@1 [--buscar DIR] [--si]   # deletes versions (id@n) from disk; warns who uses them

# Cut guide (plan `docs/PLAN_compatibilidad_cortes_catalogo.md`, phases 0 and 2): how much of the catalog each cut accepts, without generating anything.
afm catalogo cobertura PATH pierna-guemes-01 [--todas]       # each port of the piece against the rest of the catalog (same criterion as --compatible-con)
afm guia figure.stl figure.proyecto --catalogo PATH          # measures the face of each cut (shoulder, hip, neck): equivalent and inscribed radius,
                                                             # lateral position, pin margin, and its coverage as a plug and as a socket
afm guia figure.stl figure.proyecto --catalogo PATH --ajustar [--rango 2 --paso 0.25] [--guardar output.proyecto]   # tries shifting each cutting plane
afm guia figure.stl figure.proyecto --catalogo PATH --estandar [--guardar output.proyecto]   # brings each limb's face to the nearest contract size (adjusts cap_radius; with "outward" extrusion also cut_offset) and says what it could not fix
afm desde-patron guemes.proyecto hero.stl [--out hero.proyecto] [--corona Z] [--entrepierna MM]   # project for a new hero from the pattern figure: copies its planes (waist, neck, knee, elbow, wrist), redraws the silhouettes with the automatic proposal and leaves a review PNG (planes over the figure, front and side)
                                                             # "outward" limb and says which gives the most coverage (not applicable to "symmetric" limbs: the face comes from the STL)
python tools/calibrar_compat.py PATH --escribir --out docs/CALIBRACION_compat.md   # contrasts the cheap check with build + validate (minutes per combination)

# Line interface contract (phase 1 of the same plan): face sizes and lateral position per port class, in the `interfaz` key of linea.json.
afm catalogo contrato PATH --calibrar [--tolerancia 0.4] [--metrica equivalente|inscrito]   # proposes sizes by grouping the plugs' radii in the catalog (writes nothing)
afm catalogo contrato PATH --calibrar --guardar              # …and saves it in linea.json (refuses if the proposal has problems)
afm catalogo contrato PATH [--ver | --validar | --quitar]    # view the contract and each piece's size / check consistency / delete it

# Host capacity (phase 3): how much body the torso or pelvis leaves behind each pinned socket.
afm catalogo capacidad PATH [ID …]                           # measures on the STL of already cataloged pieces and says whether the line's pin fits
afm catalogo certificar PATH [ID…] [--estado] [--forzar]   # assembles each arm/leg/head on a panel of torsos (its own + lower/median/higher capacity) and saves the certification in compat.json; `listar` shows "certified k/n"; the key includes pieces, Params, contract and engine: any change invalidates it
python tools/dejar_uno_afuera.py PATH --figuras FOLDER [--metrica inscrito] [--out report.md]   # "leave one out" test: each real figure as a new one (contract with the others, adjustment, cross combinations of the same size)
afm catalogo capacidad PATH [ID …] --escribir                # …and saves it in the .pieza.json (does not touch the STL, the hash or the version)
```

"Cataloging" (`afm catalogo agregar`) prints the coverage of each newly saved piece. Coverage is **cheap** (metadata only) and counts, among the
pieces of OTHER figures with the opposite port, how many give ok / warning / no. With `<catalog>/calibracion.json` (written by `tools/calibrar_compat.py --escribir`)
it adds the *expected* probability that full compatibility also passes (Wilson lower bound at 95 %, with its *n*). In the GUI,
"Cut guide…" (Catalog tab) shows the same for the open figure.

The **contract** (`src/afm/interface.py`) fixes, per class, the sizes (equivalent radius of the face ± tolerance), the lateral x position of the
shoulder and hip, and the axis; neck and waist carry a soft contract (scale ≤ ±10 %). The radius metric belongs to the contract (`metrica` per class): "equivalent" (that of the circle of the same area, the default) or "inscribed" (the largest circle that
fits in the face, which is what decides whether the pin fits with a wall; on elongated faces it is 25–35 % smaller). A contract without `metrica` behaves as always and its fingerprint does not change.
Measurements are brought to the contract's height
(pins do not scale) and a size cannot drop below the physical floor (shaft Ø / 2 + minimum wall). Pieces are immutable: their size is
derived on the fly, not stored in them. `afm catalogo verificar` warns about plugs "outside the contract" (not a problem) and the contract's
fingerprint enters the key of `compat.json`; without a contract everything works as before.

The **capacity** (`src/afm/capacity.py`) is measured when cataloging (`extract_all`) and stays in the port of each pinned socket (`capacidad`,
an optional key of `afm-pieza-1`): the depth to the opposite skin under the head's footprint (rays without the points less than
`min_wall` from the face's edge, where the skin curves) and, at the hip, where the head sits relative to the symmetry plane (same computation as
`pipeline.hip_pin_walls`). `port_compat` compares it with what the line's pin requires (`shaft_len + head_h + clearance + min_wall`) and answers "no" if it
falls short, a warning if less than 0.5 mm is left over. A socket without the data (an old piece) is not judged: it is marked `sin_capacidad` and does not drop a level.

## Conventions

* Units: mm. Figure normalized to `ref_height` mm from feet to crown (100 by default; changed in the GUI,
  "Parameters → Figure height" + "Apply", which also rescales planes, silhouettes and trims; pins,
  clearance and the click are absolute measures and are not scaled).
* Axes: Z up, X left-right, Y back-front (front = +Y).
* The **left (+X)** side is worked on and mirrored; the torso comes out welded as a single piece.
  If the torso has an asymmetric design (a cross-body sash, medals on one side only), set
  `torso_mirror = 0` ("Parameters → Mirrored torso" in the GUI): the torso keeps both sides of the STL and only
  the limbs are mirrored (the head already comes out whole from the STL).

### Proportion adjustments and catalog pelvis

You can keep the project's torso when importing a pelvis, split the current figure and scale its original pieces
separately before regenerating the joints. See [GUI and CLI usage](docs/ajustes_piezas.md) (Spanish).

## License

GPL-3.0-or-later (see `LICENSE`). Uses manifold3d (Apache-2.0), three.js (MIT) and Pyodide (MPL-2.0).
