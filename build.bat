@echo off
rem Fabrique build\miditest.dsk (RUN"MIDITEST) et build\miditest.sym
rem   set RASM=chemin\rasm.exe   (par defaut : tools\rasm.exe)
cd /d "%~dp0"
if "%RASM%"=="" set RASM=tools\rasm.exe
if not exist build mkdir build
python tools\gen_periods.py || exit /b 1
if exist build\miditest.dsk del build\miditest.dsk
"%RASM%" src\miditest.asm -o build\miditest -s || exit /b 1
echo OK : build\miditest.dsk
