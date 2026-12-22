#!/bin/bash
# Fabrique build/miditest.dsk (RUN"MIDITEST), avec son écran de chargement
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
$PYTHON tools/gen_screen.py              # l'écran de chargement
$RASM src/loader.asm                     # build/loader.bin
$PYTHON tools/gen_screen.py --disk       # les deux sur la disquette
cp promicro/promicro.ino docs/promicro.txt   # affiché par le tutoriel
echo "OK : build/miditest.dsk"
