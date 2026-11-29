# Medidas de red del catálogo (D01)

_Medido el 2026-11-29 con `tools/medir_catalogo_red.py` (se puede repetir: `python tools/medir_catalogo_red.py --catalogo proceres-127.zip --cors URL…`)._

## Conclusiones

1. **Los assets de GitHub Releases no se pueden leer con `fetch()` desde una página de Pages**: `github.com/…/releases/download/…` redirige (302) a `release-assets.githubusercontent.com`, y **ni el primer salto ni el host final mandan `Access-Control-Allow-Origin`** (el preflight da 405). `raw.githubusercontent.com` sí manda `*`. [medido sobre un asset de `cli/cli`: el mecanismo es de la plataforma, no del repo]
2. **La galería no necesita espejo**: baja con un enlace (`<a href>`), que es una navegación y no pasa por CORS. Lo verifica `web/tests/galeria_browser.mjs` (el botón apunta al zip de Releases). El espejo de zips en Pages solo haría falta para **instalar dentro del navegador**, que está fuera de v1 (D-11). **Decisión: no hay campo `espejo` en el índice de v1**; si algún día se necesita, se agrega como clave opcional (regla aditiva, §5.1 punto 8).
3. **Pesos reales** (línea `proceres-127`, lo que viaja en un paquete): ver abajo. Las cabezas pesan 0,69 MB en promedio (máx. 1,77 MB); brazos, piernas, manos y pelvis, 0,1–0,2 MB; el color (`.color.npz`) pesa tanto como los STL comprimidos y no comprime.
4. **No medido**: el CORS de Pages (`fschpp.github.io`) y del índice real, porque el sandbox de esta sesión no alcanza Pages ni el repo del índice todavía no existe (D12). Pages suele mandar `access-control-allow-origin: *` **[I]**; importa solo si alguien carga un índice de otro origen con `?indice=` (la galería hace `fetch` del `index.json`). Repetir con `--cors https://<cuenta>.github.io/<repo>/data/index.json` apenas exista.

## Peso del catálogo `proceres-127.zip`

**114 archivos**, 20.8 MB sin comprimir, 10.7 MB en el zip. Archivo más grande: `piezas/cabeza/cabeza-sanmartin-01@2.stl` (1.35 MB).
No cuentan (no viajan en un paquete): 6 archivos, 6.6 MB (derivados que se regeneran, `caballos/` —fuera de v1— y la papelera); los mayores: `caballos/horse-baseless/v1/modelo.stl` 3.22 MB, `caballos/horse-baseless2/v1/modelo.stl` 3.22 MB, `compat.json` 0.18 MB.

### Por tipo de archivo

| Tipo | Archivos | MB | MB comprimidos |
|---|---:|---:|---:|
| `stl` | 38 | 11.12 | 4.85 |
| `color.npz` | 15 | 5.37 | 5.31 |
| `json` | 16 | 3.58 | 0.39 |
| `pieza.json` | 38 | 0.74 | 0.11 |
| `receta.json` | 7 | 0.00 | 0.00 |

### Por tipo de pieza (STL + ficha + color)

| Tipo | Piezas | MB | MB por pieza |
|---|---:|---:|---:|
| cabeza | 13 | 8.91 | 0.69 |
| torso_sup | 14 | 4.10 | 0.29 |
| brazo | 15 | 2.83 | 0.19 |
| pelvis | 3 | 0.54 | 0.18 |
| pierna | 3 | 0.44 | 0.15 |
| mano | 4 | 0.42 | 0.10 |

### Las 10 piezas más pesadas

| Pieza | STL MB | Triángulos | Color MB | Total MB |
|---|---:|---:|---:|---:|
| `cabeza/cabeza-sanmartin-01@2` | 1.35 | 26912 | 0.40 | 1.77 |
| `cabeza/cabeza-sanmartin-01@3` | 1.35 | 26912 | 0.00 | 1.37 |
| `cabeza/cabeza-sanmartin-01@1` | 1.35 | 26912 | 0.00 | 1.37 |
| `cabeza/cabeza-belgrano-lq-rsized-fixed-ok-01@6` | 1.16 | 23240 | 0.00 | 1.19 |
| `cabeza/cabeza-belgrano-lq-rsized-fixed-ok-01@5` | 1.16 | 23240 | 0.00 | 1.19 |
| `torso_sup/torso-sup-simon-bolivar-cuerpo-fixed-01@6` | 0.28 | 5540 | 0.46 | 0.79 |
| `cabeza/cabeza-guemes-segmentado-lq-fixed-resized-01@3` | 0.19 | 3768 | 0.48 | 0.68 |
| `torso_sup/torso-sup-sucre-cuerpo-01@2` | 0.15 | 3020 | 0.44 | 0.63 |
| `brazo/brazo-simon-bolivar-cuerpo-fixed-01@3` | 0.13 | 2530 | 0.46 | 0.61 |
| `torso_sup/torso-sup-sanmartin-01@2` | 0.22 | 4386 | 0.34 | 0.59 |

Sin los `.color.npz` el paquete pesa 15.4 MB sin comprimir; solo los STL, 11.1 MB. El color es casi incompresible (se ve en la columna «comprimidos»).

### Topes propuestos (≈ 2× lo medido)

| Tope | Valor |
|---|---:|
| Por archivo | 5 MB |
| Por pieza (STL + ficha + color) | 5 MB |
| Por STL | 5 MB |
| Triángulos por pieza | 100,000 |
| Zip descargado | 25 MB |
| Descomprimido total | 50 MB |
| Archivos por zip | 300 |

## CORS: ¿puede un `fetch()` del navegador leer esta URL?

Se mide con `Origin` = el del sitio. Solo se puede leer si **todos** los saltos de la cadena traen `Access-Control-Allow-Origin`. Un enlace (`<a href>`) o una navegación **no** necesitan CORS.

### ❌ `https://github.com/cli/cli/releases/download/v2.40.0/gh_2.40.0_checksums.txt`

| Salto | Estado | `Access-Control-Allow-Origin` | Preflight |
|---|---:|---|---|
| `https://github.com/cli/cli/releases/download/v2.40.0/gh_2.40.0_checksums.txt` | 302 | — (ausente) | 405 |
| `https://release-assets.githubusercontent.com/github-production-release-asset/212613049/82d5bc71-7921-4a4…` | 206 | — (ausente) | 405 |

### ✅ `https://raw.githubusercontent.com/cli/cli/trunk/README.md`

| Salto | Estado | `Access-Control-Allow-Origin` | Preflight |
|---|---:|---|---|
| `https://raw.githubusercontent.com/cli/cli/trunk/README.md` | 206 | * | 403 (ACAO *) |
