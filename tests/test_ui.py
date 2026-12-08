"""Pruebas de la interfaz sin pantalla (QT_QPA_PLATFORM=offscreen) y sin audio real."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from chsr.config import CHANNELS, Channel
from chsr.engine.meters import LevelSnapshot
from chsr.presets import PresetManager
from chsr.ui.controller import EngineController
from chsr.ui.main_window import MainWindow
from chsr.ui.theme import apply_theme


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a)
    return a


@pytest.fixture
def window(app, tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    w = MainWindow(EngineController(), PresetManager(user_dir=tmp_path / "u"), settings)
    yield w
    w._quitting = True
    w.close()


def test_loads_default_preset(window):
    assert window.current_preset == "Cine 5.1"
    assert window.mixer_panel.strips[Channel.FC].readout.value() == 2.0
    assert [window.mixer_panel.strips[c].title.text() for c in CHANNELS] == ["L", "R", "C", "SUB", "RL", "RR"]


def test_slider_updates_dsp(window):
    strip = window.mixer_panel.strips[Channel.LFE]
    strip.slider.setValue(-12)  # -6 dB
    assert window.ctrl.mixer["LFE"].gain_db == -6.0
    assert strip.readout.value() == -6.0
    g = window.ctrl.processor.gain_matrix
    assert g[3, 3] == pytest.approx(10 ** (-6 / 20), rel=1e-4)


def test_mute_and_solo_buttons(window):
    window.mixer_panel.strips[Channel.FC].solo_btn.click()
    g = window.ctrl.processor.gain_matrix
    assert np.count_nonzero(np.diag(g)) == 1 and g[2, 2] > 0
    assert window.mixer_panel.strips[Channel.FL].property("audible") is False
    window.mixer_panel.strips[Channel.FC].mute_btn.click()
    assert not window.ctrl.processor.gain_matrix.any()


def test_master_fader(window):
    window.mixer_panel.master.readout.setValue(-20)
    assert window.ctrl.mixer.master_db == -20


def test_matrix_cell_and_templates(window):
    cell = window.grid.cells[(Channel.BL, Channel.FL)]
    cell.setValue(50)
    assert window.ctrl.matrix.get("BL", "FL") == 0.5
    assert window.ctrl.processor.gain_matrix[4, 0] == pytest.approx(0.5)
    assert cell.property("active") is True


def test_preset_switch_resets_widgets(window):
    window.apply_preset("Música All-Channel Stereo")
    assert window.grid.cells[(Channel.BL, Channel.FL)].value() == 100
    assert window.grid.cells[(Channel.BL, Channel.BL)].value() == 0
    window.apply_preset("Modo Noche sin Sub")
    assert window.mixer_panel.strips[Channel.LFE].mute_btn.isChecked()
    assert window.mixer_panel.master.readout.value() == -6.0


def test_save_preset(window, monkeypatch):
    monkeypatch.setattr(window, "_ask_name", lambda default: ("Mi Perfil", True))
    window.mixer_panel.strips[Channel.FR].readout.setValue(3)
    window.save_preset()
    assert "Mi Perfil" in window.presets.list()
    assert window.presets.get("Mi Perfil").mixer["FR"].gain_db == 3
    assert window.top.preset_combo.findText("Mi Perfil") >= 0
    assert "Mi Perfil" in [a.text() for a in window.tray_preset_group.actions()]


def test_meters_and_status(window):
    snap = LevelSnapshot(np.full(6, -6.0), np.full(6, -12.0), np.full(6, -3.0), np.zeros(6, bool))
    window.mixer_panel.update_levels(snap)
    window._on_status("error", "HDMI en uso")
    assert window.top.status_text.text() == "HDMI en uso"
    assert window.top.start_btn.text().endswith("Iniciar")
    window._on_status("running", "Activo")
    assert window.top.start_btn.text().endswith("Detener")


def test_close_hides_to_tray(window):
    window.show()
    window.close()
    assert not window.isVisible()  # oculta, no cierra (en offscreen la bandeja puede no existir)
