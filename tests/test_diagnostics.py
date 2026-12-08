"""Registro de diagnóstico."""

import numpy as np

from chsr import diagnostics
from chsr.engine.outputs import HdmiAc3Output, hdmi_ac3


def read(tmp_path):
    diagnostics.flush()
    log = tmp_path / diagnostics.LOG_NAME
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_nothing_is_written_until_started(tmp_path):
    diagnostics.log("corte", total=1)
    diagnostics.start(tmp_path)
    try:
        assert read(tmp_path) == []
    finally:
        diagnostics.stop()


def test_events_are_written_and_floods_are_limited(tmp_path, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(diagnostics.time, "time", lambda: now[0])
    diagnostics.start(tmp_path)
    try:
        for _ in range(50):
            diagnostics.log("hdmi_atrasado", ms=12.345)
        now[0] += 1
        diagnostics.log("hdmi_atrasado", ms=9.0)
        lines = read(tmp_path)
    finally:
        diagnostics.stop()
    assert len(lines) == diagnostics.MAX_PER_SECOND + 1
    assert lines[0].endswith("ms=12.3")
    assert "omitidos_antes=45" in lines[-1]


def test_old_log_is_rotated(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "MAX_BYTES", 10)
    (tmp_path / diagnostics.LOG_NAME).write_text("x" * 20, encoding="utf-8")
    diagnostics.start(tmp_path)
    try:
        diagnostics.log("inicio")
        assert len(read(tmp_path)) == 1
    finally:
        diagnostics.stop()
    assert (tmp_path / "diagnostico.1.log").exists()


def test_dropped_burst_and_late_hdmi_are_logged(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(hdmi_ac3.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(hdmi_ac3.time, "perf_counter", lambda: clock[0])
    out = HdmiAc3Output()
    burst = np.ones((1536, 2), dtype=np.int16)
    diagnostics.start(tmp_path)
    try:
        out._push_spdif(np.concatenate([burst] * 4))  # la cola se desborda
        buf = np.empty((160, 2), dtype=np.int16)
        out._pull(buf)
        clock[0] += 0.020  # 20 ms para un periodo de 3.3 ms
        out._pull(buf)
        text = "\n".join(read(tmp_path))
    finally:
        diagnostics.stop()
    assert "descarte_rafaga" in text and "cola_ms=" in text
    assert "hdmi_atrasado" in text and "ms=20.0" in text
