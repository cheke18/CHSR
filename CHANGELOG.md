# Historial de versiones · Changelog

**[Español](#español)** · **[English](#english)**

## Español

### 1.1.3 — 2026-12-24
- CHPLAYER puede ajustar las bocinas, ver sus niveles y cambiar de perfil sin salir de la película. La conexión es
  local y solo para tu usuario de Windows; si no usas CHPLAYER, no cambia nada.

### 1.1.2 — 2026-12-14
- Menos cortes con la CPU al 100 %: el programa, FFmpeg y los hilos de audio tienen más prioridad en Windows.
- El registro de diagnóstico anota el uso de CPU junto a cada corte, y la prioridad al iniciar el audio.

### 1.1.1 — 2026-12-13
- Ajustes, perfiles, registro y grabaciones se guardan junto al programa, en `datos`. La primera vez se copian
  los de versiones anteriores.
- El programa ya no se descomprime en la carpeta temporal de Windows en cada arranque: ahora es un `.exe`
  con su carpeta `_internal`.
- Instalador para Windows, con la opción de iniciar con Windows.

### 1.1.0 — 2026-12-08
- Menos chasquidos en la salida HDMI: prioridad de audio de Windows y turnos de 10 ms.
- Registro de diagnóstico y atajo `Ctrl+Alt+M` para anotar chasquidos.
- Icono nuevo.

### 1.0.0 — 2026-12-08
- Primera versión: control por bocina en 2.0 y 5.1, matriz 6×6, perfiles, medidores, overlay, atajos globales,
  salida Dolby Digital por HDMI o analógica directa, en español e inglés.

## English

### 1.1.3 — 2026-12-24
- CHPLAYER can adjust the speakers, show their levels and switch profiles without leaving the movie. The connection is
  local and limited to your Windows user; if you don't use CHPLAYER, nothing changes.

### 1.1.2 — 2026-12-14
- Fewer dropouts at 100% CPU: the app, FFmpeg and the audio threads get a higher Windows priority.
- The diagnostics log records CPU usage next to each dropout, and the priority when audio starts.

### 1.1.1 — 2026-12-13
- Settings, profiles, logs and recordings are stored next to the app, in `datos`. The first run copies what
  earlier versions left behind.
- The app no longer unpacks itself into the Windows temp folder on every start: it is now an `.exe` with its
  `_internal` folder.
- Windows installer, with an option to start with Windows.

### 1.1.0 — 2026-12-08
- Fewer crackles on HDMI output: Windows audio priority and 10 ms periods.
- Diagnostics log and `Ctrl+Alt+M` shortcut to note crackles.
- New icon.

### 1.0.0 — 2026-12-08
- First release: per-speaker control in 2.0 and 5.1, 6×6 matrix, profiles, meters, overlay, global hotkeys,
  Dolby Digital output over HDMI or direct analog, in Spanish and English.
