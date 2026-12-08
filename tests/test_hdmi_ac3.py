import ctypes
import sys

import numpy as np
import pytest

from chsr.engine.outputs import HdmiAc3Output, OutputError
from chsr.engine.outputs.wasapi_iec61937 import (
    WAVEFORMATEX,
    WAVEFORMATEXTENSIBLE,
    iec61937_ac3_format,
)


def test_waveformat_layout_matches_windows_headers():
    assert ctypes.sizeof(WAVEFORMATEX) == 18
    assert ctypes.sizeof(WAVEFORMATEXTENSIBLE) == 40


def test_iec61937_format_fields():
    wf = iec61937_ac3_format()
    f = wf.Format
    assert (f.wFormatTag, f.nChannels, f.nSamplesPerSec, f.wBitsPerSample) == (0xFFFE, 2, 48000, 16)
    assert (f.nBlockAlign, f.nAvgBytesPerSec, f.cbSize) == (4, 192000, 22)
    assert wf.dwChannelMask == 0x3
    raw = bytes(wf)[24:40]
    # KSDATAFORMAT_SUBTYPE_IEC61937_DOLBY_DIGITAL {00000092-0000-0010-8000-00aa00389b71}
    assert raw == bytes.fromhex("9200000000001000800000aa00389b71")


def test_invalid_transport():
    with pytest.raises(ValueError):
        HdmiAc3Output(transport="optico")


def test_missing_ffmpeg_gives_clear_error(tmp_path):
    out = HdmiAc3Output(ffmpeg_path=tmp_path / "no_existe.exe")
    if __import__("shutil").which("ffmpeg"):
        pytest.skip("ffmpeg instalado en el PATH")
    with pytest.raises(OutputError, match="winget install Gyan.FFmpeg"):
        out.start()


def test_pull_reads_ring_and_pads_with_silence():
    out = HdmiAc3Output(prefill_frames=0)
    out.ring.write(np.full((100, 2), 7, dtype=np.int16))
    buf = np.empty((160, 2), dtype=np.int16)
    assert out._pull(buf) == 100
    assert np.all(buf[:100] == 7) and np.all(buf[100:] == 0)
    assert out.stats.underruns == 1


def test_write_ignored_when_stopped():
    HdmiAc3Output().write(np.zeros((512, 6), dtype=np.float32))  # no debe lanzar


@pytest.mark.skipif(sys.platform != "win32", reason="Solo Windows")
def test_com_enumeration_works():
    pytest.importorskip("comtypes")
    import comtypes

    from chsr.engine.outputs.wasapi_iec61937 import list_render_devices

    comtypes.CoInitialize()
    try:
        names = [n for n, _ in list_render_devices()]
    finally:
        comtypes.CoUninitialize()
    assert all(isinstance(n, str) and n for n in names)


def test_only_whole_bursts_and_bounded_latency():
    out = HdmiAc3Output(prefill_frames=0)
    out._push_spdif(np.ones((1000, 2), dtype=np.int16))
    assert out.ring.available == 0  # ráfaga incompleta: aún no entra
    out._push_spdif(np.ones((536, 2), dtype=np.int16))
    assert out.ring.available == 1344 + 1536  # colchón + ráfaga
    for _ in range(10):  # el HDMI no consume: no debe crecer sin límite ni partir ráfagas
        out._push_spdif(np.ones((1536, 2), dtype=np.int16))
    assert out.ring.available == 1344 + 2 * 1536 and out.ring.overflow_frames == 0
    assert out.stats.dropped_frames == 9 * 1536


def test_ffmpeg_accepts_wav_stream_and_emits_every_burst():
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg no instalado")
    from chsr.engine.outputs.hdmi_ac3 import build_ffmpeg_command, wav_stream_header

    audio = np.zeros((1536 * 10, 6), dtype="<f4").tobytes()
    run = subprocess.run(build_ffmpeg_command(shutil.which("ffmpeg")),
                         input=wav_stream_header() + audio, capture_output=True, timeout=30)
    assert run.returncode == 0, run.stderr
    assert len(run.stdout) == 10 * 6144 and run.stdout[:4] == bytes.fromhex("72f81f4e")


def test_startup_is_not_counted(monkeypatch):
    from chsr.engine.outputs import hdmi_ac3

    now = [100.0]
    monkeypatch.setattr(hdmi_ac3.time, "monotonic", lambda: now[0])
    out = HdmiAc3Output()
    out._warmup_until = now[0] + hdmi_ac3.WARMUP_S
    buf = np.empty((160, 2), dtype=np.int16)
    out._pull(buf)  # anillo vacío durante el arranque
    for _ in range(5):
        out._push_spdif(np.ones((1536, 2), dtype=np.int16))
    assert (out.stats.underruns, out.stats.dropped_frames) == (0, 0)

    now[0] += 1.0
    out._push_spdif(np.ones((1536, 2), dtype=np.int16))
    out.ring.clear()
    out._pull(buf)
    assert (out.stats.underruns, out.stats.dropped_frames) == (1, 1536)
