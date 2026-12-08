import numpy as np
import pytest

from chsr.config import CHANNELS, Channel
from chsr.engine import (
    AudioEngine,
    DspProcessor,
    FrameRingBuffer,
    LevelMeter,
    apply_matrix,
    build_gain_matrix,
    db_to_linear,
    linear_to_db,
    output_gains,
)
from chsr.engine.outputs import AudioOutputBackend, build_ffmpeg_command
from chsr.engine.outputs.hdmi_ac3 import SpdifByteAssembler
from chsr.models import MixerState, RoutingMatrix

SR = 48_000


def impulse(channel: Channel, n=8, value=1.0):
    b = np.zeros((n, 6), dtype=np.float32)
    b[:, channel.index] = value
    return b


def sine(freq=1000.0, amp=0.5, n=SR):
    t = np.arange(n) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


# --- dB ----------------------------------------------------------------------
@pytest.mark.parametrize("db,lin", [(0, 1.0), (-6.0206, 0.5), (6.0206, 2.0), (-20, 0.1), (-60, 0.001)])
def test_db_to_linear(db, lin):
    assert db_to_linear(db) == pytest.approx(lin, rel=1e-4)
    assert linear_to_db(lin) == pytest.approx(db, abs=1e-3)


def test_db_edge_cases():
    assert db_to_linear(float("-inf")) == 0.0
    assert linear_to_db(0.0) == -120.0
    assert linear_to_db(0.0, floor_db=-90) == -90.0
    np.testing.assert_allclose(linear_to_db(np.array([1.0, 0.1])), [0.0, -20.0], atol=1e-9)


# --- Matriz de ganancia efectiva --------------------------------------------
def test_neutral_state_is_identity():
    np.testing.assert_allclose(build_gain_matrix(MixerState(), RoutingMatrix()), np.eye(6))


def test_channel_gain_and_master():
    mixer = MixerState(master_db=-6.0206)
    mixer.set_gain("FC", 6.0206)
    g = output_gains(mixer)
    assert g[Channel.FC.index] == pytest.approx(1.0, rel=1e-4)
    assert g[Channel.FL.index] == pytest.approx(0.5, rel=1e-4)


def test_mute_and_solo():
    mixer = MixerState()
    mixer["LFE"].mute = True
    assert output_gains(mixer).tolist() == [1, 1, 1, 0, 1, 1]
    mixer["FC"].solo = True
    assert output_gains(mixer).tolist() == [0, 0, 1, 0, 0, 0]
    mixer["FC"].mute = True  # Mute gana sobre Solo
    assert output_gains(mixer).tolist() == [0] * 6


def test_gain_applies_after_routing():
    """El deslizador BL controla la bocina BL aunque su señal venga de FL."""
    mixer = MixerState()
    mixer.set_gain("BL", -6.0206)
    out = apply_matrix(impulse(Channel.FL), build_gain_matrix(mixer, RoutingMatrix.stereo_to_all()))
    assert out[0, Channel.FL.index] == pytest.approx(1.0)
    assert out[0, Channel.BL.index] == pytest.approx(0.5, rel=1e-4)
    assert out[0, Channel.BR.index] == 0.0


def test_stereo_to_all_math():
    block = np.zeros((4, 6), dtype=np.float32)
    block[:, Channel.FL.index] = 0.4
    block[:, Channel.FR.index] = 0.2
    out = apply_matrix(block, build_gain_matrix(MixerState(), RoutingMatrix.stereo_to_all()))
    np.testing.assert_allclose(out[0], [0.4, 0.2, 0.3, 0.3, 0.4, 0.2], rtol=1e-6)


def test_full_6x6_against_reference():
    rng = np.random.default_rng(1)
    m = RoutingMatrix()
    coefs = rng.uniform(0, 1, (6, 6)).round(3)
    for o, ch_o in enumerate(CHANNELS):
        for i, ch_i in enumerate(CHANNELS):
            m.set(ch_o, ch_i, coefs[o, i])
    mixer = MixerState()
    mixer.set_gain("FR", -3)
    block = rng.uniform(-0.1, 0.1, (256, 6)).astype(np.float32)
    out = apply_matrix(block, build_gain_matrix(mixer, m))
    gains = np.array([db_to_linear(mixer[c].gain_db) for c in CHANNELS])
    ref = np.array([[sum(coefs[o, i] * s[i] for i in range(6)) * gains[o] for o in range(6)] for s in block])
    np.testing.assert_allclose(out, ref, rtol=1e-4, atol=1e-6)


def test_bad_block_shape():
    with pytest.raises(ValueError):
        apply_matrix(np.zeros((10, 2), dtype=np.float32), np.eye(6))


# --- DspProcessor ------------------------------------------------------------
def test_processor_identity_passthrough():
    p = DspProcessor(smoothing=False)
    block = np.random.default_rng(0).uniform(-0.5, 0.5, (512, 6)).astype(np.float32)
    np.testing.assert_array_equal(p.process(block), block)
    assert p.process(block).dtype == np.float32


def test_processor_ramp_then_steady():
    p = DspProcessor(smoothing=True)
    mixer = MixerState()
    mixer["FL"].mute = True
    p.set_state(mixer, RoutingMatrix())
    first = p.process(impulse(Channel.FL, n=100))[:, 0]
    assert first[0] == pytest.approx(0.99) and first[-1] == pytest.approx(0.0)
    assert np.all(np.diff(first) <= 0)  # rampa descendente sin saltos
    assert np.all(p.process(impulse(Channel.FL, n=100))[:, 0] == 0.0)


def test_processor_without_smoothing_is_immediate():
    p = DspProcessor(smoothing=False)
    mixer = MixerState()
    mixer["FL"].mute = True
    p.set_state(mixer, RoutingMatrix())
    assert np.all(p.process(impulse(Channel.FL))[:, 0] == 0.0)


def test_processor_clips_and_counts():
    p = DspProcessor(smoothing=False)
    mixer = MixerState()
    mixer.set_gain("FL", 12)
    p.set_state(mixer, RoutingMatrix())
    out = p.process(impulse(Channel.FL, n=10, value=0.5))
    assert out.max() == 1.0 and p.stats.clipped_samples == 10
    assert p.output_meter.snapshot().clipped[0]


def test_processor_is_fast_enough():
    p = DspProcessor()
    p.set_state(MixerState(), RoutingMatrix.stereo_to_all())
    block = np.zeros((1024, 6), dtype=np.float32)
    for _ in range(50):
        p.process(block)
    assert p.stats.last_process_ms < 3.0


# --- Medidores ---------------------------------------------------------------
def test_meter_peak_and_rms_of_sine():
    meter = LevelMeter(SR, rms_tau_s=0.05)
    block = np.zeros((SR, 6), dtype=np.float32)
    block[:, 2] = sine(amp=0.5)
    meter.update(block)
    s = meter.snapshot()
    assert s.peak_db[2] == pytest.approx(-6.02, abs=0.05)
    assert s.rms_db[2] == pytest.approx(-9.03, abs=0.1)
    assert s.peak_db[0] == pytest.approx(-90.0)
    assert not s.clipped.any()


def test_meter_peak_falls_and_hold_expires():
    meter = LevelMeter(SR, peak_fall_db_s=20, hold_s=0.5)
    meter.update(impulse(Channel.FL, n=480, value=1.0))
    meter.update(np.zeros((SR, 6), dtype=np.float32))  # 1 s de silencio
    s = meter.snapshot()
    assert s.peak_db[0] == pytest.approx(-20.0, abs=0.5)
    assert s.hold_db[0] == pytest.approx(-90.0)
    assert s.clipped[0]
    meter.clear_clip()
    assert not meter.snapshot().clipped[0]


# --- Buffer circular ---------------------------------------------------------
def test_ring_fifo_and_wraparound():
    r = FrameRingBuffer(capacity=8, channels=2, dtype=np.int16)
    out = np.empty((5, 2), dtype=np.int16)
    for start in (0, 5, 10):
        r.write(np.arange(start * 2, start * 2 + 10, dtype=np.int16).reshape(5, 2))
        assert r.read_into(out) == 5
        assert out[0, 0] == start * 2
    assert r.underruns == 0


def test_ring_underrun_pads_zeros():
    r = FrameRingBuffer(capacity=8, channels=6)
    r.write(np.ones((3, 6), dtype=np.float32))
    out = np.full((5, 6), 9, dtype=np.float32)
    assert r.read_into(out) == 3
    assert np.all(out[3:] == 0) and r.underruns == 1


def test_ring_overflow_drops_oldest():
    r = FrameRingBuffer(capacity=4, channels=1)
    r.write(np.arange(6, dtype=np.float32).reshape(-1, 1))
    out = np.empty((4, 1), dtype=np.float32)
    r.read_into(out)
    assert out[:, 0].tolist() == [2, 3, 4, 5] and r.overflow_frames == 2


def test_ring_prefill():
    r = FrameRingBuffer(capacity=16, channels=1, prefill=4)
    out = np.empty((2, 1), dtype=np.float32)
    r.write(np.ones((2, 1), dtype=np.float32))
    assert r.read_into(out) == 0  # aún cebando
    r.write(np.ones((2, 1), dtype=np.float32))
    assert r.read_into(out) == 2


# --- Motor con backend falso ----------------------------------------------------
class FakeOutput(AudioOutputBackend):
    name = "falso"

    def __init__(self, fail=False):
        super().__init__()
        self.blocks, self.running, self.fail = [], False, fail

    def start(self):
        if self.fail:
            raise RuntimeError("no disponible")
        self.running = True

    def stop(self):
        self.running = False

    def write(self, block):
        self.blocks.append(block)

    @property
    def is_running(self):
        return self.running

    @property
    def latency_ms(self):
        return 0.0


class _Status:
    input_overflow = False


def test_engine_delivers_processed_blocks_and_switches():
    a, b = FakeOutput(), FakeOutput()
    engine = AudioEngine(a, processor=DspProcessor(smoothing=False))
    engine.processor.set_state(MixerState(), RoutingMatrix.stereo_to_all())
    engine._on_input(impulse(Channel.FL), 8, None, _Status())
    assert a.blocks[0][0].tolist() == pytest.approx([1, 0, 0.5, 0.5, 1, 0])

    engine.switch_output(b)  # motor detenido: solo cambia la referencia
    engine._on_input(impulse(Channel.FR), 8, None, _Status())
    assert len(a.blocks) == 1 and len(b.blocks) == 1


def test_engine_switch_failure_keeps_old_output():
    a = FakeOutput()
    engine = AudioEngine(a)
    engine._stream = object()  # simula motor en marcha
    a.running = True
    with pytest.raises(RuntimeError):
        engine.switch_output(FakeOutput(fail=True))
    assert engine.output is a and a.running
    engine._stream = None


# --- AC3 / ffmpeg (sin ejecutar ffmpeg) -------------------------------------
def test_ffmpeg_command():
    cmd = build_ffmpeg_command("ffmpeg")
    joined = " ".join(cmd)
    for part in ("-fflags nobuffer", "-flags low_delay", "-f wav", "-ar 48000",
                 "-max_size 12288", "-i pipe:0", "-c:a ac3", "-b:a 640k", "-f spdif pipe:1",
                 "-flush_packets 1"):
        assert part in joined
    assert cmd.index("-i") > cmd.index("-f")  # opciones de entrada antes de -i


def test_spdif_assembler_handles_partial_frames():
    asm = SpdifByteAssembler()
    data = np.arange(10, dtype="<i2").tobytes()  # 5 frames estéreo = 20 bytes
    a = asm.feed(data[:7])
    b = asm.feed(data[7:])
    frames = np.concatenate([a, b])
    assert frames.shape == (5, 2) and frames.ravel().tolist() == list(range(10))
