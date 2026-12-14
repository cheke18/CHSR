"""Prioridades de Windows y medidor de CPU."""

import subprocess
import sys
import threading

import pytest

from chsr.engine import priority
from chsr.engine.outputs import hdmi_ac3

windows = pytest.mark.skipif(sys.platform != "win32", reason="Solo Windows")


def python_child(code: str) -> str:
    """En un proceso aparte, para no cambiar la prioridad de las pruebas."""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            timeout=60, check=True)
    return result.stdout.strip()


@windows
def test_program_raises_its_own_priority():
    code = ("from chsr.engine import priority; priority.raise_process(); "
            "print(priority.priority_name())")
    assert python_child(code) == "alta"


@windows
def test_ffmpeg_is_launched_with_high_priority():
    try:
        ffmpeg = hdmi_ac3.find_ffmpeg()
    except hdmi_ac3.OutputError:
        pytest.skip("ffmpeg no instalado")
    process = subprocess.Popen([ffmpeg, "-loglevel", "quiet", "-f", "s16le", "-i", "pipe:0",
                                "-f", "null", "-"], stdin=subprocess.PIPE,
                               creationflags=hdmi_ac3.FFMPEG_FLAGS)
    try:
        assert priority.priority_name(int(process._handle)) == "alta"
    finally:
        process.kill()
        process.wait(timeout=10)


def test_portaudio_threads_are_registered_only_once(monkeypatch):
    calls = []
    monkeypatch.setattr(priority, "raise_thread", lambda: calls.append(1))

    def callback_thread():
        for _ in range(5):
            priority.boost_current_thread()

    thread = threading.Thread(target=callback_thread)
    thread.start()
    thread.join()
    assert len(calls) == 1


def test_cpu_meter_reports_the_share_of_busy_time(monkeypatch):
    # (reposo, núcleo + usuario) acumulados: en el intervalo, 25 de 100 en reposo
    samples = iter([(1000, 4000), (1025, 4100), (1025, 4100)])
    monkeypatch.setattr(priority.CpuMeter, "_times", staticmethod(lambda: next(samples)))
    meter = priority.CpuMeter()
    assert meter.sample() == 75
    assert meter.sample() is None          # sin tiempo transcurrido no hay dato


@windows
def test_cpu_meter_reads_windows():
    meter = priority.CpuMeter()
    sum(range(2_000_000))
    value = meter.sample()
    assert value is None or 0 <= value <= 100
