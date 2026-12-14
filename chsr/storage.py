"""Dónde se guardan los ajustes, y traslado desde las versiones anteriores a la 1.1.1.

El programa compilado guarda todo en la carpeta `datos`, junto al .exe. Las versiones
anteriores usaban el registro de Windows y %APPDATA%\\CHSR: la primera vez se copian
(no se borran). Desde el código fuente, o si la carpeta del programa no admite
escritura, se sigue usando el registro y %APPDATA%.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PyQt6.QtCore import QSettings

from chsr.config import APP_DATA_DIR, LEGACY_DATA_DIR

SETTINGS_NAME = "ajustes.ini"
MIGRATED_KEY = "datos_migrados"


def is_portable() -> bool:
    return APP_DATA_DIR != LEGACY_DATA_DIR


def _ini(folder: Path) -> QSettings:
    return QSettings(str(folder / SETTINGS_NAME), QSettings.Format.IniFormat)


def open_settings() -> QSettings:
    return _ini(APP_DATA_DIR) if is_portable() else QSettings("CHSR", "CHSR")


def migrate(source: Path, target: Path, old_settings: QSettings) -> bool:
    """Copia ajustes, perfiles, registro y grabaciones una sola vez, sin pisar nada."""
    settings = _ini(target)
    if settings.value(MIGRATED_KEY, False, type=bool):
        return False
    for key in old_settings.allKeys():
        if not settings.contains(key):
            settings.setValue(key, old_settings.value(key))
    complete = True
    for folder in ("presets", "logs"):
        for item in sorted((source / folder).rglob("*")):
            copy = target / item.relative_to(source)
            if not item.is_file() or copy.exists():
                continue
            try:
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, copy)
            except OSError:
                complete = False   # se reintenta en el próximo arranque
    if complete:
        settings.setValue(MIGRATED_KEY, True)
    settings.sync()
    return True


def migrate_if_needed() -> None:
    if is_portable():
        migrate(LEGACY_DATA_DIR, APP_DATA_DIR, QSettings("CHSR", "CHSR"))
