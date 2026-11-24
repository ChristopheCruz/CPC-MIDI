#!/bin/bash
# Fabrique build/miditest.dsk (RUN"MIDITEST) et build/miditest.sym
#   RASM=/chemin/rasm  PYTHON=python3  ./build.sh
set -e
cd "$(dirname "$0")"
RASM=${RASM:-rasm}
PYTHON=${PYTHON:-python3}
mkdir -p build
$PYTHON tools/gen_periods.py
rm -f build/miditest.dsk
$RASM src/miditest.asm -o build/miditest -s
test -f build/miditest.dsk
echo "OK : build/miditest.dsk"
