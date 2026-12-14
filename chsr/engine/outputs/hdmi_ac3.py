"""Salida HDMI con codificación AC3 en vivo.

Ruta típica: PC (HDMI de la GPU) → TV → salida óptica de la TV → decodificador 5.1.
También sirve una salida óptica/coaxial de la propia PC conectada al decodificador.

Flujo:
    write() [hilo de audio] → corrección de deriva → cola → hilo alimentador
                            → ffmpeg stdin (WAV float32 5.1)
    ffmpeg (AC3 640 kbps, -f spdif) stdout → hilo lector → anillo int16 (n, 2)
    anillo → renderizador HDMI exclusivo

Transportes hacia el HDMI:
    "iec61937" (por defecto): formato WASAPI nativo Dolby Digital. El HDMI anuncia
               el flujo como AC3 y la TV lo reenvía intacto por el óptico.
    "pcm":     mismas ráfagas como PCM estéreo bit-perfect (sounddevice exclusivo).
               Solo funciona si la TV saca el PCM por el óptico sin alterarlo.
"""

from __future__ import annotations

import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from chsr import diagnostics
from chsr.i18n import error_text, tr
from chsr.config import AC3_BITRATE, DEFAULT_HDMI_DEVICE, NUM_CHANNELS, SAMPLE_RATE
from chsr.engine import priority
from chsr.engine.drift import DriftCorrector, stretch_block
from chsr.engine.outputs.base import AudioOutputBackend, OutputError, OutputStats
from chsr.engine.ring_buffer import FrameRingBuffer
from chsr.recording import RollingAudio

AC3_FRAME_SAMPLES = 1536
AC3_FRAME_MS = AC3_FRAME_SAMPLES * 1000 / SAMPLE_RATE  # 32 ms
SPDIF_BYTES_PER_FRAME = 4  # estéreo × 16 bit
TRANSPORTS = ("iec61937", "pcm")
# Silencio que se antepone si la cola está vacía, para absorber la irregularidad de la captura.
CUSHION_FRAMES = 1344  # 28 ms
# Con más cola que esto al llegar una ráfaga (colchón + una ráfaga de margen) se descarta.
# Solo ocurre ante un atasco: la deriva de reloj la absorbe DriftCorrector mucho antes.
MAX_BACKLOG_FRAMES = CUSHION_FRAMES + AC3_FRAME_SAMPLES  # 60 ms
# Durante el arranque no se cuentan cortes ni descartes: son esperables.
WARMUP_S = 0.5
# ffmpeg lee la entrada en paquetes de este tamaño (512 muestras × 6 canales × 4 bytes).
INPUT_PACKET_BYTES = 12288
# Cada cuánto se anota un resumen en el registro de diagnóstico.
SUMMARY_S = 60.0
# ffmpeg sin ventana y en prioridad alta: usa muy poca CPU, pero no puede esperar turno.
FFMPEG_FLAGS = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "HIGH_PRIORITY_CLASS", 0))


def find_ffmpeg(explicit: str | Path | None = None) -> str:
    candidates = [str(explicit)] if explicit else []
    candidates += [shutil.which("ffmpeg") or "",
                   str(Path(__file__).resolve().parents[3] / "bin" / "ffmpeg.exe"),
                   str(Path(sys.executable).parent / "bin" / "ffmpeg.exe"),
                   # recién instalado con winget, aún no está en el PATH de la sesión
                   str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe")]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    raise OutputError(tr(
        "No se encontró ffmpeg. Instálalo con:  winget install Gyan.FFmpeg  "
        "o copia ffmpeg.exe en la carpeta bin\\ del proyecto."
    ))


def wav_stream_header(sample_rate: int = SAMPLE_RATE) -> bytes:
    """Cabecera WAV (float32 5.1, longitud indefinida) que precede al audio en stdin.

    Se usa WAV y no PCM crudo porque el lector de PCM crudo de ffmpeg toma 4096
    muestras de golpe: las ráfagas AC3 saldrían de 3 en 3, con ~96 ms de retraso.
    El lector WAV permite limitar el paquete con -max_size."""
    block_align = NUM_CHANNELS * 4
    float_guid = bytes.fromhex("0300000000001000800000aa00389b71")
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, NUM_CHANNELS, sample_rate, sample_rate * block_align,
                      block_align, 32, 22, 32, 0x3F) + float_guid
    unknown_size = struct.pack("<I", 0xFFFFFFFF)  # flujo sin longitud conocida
    return (b"RIFF" + unknown_size + b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt
            + b"data" + unknown_size)


def build_ffmpeg_command(ffmpeg: str = "ffmpeg", sample_rate: int = SAMPLE_RATE,
                         bit_rate: str = AC3_BITRATE) -> list[str]:
    """WAV float32 5.1 por stdin → ráfagas IEC 61937 (s16le estéreo) por stdout."""
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-fflags", "nobuffer", "-flags", "low_delay",
        "-probesize", "32", "-analyzeduration", "0",
        "-f", "wav", "-ignore_length", "1", "-max_size", str(INPUT_PACKET_BYTES), "-i", "pipe:0",
        "-c:a", "ac3", "-b:a", bit_rate, "-ar", str(sample_rate),
        "-flush_packets", "1", "-f", "spdif", "pipe:1",
    ]


class SpdifByteAssembler:
    """Bytes arbitrarios de stdout → frames int16 (n, 2), guardando el sobrante."""

    def __init__(self) -> None:
        self._rest = b""

    def feed(self, data: bytes) -> np.ndarray:
        data = self._rest + data
        usable = len(data) - len(data) % SPDIF_BYTES_PER_FRAME
        self._rest = data[usable:]
        return np.frombuffer(data[:usable], dtype="<i2").reshape(-1, 2)


class _PcmSink:
    """Transporte 'pcm': sounddevice exclusivo 2 × 16 bit."""

    def __init__(self, device: str, pull) -> None:
        self.device = device
        self._pull = pull
        self._stream = None
        self.latency_s = 0.0

    def start(self) -> None:
        import sounddevice as sd

        from chsr.engine.devices import DeviceNotFoundError, find_device

        try:
            dev = find_device(self.device, "output", min_channels=2)
        except DeviceNotFoundError as exc:
            raise OutputError(error_text(exc)) from exc
        try:
            self._stream = sd.OutputStream(
                device=dev.index, samplerate=SAMPLE_RATE, channels=2, dtype="int16",
                blocksize=0, latency="low", callback=lambda o, f, t, s: self._pull(o),
                extra_settings=sd.WasapiSettings(exclusive=True),
            )
            self.latency_s = float(self._stream.latency)
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise OutputError(tr(
                "No se pudo abrir '{device}' en modo exclusivo 48 kHz 16 bit: {error}. Activa 'Permitir que las "
                "aplicaciones tomen control exclusivo' en el dispositivo HDMI.", device=dev.name, error=str(exc),
            )) from exc

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None


class _Iec61937Sink:
    """Transporte 'iec61937': WASAPI nativo con subformato Dolby Digital."""

    def __init__(self, device: str, pull) -> None:
        from chsr.engine.outputs.wasapi_iec61937 import Iec61937Renderer

        self._renderer = Iec61937Renderer(device, pull)

    @property
    def latency_s(self) -> float:
        return self._renderer.latency_s

    @property
    def runtime_error(self) -> str | None:
        return self._renderer.runtime_error

    def start(self) -> None:
        from chsr.engine.outputs.wasapi_iec61937 import Iec61937Error

        try:
            self._renderer.start()
        except Iec61937Error as exc:
            raise OutputError(error_text(exc)) from exc

    def stop(self) -> None:
        self._renderer.stop()


class HdmiAc3Output(AudioOutputBackend):
    name = "HDMI → TV → Óptico (AC3)"

    def __init__(
        self,
        device: str = DEFAULT_HDMI_DEVICE,
        bit_rate: str = AC3_BITRATE,
        ffmpeg_path: str | Path | None = None,
        transport: str = "iec61937",
        prefill_frames: int = 0,
        max_frames: int = 4,
    ) -> None:
        super().__init__()
        if transport not in TRANSPORTS:
            raise ValueError(f"transport debe ser uno de {TRANSPORTS}")
        self.device = device        # vacío = automático
        self.device_name = ""       # el que se abrió
        self.bit_rate = bit_rate
        self.ffmpeg_path = ffmpeg_path
        self.transport = transport
        self.ring = FrameRingBuffer(
            capacity=AC3_FRAME_SAMPLES * max_frames, channels=2, dtype=np.int16,
            prefill=AC3_FRAME_SAMPLES * prefill_frames,
        )
        self._in_q: "queue.Queue[bytes | None]" = queue.Queue(maxsize=32)
        self._partial = np.empty((0, 2), dtype=np.int16)
        self._warmup_until = 0.0
        self._underrun_base = 0
        self.drift = DriftCorrector(SAMPLE_RATE)
        self._reset_drift()
        self._cpu_meter = priority.CpuMeter()
        self._cpu = self._cpu_max = 0
        self._cpu_at = 0.0
        self._proc: subprocess.Popen | None = None
        self._sink: _PcmSink | _Iec61937Sink | None = None
        self._threads: list[threading.Thread] = []
        self._stderr_tail: deque[str] = deque(maxlen=20)
        self._stop = threading.Event()

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def ffmpeg_priority(self) -> str:
        handle = getattr(self._proc, "_handle", None)
        return priority.priority_name(int(handle)) if handle else "?"

    @property
    def latency_ms(self) -> float:
        sink_s = self._sink.latency_s if self._sink else 0.0
        # trama AC3 en llenado + retardo del codificador (~256 muestras) + anillo + HDMI
        return (AC3_FRAME_MS + 256 / SAMPLE_RATE * 1000
                + self.ring.available / SAMPLE_RATE * 1000 + sink_s * 1000)

    def new_history(self) -> RollingAudio:
        return RollingAudio(2, np.int16)  # ráfagas IEC 61937 tal como salen

    @property
    def ffmpeg_errors(self) -> str:
        return "\n".join(self._stderr_tail)

    # --- ciclo de vida -------------------------------------------------------
    def start(self) -> None:
        if self.is_running:
            return
        ffmpeg = find_ffmpeg(self.ffmpeg_path)
        self._stop.clear()
        self.ring.clear()
        self._drain_queue()
        self._partial = self._partial[:0]
        self.stats = OutputStats()
        self._warmup_until = float("inf")
        self._reset_drift()

        from chsr.engine.autodetect import resolve_output
        from chsr.engine.devices import DeviceNotFoundError

        try:
            self.device_name = resolve_output("hdmi", self.device)
        except DeviceNotFoundError as exc:
            raise OutputError(error_text(exc)) from exc
        sink_cls = _Iec61937Sink if self.transport == "iec61937" else _PcmSink
        self._sink = sink_cls(self.device_name, self._pull)
        self._sink.start()  # falla aquí (formato no soportado, en uso…) antes de lanzar ffmpeg

        flags = FFMPEG_FLAGS
        try:
            self._proc = subprocess.Popen(
                build_ffmpeg_command(ffmpeg, SAMPLE_RATE, self.bit_rate),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                bufsize=0, creationflags=flags,
            )
        except OSError as exc:
            self._sink.stop()
            self._sink = None
            raise OutputError(tr("No se pudo ejecutar ffmpeg: {error}", error=str(exc))) from exc
        self._threads = [
            threading.Thread(target=self._feeder, name="chsr-ffmpeg-in", daemon=True),
            threading.Thread(target=self._reader, name="chsr-ffmpeg-out", daemon=True),
            threading.Thread(target=self._stderr_reader, name="chsr-ffmpeg-err", daemon=True),
        ]
        for t in self._threads:
            t.start()
        self._warmup_until = time.monotonic() + WARMUP_S

    def stop(self) -> None:
        self._stop.set()
        if self._sink is not None:
            self._sink.stop()
            self._sink = None
        try:
            self._in_q.put_nowait(None)
        except queue.Full:
            pass
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except OSError:
                pass
            try:
                self._proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=1.0)
            self._proc = None
        for t in self._threads:
            t.join(timeout=1.0)
        self._threads = []

    # --- E/S -----------------------------------------------------------------
    def write(self, block: np.ndarray) -> None:
        if self._proc is None:
            return
        if block.shape[1] != NUM_CHANNELS:
            raise ValueError(f"Se esperaban {NUM_CHANNELS} canales")
        delta = self.drift.step(block.shape[0])
        if delta:
            block = stretch_block(block, delta)
            self.stats.drift_samples += delta
        try:
            self._in_q.put_nowait(np.ascontiguousarray(block, dtype="<f4").tobytes())
            self._fed_frames += block.shape[0]
        except queue.Full:
            self._count_drop(block.shape[0])
            diagnostics.log("descarte_entrada", muestras=block.shape[0], **self._snapshot())

    def _snapshot(self) -> dict:
        """Estado de la cadena en el momento de un evento."""
        return {
            "cola_ms": self.ring.available / SAMPLE_RATE * 1000,
            "en_ffmpeg": self._fed_frames - self._out_frames,
            "en_espera": self._in_q.qsize(),
            "correccion": self.drift.rate,
            "cpu": self._cpu,
        }

    def _sample_cpu(self) -> None:
        """Uso de CPU del último segundo, para relacionarlo con los cortes en el registro."""
        now = time.monotonic()
        if now - self._cpu_at < 1.0:
            return
        self._cpu_at = now
        value = self._cpu_meter.sample()
        if value is not None:
            self._cpu = value
            self._cpu_max = max(self._cpu_max, value)

    def _log_pull(self, frames: int) -> None:
        """Anota si el HDMI pidió tarde (el dispositivo se quedó sin datos nuevos),
        si faltó audio, y un resumen periódico."""
        now = time.perf_counter()
        last = self._last_pull[0]
        if time.monotonic() < self._warmup_until or not last:
            self._summary_at, self._logged_underruns = now + SUMMARY_S, self.stats.underruns
            return
        self.gaps.add(now, now - last, frames / SAMPLE_RATE)
        if now - last > 2 * frames / SAMPLE_RATE + 0.002:
            diagnostics.log("hdmi_atrasado", ms=(now - last) * 1000, periodo_ms=frames / SAMPLE_RATE * 1000)
        if self.stats.underruns > self._logged_underruns:
            self._logged_underruns = self.stats.underruns
            diagnostics.log("corte", total=self.stats.underruns, **self._snapshot())
        if now >= self._summary_at:
            self._summary_at = now + SUMMARY_S
            worst, late = self.gaps.report()
            diagnostics.log("resumen", peor_hdmi_ms=worst, tardios_15s=late, descartes=self.stats.dropped_frames, cortes=self.stats.underruns,
                            ajuste_reloj=self.stats.drift_samples, cpu_max=self._cpu_max,
                            **self._snapshot())
            self._cpu_max = 0

    def _pull(self, out: np.ndarray) -> int:
        """Llamado por el renderizador HDMI: entrega ráfagas o ceros (pausa)."""
        n = self.ring.read_into(out)
        if self.history is not None:
            self.history.write(out)
        if time.monotonic() < self._warmup_until:
            self._underrun_base = self.ring.underruns
        self.stats.underruns = self.ring.underruns - self._underrun_base
        self.stats.buffered_frames = self.ring.available
        self._sample_cpu()
        self._log_pull(len(out))
        self._last_pull = (time.perf_counter(), len(out))
        err = getattr(self._sink, "runtime_error", None)
        if err and not self.stats.last_error:
            self._record_error(err)
        return n

    def _drain_queue(self) -> None:
        while True:
            try:
                self._in_q.get_nowait()
            except queue.Empty:
                return

    def _feeder(self) -> None:
        proc = self._proc
        priority.raise_thread()   # Windows lo revierte al terminar el hilo
        try:
            proc.stdin.write(wav_stream_header())
        except OSError as exc:
            self._record_error(tr("ffmpeg no aceptó la cabecera: {error}", error=str(exc)))
            return
        while not self._stop.is_set():
            try:
                data = self._in_q.get(timeout=0.1)
            except queue.Empty:
                continue
            if data is None:
                break
            try:
                proc.stdin.write(data)
            except (BrokenPipeError, OSError, ValueError) as exc:
                self._record_error(tr("ffmpeg dejó de aceptar datos: {error}", error=str(exc)))
                break

    def _reader(self) -> None:
        proc = self._proc
        priority.raise_thread()
        assembler = SpdifByteAssembler()
        while not self._stop.is_set():
            try:
                data = proc.stdout.read(AC3_FRAME_SAMPLES * SPDIF_BYTES_PER_FRAME)
            except (OSError, ValueError):
                break
            if not data:
                if not self._stop.is_set():
                    self._record_error(tr("ffmpeg terminó inesperadamente: {error}",
                                          error=" ".join(self.ffmpeg_errors.split())[:300]))
                break
            self._push_spdif(assembler.feed(data))

    def _push_spdif(self, frames: np.ndarray) -> None:
        """Mete en el anillo solo ráfagas IEC 61937 completas. Si hay demasiado
        retraso acumulado se salta una ráfaga entera: cortar una a medias haría
        chasquear al decodificador."""
        self._partial = np.concatenate((self._partial, frames))
        while len(self._partial) >= AC3_FRAME_SAMPLES:
            burst = self._partial[:AC3_FRAME_SAMPLES]
            self._partial = self._partial[AC3_FRAME_SAMPLES:]
            self._out_frames += AC3_FRAME_SAMPLES
            if self.ring.available > MAX_BACKLOG_FRAMES:
                self._count_drop(AC3_FRAME_SAMPLES)
                diagnostics.log("descarte_rafaga", muestras=AC3_FRAME_SAMPLES, **self._snapshot())
                self.drift.level = None
            else:
                if self.ring.available == 0:
                    if self._out_frames > AC3_FRAME_SAMPLES and time.monotonic() >= self._warmup_until:
                        diagnostics.log("cola_vacia", **self._snapshot())
                    self.ring.write(np.zeros((CUSHION_FRAMES, 2), dtype=np.int16))
                    self.drift.level = None
                else:
                    self._observe_level()
                self.ring.write(burst)

    def _reset_drift(self) -> None:
        self.drift.reset()
        self._fed_frames = 0           # muestras entregadas a ffmpeg
        self._out_frames = 0           # muestras devueltas en ráfagas
        self._encoder_lag: int | None = None
        self._last_pull = (0.0, 0)     # (instante, muestras) de la última lectura del HDMI
        self._summary_at = 0.0
        self._logged_underruns = 0

    def _observe_level(self) -> None:
        """Nivel continuo de toda la cadena, medido justo antes de encolar una ráfaga.

        Se suman las muestras que aún están dentro de ffmpeg (por encima de su retardo
        fijo) y la parte sin reproducir del último bloque que pidió el HDMI; así la
        medida no salta por el tamaño de los bloques, solo cambia con la deriva."""
        pending = self._fed_frames - self._out_frames
        if self._encoder_lag is None or pending < self._encoder_lag:
            self._encoder_lag = pending
        when, size = self._last_pull
        unplayed = max(0.0, size - (time.perf_counter() - when) * SAMPLE_RATE)
        if time.monotonic() >= self._warmup_until:
            self.drift.observe(self.ring.available + unplayed + pending - self._encoder_lag,
                               CUSHION_FRAMES + size / 2)

    def _count_drop(self, frames: int) -> None:
        if time.monotonic() >= self._warmup_until:
            self.stats.dropped_frames += frames

    def _stderr_reader(self) -> None:
        for raw in iter(self._proc.stderr.readline, b""):
            self._stderr_tail.append(raw.decode("utf-8", "replace").rstrip())

    def _record_error(self, msg: str) -> None:
        self.stats.errors += 1
        self.stats.last_error = msg
        diagnostics.log("error", mensaje=repr(str(msg)))
