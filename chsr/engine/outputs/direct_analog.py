"""Salida directa a la tarjeta de sonido: 5.1 (tomas de 3.5 mm) o estéreo."""

from __future__ import annotations

import time

import numpy as np

from chsr import diagnostics
from chsr.config import DEFAULT_ANALOG_DEVICE, DEFAULT_BLOCKSIZE, NUM_CHANNELS, SAMPLE_RATE
from chsr.engine import priority
from chsr.engine.dsp_math import downmix_stereo
from chsr.engine.outputs.base import AudioOutputBackend, OutputError
from chsr.engine.ring_buffer import FrameRingBuffer
from chsr.i18n import error_text, tr
from chsr.recording import RollingAudio


class DirectAnalogOutput(AudioOutputBackend):
    name = "Directa 3.5 mm"

    def __init__(
        self,
        device: str = DEFAULT_ANALOG_DEVICE,
        blocksize: int = DEFAULT_BLOCKSIZE,
        prefill_blocks: int = 1,
        max_blocks: int = 4,
        exclusive: bool = False,
    ) -> None:
        super().__init__()
        self.device = device            # vacío = automático
        self.device_name = ""           # el que se abrió
        self.channels = NUM_CHANNELS
        self.blocksize = blocksize
        self.exclusive = exclusive
        self.ring = FrameRingBuffer(
            capacity=blocksize * max_blocks, channels=NUM_CHANNELS,
            dtype=np.float32, prefill=blocksize * prefill_blocks,
        )
        self._stream = None
        self._device_latency_s = 0.0
        self._last_output = 0.0

    def new_history(self) -> RollingAudio:
        return RollingAudio(self.channels)

    @property
    def is_running(self) -> bool:
        return self._stream is not None

    @property
    def latency_ms(self) -> float:
        return (self.ring.available / SAMPLE_RATE + self._device_latency_s) * 1000.0

    def start(self) -> None:
        if self._stream is not None:
            return
        import sounddevice as sd

        from chsr.engine.autodetect import resolve_output
        from chsr.engine.devices import DeviceNotFoundError, find_device

        try:
            dev = find_device(resolve_output("analog", self.device), "output", min_channels=2)
        except DeviceNotFoundError as exc:
            raise OutputError(tr(
                "{error}. Conecta los altavoces y revisa su configuración en Windows (estéreo o 5.1).",
                error=error_text(exc))) from exc
        self.device_name = dev.name
        self.channels = NUM_CHANNELS if dev.max_output_channels >= NUM_CHANNELS else 2
        self.ring.clear()
        self._last_output = 0.0
        extra = sd.WasapiSettings(exclusive=self.exclusive, auto_convert=not self.exclusive)
        try:
            self._stream = sd.OutputStream(
                device=dev.index, samplerate=SAMPLE_RATE, channels=self.channels,
                dtype="float32", blocksize=0, latency="low",
                callback=self._on_output, extra_settings=extra,
            )
            self._device_latency_s = float(self._stream.latency)
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise OutputError(tr("No se pudo abrir '{device}' a 48 kHz: {error}",
                                 device=dev.name, error=str(exc))) from exc

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def write(self, block: np.ndarray) -> None:
        if self._stream is not None:
            self.ring.write(block)

    def _on_output(self, outdata, frames, time_info, status) -> None:
        priority.boost_current_thread()
        if outdata.shape[1] == NUM_CHANNELS:
            self.ring.read_into(outdata)
        else:
            block = np.empty((frames, NUM_CHANNELS), dtype=np.float32)
            self.ring.read_into(block)
            outdata[:] = downmix_stereo(block)
        if self.ring.underruns > self.stats.underruns:
            diagnostics.log("corte", total=self.ring.underruns)
        if self.ring.overflow_frames > self.stats.dropped_frames:
            diagnostics.log("descarte", muestras=self.ring.overflow_frames - self.stats.dropped_frames)
        self.stats.underruns = self.ring.underruns
        self.stats.dropped_frames = self.ring.overflow_frames
        self.stats.buffered_frames = self.ring.available
        now = time.perf_counter()
        if self._last_output:
            self.gaps.add(now, now - self._last_output, frames / SAMPLE_RATE)
        self._last_output = now
        if self.history is not None and outdata.shape[1] == self.history.channels:
            self.history.write(outdata)
