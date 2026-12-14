"""Detección automática de salidas y formatos 2.0 / 5.1."""

import numpy as np
import pytest

from chsr.engine.autodetect import pick_analog, pick_digital
from chsr.engine.devices import AudioDevice
from chsr.engine.dsp_math import downmix_stereo, expand_to_surround


def dev(name, channels):
    return AudioDevice(0, name, 0, channels, 48000.0)


TV = dev("Mi TV (NVIDIA High Definition Audio)", 8)
OPTICAL = dev("Digital Output (Sound Card)", 2)
SPEAKERS_51 = dev("Altavoces (Sound Card)", 6)
HEADSET = dev("Auriculares USB", 2)


def test_digital_prefers_hdmi_that_accepts_dolby():
    assert pick_digital([OPTICAL, TV, HEADSET], lambda n: n != HEADSET.name) == TV
    assert pick_digital([OPTICAL, TV], lambda n: n == OPTICAL.name) == OPTICAL
    assert pick_digital([HEADSET], lambda n: False) is None


def test_analog_avoids_digital_and_prefers_surround():
    assert pick_analog([TV, OPTICAL, HEADSET, SPEAKERS_51]) == SPEAKERS_51
    assert pick_analog([TV, HEADSET], HEADSET.name) == HEADSET
    assert pick_analog([TV, OPTICAL]) is None
    assert pick_analog([]) is None


def test_stereo_capture_goes_to_front_speakers():
    out = expand_to_surround(np.ones((4, 2), dtype=np.float32))
    assert out.shape == (4, 6) and out[:, :2].all() and not out[:, 2:].any()


def test_downmix_keeps_stereo_and_folds_surround_without_clipping():
    block = np.zeros((1, 6), dtype=np.float32)
    block[0] = [0.5, -0.5, 0, 0.9, 0, 0]
    assert downmix_stereo(block)[0] == pytest.approx([0.5, -0.5])
    block[0] = [0.2, 0.2, 0.2, 0, 0.2, 0]
    assert downmix_stereo(block)[0] == pytest.approx([0.2 + 0.7071 * 0.4, 0.2 + 0.7071 * 0.2], rel=1e-4)
    block[0] = [1, 1, 1, 1, 1, 1]
    assert downmix_stereo(block).max() == 1.0


def test_ffmpeg_never_opens_a_console(monkeypatch):
    import subprocess

    from chsr.engine.outputs import HdmiAc3Output, OutputError, hdmi_ac3

    seen = {}

    def fake_popen(cmd, **kwargs):
        seen.update(kwargs)
        raise OSError("sin ejecutar")

    class FakeSink:
        def __init__(self, *a): ...
        def start(self): ...
        def stop(self): ...

    monkeypatch.setattr(hdmi_ac3, "find_ffmpeg", lambda *a: "ffmpeg")
    monkeypatch.setattr(hdmi_ac3, "_Iec61937Sink", FakeSink)
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with pytest.raises(OutputError):
        HdmiAc3Output(device="cualquiera").start()
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert seen["creationflags"] & no_window == no_window


def test_device_selector_saves_choice_and_can_go_back_to_automatic(tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication

    from chsr.presets import PresetManager
    from chsr.ui import main_window
    from chsr.ui.controller import EngineController

    app = QApplication.instance() or QApplication([])  # noqa: F841
    monkeypatch.setattr(main_window, "physical_outputs", lambda: [TV, SPEAKERS_51])

    def build():
        settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
        return main_window.MainWindow(EngineController(), PresetManager(user_dir=tmp_path), settings)

    window = build()
    combo = window.top.device_combo
    assert [combo.itemData(i) for i in range(combo.count())] == ["", TV.name, SPEAKERS_51.name]
    combo.activated.emit(1)
    assert window.ctrl.hdmi_device == TV.name
    again = build()
    assert again.ctrl.hdmi_device == TV.name and again.top.device_combo.currentData() == TV.name
    again.top.device_combo.activated.emit(0)
    assert again.ctrl.hdmi_device == "" and build().top.device_combo.currentIndex() == 0
