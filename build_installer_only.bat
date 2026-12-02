@echo off
rem Repeats only the last step: makes Latentio-x.y.z-setup.exe from the program that is already built.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\build.ps1" -OnlyInstaller
if errorlevel 1 (
  echo.
  echo  *** Making the installer failed. Please send the message above this line. ***
) else (
  start "" "%~dp0dist"
)
echo.
pause
