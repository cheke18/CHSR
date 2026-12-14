# Compila la carpeta dist\CHSR-AudioControl\ con el .exe (ffmpeg no se incluye).
Set-Location $PSScriptRoot
$python = if (Test-Path .\.venv\Scripts\python.exe) { ".\.venv\Scripts\python.exe" } else { "python" }
& $python -m PyInstaller --noconfirm --clean CHSR-AudioControl.spec
exit $LASTEXITCODE
