#!/bin/bash
# Fabrique build/miditest.dsk (RUN"MIDITEST), avec son écran de chargement
#   RASM=/chemin/rasm  PYTHON=python3  ./build.sh
set -e
cd "$(dirname "$0")"
RASM=${RASM:-rasm}
PYTHON=${PYTHON:-python3}
mkdir -p build
$PYTHON tools/gen_periods.py
$PYTHON tools/gen_screen.py              # l'écran de chargement, le bandeau du menu
rm -f build/miditest.dsk
$RASM src/miditest.asm -fq -o build/miditest -s -sq     # (-fq : textes en UTF-8)
test -f build/miditest.dsk
$RASM src/loader.asm                     # build/loader.bin
$PYTHON tools/gen_screen.py --disk       # le chargeur et l'écran sur la disquette
cp promicro/promicro.ino docs/promicro.txt   # affiché par le tutoriel
echo "OK : build/miditest.dsk"
