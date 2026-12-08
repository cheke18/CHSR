"""«Iniciar con Windows»: entrada del usuario actual en la clave Run del registro."""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CHSR-AudioControl"
ARGUMENTS = "--minimized --autostart"   # en la bandeja y con el audio activo


def command() -> str:
    """Con el programa compilado apunta a CHSR-AudioControl.exe; desde el código, a pythonw."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {ARGUMENTS}'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    script = Path(__file__).resolve().parents[2] / "main.py"
    return f'"{pythonw}" "{script}" {ARGUMENTS}'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
        return True
    except OSError:
        return False


def set_enabled(enabled: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
