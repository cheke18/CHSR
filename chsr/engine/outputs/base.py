"""Interfaz común de los backends de salida."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from chsr.recording import GapTracker, RollingAudio


class OutputError(RuntimeError):
    """Error de salida con mensaje claro para el usuario."""


@dataclass
class OutputStats:
    underruns: int = 0
    dropped_frames: int = 0
    drift_samples: int = 0   # muestras añadidas (+) o quitadas (-) por deriva de reloj
    buffered_frames: int = 0
    errors: int = 0
    last_error: str = ""


class AudioOutputBackend(ABC):
    """Recibe bloques (n, 6) float32 en orden FL FR FC LFE BL BR.

    write() se llama desde el hilo de audio de captura: NO debe bloquear."""

    name: str = "salida"

    def __init__(self) -> None:
        self.stats = OutputStats()
        self.gaps = GapTracker()                    # intervalos entre peticiones del dispositivo
        self.history: RollingAudio | None = None    # lo enviado (solo para diagnóstico)

    def new_history(self) -> RollingAudio | None:
        return None

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def write(self, block: np.ndarray) -> None: ...

    @property
    @abstractmethod
    def is_running(self) -> bool: ...

    @property
    @abstractmethod
    def latency_ms(self) -> float:
        """Latencia estimada añadida por este backend (sin contar la captura)."""
