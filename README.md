# Action Figure Maker

**English** · [Español](README.es.md)

Turn a single-piece STL of a figure into a **jointed action figure that prints already assembled** — no glue, no screws.
Arms, legs, neck and waist move on printed pins, in the style of the 1980s Kenner figures.

Desktop app for Linux (Python + GTK4) and Windows

![Planes and limb outlines drawn over a textured figure](docs/screenshots/01-planes-and-outlines.jpg)

## Features

### From STL to a print-in-place articulated action figure ready for 3D printing in color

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

* **Build a new figure from catalog parts.** The *Assemble figure from catalog* window needs no STL: pick one part for each place, starting with the torso (torso, pelvis, head, arm, leg, hand, foot), and the 3D view shows the figure as you choose. Each candidate is checked against the parts already chosen and marked *ok* or *warning* before you build, so you can put the torso of one hero on the legs of another and see at once whether the cuts are compatible. You can also scale each part in X, Y and Z, recolor it, and save the combination as a recipe to reopen later.
* **Joint options per figure.** Choose click-in shoulders and hips, arms with an elbow joint, legs with a knee joint, hand rotation and an articulated (separate) hand that turns inside the arm.
* **Weapons and accessories.** Parts of type *weapon/accessory* travel with the figure and are checked for fit against the figure's hand (hand grip axis, drill diameter).
* **Configurable weapon mount.** An accessory can also be carried on the body. In *Weapons on the body* you choose the weapon, the place (pelvis, torso, arm, leg or head), the side, the mount type (closed loop, snap-in clip or open cradle), the clearance and the wall thickness. You set the anchor by clicking on the figure's flank and the direction by dragging from the grip toward the tip, and a zone map shows where there is room for the mount. The preview tells you whether the weapon fits through the opening and whether it hits the body, and the mount can be saved as a catalog piece.
* **Mounts.** Horse-riding support: static horses that take the seated articulated figure.
* **Versioned parts.** Saving to the catalog can create a *new version* of a part that already exists; figures built with the previous version keep using it. Parts can be certified, tagged and filtered.
* **Catalogs by line.** A catalog belongs to a figure line (for example `proceres-127`, 127 mm), and compatibility between cuts is checked before you assemble.

![Part catalog manager](docs/screenshots/07-part-catalog.jpg)

![Assembling a figure from catalog parts](docs/screenshots/10-assemble-from-catalog.jpg)

![Saving the generated parts to the catalog, with a replacement head](docs/screenshots/12-save-to-catalog.jpg)

### Click-in shoulders and hips

Plain mushroom pins turn freely and let the pose droop. With **Click on the shoulders** and **Click on the hips** ticked, the joint holds its pose:

* **How it works.** The limb carries a small disc with rounded notches, and the torso (or pelvis) holds two printed tabs that drop into those notches. The mushroom pin stays as the axial lock, so the limb still cannot be pulled out. There are no springs, rubber or screws: the tabs are the spring.
* **Positions.** The shoulder turns through 360° and clicks every 90° (down, forward, up, back). The hip has two positions: straight down and forward at 90° (seated, for riding or sitting).
* **Printed in place.** The tabs, disc and pocket come out of the same print as the rest of the figure. Notch depth, disc size, tab length and thickness, flank angle and clearance are editable in the line profile.
* Turn the option off and only the freely turning mushroom pin remains.

### Wear of printed PLA

PLA rubbing on PLA polishes down after thousands of pose changes, and a tab that is held bent creeps and goes slack. The click mechanism is designed around that, but it is a mitigation, not a cure:

* **The tab rests relaxed in the notch.** It only flexes while it passes from one notch to the next; it is never held under load, which avoids creep.
* **Limited strain.** The build computes the bending strain of every tab and checks it against a 1 % limit. A thicker tab (0.8 mm nozzle) needs more length, so the nozzle-specific defaults are 10 mm long for 0.4 and 12 mm for 0.8.
* **Layers run along the tab.** The tabs sit on the fixed part and print flat, so the bending stress runs along the layers and not between them, where PLA is weakest.
* **Rounded tips.** No sharp edges to wear away.
* **Optional dry lubricant** (graphite or PTFE powder) on the notches if you pose the figure a lot. It is not part of the model.
* **Not yet measured.** A cycle-test protocol is included (5,000 poses per test piece, holding torque measured at the start, at 1,000 and at 5,000; the target is a drop of 30 % or less), but the results with real prints are still pending, so no lifetime is promised. PLA also softens with heat (a car in the sun), so keep the figure away from it.

### Test prints for tolerances

Every printer and filament closes gaps differently, so before printing a figure you print small **test plates** and pick the cell that works:

* **What you can test.** Hip and shoulder pins, the elbow/knee hinge, limb swivel (biceps, thigh, shin), ball joint, click mechanism, hand/handle grip and weapon mount. Each plate sweeps clearance and pin or ball diameter in a grid, with the cell number embossed on it.
* **From the app or the command line.** In *Parameters → Joint test coupons*, or with `afm probe --tipo hongo|bisagra|clic|montura|giro|rotula|agarre|…`. In the app the click and weapon mount plates are not offered yet; use the command line for those.
* **Output.** `probetas.stl`, a `probetas.3mf` with one named object per cell (in Bambu Studio / Orca the object list reads for example *#7: clearance 0.4 mm, shaft Ø4.1 mm*), a table with the estimated numbers, and a `probetas.json`.
* **Pick the winner.** Print with the same layer height and nozzle as the figures, try each cell by hand, and tell the app which one worked (*Use this cell*, or `afm probe-resultado probetas.json 7 --perfil my_line`): its clearance is saved in your line profile, and the next figures are generated with it.

![Cut view for printing without supports](docs/screenshots/16-print-without-supports.jpg)

> **Printing without supports.** The export option *Modify for printing without supports* flattens the legs and the tail so the parts lie on the bed, and rotates the arms forward. The cut view shows the bed (blue plane) and what gets cut. It is an export option and does not change the recipe.

### Color

* **Import files with color.** Open a textured FBX and keep its colors on the printed pieces. The app groups the texture into *K* dominant colors, you assign a color role to each (skin, gold, black, white…), and the color is baked into the piece.
* **Color roles and palette.** Each line has a palette of named roles (skin, blue suit, red, gold…). Change a role once and every piece that uses it is recolored — in the catalog and in assembled figures.
* **Catalog color replacement.** Recolor pieces of the catalog by role when you assemble a figure, or retouch a single piece with the paint tool (brush, line, circle, square, fill, whole polygon, erase, undo/redo).
* **3MF export.** Colored figures can be exported as 3MF for multi-color printing (Bambu Studio and similar slicers), next to the usual per-piece STL files.

![Importing colors from a textured FBX](docs/screenshots/13-fbx-color-roles.jpg)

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

**Windows 10 / 11 (64-bit, beta).** Download `ActionFigureMaker-Setup-x86_64.exe` (installs for your user, no administrator
rights) or `ActionFigureMaker-portable-x86_64.zip` (unzip and run `ActionFigureMaker.exe`) from the
[Releases](https://github.com/fschpp/action_figure_maker_stl/releases) page; nothing else to install. Windows SmartScreen
will warn about an unknown publisher because the installer is not code-signed: choose *More info* → *Run anyway*. Check the
download against `SHA256SUMS` if you want. Without a graphics card that supports OpenGL 3.3 (virtual machines, remote
desktop) the app switches to a slower software mode on its own. Details and known limits: `docs/PLAN_windows_msys2.md`.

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

Step-by-step guide (Spanish): [`docs/tutorial_gui.md`](docs/tutorial_gui.md) · One-page summary: [`docs/manual_corto.md`](docs/manual_corto.md) · Web: [`docs/tutorial_web.md`](docs/tutorial_web.md)

The interface speaks English, Spanish and Portuguese. Switch it with the language button at the top, or start with `afm-gui --lang en`.

## More

* Command line, parts catalogs, weapons and accessories: [`docs/referencia_motor.md`](docs/referencia_motor.md) (Spanish)
* Project status: [`PROGRESS.md`](PROGRESS.md) · Design notes: [`docs/`](docs/)
* Developers: `pip install -e ".[dev]"` then `pytest`

## License

GPL-3.0-or-later (see `LICENSE`). Uses manifold3d (Apache-2.0), three.js (MIT) and Pyodide (MPL-2.0).
