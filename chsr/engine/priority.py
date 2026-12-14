"""Prioridades de Windows: que el audio no espere turno cuando la CPU está al 100 %.

CHSR y ffmpeg gastan muy poca CPU, pero con prioridad normal compiten de igual a igual
con juegos y otros programas; si tardan unas decenas de milisegundos en ser atendidos,
el HDMI se queda sin audio y se oye un chasquido.

Fuera de Windows (o si el sistema lo deniega) las funciones no hacen nada.
"""

from __future__ import annotations

import ctypes
import sys
import threading

HIGH_PRIORITY_CLASS = 0x80
_NAMES = {0x40: "baja", 0x4000: "por_debajo", 0x20: "normal", 0x8000: "por_encima",
          HIGH_PRIORITY_CLASS: "alta", 0x100: "tiempo_real"}

_thread_state = threading.local()


def _kernel32():
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.GetPriorityClass.argtypes = [wintypes.HANDLE]
    k.GetPriorityClass.restype = wintypes.DWORD
    k.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.c_uint64)] * 3   # FILETIME = 64 bits
    return k


def raise_process() -> bool:
    """Pone el programa en prioridad «Alta»."""
    if sys.platform != "win32":
        return False
    k = _kernel32()
    return bool(k.SetPriorityClass(k.GetCurrentProcess(), HIGH_PRIORITY_CLASS))


def priority_name(handle=None) -> str:
    """Prioridad de un proceso (por defecto el actual), para el registro."""
    if sys.platform != "win32":
        return "?"
    k = _kernel32()
    value = k.GetPriorityClass(k.GetCurrentProcess() if handle is None else handle)
    return _NAMES.get(value, "?")


def raise_thread() -> int | None:
    """Registra el hilo actual como «Pro Audio» (MMCSS) para que Windows lo atienda antes.
    Devuelve el identificador para revertirlo, o None si no se pudo."""
    try:
        from ctypes import wintypes

        register = ctypes.WinDLL("avrt").AvSetMmThreadCharacteristicsW
        register.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        register.restype = wintypes.HANDLE
        return register("Pro Audio", ctypes.byref(wintypes.DWORD(0))) or None
    except (OSError, AttributeError, ImportError, ValueError):
        return None


def restore_thread(handle: int | None) -> None:
    if handle:
        from ctypes import wintypes

        revert = ctypes.WinDLL("avrt").AvRevertMmThreadCharacteristics
        revert.argtypes = [wintypes.HANDLE]
        revert(handle)


def boost_current_thread() -> None:
    """Para los hilos de PortAudio, que no creamos nosotros: se intenta una sola vez por
    hilo (se puede llamar en cada bloque). Windows lo revierte al terminar el hilo."""
    if not getattr(_thread_state, "done", False):
        _thread_state.done = True
        _thread_state.handle = raise_thread()


class CpuMeter:
    """Uso de CPU de todo el equipo (0-100) desde la medición anterior."""

    def __init__(self) -> None:
        self._last = self._times()

    @staticmethod
    def _times() -> tuple[int, int] | None:
        if sys.platform != "win32":
            return None
        idle, kernel, user = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        if not _kernel32().GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        return idle.value, kernel.value + user.value     # «kernel» ya incluye el reposo

    def sample(self) -> int | None:
        now = self._times()
        last, self._last = self._last, now
        if now is None or last is None or now[1] <= last[1]:
            return None
        busy = 1.0 - (now[0] - last[0]) / (now[1] - last[1])
        return round(100 * min(max(busy, 0.0), 1.0))
