@echo off
rem Pravi Windows instalaciju programa OpenSEM-Studio (OpenSEM-Studio-x.y.z-setup.exe).
rem Treba internet; traje 10-20 minuta prvi put.
cd /d "%~dp0"
echo.
echo  OpenSEM-Studio - izrada Windows instalacije
echo  ------------------------------------
echo  Skripta preuzima Python, R i lavaan, pravi program i instalaciju.
echo  Rezultat ce biti u folderu "dist".
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\build.ps1"
if errorlevel 1 (
  echo.
  echo  *** Izrada nije uspjela. Posaljite poruku iznad ove linije. ***
) else (
  start "" "%~dp0dist"
)
echo.
pause
