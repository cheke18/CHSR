"""Atajos globales con RegisterHotKey (ctypes, sin dependencias) en un hilo propio.

El hilo tiene su propia cola de mensajes, así que nunca bloquea el de PyQt6; cada
pulsación llega a la interfaz mediante la señal `triggered`.

AltGr = Ctrl+Alt: en teclados en español algunas combinaciones escriben símbolos
(p. ej. AltGr+2 = @). Esas no se registran, para no robarte el carácter.
"""

from __future__ import annotations

import ctypes
import json
import sys
import threading
from ctypes import wintypes
from typing import NamedTuple

from PyQt6.QtCore import QObject, pyqtSignal

from chsr.config import CHANNEL_LABELS, CHANNEL_SHORT, Channel
from chsr.i18n import tr

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_QUIT = 0x0012
WM_HOTKEY = 0x0312

VK_PRIOR, VK_NEXT, VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x21, 0x22, 0x25, 0x26, 0x27, 0x28
CTRL_ALT = MOD_CONTROL | MOD_ALT
SLOTS = 2  # atajo principal y alternativo

Combo = tuple[int, int]                      # (modificadores, tecla virtual)
Bindings = dict[str, list["Combo | None"]]   # acción -> [principal, alternativo]

# Destinos de los atajos de volumen, en el orden de las teclas 1…6 (None = master)
TARGETS: dict[str, Channel | None] = {
    "master": None,
    "fl": Channel.FL,
    "fr": Channel.FR,
    "center": Channel.FC,
    "sub": Channel.LFE,
    "bl": Channel.BL,
    "br": Channel.BR,
}
KINDS = ("+", "-", "_mute")

# acción: repetir al mantener pulsada
ACTIONS: dict[str, bool] = {"overlay": False, "edit": False, "mark": False}
ACTIONS.update({target + kind: kind != "_mute" for target in TARGETS for kind in KINDS})

CTRL_ALT_SHIFT = CTRL_ALT | MOD_SHIFT
VK_F1, VK_NUMPAD0 = 0x70, 0x60


def _default_table() -> "Bindings":
    """Ctrl+Alt+N sube, Ctrl+Alt+Shift+N baja y Ctrl+Alt+FN silencia (N = 1…6; 0 = master).
    El alternativo (teclado numérico o flechas) cubre teclados donde AltGr+N escribe un símbolo."""
    table: Bindings = {"overlay": [(CTRL_ALT, ord("O")), None], "edit": [(CTRL_ALT, ord("E")), None],
                       "mark": [(CTRL_ALT, ord("M")), None]}
    alternates = {"master": (VK_UP, VK_DOWN), "center": (VK_PRIOR, VK_NEXT), "sub": (VK_RIGHT, VK_LEFT)}
    for number, target in enumerate(TARGETS):  # master = 0
        up_alt, down_alt = alternates.get(target, (VK_NUMPAD0 + number, None))
        digit = ord(str(number))
        table[target + "+"] = [(CTRL_ALT, digit), (CTRL_ALT, up_alt)]
        table[target + "-"] = [(CTRL_ALT_SHIFT, digit), (CTRL_ALT, down_alt) if down_alt else None]
        table[target + "_mute"] = [(CTRL_ALT, VK_F1 + (number or 7) - 1), None]
    return table


_KEY_NAMES = {VK_UP: "↑", VK_DOWN: "↓", VK_LEFT: "←", VK_RIGHT: "→",
              0x6A: "Num *", 0x6B: "Num +", 0x6D: "Num -", 0x6E: "Num .", 0x6F: "Num /"}
_WORD_KEYS = {VK_PRIOR: "RePág", VK_NEXT: "AvPág", 0x24: "Inicio", 0x23: "Fin", 0x2D: "Insert",
              0x2E: "Supr", 0x20: "Espacio", 0x0D: "Enter", 0x13: "Pausa"}


def target_name(target: str) -> str:
    channel = TARGETS[target]
    if channel is None:
        return "MASTER"
    return f"{CHANNEL_SHORT[channel]} · {tr(CHANNEL_LABELS[channel])}"


def action_label(action: str) -> str:
    """Descripción de una acción en el idioma actual."""
    if action == "overlay":
        return tr("Fijar / ocultar el overlay")
    if action == "edit":
        return tr("Editar el overlay (mover y escalar)")
    if action == "mark":
        return tr("Anotar un chasquido en el registro")
    if action.endswith("_mute"):
        return tr("Silenciar {name}", name=target_name(action[:-5]))
    if action.endswith("+"):
        return tr("Subir {name}", name=target_name(action[:-1]))
    return tr("Bajar {name}", name=target_name(action[:-1]))


class Hotkey(NamedTuple):
    action: str
    vk: int
    label: str
    repeat: bool = True
    mods: int = CTRL_ALT


def key_name(vk: int) -> str:
    if vk in _KEY_NAMES:
        return _KEY_NAMES[vk]
    if vk in _WORD_KEYS:
        return tr(_WORD_KEYS[vk])
    if ord("0") <= vk <= ord("9") or ord("A") <= vk <= ord("Z"):
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(32)
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
        if ctypes.windll.user32.GetKeyNameTextW(scan << 16, buf, 32):
            return buf.value
    return f"Tecla {vk}"


def combo_label(combo: Combo | None) -> str:
    if combo is None:
        return "—"
    mods, vk = combo
    parts = [name for bit, name in ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"),
                                    (MOD_SHIFT, "Shift"), (MOD_WIN, "Win")) if mods & bit]
    return "+".join(parts + [key_name(vk)])


def is_valid_combo(combo: Combo) -> bool:
    """Exige Ctrl, Alt o Win (si no, se robaría la tecla a todo Windows); F1–F24 valen solas."""
    mods, vk = combo
    if vk in (0, 0x10, 0x11, 0x12, 0x5B, 0x5C) or 0xA0 <= vk <= 0xA5:
        return False  # solo modificadores
    return bool(mods & (MOD_CONTROL | MOD_ALT | MOD_WIN)) or 0x70 <= vk <= 0x87


def default_bindings() -> Bindings:
    return _default_table()


def bindings_to_json(bindings: Bindings) -> str:
    return json.dumps({a: [list(c) if c else None for c in slots] for a, slots in bindings.items()})


def bindings_from_json(text: str) -> Bindings:
    """Lo que falte o esté dañado toma el valor por defecto, sin repetir combinaciones."""
    result = default_bindings()
    try:
        data = json.loads(text) if text else {}
        saved = {}
        for action in ACTIONS:
            if action not in data:
                continue
            slots = [None if c is None else (int(c[0]), int(c[1])) for c in data[action]][:SLOTS]
            saved[action] = [c if c and is_valid_combo(c) else None for c in slots + [None] * SLOTS][:SLOTS]
    except (ValueError, TypeError, IndexError, KeyError):
        return default_bindings()
    used = {c for slots in saved.values() for c in slots if c}
    for action in result:
        result[action] = saved.get(action, [None if c in used else c for c in result[action]])
    return result


def bindings_to_hotkeys(bindings: Bindings) -> tuple[Hotkey, ...]:
    return tuple(Hotkey(action, c[1], combo_label(c), ACTIONS[action], c[0])
                 for action in ACTIONS for c in bindings.get(action, []) if c)


DEFAULT_HOTKEYS: tuple[Hotkey, ...] = bindings_to_hotkeys(default_bindings())


def types_character(vk: int, shift: bool = False) -> bool:
    """True si Ctrl+Alt+<vk> (AltGr) escribe un carácter con la distribución de teclado actual."""
    user32 = ctypes.windll.user32
    user32.GetKeyboardLayout.restype = ctypes.c_void_p
    user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_char_p, wintypes.LPWSTR,
                                   ctypes.c_int, wintypes.UINT, ctypes.c_void_p]
    state = bytearray(256)
    state[0x11] = state[0x12] = 0x80  # VK_CONTROL, VK_MENU
    if shift:
        state[0x10] = 0x80
    buf = ctypes.create_unicode_buffer(8)
    scan = user32.MapVirtualKeyW(vk, 0)
    # flag 4: no alterar el estado del teclado (teclas muertas)
    n = user32.ToUnicodeEx(vk, scan, bytes(state), buf, 8, 4, user32.GetKeyboardLayout(0))
    return n < 0 or (n > 0 and buf[0] >= " ")


class GlobalHotkeys(QObject):
    triggered = pyqtSignal(str)

    def __init__(self, hotkeys: tuple[Hotkey, ...] = DEFAULT_HOTKEYS) -> None:
        super().__init__()
        self.hotkeys = hotkeys
        self.registered: dict[int, Hotkey] = {}
        self.failed: list[str] = []    # ocupadas por otra aplicación
        self.skipped: list[str] = []   # escriben un carácter con AltGr
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()

    def start(self) -> None:
        if sys.platform != "win32" or self._thread is not None:
            return
        self.failed, self.skipped = [], []
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="chsr-hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(2)

    def stop(self) -> None:
        if self._thread is None:
            return
        ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._thread.join(timeout=2)
        self._thread = None

    def set_hotkeys(self, hotkeys: tuple[Hotkey, ...]) -> None:
        """Sustituye los atajos y los vuelve a registrar."""
        self.stop()
        self.hotkeys = hotkeys
        self.start()

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # crea la cola del hilo
        try:
            for ident, hk in enumerate(self.hotkeys, start=1):
                if hk.mods & CTRL_ALT == CTRL_ALT and types_character(hk.vk, bool(hk.mods & MOD_SHIFT)):
                    self.skipped.append(hk.label)
                    continue
                mods = hk.mods | (0 if hk.repeat else MOD_NOREPEAT)
                if user32.RegisterHotKey(None, ident, mods, hk.vk):
                    self.registered[ident] = hk
                else:
                    self.failed.append(hk.label)
            self._ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in self.registered:
                    self.triggered.emit(self.registered[msg.wParam].action)
        finally:
            for ident in list(self.registered):
                user32.UnregisterHotKey(None, ident)
            self.registered.clear()
            self._ready.set()
