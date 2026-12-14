# Crea dist\CHSR-AudioControl-Setup-<version>.exe (requiere Inno Setup 6:
#   winget install JRSoftware.InnoSetup ).
Set-Location $PSScriptRoot
if (-not (Test-Path .\dist\CHSR-AudioControl.exe)) {
    Write-Host 'Falta dist\CHSR-AudioControl.exe: ejecuta primero build.ps1' -ForegroundColor Yellow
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
exit $LASTEXITCODE
