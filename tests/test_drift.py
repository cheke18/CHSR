"""Corrección de deriva de reloj en la salida HDMI."""

import numpy as np
import pytest

from chsr.engine.drift import CROSSFADE_SAMPLES, DriftCorrector, stretch_block
from chsr.engine.outputs import HdmiAc3Output, hdmi_ac3


def sine(n=512, hz=1000.0):
    return np.repeat(np.sin(2 * np.pi * hz * np.arange(n) / 48000)[:, None], 6, axis=1).astype(np.float32)


@pytest.mark.parametrize("delta", [-1, 1])
def test_stretch_changes_one_sample_without_clicks(delta):
    x = sine()
    y = stretch_block(x, delta)
    assert y.shape == (512 + delta, 6) and y.dtype == np.float32
    assert np.array_equal(y[:200], x[:200]) and np.array_equal(y[-200:], x[-200:])
    # ningún salto mayor que el de la propia onda (un corte seco daría casi el doble)
    assert np.abs(np.diff(y[:, 0])).max() <= np.abs(np.diff(x[:, 0])).max() * 1.05


def test_stretch_ignores_zero_and_tiny_blocks():
    x = sine()
    assert stretch_block(x, 0) is x
    tiny = sine(CROSSFADE_SAMPLES)
    assert stretch_block(tiny, -1) is tiny


def test_corrector_direction_deadband_and_limit():
    c = DriftCorrector()
    c.observe(1400, 1344)
    assert c.rate == 0  # dentro del margen
    c.reset()
    c.observe(9000, 1344)
    assert c.rate == c.max_rate
    assert sum(c.step(512) for _ in range(94)) == pytest.approx(-48, abs=1)  # 1 s: quitar
    c.reset()
    c.observe(0, 1344)
    assert sum(c.step(512) for _ in range(94)) > 0  # añadir


class Clock:
    now = 100.0


def simulate(monkeypatch, ppm, seconds=900, pull=480, block=512, lag=256, correct=True):
    """Captura a 48000·(1+ppm) y HDMI a 48000 exactos, con ffmpeg simulado."""
    clock = Clock()
    monkeypatch.setattr(hdmi_ac3.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(hdmi_ac3.time, "perf_counter", lambda: clock.now)
    out = HdmiAc3Output()
    if not correct:
        out.drift.step = lambda frames: 0
    out._proc = object()  # basta para que write() acepte bloques
    out._warmup_until = clock.now + hdmi_ac3.WARMUP_S
    audio = np.zeros((block, 6), dtype=np.float32)
    buf = np.empty((pull, 2), dtype=np.int16)
    burst = np.ones((1536, 2), dtype=np.int16)
    t_in = t_out = 0.0
    in_ffmpeg = 0
    end = clock.now + seconds
    t_in, t_out = clock.now, clock.now + 0.003
    while clock.now < end:
        if t_in <= t_out:
            clock.now = t_in
            out.write(audio)
            in_ffmpeg += len(out._in_q.get_nowait()) // 24
            while in_ffmpeg >= 1536 + lag:
                in_ffmpeg -= 1536
                out._push_spdif(burst)
            t_in += block / (48000 * (1 + ppm * 1e-6))
        else:
            clock.now = t_out
            out._pull(buf)
            t_out += pull / 48000
    return out.stats


@pytest.mark.parametrize("ppm", [-200, -50, 0, 50, 200])
@pytest.mark.parametrize("pull", [160, 480])  # periodo típico de un HDMI
def test_no_drops_nor_underruns_despite_drift(monkeypatch, ppm, pull):
    stats = simulate(monkeypatch, ppm, pull=pull)
    assert (stats.underruns, stats.dropped_frames) == (0, 0)
    expected = -ppm * 1e-6 * 48000 * 900  # lo que se desvían los relojes en 15 min
    assert stats.drift_samples == pytest.approx(expected, abs=1600)


def test_without_correction_the_same_drift_drops_bursts(monkeypatch):
    assert simulate(monkeypatch, 200, correct=False).dropped_frames > 0
