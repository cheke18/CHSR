"""Grabación de diagnóstico: memoria de los últimos segundos de audio.

Solo se escribe en disco cuando el usuario anota un chasquido. Los hilos de audio
únicamente copian cada bloque a un anillo en memoria y anotan cuánto tardó.
"""

from __future__ import annotations

import subprocess
import threading
import wave
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np

from chsr import diagnostics
from chsr.config import SAMPLE_RATE

SECONDS = 15
KEEP = 10  # grabaciones que se conservan; las más antiguas se borran
FOLDER = "grabaciones"


class RollingAudio:
    """Anillo sin candados con los últimos `seconds` de audio (un solo escritor).

    Reserva un segundo de margen: mientras se lee, el escritor solo pisa ese margen."""

    def __init__(self, channels: int, dtype=np.float32, seconds: float = SECONDS,
                 rate: int = SAMPLE_RATE) -> None:
        self.channels = channels
        self.frames = int(seconds * rate)
        self._buf = np.zeros((self.frames + rate, channels), dtype=dtype)
        self._total = 0

    def write(self, block: np.ndarray) -> None:
        capacity = len(self._buf)
        block = block[-capacity:]
        start = self._total % capacity
        first = min(len(block), capacity - start)
        self._buf[start:start + first] = block[:first]
        self._buf[:len(block) - first] = block[first:]
        self._total += len(block)

    def last(self) -> np.ndarray:
        total = self._total
        count = min(total, self.frames)
        return self._buf[np.arange(total - count, total) % len(self._buf)]


class GapTracker:
    """Peor intervalo entre bloques, y cuántos llegaron tarde, en los últimos segundos."""

    def __init__(self, seconds: int = SECONDS) -> None:
        self._seconds: deque[list] = deque(maxlen=seconds)  # [segundo, peor, tardíos]
        self._lock = threading.Lock()

    def add(self, now: float, gap: float, expected: float) -> None:
        with self._lock:
            if not self._seconds or self._seconds[-1][0] != int(now):
                self._seconds.append([int(now), 0.0, 0])
            entry = self._seconds[-1]
            entry[1] = max(entry[1], gap)
            if gap > 1.5 * expected:  # se perdió al menos medio turno
                entry[2] += 1

    def report(self) -> tuple[float, int]:
        """(peor intervalo en ms, número de bloques tardíos)."""
        with self._lock:
            if not self._seconds:
                return 0.0, 0
            return max(e[1] for e in self._seconds) * 1000, sum(e[2] for e in self._seconds)


def _write_wav(path: Path, audio: np.ndarray) -> None:
    if audio.dtype != np.int16:
        audio = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(audio.shape[1])
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(audio.tobytes())


def _decode_spdif(source: Path, target: Path) -> str:
    """Decodifica lo que se envió al HDMI. Devuelve los errores de ffmpeg (vacío = limpio)."""
    from chsr.engine.outputs.hdmi_ac3 import find_ffmpeg

    done = subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "spdif", "-i", str(source),
         "-c:a", "pcm_s16le", str(target)],
        capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return " ".join(done.stderr.decode("utf-8", "replace").split())[:300]


def _prune(folder: Path) -> None:
    stamps = sorted({f.name.split("_")[0] for f in folder.glob("*_*.*")})
    for stamp in stamps[:-KEEP]:
        for old in folder.glob(f"{stamp}_*.*"):
            old.unlink(missing_ok=True)


def save(folder: Path, entrada: RollingAudio | None, salida: RollingAudio | None,
         stamp: str = "") -> list[Path]:
    """Guarda entrada y salida. Una salida int16 se trata como AC3 en IEC 61937."""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    written: list[Path] = []
    try:
        folder.mkdir(parents=True, exist_ok=True)
        # primero se copian las dos memorias, para que correspondan al mismo momento
        captured = entrada.last() if entrada is not None else None
        sent = salida.last() if salida is not None else None
        if captured is not None:
            written.append(folder / f"{stamp}_entrada.wav")
            _write_wav(written[-1], captured)
        errors = ""
        if sent is not None and sent.dtype == np.int16:
            raw = folder / f"{stamp}_salida.spdif"
            sent.astype("<i2").tofile(raw)
            written.append(raw)
            target = folder / f"{stamp}_salida.wav"
            errors = _decode_spdif(raw, target)
            if target.exists():
                written.append(target)
        elif sent is not None:
            written.append(folder / f"{stamp}_salida.wav")
            _write_wav(written[-1], sent)
        _prune(folder)
        diagnostics.log("grabacion_guardada", nombre=stamp, archivos=len(written),
                        errores_decodificador=repr(errors))
    except Exception as exc:  # noqa: BLE001 - el diagnóstico nunca debe afectar al audio
        diagnostics.log("error", mensaje=repr(f"grabación: {exc}"))
    return written


def save_async(folder: Path, entrada: RollingAudio | None, salida: RollingAudio | None) -> threading.Thread:
    thread = threading.Thread(target=save, args=(folder, entrada, salida), name="chsr-grabacion",
                              daemon=True)
    thread.start()
    return thread
