#!/usr/bin/env bash
# Compila e instala manifold3d con MinGW (MSYS2, UCRT64) dentro del entorno virtual activo.
# El paquete de MSYS2 (3.4.1) cambia la geometría: con él fallan pruebas que pasan con 3.5.5.
# Usa tbb, clipper2 y nanobind de pacman.
set -euo pipefail

VERSION=3.5.5
URL=https://files.pythonhosted.org/packages/9e/f0/6884cbd1f12f80345eff5e78a94eb5c606d45ee37d9be454ab9547557fa6/manifold3d-3.5.5.tar.gz
SHA256=c506df413e749c80d323998c3ec7e2cb6e29e1a97b7d73e8740ddfb3490aa64f

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" "$URL" "$tmp/manifold3d-$VERSION.tar.gz"
echo "$SHA256 *$tmp/manifold3d-$VERSION.tar.gz" | sha256sum -c -

python -m pip install --no-deps --no-build-isolation "$tmp/manifold3d-$VERSION.tar.gz"
python -c "import importlib.metadata as m, manifold3d; v = m.version('manifold3d'); print('manifold3d', v, manifold3d.__file__); assert v == '$VERSION'"
