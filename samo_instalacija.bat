@echo off
rem Ponavlja samo zadnji korak: pravi OpenSEM-Studio-x.y.z-setup.exe od vec napravljenog programa.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\build.ps1" -OnlyInstaller
if errorlevel 1 (
  echo.
  echo  *** Izrada instalacije nije uspjela. Posaljite poruku iznad ove linije. ***
) else (
  start "" "%~dp0dist"
)
echo.
pause
