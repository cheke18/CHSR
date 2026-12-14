"""Motor DSP central.

- DspProcessor: procesamiento puro (matriz 6×6 + ganancias + medidores). Sin E/S,
  100 % testeable.
- AudioEngine: captura del dispositivo virtual 5.1 (WASAPI, 48 kHz) y entrega de
  cada bloque procesado (n, 6) float32 al backend de salida activo. No sabe qué
  backend es; se puede cambiar en caliente con switch_output().
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import numpy as np

from chsr import diagnostics
from chsr.i18n import tr
from chsr.config import DEFAULT_BLOCKSIZE, DEFAULT_CAPTURE_DEVICE, NUM_CHANNELS, SAMPLE_RATE
from chsr.engine import priority
from chsr.engine.dsp_math import expand_to_surround
from chsr.engine.dsp_math import apply_matrix, apply_matrix_ramped, build_gain_matrix
from chsr.engine.meters import LevelMeter
from chsr.engine.outputs.base import AudioOutputBackend, OutputError
from chsr.models.channel import MixerState
from chsr.models.routing_matrix import RoutingMatrix
from chsr.recording import GapTracker, RollingAudio


@dataclass
class ProcessorStats:
    blocks: int = 0
    clipped_samples: int = 0
    last_process_ms: float = 0.0
    max_process_ms: float = 0.0
    input_overflows: int = 0


class DspProcessor:
    def __init__(self, sample_rate: int = SAMPLE_RATE, smoothing: bool = True) -> None:
        self.sample_rate = sample_rate
        self.smoothing = smoothing
        self._lock = threading.Lock()
        self._current = np.eye(NUM_CHANNELS, dtype=np.float32)
        self._target = self._current.copy()
        self.input_meter = LevelMeter(sample_rate)
        self.output_meter = LevelMeter(sample_rate)
        self.stats = ProcessorStats()

    @property
    def gain_matrix(self) -> np.ndarray:
        with self._lock:
            return self._target.copy()

    def set_state(self, mixer: MixerState, matrix: RoutingMatrix) -> None:
        """Llamado desde la UI. El nuevo valor se aplica con rampa en el siguiente bloque."""
        self.set_gain_matrix(build_gain_matrix(mixer, matrix))

    def set_gain_matrix(self, g: np.ndarray) -> None:
        if g.shape != (NUM_CHANNELS, NUM_CHANNELS):
            raise ValueError(f"La matriz debe ser {NUM_CHANNELS}x{NUM_CHANNELS}")
        with self._lock:
            self._target = np.asarray(g, dtype=np.float32).copy()
            if not self.smoothing:
                self._current = self._target.copy()

    def process(self, block: np.ndarray) -> np.ndarray:
        """block (n, 6) float32 → nuevo array (n, 6) float32 limitado a [-1, 1]."""
        t0 = time.perf_counter()
        block = np.asarray(block, dtype=np.float32)
        with self._lock:
            old, new = self._current, self._target
            self._current = new
        if old is new or np.array_equal(old, new):
            out = apply_matrix(block, new)
        else:
            out = apply_matrix_ramped(block, old, new)
        out = out.astype(np.float32, copy=False)

        self.input_meter.update(block)
        self.output_meter.update(out)  # antes del recorte: detecta saturación real
        clipped = np.count_nonzero(np.abs(out) > 1.0)
        if clipped:
            self.stats.clipped_samples += int(clipped)
            np.clip(out, -1.0, 1.0, out=out)

        ms = (time.perf_counter() - t0) * 1000.0
        self.stats.blocks += 1
        self.stats.last_process_ms = ms
        self.stats.max_process_ms = max(self.stats.max_process_ms, ms)
        return out


class AudioEngine:
    def __init__(
        self,
        output: AudioOutputBackend,
        capture_device: str = DEFAULT_CAPTURE_DEVICE,
        blocksize: int = DEFAULT_BLOCKSIZE,
        processor: DspProcessor | None = None,
    ) -> None:
        self.capture_device = capture_device
        self.blocksize = blocksize
        self.processor = processor or DspProcessor()
        self._output = output
        self._out_lock = threading.Lock()
        self._stream = None
        self.source_channels = NUM_CHANNELS
        self._last_input = 0.0
        self.input_gaps = GapTracker()
        self.input_history: RollingAudio | None = None

    @property
    def output(self) -> AudioOutputBackend:
        return self._output

    @property
    def is_running(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        if self._stream is not None:
            return
        import sounddevice as sd

        from chsr.engine.devices import find_device

        dev = find_device(self.capture_device, "input", min_channels=2)
        self.source_channels = NUM_CHANNELS if dev.max_input_channels >= NUM_CHANNELS else 2
        self._output.start()
        self._last_input = 0.0
        if diagnostics.active():
            self.input_history = RollingAudio(self.source_channels)
            self._output.history = self._output.new_history()
        try:
            self._stream = sd.InputStream(
                device=dev.index, samplerate=SAMPLE_RATE, channels=self.source_channels,
                dtype="float32", blocksize=self.blocksize, latency="low",
                callback=self._on_input,
            )
            self._stream.start()
            diagnostics.log("inicio", salida=type(self._output).__name__,
                            dispositivo=repr(getattr(self._output, "device_name", "")),
                            captura=repr(dev.name), canales=self.source_channels,
                            bloque=self.blocksize, prioridad=priority.priority_name(),
                            prioridad_ffmpeg=getattr(self._output, "ffmpeg_priority", "-"))
        except Exception as exc:
            self._stream = None
            self._output.stop()
            raise OutputError(tr(
                "No se pudo capturar '{device}': {error}. Configúralo en Windows a 48 kHz, en estéreo o 5.1 "
                "(Panel de sonido → Grabación → Propiedades).", device=dev.name, error=str(exc),
            )) from exc

    def stop(self) -> None:
        if self._stream is not None:
            stats = self._output.stats
            diagnostics.log("fin", descartes=stats.dropped_frames, cortes=stats.underruns,
                            ajuste_reloj=stats.drift_samples)
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
        self._output.stop()

    def switch_output(self, new_output: AudioOutputBackend) -> None:
        """Cambia de backend en caliente. Si el nuevo falla, se restaura el anterior."""
        old = self._output
        if new_output is old:
            return
        running = self.is_running
        if running:
            new_output.start()  # lanza OutputError si falla; el anterior sigue sonando
            if diagnostics.active():
                new_output.history = new_output.new_history()
        with self._out_lock:
            self._output = new_output
        if running:
            old.stop()

    def _on_input(self, indata, frames, time_info, status) -> None:
        priority.boost_current_thread()
        now = time.perf_counter()
        gap = now - self._last_input if self._last_input else 0.0
        self._last_input = now
        if gap:
            self.input_gaps.add(now, gap, frames / SAMPLE_RATE)
        if self.input_history is not None:
            self.input_history.write(indata)
        if gap > 2.5 * frames / SAMPLE_RATE:
            diagnostics.log("captura_atrasada", ms=gap * 1000)
        if status.input_overflow:
            self.processor.stats.input_overflows += 1
            diagnostics.log("captura_perdio_audio", total=self.processor.stats.input_overflows)
        if indata.shape[1] < NUM_CHANNELS:
            indata = expand_to_surround(indata)
        clipped = self.processor.stats.clipped_samples
        out = self.processor.process(indata)
        if self.processor.stats.last_process_ms > 8.0:
            diagnostics.log("dsp_lento", ms=self.processor.stats.last_process_ms)
        if self.processor.stats.clipped_samples > clipped:
            diagnostics.log("saturacion", muestras=self.processor.stats.clipped_samples - clipped)
        with self._out_lock:
            output = self._output
        output.write(out)
