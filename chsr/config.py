"""Constantes globales: canales, formato de audio, límites y rutas."""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path


APP_TITLE: str = "CHSR - Audio Control"


class Channel(str, Enum):
    """Orden estándar Windows/SMPTE 5.1: 0:FL 1:FR 2:FC 3:LFE 4:BL 5:BR.
    El índice de cada miembro es la columna/fila en los arrays numpy."""

    FL = "FL"
    FR = "FR"
    FC = "FC"
    LFE = "LFE"
    BL = "BL"
    BR = "BR"

    @property
    def index(self) -> int:
        return CHANNELS.index(self)


CHANNELS: tuple[Channel, ...] = tuple(Channel)
NUM_CHANNELS: int = 6

CHANNEL_LABELS: dict[Channel, str] = {
    Channel.FL: "Frontal Izq.",
    Channel.FR: "Frontal Der.",
    Channel.FC: "Centro",
    Channel.LFE: "Subwoofer",
    Channel.BL: "Trasero Izq.",
    Channel.BR: "Trasero Der.",
}

# Nombres cortos para la interfaz
CHANNEL_SHORT: dict[Channel, str] = {
    Channel.FL: "L",
    Channel.FR: "R",
    Channel.FC: "C",
    Channel.LFE: "SUB",
    Channel.BL: "RL",
    Channel.BR: "RR",
}

# Formato de audio del motor
SAMPLE_RATE: int = 48_000
DEFAULT_BLOCKSIZE: int = 512          # 10.7 ms a 48 kHz
SMOOTHING_ENABLED: bool = True        # rampa lineal al cambiar ganancias (sin "clics")

# Límites
MIN_GAIN_DB: float = -60.0
MAX_GAIN_DB: float = 12.0
MAX_MATRIX_COEF: float = 4.0          # ≈ +12 dB por celda
METER_FLOOR_DB: float = -90.0

# Nombres (parciales) de dispositivos por defecto
DEFAULT_CAPTURE_DEVICE: str = "CABLE Output"   # VB-Cable a 48 kHz (estéreo o 5.1)
DEFAULT_ANALOG_DEVICE: str = ""                # vacío = detectar automáticamente
DEFAULT_HDMI_DEVICE: str = ""                  # vacío = detectar automáticamente

# AC3
AC3_BITRATE: str = "640k"

# Datos de usuario
APP_DATA_DIR: Path = Path(os.environ.get("APPDATA", str(Path.home()))) / "CHSR"
USER_PRESETS_DIR: Path = APP_DATA_DIR / "presets"
DEFAULT_PRESETS_DIR: Path = Path(__file__).parent / "presets" / "defaults"
