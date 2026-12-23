@echo off
rem Fabrique build\miditest-fr.dsk (RUN"MIDITEST), avec son ecran de chargement,
rem puis les versions anglaise et espagnole : miditest-en.dsk, miditest-es.dsk
rem   set RASM=chemin\rasm.exe   (par defaut : tools\rasm.exe)
cd /d "%~dp0"
if "%RASM%"=="" set RASM=tools\rasm.exe
if not exist build mkdir build
python tools\gen_periods.py || exit /b 1
python tools\gen_screen.py || exit /b 1
if exist build\miditest-fr.dsk del build\miditest-fr.dsk
"%RASM%" src\miditest.asm -fq -o build\miditest -s -sq || exit /b 1
"%RASM%" src\loader.asm || exit /b 1
python tools\gen_screen.py --disk || exit /b 1
python tools\lang.py en es --rasm "%RASM%" || exit /b 1
python tools\gen_site.py || exit /b 1
echo OK : build\miditest-fr.dsk, miditest-en.dsk, miditest-es.dsk
