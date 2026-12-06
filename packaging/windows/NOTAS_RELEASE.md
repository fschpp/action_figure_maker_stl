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
