@echo off
rem Fabrique build\miditest.dsk (RUN"MIDITEST), avec son ecran de chargement
rem   set RASM=chemin\rasm.exe   (par defaut : tools\rasm.exe)
cd /d "%~dp0"
if "%RASM%"=="" set RASM=tools\rasm.exe
if not exist build mkdir build
python tools\gen_periods.py || exit /b 1
python tools\gen_screen.py || exit /b 1
if exist build\miditest.dsk del build\miditest.dsk
"%RASM%" src\miditest.asm -fq -o build\miditest -s -sq || exit /b 1
"%RASM%" src\loader.asm || exit /b 1
python tools\gen_screen.py --disk || exit /b 1
copy /y promicro\promicro.ino docs\promicro.txt >nul
echo OK : build\miditest.dsk
