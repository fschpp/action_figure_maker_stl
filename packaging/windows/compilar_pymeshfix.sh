#!/usr/bin/env bash
# Compila e instala pymeshfix con MinGW (MSYS2, UCRT64) dentro del entorno virtual activo.
# En src/io.cpp convierte un puntero a `long int`; en Windows `long` tiene 32 bits y GCC lo rechaza.
# Ahí se guarda un índice de triángulo, así que alcanza con pasar por intptr_t.
set -euo pipefail

VERSION=0.18.1
URL=https://files.pythonhosted.org/packages/fc/d8/c5124ee26c10bd2d77333eb5a8cddc89cb45ced9f1b173235e13ecfa6ebd/pymeshfix-0.18.1.tar.gz
SHA256=c3386a123e3ecfcff59f229a4fc620ae0e03fa9c7fec025fbd2885349fa8fa3f

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" "$URL" "$tmp/src.tar.gz"
echo "$SHA256 *$tmp/src.tar.gz" | sha256sum -c -
tar -xzf "$tmp/src.tar.gz" -C "$tmp"
src="$tmp/pymeshfix-$VERSION"

viejo='(long int)(t[123]->info)'
n=$(grep -o "$viejo" "$src/src/io.cpp" | wc -l)
[ "$n" -eq 3 ] || { echo "Se esperaban 3 conversiones en src/io.cpp y hay $n: revisar el parche" >&2; exit 1; }
sed -i 's/(long int)(t\([123]\)->info)/(intptr_t)(t\1->info)/g' "$src/src/io.cpp"

python -m pip install --no-deps --no-build-isolation "$src"
