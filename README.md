# CHSR - Audio Control v1.1.3

**[Español](#español)** · **[English](#english)**

[![Descargar / Download](https://img.shields.io/badge/Descargar%20%2F%20Download-v1.1.3-FA5C5C?style=for-the-badge&logo=itchdotio&logoColor=white)](https://cheke18.itch.io/chsr)

Blog: [18gametools.blogspot.com](https://18gametools.blogspot.com/) · CHSR: [cheke18.itch.io/chsr](https://cheke18.itch.io/chsr) · Herramientas / Tools: [cheke18.itch.io](https://cheke18.itch.io)

---

## Español

Controlador virtual de audio **2.0 y 5.1** para Windows: volumen, mute y solo por bocina, matriz de
enrutamiento 6×6, perfiles, medidores en vivo, overlay para pantalla completa y atajos globales.
No necesita Equalizer APO. Interfaz en español e inglés (botón **ES / EN**).

### Descarga

Desde [itch.io](https://cheke18.itch.io/chsr), elige una de las dos:

- **`CHSR-AudioControl-Setup-1.1.3.exe`**: instalador (recomendado).
- **`CHSR-AudioControl_v1.1.3_Win64.zip`**: ZIP con ese mismo instalador, el programa sin instalar y el script `install.bat`.

### Requisitos

- Windows 10 u 11 de 64 bits.
- [VB-Cable](https://vb-audio.com/Cable/) (dispositivo de audio virtual, de VB-Audio; no se incluye).
- [FFmpeg](https://ffmpeg.org/) para la salida Dolby Digital (`winget install Gyan.FFmpeg`; no se incluye).
- Una salida: HDMI o digital que acepte Dolby Digital, o la tarjeta de sonido analógica.

### Instalador

Ejecuta **`CHSR-AudioControl-Setup-1.1.3.exe`**. Se instala solo para tu usuario (no pide permisos de
administrador), crea los accesos directos y ofrece la casilla **Iniciar con Windows** (se abre en la bandeja,
con el audio activo). Si faltan FFmpeg o VB-Cable, al terminar te propone instalarlos. Para actualizar,
cierra antes CHSR desde la bandeja (**Salir**). Se desinstala desde «Aplicaciones instaladas».

### Instalación desde el ZIP

1. Descomprime el ZIP entero (`CHSR-AudioControl.exe` necesita la carpeta `_internal` que va a su lado).
2. Ejecuta **`CHSR-AudioControl-Setup-1.1.3.exe`** (recomendado) o, si lo prefieres, `install.bat`. Este último instala FFmpeg con winget, copia el programa a
   `%LOCALAPPDATA%\Programs\CHSR-AudioControl`, crea accesos directos en el escritorio y el menú
   Inicio, y te guía con VB-Cable.

Ni el instalador ni el programa están firmados: Windows SmartScreen puede avisar («Más información» → «Ejecutar de todas formas»).

### Actualizar desde una versión anterior

1. Cierra CHSR desde el icono de la bandeja (**Salir**); cerrar la ventana no basta.
2. Ejecuta el instalador nuevo (o descomprime el ZIP nuevo y ejecuta `install.bat`).
3. Tus ajustes y perfiles se conservan.

### Configuración de Windows

1. **Reproducción:** `CABLE Input` como dispositivo predeterminado, en **5.1 envolvente** o **Estéreo**, 48 000 Hz.
2. **Grabación:** `CABLE Output` → Propiedades → 48 000 Hz, sin silenciar.
3. **TV por HDMI:** salida de audio digital de la TV en **Paso / Passthrough / Bitstream** (no en «PCM» ni en una
   conversión a Dolby de la propia TV). En el dispositivo HDMI de Windows, permite el control exclusivo.

### Salidas y formatos

| Salida | Ruta | Estado |
|---|---|---|
| Digital HDMI / óptica (AC3 5.1, 640 kbps) | PC → TV (HDMI) → óptico → decodificador 5.1 | Probada |
| Analógica directa (3.5 mm), 5.1 o 2.0 | PC → altavoces | Implementada; **aún sin verificar con hardware real** |

- El dispositivo se detecta solo; puedes elegir otro en **Dispositivo**.
- En 2.0 hacia altavoces estéreo, el centro y los traseros se mezclan en las frontales.
- La salida digital añade unos 80–110 ms de latencia por la codificación AC3.

**Roadmap:** 7.1 y 8.1 **aún no están probados ni soportados**. AC3 no admite más de 5.1, así que requerirían
otra vía de salida.

### Atajos de teclado

Funcionan en cualquier programa. Cada pulsación cambia 1 dB y el overlay muestra la bocina ajustada.

| Bocina | Subir | Bajar | Silenciar | Alternativo (subir / bajar) |
|---|---|---|---|---|
| L (frontal izq.) | `Ctrl+Alt+1` | `Ctrl+Alt+Shift+1` | `Ctrl+Alt+F1` | `Ctrl+Alt+Num 1` / — |
| R (frontal der.) | `Ctrl+Alt+2` | `Ctrl+Alt+Shift+2` | `Ctrl+Alt+F2` | `Ctrl+Alt+Num 2` / — |
| C (centro) | `Ctrl+Alt+3` | `Ctrl+Alt+Shift+3` | `Ctrl+Alt+F3` | `Ctrl+Alt+RePág` / `Ctrl+Alt+AvPág` |
| SUB (subwoofer) | `Ctrl+Alt+4` | `Ctrl+Alt+Shift+4` | `Ctrl+Alt+F4` | `Ctrl+Alt+→` / `Ctrl+Alt+←` |
| RL (trasero izq.) | `Ctrl+Alt+5` | `Ctrl+Alt+Shift+5` | `Ctrl+Alt+F5` | `Ctrl+Alt+Num 5` / — |
| RR (trasero der.) | `Ctrl+Alt+6` | `Ctrl+Alt+Shift+6` | `Ctrl+Alt+F6` | `Ctrl+Alt+Num 6` / — |
| MASTER | `Ctrl+Alt+0` | `Ctrl+Alt+Shift+0` | `Ctrl+Alt+F7` | `Ctrl+Alt+↑` / `Ctrl+Alt+↓` |

| Overlay y ayuda | Atajo |
|---|---|
| Fijar / ocultar el overlay | `Ctrl+Alt+O` |
| Editar el overlay (mover, escalar, controlar con el ratón) | `Ctrl+Alt+E` |
| Anotar un chasquido (guarda los últimos 15 s de audio para analizarlo) | `Ctrl+Alt+M` |
| Ayuda de atajos (con la ventana activa) | `F1` |

Todos se pueden cambiar en la pestaña **Atajos**. En algunos teclados `AltGr` (= `Ctrl+Alt`) más un número
escribe un símbolo: esas combinaciones no se registran y puedes usar la alternativa.
El overlay no aparece sobre juegos en pantalla completa *exclusiva*.

### Bandeja del sistema

Al cerrar la ventana el audio sigue activo. El menú del icono permite cambiar perfil, salida e idioma, y activar
**Iniciar con Windows**.

### Diagnóstico de chasquidos y cortes

CHSR anota los descartes, cortes y retrasos en `datos\logs\diagnostico.log`, junto al programa
(menú de la bandeja → **Abrir registro de diagnóstico**). Si oyes un chasquido, pulsa `Ctrl+Alt+M`
en los 10 segundos siguientes: además de anotarlo, guarda los últimos 15 segundos de audio en la
carpeta `grabaciones`. Esas grabaciones contienen lo que estuviera sonando en el PC, **solo se crean
al pulsar el atajo**, no se envían a ningún sitio y se conservan las 10 últimas.

Cada corte del registro lleva el uso de CPU del equipo (`cpu=`), para ver si coincide con momentos de carga alta.

### Novedades de la 1.1.3

- [CHPLAYER](https://github.com/cheke18/CHPLAYER) puede ajustar las bocinas, ver sus niveles y cambiar de perfil sin salir de la película. La conexión es
  local y solo para tu usuario de Windows; si no usas CHPLAYER, no cambia nada.

### Novedades de la 1.1.2

- Menos cortes con la CPU al 100 %: el programa, FFmpeg y los hilos de audio tienen más prioridad en Windows.
- El registro anota el uso de CPU junto a cada corte.

Versiones anteriores: [CHANGELOG.md](CHANGELOG.md).

### Desde el código fuente

Requiere Python 3.11 o superior (probado con 3.12).

```powershell
git clone https://github.com/cheke18/CHSR.git
```

```powershell
cd CHSR; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
```

```powershell
.\.venv\Scripts\python main.py
```

También puedes ejecutar `install.bat` dentro del repositorio. Pruebas: `.\.venv\Scripts\python -m pytest`.
Ejecutable: `.\build.ps1` genera la carpeta `dist\CHSR-AudioControl\`. Después, `.\build_installer.ps1` crea el instalador y el ZIP (requiere [Inno Setup 6](https://jrsoftware.org/isinfo.php)).

### Arquitectura

```
Windows → CABLE Input ─► CABLE Output ─► captura (sounddevice / WASAPI)
                                              │
                              DSP: matriz 6×6 + ganancias (numpy)
                                              │
              ┌───────────────────────────────┴──────────────────────────┐
     DirectAnalogOutput                                           HdmiAc3Output
     PCM 5.1 o 2.0                        corrección de deriva → ffmpeg (AC3) → IEC 61937 → WASAPI exclusivo
```

Orden de canales: `FL, FR, FC, LFE, BL, BR`. El motor DSP no sabe qué salida está activa.

### Dónde se guardan los datos

Ajustes, perfiles propios, registro y grabaciones van en la carpeta `datos`, junto a `CHSR-AudioControl.exe`;
el programa no crea carpetas temporales. La primera vez copia lo que hubiera de versiones anteriores
(`%APPDATA%\CHSR` y el registro de Windows). Desinstalar no borra `datos`. Si la carpeta del programa no
admite escritura, o al ejecutar desde el código fuente, se usa `%APPDATA%\CHSR`.

---

## English

Virtual **2.0 and 5.1** audio controller for Windows: per-speaker volume, mute and solo, 6×6 routing matrix,
profiles, live meters, a fullscreen overlay and global hotkeys. Equalizer APO is not required.
Spanish and English interface (**ES / EN** button).

### Download

From [itch.io](https://cheke18.itch.io/chsr), pick one:

- **`CHSR-AudioControl-Setup-1.1.3.exe`**: installer (recommended).
- **`CHSR-AudioControl_v1.1.3_Win64.zip`**: ZIP with that same installer, the app itself and the `install.bat` script.

### Requirements

- 64-bit Windows 10 or 11.
- [VB-Cable](https://vb-audio.com/Cable/) (virtual audio device by VB-Audio; not included).
- [FFmpeg](https://ffmpeg.org/) for Dolby Digital output (`winget install Gyan.FFmpeg`; not included).
- An output: HDMI or digital that accepts Dolby Digital, or your analog sound card.

### Installer

Run **`CHSR-AudioControl-Setup-1.1.3.exe`**. It installs for your user only (no administrator rights), creates
the shortcuts and offers a **Start with Windows** checkbox (opens in the tray with audio running). If FFmpeg
or VB-Cable are missing, it offers to install them at the end. To upgrade, quit CHSR from the tray first.
Uninstall it from "Installed apps".

### Setup from the ZIP

1. Unzip the whole download (`CHSR-AudioControl.exe` needs the `_internal` folder next to it).
2. Run **`CHSR-AudioControl-Setup-1.1.3.exe`** (recommended) or, if you prefer, `install.bat`. The latter installs FFmpeg with winget, copies the app to
   `%LOCALAPPDATA%\Programs\CHSR-AudioControl`, creates Desktop and Start Menu shortcuts and guides you through VB-Cable.

Neither the installer nor the app is code-signed, so Windows SmartScreen may warn you (“More info” → “Run anyway”).

### Upgrading from an earlier version

1. Quit CHSR from the tray icon (**Quit**); closing the window is not enough.
2. Run the new installer (or unzip the new download and run `install.bat`).
3. Your settings and profiles are kept.

### Windows configuration

1. **Playback:** set `CABLE Input` as the default device, **5.1 surround** or **Stereo**, 48,000 Hz.
2. **Recording:** `CABLE Output` → Properties → 48,000 Hz, not muted.
3. **TV over HDMI:** set the TV digital audio output to **Passthrough / Bitstream** (not “PCM” and not the TV's own
   Dolby conversion). Allow exclusive control on the Windows HDMI device.

### Outputs and formats

| Output | Path | Status |
|---|---|---|
| Digital HDMI / optical (AC3 5.1, 640 kbps) | PC → TV (HDMI) → optical → 5.1 decoder | Tested |
| Direct analog (3.5 mm), 5.1 or 2.0 | PC → speakers | Implemented; **not yet verified on real hardware** |

- The device is detected automatically; pick another one under **Device** if needed.
- On stereo speakers, center and rear channels are folded into the front pair.
- Digital output adds about 80–110 ms of latency because of AC3 encoding.

**Roadmap:** 7.1 and 8.1 are **not tested or supported yet**. AC3 cannot carry more than 5.1, so they would need
a different output path.

### Keyboard shortcuts

They work in any program. Each press changes 1 dB and the overlay shows the adjusted speaker.

| Speaker | Volume up | Volume down | Mute | Alternate (up / down) |
|---|---|---|---|---|
| L (front left) | `Ctrl+Alt+1` | `Ctrl+Alt+Shift+1` | `Ctrl+Alt+F1` | `Ctrl+Alt+Num 1` / — |
| R (front right) | `Ctrl+Alt+2` | `Ctrl+Alt+Shift+2` | `Ctrl+Alt+F2` | `Ctrl+Alt+Num 2` / — |
| C (center) | `Ctrl+Alt+3` | `Ctrl+Alt+Shift+3` | `Ctrl+Alt+F3` | `Ctrl+Alt+PgUp` / `Ctrl+Alt+PgDn` |
| SUB (subwoofer) | `Ctrl+Alt+4` | `Ctrl+Alt+Shift+4` | `Ctrl+Alt+F4` | `Ctrl+Alt+→` / `Ctrl+Alt+←` |
| RL (rear left) | `Ctrl+Alt+5` | `Ctrl+Alt+Shift+5` | `Ctrl+Alt+F5` | `Ctrl+Alt+Num 5` / — |
| RR (rear right) | `Ctrl+Alt+6` | `Ctrl+Alt+Shift+6` | `Ctrl+Alt+F6` | `Ctrl+Alt+Num 6` / — |
| MASTER | `Ctrl+Alt+0` | `Ctrl+Alt+Shift+0` | `Ctrl+Alt+F7` | `Ctrl+Alt+↑` / `Ctrl+Alt+↓` |

| Overlay and help | Shortcut |
|---|---|
| Pin / hide the overlay | `Ctrl+Alt+O` |
| Edit the overlay (move, resize, mouse control) | `Ctrl+Alt+E` |
| Note a crackle (saves the last 15 s of audio for analysis) | `Ctrl+Alt+M` |
| Shortcut help (with the window focused) | `F1` |

All of them can be remapped in the **Shortcuts** tab. On some keyboard layouts `AltGr` (= `Ctrl+Alt`) plus a
number types a symbol: those combinations are not registered, use the alternate instead.
The overlay does not appear over games running in *exclusive* fullscreen.

### System tray

Closing the window keeps audio running. The tray menu switches profile, output and language, and enables
**Start with Windows**.

### Diagnosing crackles and dropouts

CHSR logs dropped audio, underruns and late deliveries to `datos\logs\diagnostico.log`, next to the app
(tray menu → **Open diagnostics log**). If you hear a crackle, press `Ctrl+Alt+M` within 10 seconds:
besides noting it, the last 15 seconds of audio are saved in the `grabaciones` folder. Those
recordings contain whatever the PC was playing, **are created only when you press the shortcut**,
are never sent anywhere, and only the last 10 are kept.

Each dropout in the log carries the computer's CPU usage (`cpu=`), so you can tell whether it coincides with heavy load.

### Where data is stored

Settings, your own profiles, logs and recordings live in the `datos` folder next to `CHSR-AudioControl.exe`,
and the app creates no temporary folders. The first run copies what earlier versions left in
`%APPDATA%\CHSR` and the Windows registry. Uninstalling keeps `datos`. If the app folder is not writable,
or when running from source, `%APPDATA%\CHSR` is used.

### What's new in 1.1.3

- [CHPLAYER](https://github.com/cheke18/CHPLAYER) can adjust the speakers, show their levels and switch profiles without leaving the movie. The connection is
  local and limited to your Windows user; if you don't use CHPLAYER, nothing changes.

### What's new in 1.1.2

- Fewer dropouts at 100% CPU: the app, FFmpeg and the audio threads get a higher Windows priority.
- The log records CPU usage next to each dropout.

Earlier versions: [CHANGELOG.md](CHANGELOG.md).

### Running from source

Requires Python 3.11 or newer (tested with 3.12). Clone the repository, create a virtual environment, install
`requirements.txt` and run `python main.py` (see the commands in the Spanish section), or run `install.bat`
from the repository folder. `build.ps1` builds the `dist\CHSR-AudioControl\` folder and then `build_installer.ps1` creates the installer and the ZIP (needs Inno Setup 6); tests run with `python -m pytest`.

---

## Licencia y autoría · License and authorship

**CHSR - Audio Control** — © 2026 **Ezequiel Guzman (cheke18)**.

El código de este repositorio se publica bajo la licencia [Apache 2.0](LICENSE).
The source code in this repository is released under the [Apache License 2.0](LICENSE).

**Componentes de terceros / Third-party components:** la interfaz usa [PyQt6](https://riverbankcomputing.com/software/pyqt/),
con licencia GPL v3, que se incluye dentro del ejecutable; por ello el binario distribuido queda sujeto además a las
condiciones de la GPL v3. *The interface uses PyQt6 (GPL v3), which is bundled in the executable, so the distributed
binary is also subject to the terms of the GPL v3.* FFmpeg y VB-Cable no se incluyen / are not included.
