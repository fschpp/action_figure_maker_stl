# Action Figure Maker

**English** · [Español](README.es.md)

Turn a single-piece STL of a figure into a **jointed action figure that prints already assembled** — no glue, no screws.
Arms, legs, neck and waist move on printed pins, in the style of the 1980s Kenner figures.

Desktop app for Linux (Python + GTK4).

![Planes and limb outlines drawn over a textured figure](docs/screenshots/01-planes-and-outlines.jpg)

## Features

### From STL to a print-in-place articulated action figure ready for 3D drinting in color

* **Cutting by planes.** Define the symmetry plane and one plane per limb (3 points each) directly on the 3D model. Arms, legs, neck (head) and waist (turn) are separated along those planes, and you work on one side while the other is mirrored (live mirror).
* **Automatic outlines.** Each limb gets a cut outline that the program proposes automatically from the figure's silhouette; you only fix vertices, and you can add a 2nd and 3rd outline for more complex cuts (for example the hip step on the legs).
* **Print-in-place.** The torso comes out as one piece, and arms and legs are trapped in cavities on mushroom-head pins, so the whole figure is printed in a single run, already assembled and seated.
* **Joint simulator.** Place a pin on the cut face and the app simulates the joint: it shows the bend range, the heat/snap behaviour and the collisions before you print anything. Elbows and knees are supported as well as shoulders and hips.
* **X-ray view.** Draw the figure translucent to see the pins, sockets and joint walls inside, and view the generated figure in the seated hip pose to check collisions. Display only: it changes neither the figure nor the export.
* **Joint plugins** (`afm/joint_types`) and a **line profile** (clearances, pin sizes, seated angle), plus calibration test pieces to tune your printer.
* **Replacement heads.** Swap the original head for another STL: it is scaled uniformly to the neck base, you can rotate it, trim its base with a 3-point plane and choose where the neck pin goes.

![Generated figure and the joint check report](docs/screenshots/02-generated-figure.jpg)

![X-ray view of the seated figure showing pins and sockets](docs/screenshots/03-xray-hip-pose.jpg)

![Joint simulator on a leg](docs/screenshots/04-joint-simulator-leg.jpg)

![Joint simulator on an arm](docs/screenshots/05-joint-simulator-arm.jpg)

### Part catalog: mix and match

Every generated limb, torso, pelvis, head, hand and accessory can be saved into a **part catalog** and reused later:

* **Combine figures.** Assemble a new figure from catalog parts without opening any STL — torso from one hero, head from another, arms and legs from a third. Choose click-in shoulders and hips, elbow and knee joints, hand rotation and an articulated (separate) hand, and scale each part in X, Y and Z.
* **Weapons and accessories.** Parts of type *weapon/accessory* travel with the figure and are checked for fit against the figure's hand (hand grip axis, drill diameter). Weapons can also be mounted on the body.
* **Mounts.** Horse-riding support: static horses that take the seated articulated figure.
* **Versioned parts.** Saving to the catalog can create a *new version* of a part that already exists; figures built with the previous version keep using it. Parts can be certified, tagged and filtered.
* **Catalogs by line.** A catalog belongs to a figure line (for example `proceres-127`, 127 mm), and compatibility between cuts is checked before you assemble.

![Part catalog manager](docs/screenshots/07-part-catalog.jpg)

![Assembling a figure from catalog parts](docs/screenshots/10-assemble-from-catalog.jpg)

![Saving the generated parts to the catalog, with a replacement head](docs/screenshots/12-save-to-catalog.jpg)

### Color

* **Import files with color.** Open a textured FBX and keep its colors on the printed pieces. The app groups the texture into *K* dominant colors, you assign a color role to each (skin, gold, black, white…), and the color is baked into the piece.
* **Color roles and palette.** Each line has a palette of named roles (skin, blue suit, red, gold…). Change a role once and every piece that uses it is recolored — in the catalog and in assembled figures.
* **Catalog color replacement.** Recolor pieces of the catalog by role when you assemble a figure, or retouch a single piece with the paint tool (brush, line, circle, square, fill, whole polygon, erase, undo/redo).
* **3MF export.** Colored figures can be exported as 3MF for multi-color printing (Bambu Studio and similar slicers), next to the usual per-piece STL files.

![Importing colors from a textured FBX](docs/screenshots/13-fbx-color-roles.jpg)

![FBX colors applied to a catalog head](docs/screenshots/14-fbx-color-piece.jpg)

![Trying the FBX colors on the piece](docs/screenshots/15-fbx-try-on-piece.jpg)

![Line palette with color roles](docs/screenshots/09-color-roles.jpg)

![Paint tool for retouching a part's color](docs/screenshots/08-color-painting.jpg)

### Online catalogs: publish and import

* **Browse online catalogs.** Search by name, author or tag; filter by type, category, line and license; sort by most downloaded.
* **Install packages** (a `.zip` with the parts, their colors and a manifest) from an online index, check compatibility with your own catalog first, and keep the catalog available offline.
* **Publish your own.** Share a catalog or a collection of parts as a package on GitHub Releases and list it in an index. You can also add third-party indexes.
* Listings are **unverified**: the index does not review the content, and the license and origin are declared by whoever publishes the package. Check the license before reusing a package.

![Browsing online catalogs](docs/screenshots/06-online-catalogs.jpg)

![Replacement head ready on the figure](docs/screenshots/11-replacement-head.jpg)

> The sample package *Heroes America – Wave 1* (San Martín, Güemes, Bolívar and Sucre, 127 mm line, CC-BY-NC-4.0) is published through the online catalog.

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
