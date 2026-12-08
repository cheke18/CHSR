"""Medidores de nivel por canal (pico/RMS) con balística tipo VU para la UI."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np

from chsr.config import METER_FLOOR_DB, NUM_CHANNELS
from chsr.engine.dsp_math import linear_to_db


@dataclass(frozen=True)
class LevelSnapshot:
    peak_db: np.ndarray      # pico instantáneo con caída (6,)
    rms_db: np.ndarray       # RMS suavizado (6,)
    hold_db: np.ndarray      # retención de pico (6,)
    clipped: np.ndarray      # bool (6,): hubo saturación desde el último reset


def block_peak_rms(block: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pico y RMS lineales por canal de un bloque (n, 6)."""
    if block.size == 0:
        z = np.zeros(block.shape[1] if block.ndim == 2 else NUM_CHANNELS, dtype=np.float64)
        return z, z.copy()
    peak = np.max(np.abs(block), axis=0).astype(np.float64)
    rms = np.sqrt(np.mean(np.square(block, dtype=np.float64), axis=0))
    return peak, rms


class LevelMeter:
    """Actualizado desde el hilo de audio, leído desde la UI (thread-safe).

    - Pico: ataque instantáneo, caída de `peak_fall_db_s` dB/s.
    - RMS: suavizado exponencial con constante `rms_tau_s` (≈300 ms, como un VU).
    - Hold: mantiene el máximo `hold_s` segundos.
    """

    def __init__(self, sample_rate: int, channels: int = NUM_CHANNELS,
                 peak_fall_db_s: float = 24.0, rms_tau_s: float = 0.3, hold_s: float = 1.5) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.peak_fall_db_s = peak_fall_db_s
        self.rms_tau_s = rms_tau_s
        self.hold_s = hold_s
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with getattr(self, "_lock", threading.Lock()):
            self._peak = np.full(self.channels, METER_FLOOR_DB)
            self._rms_pow = np.zeros(self.channels)
            self._hold = np.full(self.channels, METER_FLOOR_DB)
            self._hold_age = np.zeros(self.channels)
            self._clipped = np.zeros(self.channels, dtype=bool)

    def update(self, block: np.ndarray) -> None:
        n = block.shape[0]
        if n == 0:
            return
        dt = n / self.sample_rate
        peak_lin, rms_lin = block_peak_rms(block)
        peak_db = np.maximum(linear_to_db(peak_lin), METER_FLOOR_DB)
        alpha = 1.0 - np.exp(-dt / self.rms_tau_s)
        with self._lock:
            fallen = self._peak - self.peak_fall_db_s * dt
            self._peak = np.maximum(peak_db, np.maximum(fallen, METER_FLOOR_DB))
            self._rms_pow += alpha * (rms_lin ** 2 - self._rms_pow)
            self._hold_age += dt
            new_hold = (peak_db >= self._hold) | (self._hold_age > self.hold_s)
            self._hold = np.where(new_hold, peak_db, self._hold)
            self._hold_age = np.where(new_hold, 0.0, self._hold_age)
            self._clipped |= peak_lin >= 1.0

    def snapshot(self) -> LevelSnapshot:
        with self._lock:
            rms_db = np.maximum(linear_to_db(np.sqrt(self._rms_pow)), METER_FLOOR_DB)
            return LevelSnapshot(self._peak.copy(), np.atleast_1d(rms_db).copy(),
                                 self._hold.copy(), self._clipped.copy())

    def clear_clip(self) -> None:
        with self._lock:
            self._clipped[:] = False
