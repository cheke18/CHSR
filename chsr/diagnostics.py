"""Registro de diagnóstico: anota cortes, descartes y pausas para poder investigarlos.

`log()` se llama desde los hilos de audio: solo guarda el evento en memoria. Un hilo
aparte lo escribe en disco cada segundo. Sin `start()` no hace nada (pruebas, etc.).

Archivo: datos\\logs\\diagnostico.log junto al programa (desde el código fuente, en
%APPDATA%\\CHSR). Al pasar de 5 MB se guarda como .1.log.
"""

from __future__ import annotations

import gc
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from chsr.config import APP_DATA_DIR

LOG_DIR: Path = APP_DATA_DIR / "logs"
LOG_NAME = "diagnostico.log"
MAX_BYTES = 5_000_000
MAX_PER_SECOND = 5      # por tipo de evento; el resto solo se cuenta
GC_PAUSE_MS = 5.0

_path: Path | None = None
_pending: deque = deque(maxlen=5000)
_thread: threading.Thread | None = None
_stop = threading.Event()
_window: dict[str, list] = {}   # evento -> [segundo, anotados, omitidos]
_gc_started = 0.0


def path() -> Path:
    """Archivo del registro (el activo o, si no se inició, el predeterminado)."""
    return _path or LOG_DIR / LOG_NAME


def active() -> bool:
    return _path is not None


def log(event: str, **data) -> None:
    """Anota un evento. Seguro y barato desde cualquier hilo."""
    if _path is None:
        return
    now = time.time()
    second = int(now)
    state = _window.get(event)
    if state is None or state[0] != second:
        if state is not None and state[2]:
            data["omitidos_antes"] = state[2]
        _window[event] = state = [second, 0, 0]
    if state[1] >= MAX_PER_SECOND:
        state[2] += 1
        return
    state[1] += 1
    _pending.append((now, event, data))


def format_line(when: float, event: str, data: dict) -> str:
    stamp = datetime.fromtimestamp(when).isoformat(sep=" ", timespec="milliseconds")
    fields = " ".join(f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}" for k, v in data.items())
    return f"{stamp}  {event:<22} {fields}".rstrip()


def flush() -> None:
    if _path is None or not _pending:
        return
    lines = []
    while _pending:
        lines.append(format_line(*_pending.popleft()))
    try:
        if _path.exists() and _path.stat().st_size > MAX_BYTES:
            _path.replace(_path.with_suffix(".1.log"))
        with _path.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass  # el diagnóstico nunca debe afectar al audio


def _on_gc(phase: str, info: dict) -> None:
    """Las pausas del recolector de basura detienen todos los hilos: se anotan."""
    global _gc_started
    if phase == "start":
        _gc_started = time.perf_counter()
    else:
        ms = (time.perf_counter() - _gc_started) * 1000
        if ms >= GC_PAUSE_MS:
            log("pausa_python", ms=ms, generacion=info.get("generation"))


def _writer() -> None:
    while not _stop.wait(1.0):
        flush()


def start(directory: Path | None = None) -> None:
    global _path, _thread
    if _path is not None:
        return
    folder = Path(directory or LOG_DIR)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    _path = folder / LOG_NAME
    _window.clear()
    _stop.clear()
    gc.callbacks.append(_on_gc)
    _thread = threading.Thread(target=_writer, name="chsr-diagnostico", daemon=True)
    _thread.start()


def stop() -> None:
    global _path, _thread
    if _path is None:
        return
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=2)
        _thread = None
    if _on_gc in gc.callbacks:
        gc.callbacks.remove(_on_gc)
    flush()
    _path = None
