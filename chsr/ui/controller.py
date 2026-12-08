"""Puente entre la interfaz y el motor de audio.

Arrancar, detener y cambiar de salida puede tardar (ffmpeg, COM, WASAPI), así que
se ejecuta en hilos de fondo; el resultado vuelve a la UI por señales Qt
(entregadas en el hilo principal automáticamente).
"""

from __future__ import annotations

import copy
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from chsr import diagnostics
from chsr.config import (
    DEFAULT_ANALOG_DEVICE,
    DEFAULT_BLOCKSIZE,
    DEFAULT_CAPTURE_DEVICE,
    DEFAULT_HDMI_DEVICE,
    SAMPLE_RATE,
)
from chsr.engine import AudioEngine, DirectAnalogOutput, DspProcessor, HdmiAc3Output
from chsr.engine.outputs.base import AudioOutputBackend
from chsr.i18n import error_text, tr
from chsr.models.channel import MixerState
from chsr.models.preset import Preset
from chsr.models.routing_matrix import RoutingMatrix

MODE_NAMES = {"hdmi": "HDMI / digital (AC3)", "analog": "Analógica 3.5 mm"}


class EngineController(QObject):
    # estado: stopped | starting | running | warning | error
    statusChanged = pyqtSignal(str, object)   # el texto conserva su clave de traducción

    def __init__(self, mode: str = "hdmi", capture_device: str = DEFAULT_CAPTURE_DEVICE,
                 analog_device: str = DEFAULT_ANALOG_DEVICE, hdmi_device: str = DEFAULT_HDMI_DEVICE,
                 blocksize: int = DEFAULT_BLOCKSIZE) -> None:
        super().__init__()
        self.mode = mode
        self.capture_device = capture_device
        self.analog_device = analog_device
        self.hdmi_device = hdmi_device
        self.blocksize = blocksize
        self.processor = DspProcessor()
        self.mixer = MixerState()
        self.matrix = RoutingMatrix()
        self.engine: AudioEngine | None = None
        self._busy = threading.Lock()
        self._last_underruns = 0
        self.state = "stopped"

    # --- estado DSP -------------------------------------------------------------
    def apply_dsp(self) -> None:
        self.processor.set_state(self.mixer, self.matrix)

    def load_preset(self, preset: Preset) -> None:
        self.mixer = copy.deepcopy(preset.mixer)
        self.matrix = preset.matrix.copy()
        self.apply_dsp()

    def snapshot_preset(self, name: str) -> Preset:
        return Preset(name, copy.deepcopy(self.mixer), self.matrix.copy())

    # --- motor -----------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self.engine is not None and self.engine.is_running

    @property
    def output(self) -> AudioOutputBackend | None:
        return self.engine.output if self.engine else None

    def _make_output(self, mode: str) -> AudioOutputBackend:
        if mode == "analog":
            return DirectAnalogOutput(self.analog_device, self.blocksize)
        return HdmiAc3Output(self.hdmi_device)

    def device_for(self, mode: str) -> str:
        """Dispositivo elegido para un modo; vacío = automático."""
        return self.analog_device if mode == "analog" else self.hdmi_device

    def set_device(self, mode: str, name: str) -> None:
        if name == self.device_for(mode):
            return
        if mode == "analog":
            self.analog_device = name
        else:
            self.hdmi_device = name
        if mode != self.mode or not self.is_running:
            return

        def job() -> None:
            self._emit("starting", tr("Cambiando de dispositivo…"))
            engine, self.engine = self.engine, None
            engine.stop()  # soltar el anterior: puede estar en modo exclusivo
            engine = AudioEngine(self._make_output(mode), self.capture_device,
                                 self.blocksize, self.processor)
            engine.start()
            self.engine = engine
            self._last_underruns = 0
            self._emit("running", self._running_text())

        self._run_bg(job)

    def _emit(self, state: str, text: str) -> None:
        if state == "error" and self.state != "error":
            diagnostics.log("error", mensaje=repr(str(text)))
        self.state = state
        self.statusChanged.emit(state, text)

    def _run_bg(self, job) -> bool:
        if not self._busy.acquire(blocking=False):
            return False

        def wrapper() -> None:
            try:
                job()
            except Exception as exc:  # noqa: BLE001 - todo error se muestra en la UI
                self._emit("error", error_text(exc))
            finally:
                self._busy.release()

        threading.Thread(target=wrapper, name="chsr-ui-job", daemon=True).start()
        return True

    def start(self) -> None:
        if self.is_running:
            return
        self.apply_dsp()

        def job() -> None:
            self._emit("starting", tr("Iniciando {mode}…", mode=tr(MODE_NAMES[self.mode])))
            engine = AudioEngine(self._make_output(self.mode), self.capture_device,
                                 self.blocksize, self.processor)
            engine.start()
            self.engine = engine
            self._last_underruns = 0
            self._emit("running", self._running_text())

        self._run_bg(job)

    def stop(self, wait: bool = False) -> None:
        engine = self.engine
        if engine is None:
            return

        def job() -> None:
            engine.stop()
            self.engine = None
            self._emit("stopped", tr("Detenido"))

        if wait:
            job()
        else:
            self._run_bg(job)

    def toggle(self) -> None:
        self.stop() if self.is_running else self.start()

    def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        previous, self.mode = self.mode, mode
        if not self.is_running:
            return

        def job() -> None:
            self._emit("starting", tr("Cambiando a {mode}…", mode=tr(MODE_NAMES[mode])))
            try:
                self.engine.switch_output(self._make_output(mode))
            except Exception as exc:  # noqa: BLE001 - la salida anterior sigue sonando
                self.mode = previous
                self._emit("error", tr("No se pudo cambiar a {mode} (sigue {previous}): {error}",
                                       mode=tr(MODE_NAMES[mode]), previous=tr(MODE_NAMES[previous]),
                                       error=error_text(exc)))
                return
            self._last_underruns = 0
            self._emit("running", self._running_text())

        self._run_bg(job)

    # --- monitorización (llamada desde un QTimer) -----------------------------
    def _running_text(self) -> str:
        out = self.output
        lat = self.blocksize / SAMPLE_RATE * 1000 + (out.latency_ms if out else 0)
        text = tr("Activo · {mode} · ≈{ms} ms", mode=tr(MODE_NAMES[self.mode]), ms=f"{lat:.0f}")
        if self.engine and self.engine.source_channels == 2:
            text = tr("{running} · entrada 2.0", running=text)
        return text

    def poll_health(self) -> None:
        """Detecta errores en tiempo de ejecución (ffmpeg caído, HDMI ocupado, cortes)."""
        if self.state not in ("running", "warning") or not self.is_running:
            return
        stats = self.output.stats
        if stats.last_error:
            self._emit("error", stats.last_error)
            return
        new_underruns = stats.underruns - self._last_underruns
        self._last_underruns = stats.underruns
        if new_underruns > 0:
            self._emit("warning", tr("{running} · {count} cortes recientes",
                                     running=self._running_text(), count=new_underruns))
        else:
            self._emit("running", self._running_text())
