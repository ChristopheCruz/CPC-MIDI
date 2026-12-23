#!/bin/bash
# Fabrique build/miditest-fr.dsk (RUN"MIDITEST), avec son écran de chargement,
# puis les versions anglaise et espagnole : miditest-en.dsk, miditest-es.dsk
#   RASM=/chemin/rasm  PYTHON=python3  ./build.sh
set -e
cd "$(dirname "$0")"
RASM=${RASM:-rasm}
PYTHON=${PYTHON:-python3}
mkdir -p build
$PYTHON tools/gen_periods.py
$PYTHON tools/gen_screen.py              # l'écran de chargement, le bandeau du menu
rm -f build/miditest-fr.dsk
$RASM src/miditest.asm -fq -o build/miditest -s -sq     # (-fq : textes en UTF-8)
test -f build/miditest-fr.dsk
$RASM src/loader.asm                     # build/loader.bin
$PYTHON tools/gen_screen.py --disk       # le chargeur et l'écran sur la disquette
$PYTHON tools/lang.py en es --rasm "$RASM"   # les disquettes anglaise et espagnole
$PYTHON tools/gen_site.py                # les pages du site (docs/)
echo "OK : build/miditest-fr.dsk, miditest-en.dsk, miditest-es.dsk"
