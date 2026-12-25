# Crea en dist\ los dos archivos que se publican, a partir de lo compilado con build.ps1:
#   CHSR-AudioControl-Setup-<version>.exe      instalador (requiere Inno Setup 6:
#                                              winget install JRSoftware.InnoSetup)
#   CHSR-AudioControl_v<version>_Win64.zip     instalador + programa + install.bat
Set-Location $PSScriptRoot
$app = '.\dist\CHSR-AudioControl'
if (-not (Test-Path "$app\CHSR-AudioControl.exe")) {
    Write-Host "Falta $app\CHSR-AudioControl.exe: ejecuta primero build.ps1" -ForegroundColor Yellow
    exit 1
}

$compiler = @(
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if (-not $compiler) {
    Write-Host 'No se encontró Inno Setup 6: winget install JRSoftware.InnoSetup' -ForegroundColor Yellow
    exit 1
}

& $compiler .\installer\CHSR-AudioControl.iss
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$version = [regex]::Match((Get-Content .\chsr\__init__.py -Raw), '__version__ = "([^"]+)"').Groups[1].Value
$zip = ".\dist\CHSR-AudioControl_v${version}_Win64.zip"
$staging = '.\build\zip'
if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
New-Item -ItemType Directory -Force $staging | Out-Null
# Sin la carpeta «datos», por si el programa se probó desde dist
Copy-Item "$app\CHSR-AudioControl.exe", "$app\_internal" $staging -Recurse
Copy-Item .\install.bat, .\setup_windows.ps1, .\LICENSE, ".\dist\CHSR-AudioControl-Setup-$version.exe" $staging
if (Test-Path $zip) { Remove-Item $zip -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory((Resolve-Path $staging).Path, (Join-Path $PSScriptRoot $zip))
Remove-Item $staging -Recurse -Force
Write-Host "Creado $zip"
