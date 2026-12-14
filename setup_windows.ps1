# CHSR - Audio Control v1.1.1: instalación automática / automatic setup
# Uso / usage:  install.bat      (o / or:  setup_windows.ps1 [-DryRun])
param([switch]$DryRun)

$ErrorActionPreference = 'Stop'
$AppName = 'CHSR-AudioControl'
$Spanish = (Get-UICulture).TwoLetterISOLanguageName -eq 'es'

function Say([string]$es, [string]$en, [string]$color = 'Gray') {
    $text = if ($Spanish) { $es } else { $en }
    Write-Host $text -ForegroundColor $color
}

function Confirm-Step([string]$es, [string]$en) {
    if ($DryRun) { return $false }
    $question = if ($Spanish) { "$es [S/n]" } else { "$en [Y/n]" }
    return (Read-Host $question) -notmatch '^[nN]'
}

# ---------------------------------------------------------------- 1. FFmpeg
Say '== 1/3  FFmpeg (necesario para la salida Dolby Digital)' '== 1/3  FFmpeg (needed for Dolby Digital output)' 'Cyan'
$links = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\ffmpeg.exe'
if ((Get-Command ffmpeg -ErrorAction SilentlyContinue) -or (Test-Path $links)) {
    Say 'FFmpeg ya está instalado.' 'FFmpeg is already installed.' 'Green'
} elseif (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Say 'No se encontró winget. Instala "App Installer" desde Microsoft Store y repite.' `
        'winget was not found. Install "App Installer" from the Microsoft Store and run this again.' 'Yellow'
} elseif ($DryRun) {
    Write-Host '[DryRun] winget install --id Gyan.FFmpeg -e'
} else {
    winget install --id Gyan.FFmpeg -e
    if ($LASTEXITCODE -ne 0) {
        Say 'winget no pudo instalar FFmpeg. Instálalo manualmente: winget install Gyan.FFmpeg' `
            'winget could not install FFmpeg. Install it manually: winget install Gyan.FFmpeg' 'Yellow'
    }
}

# ---------------------------------------------------------------- 2. Programa y accesos directos
Say "`n== 2/3  Programa y accesos directos" "`n== 2/3  Application and shortcuts" 'Cyan'
$exe = @("$PSScriptRoot\$AppName.exe", "$PSScriptRoot\dist\$AppName\$AppName.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
$arguments = ''

if ($exe) {
    $folder = Join-Path $env:LOCALAPPDATA "Programs\$AppName"
    $target = Join-Path $folder "$AppName.exe"
    if ($DryRun) {
        Write-Host "[DryRun] $exe -> $target"
    } else {
        if (Get-Process $AppName -ErrorAction SilentlyContinue) {
            Say 'Cierra CHSR (icono de la bandeja -> Salir) y pulsa Enter.' `
                'Quit CHSR (tray icon -> Quit) and press Enter.' 'Yellow'
            Read-Host | Out-Null
        }
        New-Item -ItemType Directory -Force $folder | Out-Null
        $libraries = Join-Path $folder '_internal'
        if (Test-Path $libraries) { Remove-Item $libraries -Recurse -Force }
        Copy-Item $exe $target -Force
        Copy-Item (Join-Path (Split-Path $exe) '_internal') $folder -Recurse -Force
        if (Test-Path "$PSScriptRoot\LICENSE") { Copy-Item "$PSScriptRoot\LICENSE" $folder -Force }
        Say "Instalado en $folder" "Installed to $folder" 'Green'
    }
} elseif (Test-Path "$PSScriptRoot\main.py") {
    # Instalación desde el código fuente: entorno virtual propio
    $venv = Join-Path $PSScriptRoot '.venv'
    $target = Join-Path $venv 'Scripts\pythonw.exe'
    $arguments = "`"$PSScriptRoot\main.py`""
    $folder = $PSScriptRoot
    if ($DryRun) {
        Write-Host "[DryRun] python -m venv .venv ; pip install -r requirements.txt"
    } else {
        if (-not (Test-Path $target)) {
            if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
                throw 'Python 3.11+ no encontrado / not found: winget install Python.Python.3.12'
            }
            python -m venv $venv
        }
        & "$venv\Scripts\python.exe" -m pip install -r "$PSScriptRoot\requirements.txt"
        if ($LASTEXITCODE -ne 0) { throw 'pip install' }
    }
} else {
    throw "$AppName.exe / main.py: no encontrado / not found"
}

$shell = New-Object -ComObject WScript.Shell
foreach ($place in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
    $link = Join-Path $place "$AppName.lnk"
    if ($DryRun) { Write-Host "[DryRun] $link -> $target $arguments"; continue }
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $target
    $shortcut.Arguments = $arguments
    $shortcut.WorkingDirectory = $folder
    $shortcut.Description = 'CHSR - Audio Control'
    $shortcut.Save()
    Say "Acceso directo: $link" "Shortcut: $link" 'Green'
}

# ---------------------------------------------------------------- 3. VB-Cable
Say "`n== 3/3  VB-Cable (dispositivo virtual de entrada)" "`n== 3/3  VB-Cable (virtual input device)" 'Cyan'
$cable = Get-CimInstance Win32_SoundDevice | Where-Object { $_.Name -like '*VB-Audio*' }
if ($cable) {
    Say 'VB-Cable está instalado.' 'VB-Cable is installed.' 'Green'
} else {
    Say 'VB-Cable no está instalado. Descárgalo de https://vb-audio.com/Cable/, ejecuta VBCABLE_Setup_x64.exe como administrador y reinicia.' `
        'VB-Cable is not installed. Download it from https://vb-audio.com/Cable/, run VBCABLE_Setup_x64.exe as administrator and reboot.' 'Yellow'
    if (Confirm-Step '¿Abrir la página de descarga?' 'Open the download page?') {
        Start-Process 'https://vb-audio.com/Cable/'
    }
}

Say @"

Configuración en Windows (Panel de sonido):
  1. Reproducción: 'CABLE Input' como dispositivo predeterminado.
     Configurar altavoces -> 5.1 envolvente (o Estéreo). Formato: 48000 Hz.
  2. Grabación: 'CABLE Output' -> Propiedades -> 48000 Hz, sin silenciar.
  3. TV por HDMI: pon la salida de audio digital de la TV en 'Paso' / 'Passthrough' / 'Bitstream'.
"@ @"

Windows setup (Sound control panel):
  1. Playback: set 'CABLE Input' as the default device.
     Configure speakers -> 5.1 surround (or Stereo). Format: 48000 Hz.
  2. Recording: 'CABLE Output' -> Properties -> 48000 Hz, not muted.
  3. TV over HDMI: set the TV digital audio output to 'Passthrough' / 'Bitstream'.
"@
if (Confirm-Step '¿Abrir el Panel de sonido ahora?' 'Open the Sound control panel now?') {
    Start-Process 'mmsys.cpl'
}
Say "`nListo." "`nDone." 'Green'
