"""FIFO circular de frames (n, canales) thread-safe, para desacoplar el reloj de
captura del reloj del dispositivo de salida."""

from __future__ import annotations

import threading

import numpy as np


class FrameRingBuffer:
    """- write(): si se supera la capacidad, descarta los frames MÁS ANTIGUOS
      (mantiene la latencia acotada ante deriva de relojes).
    - read_into(): rellena con ceros si no hay suficientes datos (subdesbordamiento).
    - Arranque cebado: no entrega datos hasta acumular `prefill` frames, para
      que el primer bloque no provoque cortes."""

    def __init__(self, capacity: int, channels: int, dtype=np.float32, prefill: int = 0) -> None:
        if capacity <= 0 or prefill < 0 or prefill > capacity:
            raise ValueError("Capacidad/prefill inválidos")
        self.capacity = capacity
        self.channels = channels
        self.prefill = prefill
        self._buf = np.zeros((capacity, channels), dtype=dtype)
        self._read = 0
        self._count = 0
        self._primed = prefill == 0
        self._lock = threading.Lock()
        self.overflow_frames = 0
        self.underruns = 0

    @property
    def available(self) -> int:
        with self._lock:
            return self._count

    def clear(self) -> None:
        with self._lock:
            self._read = self._count = 0
            self._primed = self.prefill == 0

    def write(self, frames: np.ndarray) -> None:
        if frames.ndim != 2 or frames.shape[1] != self.channels:
            raise ValueError(f"Se esperaba (n, {self.channels}), se recibió {frames.shape}")
        n = frames.shape[0]
        with self._lock:
            if n >= self.capacity:
                self.overflow_frames += self._count + n - self.capacity
                self._buf[:] = frames[-self.capacity:]
                self._read, self._count = 0, self.capacity
            else:
                excess = self._count + n - self.capacity
                if excess > 0:
                    self._read = (self._read + excess) % self.capacity
                    self._count -= excess
                    self.overflow_frames += excess
                start = (self._read + self._count) % self.capacity
                first = min(n, self.capacity - start)
                self._buf[start:start + first] = frames[:first]
                self._buf[:n - first] = frames[first:]
                self._count += n
            if not self._primed and self._count >= self.prefill:
                self._primed = True

    def read_into(self, out: np.ndarray) -> int:
        """Copia hasta len(out) frames en `out`; el resto se pone a cero.
        Devuelve cuántos frames reales se copiaron."""
        n = out.shape[0]
        with self._lock:
            take = min(n, self._count) if self._primed else 0
            first = min(take, self.capacity - self._read)
            out[:first] = self._buf[self._read:self._read + first]
            out[first:take] = self._buf[:take - first]
            self._read = (self._read + take) % self.capacity
            self._count -= take
            if take < n:
                out[take:] = 0
                if self._primed:
                    self.underruns += 1
                    if self.prefill and self._count == 0:
                        self._primed = False  # volver a cebar tras vaciarse
        return take
