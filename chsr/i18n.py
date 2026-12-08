"""Traducciones español / inglés.

El texto en español es la clave: `tr("Detener")` devuelve "Stop" en inglés. Lo que
devuelve `tr` es una cadena que recuerda su clave, así que un mensaje ya mostrado
(un estado o un error) puede volver a traducirse con `retranslate` al cambiar de idioma.
"""

from __future__ import annotations

import sys

LANGUAGES: dict[str, str] = {"es": "Español", "en": "English"}
_language = "es"


class Tr(str):
    key: str
    kwargs: dict

    def __new__(cls, key: str, kwargs: dict) -> "Tr":
        text = EN.get(key, key) if _language == "en" else key
        if kwargs:
            text = text.format(**{k: retranslate(v) for k, v in kwargs.items()})
        self = super().__new__(cls, text)
        self.key, self.kwargs = key, kwargs
        return self


def tr(key: str, /, **kwargs) -> Tr:
    return Tr(key, kwargs)


def retranslate(value):
    """Vuelve a traducir al idioma actual; lo que no venga de `tr` no cambia."""
    return Tr(value.key, value.kwargs) if isinstance(value, Tr) else value


def error_text(exc: BaseException):
    """Mensaje de una excepción conservando la posibilidad de retraducirlo."""
    return exc.args[0] if exc.args and isinstance(exc.args[0], Tr) else str(exc)


def language() -> str:
    return _language


def set_language(code: str) -> None:
    global _language
    _language = code if code in LANGUAGES else "es"


def system_language() -> str:
    """Español si Windows está en español; inglés en cualquier otro caso."""
    if sys.platform == "win32":
        import ctypes

        return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
    return "en"


# Nombres visibles de los perfiles de fábrica (su nombre interno no cambia)
PRESET_NAMES_EN: dict[str, str] = {
    "Cine 5.1": "Cinema 5.1",
    "Música All-Channel Stereo": "All-Channel Stereo Music",
    "Modo Noche sin Sub": "Night Mode (no Sub)",
}


def preset_label(name: str) -> str:
    return PRESET_NAMES_EN.get(name, name) if _language == "en" else name


def preset_from_label(label: str) -> str:
    """Nombre interno a partir del visible (para sobrescribir un perfil de fábrica)."""
    if _language == "en":
        return next((n for n, shown in PRESET_NAMES_EN.items() if shown == label), label)
    return label


EN: dict[str, str] = {
    # diagnóstico
    "Anotar un chasquido en el registro": "Note a crackle in the log",
    "Anotar chasquido": "Note crackle",
    "Chasquido anotado": "Crackle noted",
    "Abrir registro de diagnóstico": "Open diagnostics log",
    # canales
    "Frontal Izq.": "Front Left",
    "Frontal Der.": "Front Right",
    "Centro": "Center",
    "Subwoofer": "Subwoofer",
    "Trasero Izq.": "Rear Left",
    "Trasero Der.": "Rear Right",
    # barra superior y modos
    "Digital HDMI / óptica (AC3)": "Digital HDMI / optical (AC3)",
    "Analógica directa (3.5 mm)": "Direct analog (3.5 mm)",
    "HDMI / digital (AC3)": "HDMI / digital (AC3)",
    "Analógica 3.5 mm": "Analog 3.5 mm",
    "Dispositivo:": "Device:",
    "Automático": "Automatic",
    "Automático — {device}": "Automatic — {device}",
    "Cambiando de dispositivo…": "Switching device…",
    "{running} · entrada 2.0": "{running} · 2.0 input",
    "No se encontró ninguna salida que acepte Dolby Digital. Conecta la TV por HDMI "
    "(o usa una salida óptica) o elige el dispositivo manualmente.":
        "No output accepting Dolby Digital was found. Connect the TV over HDMI "
        "(or use an optical output) or pick the device manually.",
    "No se encontró ninguna salida analógica. Conecta los altavoces o elige el dispositivo manualmente.":
        "No analog output was found. Connect the speakers or pick the device manually.",
    "Iniciar con Windows": "Start with Windows",
    "No se pudo cambiar el inicio con Windows: {error}": "Could not change the Windows startup setting: {error}",
    "Salida:": "Output:",
    "Perfil:": "Profile:",
    "Se puede cambiar con el motor en marcha": "Can be changed while audio is running",
    "▶  Iniciar": "▶  Start",
    "■  Detener": "■  Stop",
    "💾  Guardar": "💾  Save",
    "Guardar el perfil actual": "Save the current profile",
    "❓  Ayuda": "❓  Help",
    "Atajos de teclado (F1)": "Keyboard shortcuts (F1)",
    "Cambiar idioma / Change language": "Cambiar idioma / Change language",
    # estado
    "Detenido": "Stopped",
    "Iniciando {mode}…": "Starting {mode}…",
    "Cambiando a {mode}…": "Switching to {mode}…",
    "No se pudo cambiar a {mode} (sigue {previous}): {error}":
        "Could not switch to {mode} ({previous} is still playing): {error}",
    "Activo · {mode} · ≈{ms} ms": "Active · {mode} · ≈{ms} ms",
    "{running} · {count} cortes recientes": "{running} · {count} recent dropouts",
    # mezclador
    "Volumen general": "Master volume",
    "Arrastra o usa la rueda. Doble clic = 0 dB": "Drag or use the wheel. Double click = 0 dB",
    "Silenciar esta bocina": "Mute this speaker",
    "Silenciar todo": "Mute everything",
    "Escuchar solo esta bocina (puedes combinar varias)": "Solo this speaker (you can combine several)",
    # matriz
    "Cada fila es una bocina física; cada columna, un canal que envía Windows. "
    "100 % = señal completa, 0 % = nada. Puedes superar 100 % (hasta {max} %), "
    "pero vigila la saturación en los medidores.":
        "Each row is a physical speaker; each column is a channel sent by Windows. "
        "100 % = full signal, 0 % = nothing. You can exceed 100 % (up to {max} %), "
        "but watch the meters for clipping.",
    "Bocina ↓  /  Entrada →": "Speaker ↓  /  Input →",
    "Entrada de Windows: {name}": "Windows input: {name}",
    "{input} → bocina {output}\nRueda del ratón: ±5 %. Doble clic para escribir.":
        "{input} → speaker {output}\nMouse wheel: ±5 %. Double click to type.",
    "Identidad (5.1 normal)": "Identity (normal 5.1)",
    "Estéreo → 6 bocinas": "Stereo → 6 speakers",
    "Todo al centro": "Everything to center",
    "Limpiar todo": "Clear all",
    # ventana principal
    "🎚  Mezclador": "🎚  Mixer",
    "🔀  Matriz de enrutamiento 6×6": "🔀  6×6 routing matrix",
    "⌨  Atajos": "⌨  Shortcuts",
    "Listo": "Ready",
    "Perfil": "Profile",
    "No existe el perfil «{name}»": "The profile “{name}” does not exist",
    "Perfil cargado: {name}": "Profile loaded: {name}",
    "Guardar perfil": "Save profile",
    "Nombre del perfil:": "Profile name:",
    "Ya existe «{name}». ¿Sobrescribirlo?": "“{name}” already exists. Overwrite it?",
    "Sí": "Yes",
    "No": "No",
    "Aceptar": "OK",
    "Cancelar": "Cancel",
    "No se pudo guardar: {error}": "Could not save: {error}",
    "Perfil guardado en {path}": "Profile saved to {path}",
    "Salida seleccionada: {mode}": "Selected output: {mode}",
    "DSP {last} ms (máx {max}) · cortes {underruns} · descartes {drops} · "
    "ajuste de reloj {drift} · muestras saturadas {clipped}":
        "DSP {last} ms (max {max}) · dropouts {underruns} · discarded {drops} · "
        "clock adjust {drift} · clipped samples {clipped}",
    "Overlay: {keys}": "Overlay: {keys}",
    "Editar: {keys}": "Edit: {keys}",
    "⚠ revisa Atajos": "⚠ check Shortcuts",
    # bandeja
    "Mostrar ventana": "Show window",
    "Iniciar audio": "Start audio",
    "Detener audio": "Stop audio",
    "Fijar overlay": "Pin overlay",
    "Editar overlay": "Edit overlay",
    "Salida": "Output",
    "Ayuda / Atajos de teclado": "Help / Keyboard shortcuts",
    "Idioma / Language": "Idioma / Language",
    "Salir": "Quit",
    "{app} sigue activo": "{app} is still running",
    "El audio continúa en segundo plano. Clic derecho en el icono para cambiar de perfil o salir.":
        "Audio keeps playing in the background. Right click the icon to change profile or quit.",
    # overlay y avisos
    "✥ EDITAR": "✥ EDIT",
    "{name} {db} dB (silenciado)": "{name} {db} dB (muted)",
    "{name}: silenciado": "{name}: muted",
    "{name}: con sonido": "{name}: unmuted",
    # atajos
    "Fijar / ocultar el overlay": "Pin / hide the overlay",
    "Editar el overlay (mover y escalar)": "Edit the overlay (move and resize)",
    "Subir {name}": "Volume up {name}",
    "Bajar {name}": "Volume down {name}",
    "Silenciar {name}": "Mute {name}",
    "RePág": "PgUp",
    "AvPág": "PgDn",
    "Inicio": "Home",
    "Fin": "End",
    "Insert": "Insert",
    "Supr": "Del",
    "Espacio": "Space",
    "Enter": "Enter",
    "Pausa": "Pause",
    "Haz clic en una casilla y pulsa la combinación. Esc cancela; Supr borra el atajo. "
    "Funcionan en cualquier programa, aunque CHSR esté en la bandeja.":
        "Click a box and press the key combination. Esc cancels; Del clears the shortcut. "
        "They work in any program, even when CHSR is in the tray.",
    "Acción": "Action",
    "Atajo principal": "Primary shortcut",
    "Alternativo": "Alternate",
    "Estado": "Status",
    "Restablecer atajos por defecto": "Restore default shortcuts",
    "Pulsa la combinación…": "Press the combination…",
    "Usa Ctrl, Alt o Win junto con la tecla (F1–F24 pueden ir solas).":
        "Use Ctrl, Alt or Win together with the key (F1–F24 can be used alone).",
    "{keys} se quitó de «{action}».": "{keys} was removed from “{action}”.",
    "Atajos restablecidos.": "Shortcuts restored.",
    "⚠ {keys}: usado por otra app": "⚠ {keys}: used by another app",
    "⚠ {keys}: escribe un símbolo": "⚠ {keys}: types a symbol",
    # ayuda
    "Atajos de teclado": "Keyboard shortcuts",
    "Bocina": "Speaker",
    "Subir": "Up",
    "Bajar": "Down",
    "Silenciar": "Mute",
    "Cada pulsación cambia 1 dB y muestra el overlay con la bocina ajustada.":
        "Each press changes 1 dB and shows the overlay with the adjusted speaker.",
    "En modo edición del overlay: arrastra para moverlo, usa la esquina para escalar; sobre una "
    "barra, la rueda o el arrastre cambian el volumen y un clic la silencia.":
        "In overlay edit mode: drag to move it, use the corner to resize; on a bar, the wheel or "
        "dragging changes the volume and a click mutes it.",
    "Puedes cambiar cualquier combinación en la pestaña Atajos.":
        "You can change any combination in the Shortcuts tab.",
    "Cerrar": "Close",
    # errores del motor
    "Falta 'sounddevice' (pip install sounddevice)": "'sounddevice' is missing (pip install sounddevice)",
    "WASAPI no está disponible en este sistema": "WASAPI is not available on this system",
    "No hay un dispositivo de {kind} WASAPI con '{name}' y ≥{channels} canales. Disponibles: {available}":
        "There is no WASAPI {kind} device matching '{name}' with ≥{channels} channels. Available: {available}",
    "entrada": "input",
    "salida": "output",
    "(ninguno)": "(none)",
    "No se pudo capturar '{device}': {error}. Configúralo en Windows a 48 kHz, en estéreo o 5.1 "
    "(Panel de sonido → Grabación → Propiedades).":
        "Could not capture '{device}': {error}. Set it in Windows to 48 kHz, stereo or 5.1 "
        "(Sound panel → Recording → Properties).",
    "{error}. Conecta los altavoces y revisa su configuración en Windows (estéreo o 5.1).":
        "{error}. Connect the speakers and check their Windows configuration (stereo or 5.1).",
    "No se pudo abrir '{device}' a 48 kHz: {error}": "Could not open '{device}' at 48 kHz: {error}",
    "No se encontró ffmpeg. Instálalo con:  winget install Gyan.FFmpeg  "
    "o copia ffmpeg.exe en la carpeta bin\\ del proyecto.":
        "ffmpeg was not found. Install it with:  winget install Gyan.FFmpeg  "
        "or copy ffmpeg.exe into the project's bin\\ folder.",
    "No se pudo abrir '{device}' en modo exclusivo 48 kHz 16 bit: {error}. Activa 'Permitir que las "
    "aplicaciones tomen control exclusivo' en el dispositivo HDMI.":
        "Could not open '{device}' in exclusive 48 kHz 16-bit mode: {error}. Enable 'Allow applications "
        "to take exclusive control' on the HDMI device.",
    "No se pudo ejecutar ffmpeg: {error}": "Could not run ffmpeg: {error}",
    "ffmpeg no aceptó la cabecera: {error}": "ffmpeg rejected the header: {error}",
    "ffmpeg dejó de aceptar datos: {error}": "ffmpeg stopped accepting data: {error}",
    "ffmpeg terminó inesperadamente: {error}": "ffmpeg stopped unexpectedly: {error}",
    "Falta 'comtypes' (pip install comtypes)": "'comtypes' is missing (pip install comtypes)",
    "No hay salida activa que contenga '{name}'. Disponibles: {available}":
        "There is no active output matching '{name}'. Available: {available}",
    "'{device}' no acepta Dolby Digital por HDMI. En Panel de sonido → Propiedades → Formatos "
    "admitidos debe aparecer 'Dolby Digital'; si no, la TV no lo anuncia en su EDID (activa en la "
    "TV la salida digital en 'Auto'/'Passthrough'/'Bitstream').":
        "'{device}' does not accept Dolby Digital over HDMI. 'Dolby Digital' must appear under Sound "
        "panel → Properties → Supported formats; otherwise the TV does not advertise it in its EDID "
        "(set the TV's digital output to 'Auto'/'Passthrough'/'Bitstream').",
    "'{device}' está en uso o no permite modo exclusivo. Activa 'Permitir que las aplicaciones "
    "tomen control exclusivo' y cierra otras apps que lo usen.":
        "'{device}' is in use or does not allow exclusive mode. Enable 'Allow applications to take "
        "exclusive control' and close other apps using it.",
    "Error WASAPI en '{device}': {error}": "WASAPI error on '{device}': {error}",
    "Tiempo de espera agotado al abrir el HDMI": "Timed out while opening HDMI",
    "Error inesperado en el HDMI: {error}": "Unexpected HDMI error: {error}",
}
