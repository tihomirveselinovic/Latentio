# Builds the OpenSEM-Studio Windows installer.  Run through napravi_instalaciju.bat.
# Copyright (C) 2026 Tihomir Veselinovic - GPL-3.0-or-later
#
# Everything is downloaded into build\work; nothing is installed system-wide
# except the R and Inno Setup tools, which are removed again at the end.

param([switch]$OnlyInstaller)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$PyVersion = "3.12.8"
$RVersion  = "4.5.1"
# Versions are pinned together; a newer numpy than PyInstaller knows breaks the packaged program.
$PipPackages = @("numpy==2.1.3", "PySide6==6.8.1", "pandas==2.2.3", "openpyxl==3.1.5", "pyreadstat==1.2.8",
                 "pyinstaller==6.11.1", "pyinstaller-hooks-contrib==2024.10")

$Root = Split-Path -Parent $PSScriptRoot
$Work = Join-Path $Root "build\work"
$Dl   = Join-Path $Work "downloads"
$Dist = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $Dl | Out-Null
$Version = (Select-String -Path (Join-Path $Root "opensem\__init__.py") -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value

function Step($text) { Write-Host ""; Write-Host "=== $text ===" -ForegroundColor Cyan }

function Get-File([string[]]$Urls, [string]$Out) {
    if (Test-Path $Out) { Write-Host "  Already downloaded: $(Split-Path -Leaf $Out)"; return }
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    foreach ($u in $Urls) {
        Write-Host "  Downloading $u"
        try {
            Invoke-WebRequest -Uri $u -OutFile "$Out.part" -UseBasicParsing -UserAgent "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
            Move-Item -Force "$Out.part" $Out
            return
        } catch {
            Write-Host "    PowerShell download failed: $($_.Exception.Message)" -ForegroundColor Yellow
            Remove-Item -Force -ErrorAction SilentlyContinue "$Out.part"
        }
        if (Test-Path $curl) {
            & $curl -L --fail --silent --show-error -A "Mozilla/5.0" -o "$Out.part" $u
            if ($LASTEXITCODE -eq 0 -and (Test-Path "$Out.part")) {
                Move-Item -Force "$Out.part" $Out
                return
            }
            Write-Host "    curl download failed too, trying the next address..." -ForegroundColor Yellow
            Remove-Item -Force -ErrorAction SilentlyContinue "$Out.part"
        }
    }
    throw "Could not download $(Split-Path -Leaf $Out) from any address."
}

function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Exe $($Arguments -join ' ')" }
}

Write-Host "Building OpenSEM-Studio $Version" -ForegroundColor Green

$AppDir = Join-Path $Dist "OpenSEM-Studio"
if ($OnlyInstaller) {
    if (-not (Test-Path (Join-Path $AppDir "OpenSEM-Studio.exe"))) { throw "dist\OpenSEM-Studio was not built yet. Run napravi_instalaciju.bat first." }
    Write-Host "Skipping steps 1-5 (program already built)." -ForegroundColor Green
} else {
# ------------------------------------------------------------------ 1. Python
Step "1/6  Python $PyVersion (private copy)"
$PyDir = Join-Path $Work "python"
$Py = Join-Path $PyDir "tools\python.exe"
if (-not (Test-Path $Py)) {
    $pkg = Join-Path $Dl "python.$PyVersion.zip"
    Get-File @("https://www.nuget.org/api/v2/package/python/$PyVersion") $pkg
    Expand-Archive -Force -Path $pkg -DestinationPath $PyDir
}
if (-not (Test-Path $Py)) { throw "Python was not unpacked correctly." }
Invoke-Checked $Py @("-m", "ensurepip", "--upgrade")

# ------------------------------------------------------------------ 2. Python packages
Step "2/6  Python packages (Qt, pandas, PyInstaller)"
Invoke-Checked $Py (@("-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location") + $PipPackages)

# ------------------------------------------------------------------ 3. R
Step "3/6  R $RVersion (bundled into OpenSEM-Studio)"
$RPortable = Join-Path $Work "R"
$Rscript = Join-Path $RPortable "bin\Rscript.exe"
if (-not (Test-Path $Rscript)) {
    $rInst = Join-Path $Dl "R-$RVersion-win.exe"
    Get-File @("https://cloud.r-project.org/bin/windows/base/old/$RVersion/R-$RVersion-win.exe",
               "https://cloud.r-project.org/bin/windows/base/R-$RVersion-win.exe") $rInst
    $rTmp = Join-Path $Work "R-install"
    Write-Host "  Installing R temporarily (silent)..."
    $p = Start-Process -FilePath $rInst -Wait -PassThru -ArgumentList @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/NOICONS",
        "/DIR=`"$rTmp`"", "/COMPONENTS=main,x64", "/TASKS=`"`"")
    if (-not (Test-Path (Join-Path $rTmp "bin\Rscript.exe"))) { throw "R installation failed (code $($p.ExitCode))." }
    Write-Host "  Copying R into the build folder..."
    Copy-Item -Recurse -Force $rTmp $RPortable
    $unins = Get-ChildItem -Path $rTmp -Filter "unins*.exe" | Select-Object -First 1
    if ($unins) {
        Write-Host "  Removing the temporary R installation..."
        Start-Process -FilePath $unins.FullName -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait | Out-Null
    }
    Get-ChildItem -Path $RPortable -Filter "unins*" | Remove-Item -Force -ErrorAction SilentlyContinue
}

# ------------------------------------------------------------------ 4. lavaan
Step "4/6  R packages (lavaan, jsonlite)"
Invoke-Checked $Rscript @("--vanilla", (Join-Path $PSScriptRoot "install_r_packages.R"))
foreach ($d in @("doc\manual", "tests", "Tcl")) {
    $t = Join-Path $RPortable $d
    if (Test-Path $t) { Remove-Item -Recurse -Force $t }
}

# ------------------------------------------------------------------ 5. program
Step "5/6  OpenSEM-Studio program (PyInstaller)"
if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
Push-Location $Root
try {
    Invoke-Checked $Py @("-m", "PyInstaller", "--noconfirm", "--clean",
                         "--distpath", $Dist, "--workpath", (Join-Path $Work "pyinstaller"),
                         (Join-Path $PSScriptRoot "opensem.spec"))
} finally { Pop-Location }
Write-Host "  Adding R to the program folder..."
Copy-Item -Recurse -Force $RPortable (Join-Path $AppDir "R")

Write-Host "  Testing the packaged program (OpenSEM-Studio.exe --selftest)..."
$testOut = Join-Path $Work "selftest.txt"
Remove-Item -Force -ErrorAction SilentlyContinue $testOut
$exe = Join-Path $AppDir "OpenSEM-Studio.exe"
$p = Start-Process -FilePath $exe -ArgumentList @("--selftest", "`"$testOut`"") -Wait -PassThru
$report = if (Test-Path $testOut) { Get-Content -Raw $testOut } else { "(no report written)" }
if ($p.ExitCode -ne 0 -or -not ($report -match "SELFTEST PASSED")) {
    Write-Host $report -ForegroundColor Red
    throw "The packaged program failed its self-test (see the message above)."
}
Write-Host ($report.Trim()) -ForegroundColor Green

Write-Host "  Testing the program window (OpenSEM-Studio.exe --selftest-gui)..."
$guiOut = Join-Path $Work "selftest_gui.txt"
Remove-Item -Force -ErrorAction SilentlyContinue $guiOut
$p = Start-Process -FilePath $exe -ArgumentList @("--selftest-gui", "`"$guiOut`"") -Wait -PassThru
$report = if (Test-Path $guiOut) { Get-Content -Raw $guiOut } else { "(no report written)" }
if ($p.ExitCode -ne 0 -or -not ($report -match "GUI SELFTEST PASSED")) {
    Write-Host $report -ForegroundColor Red
    throw "The program window failed its self-test (see the message above)."
}
Write-Host ($report.Trim()) -ForegroundColor Green
}  # end of steps 1-5

# ------------------------------------------------------------------ 6. installer
Step "6/6  Windows installer (Inno Setup)"
$Zip = Join-Path $Dist "OpenSEM-Studio-$Version-portable.zip"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Compress-Archive -Path $AppDir -DestinationPath $Zip
Write-Host "  Portable version: $Zip"

# Inno Setup: use an installed copy if there is one, otherwise download it.
$IsDir = Join-Path $Work "innosetup"
$Iscc = @((Join-Path $IsDir "ISCC.exe"),
          (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
          (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
          (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $Iscc) {
    try {
        $isInst = Join-Path $Dl "innosetup.exe"
        Get-File @("https://github.com/jrsoftware/issrc/releases/download/is-6_5_4/innosetup-6.5.4.exe",
                   "https://github.com/jrsoftware/issrc/releases/download/is-6_4_3/innosetup-6.4.3.exe",
                   "https://files.jrsoftware.org/is/6/innosetup-6.5.4.exe",
                   "https://jrsoftware.org/download.php/is.exe?site=1") $isInst
        Write-Host "  Installing Inno Setup into the build folder (silent)..."
        Start-Process -FilePath $isInst -Wait -ArgumentList @(
            "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/NOICONS", "/DIR=`"$IsDir`"") | Out-Null
        if (Test-Path (Join-Path $IsDir "ISCC.exe")) { $Iscc = Join-Path $IsDir "ISCC.exe" }
    } catch {
        Write-Host "  $($_.Exception.Message)" -ForegroundColor Yellow
    }
}
if ($Iscc) {
    Write-Host "  Using $Iscc"
    Invoke-Checked $Iscc @("/Q", "/DAppVersion=$Version", (Join-Path $PSScriptRoot "installer.iss"))
    Write-Host ""
    Write-Host "DONE." -ForegroundColor Green
    Write-Host "  Installer:        $(Join-Path $Dist "OpenSEM-Studio-$Version-setup.exe")"
    Write-Host "  Portable version: $Zip"
} else {
    Write-Host ""
    Write-Host "The portable version is ready: $Zip" -ForegroundColor Green
    Write-Host "The installer (.exe) was not made because Inno Setup could not be downloaded." -ForegroundColor Yellow
    Write-Host "Install Inno Setup 6 by hand from https://jrsoftware.org/isdl.php" -ForegroundColor Yellow
    Write-Host "and then run samo_instalacija.bat (takes about one minute)." -ForegroundColor Yellow
}
