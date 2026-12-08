"""Grabación de diagnóstico."""

import subprocess
import wave

import numpy as np
import pytest

from chsr import recording
from chsr.engine.outputs import OutputError
from chsr.engine.outputs.hdmi_ac3 import build_ffmpeg_command, find_ffmpeg, wav_stream_header
from chsr.recording import GapTracker, RollingAudio


def test_ring_keeps_only_the_last_seconds():
    ring = RollingAudio(1, seconds=1, rate=100)
    for start in range(0, 700, 7):
        ring.write(np.arange(start, start + 7, dtype=np.float32)[:, None])
    assert ring.last()[:, 0].tolist() == list(range(600, 700))


def test_ring_before_it_fills():
    ring = RollingAudio(2, seconds=1, rate=100)
    ring.write(np.ones((3, 2), dtype=np.float32))
    assert ring.last().shape == (3, 2)


def test_gap_tracker_reports_worst_and_late_blocks():
    gaps = GapTracker(seconds=2)
    gaps.add(10.0, 0.050, 0.003)  # quedará fuera de la ventana
    gaps.add(11.0, 0.0033, 0.003)
    gaps.add(11.5, 0.0070, 0.003)
    gaps.add(12.0, 0.0031, 0.003)
    worst, late = gaps.report()
    assert worst == pytest.approx(7.0) and late == 1


def test_saved_output_is_decoded_back_to_surround(tmp_path):
    try:
        ffmpeg = find_ffmpeg()
    except OutputError:
        pytest.skip("sin ffmpeg")
    t = np.arange(48000) / 48000
    audio = np.repeat((0.5 * np.sin(2 * np.pi * 440 * t))[:, None], 6, axis=1).astype("<f4")
    bursts = subprocess.run(build_ffmpeg_command(ffmpeg), input=wav_stream_header() + audio.tobytes(),
                            capture_output=True, timeout=60).stdout
    sent = RollingAudio(2, np.int16)
    sent.write(np.frombuffer(bursts, dtype="<i2").reshape(-1, 2)[700:])  # empieza a mitad de ráfaga
    captured = RollingAudio(6)
    captured.write(audio)

    files = recording.save(tmp_path, captured, sent, stamp="prueba")

    assert [f.name for f in files] == ["prueba_entrada.wav", "prueba_salida.spdif", "prueba_salida.wav"]
    with wave.open(str(files[0])) as f:
        assert (f.getnchannels(), f.getnframes()) == (6, 48000)
    data = files[2].read_bytes()
    samples = np.frombuffer(data[data.index(b"data") + 8:], dtype="<i2").reshape(-1, 6)
    assert len(samples) > 40000 and np.abs(samples).max() > 10000


def test_old_recordings_are_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(recording, "KEEP", 2)
    ring = RollingAudio(2, seconds=1, rate=100)
    ring.write(np.zeros((10, 2), dtype=np.float32))
    for stamp in ("a1", "a2", "a3"):
        recording.save(tmp_path, ring, None, stamp=stamp)
    assert sorted(f.name for f in tmp_path.iterdir()) == ["a2_entrada.wav", "a3_entrada.wav"]
