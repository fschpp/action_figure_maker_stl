**Windows 10/11 (64-bit) beta of Action Figure Maker {{VERSION}}** — nothing else to install. · [README](https://github.com/fschpp/action_figure_maker_stl/blob/main/README.md) · [Versión en español abajo](#es)

### What to download
- `ActionFigureMaker-Setup-x86_64.exe`: installer for the current user (no administrator rights needed).
- `ActionFigureMaker-portable-x86_64.zip`: the same app without installing; unzip into a folder and run `ActionFigureMaker.exe`.
- `SHA256SUMS`: checksums to verify the downloads.

### Before you use it
- **Windows SmartScreen** will warn "Windows protected your PC" because the installer is **not code-signed**. To continue: "More info" → "Run anyway".
- This is a **beta**: it was tested in CI (Windows Server 2022) and in a Windows 10 virtual machine, covering the full flow (load an STL, planes, silhouettes, generate, export, catalog with color preview). It has not been tested yet on a PC with a real graphics card.
- If the system has no OpenGL 3.3 (virtual machines, remote desktop), the app uses a software-only compatibility mode (Mesa llvmpipe); it is slower but works.
- Geometry can differ by micrometers from the Linux/Flatpak version (they are compatible: catalogs created on one work on the other).
- If something fails: run `diagnostico.cmd` (in the install folder) and attach `%LOCALAPPDATA%\ActionFigureMaker\afm.log` to an issue.

### Licenses and source code
GPL-3.0-or-later. The license texts of everything included, and where the source code of each part is, are in `licencias\` and `FUENTE.txt` inside the package. Built from commit `{{COMMIT}}` by `.github/workflows/windows-portable.yml`. See the [README](https://github.com/fschpp/action_figure_maker_stl/blob/main/README.md) for what the app does and how to use it.

---

<a id="es"></a>
## Versión en español

**Versión beta para Windows 10/11 (64 bits) de Action Figure Maker {{VERSION}}** — no necesita instalar nada más.

### Qué bajar
- `ActionFigureMaker-Setup-x86_64.exe`: instalador para el usuario actual (no pide permisos de administrador).
- `ActionFigureMaker-portable-x86_64.zip`: la misma app sin instalar; descomprimir en una carpeta y abrir `ActionFigureMaker.exe`.
- `SHA256SUMS`: sumas de control para verificar las descargas.

### Antes de usarlo
- **Windows SmartScreen** va a avisar «Windows protegió su PC» porque el instalador **no está firmado digitalmente**. Para continuar: «Más información» → «Ejecutar de todas formas».
- Es una **beta**: se probó en CI (Windows Server 2022) y en una máquina virtual con Windows 10, flujo completo (cargar un STL, planos, siluetas, generar, exportar, catálogo con vista previa a color). Todavía no se probó en una PC con placa de video real.
- Si el sistema no tiene OpenGL 3.3 (máquinas virtuales, escritorio remoto) la app usa solo un modo compatible por software (Mesa llvmpipe); es más lento pero funciona.
- La geometría puede diferir en micrómetros de la versión Linux/Flatpak (son compatibles: los catálogos creados en uno se usan en el otro).
- Si algo falla: ejecutar `diagnostico.cmd` (carpeta de instalación) y adjuntar `%LOCALAPPDATA%\ActionFigureMaker\afm.log` en un issue.

### Licencias y código fuente
GPL-3.0-or-later. Los textos de licencia de lo incluido y dónde está el código fuente de cada parte están en `licencias\` y `FUENTE.txt` dentro del paquete. Construido desde el commit `{{COMMIT}}` por `.github/workflows/windows-portable.yml`.


