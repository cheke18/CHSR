"""Corrección de deriva de reloj entre la captura (VB-Cable) y la salida (HDMI).

Los dos relojes nunca van exactamente igual, así que la cola crece o se vacía poco a
poco. En lugar de tirar una ráfaga AC3 entera (32 ms) cuando se desborda, se quita o
se añade UNA muestra de vez en cuando antes de codificar, fundida con sus vecinas.
"""

from __future__ import annotations

import numpy as np

CROSSFADE_SAMPLES = 64  # 1.3 ms


def stretch_block(block: np.ndarray, delta: int, fade: int = CROSSFADE_SAMPLES) -> np.ndarray:
    """Devuelve `block` (n, canales) con una muestra menos (delta=-1) o una más (delta=+1).

    El desplazamiento se reparte con un fundido de `fade` muestras en mitad del bloque,
    de modo que no haya saltos. Con delta=0 o bloques demasiado cortos no cambia nada."""
    n = len(block)
    if delta == 0 or n < fade + 2:
        return block
    s = (n - fade) // 2
    w = (np.arange(1, fade + 1, dtype=block.dtype) / (fade + 1))[:, None]
    if delta < 0:
        mixed = block[s:s + fade] * (1 - w) + block[s + 1:s + fade + 1] * w
        return np.concatenate((block[:s], mixed, block[s + fade + 1:]))
    mixed = block[s + 1:s + fade + 1] * (1 - w) + block[s:s + fade] * w
    return np.concatenate((block[:s + 1], mixed, block[s + fade:]))


class DriftCorrector:
    """Control proporcional lento sobre el nivel de la cola.

    observe() recibe el nivel (en muestras) cada vez que llega una ráfaga;
    step() indica, bloque a bloque, si hay que quitar (-1) o añadir (+1) una muestra."""

    def __init__(self, sample_rate: int = 48_000, deadband: int = 128, gain: float = 0.05,
                 max_rate: float = 48.0, smoothing: float = 1 / 32) -> None:
        self.sample_rate = sample_rate
        self.deadband = deadband        # margen sin corregir (2.7 ms)
        self.gain = gain                # muestras/s por muestra de error
        self.max_rate = max_rate        # 48 muestras/s = 0.1 %, inaudible
        self.smoothing = smoothing      # ≈ 1 s de promedio con ráfagas de 32 ms
        self.reset()

    def reset(self) -> None:
        self.level: float | None = None
        self.rate = 0.0                 # >0: sobra audio (quitar); <0: falta (añadir)
        self._accum = 0.0

    def observe(self, level: float, target: float) -> None:
        self.level = level if self.level is None else self.level + self.smoothing * (level - self.level)
        error = self.level - target
        excess = max(abs(error) - self.deadband, 0.0)
        self.rate = float(np.sign(error)) * min(excess * self.gain, self.max_rate)

    def step(self, frames: int) -> int:
        self._accum += self.rate * frames / self.sample_rate
        if self._accum >= 1.0:
            self._accum -= 1.0
            return -1
        if self._accum <= -1.0:
            self._accum += 1.0
            return 1
        return 0
