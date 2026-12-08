"""Overlay y atajos globales."""

import ctypes
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtWidgets import QApplication

from chsr.config import Channel
from chsr.presets import PresetManager
from chsr.ui.controller import EngineController
from chsr.ui.hotkeys import WM_HOTKEY, GlobalHotkeys, Hotkey
from chsr.ui.main_window import MainWindow
from chsr.ui.overlay import Overlay


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    w = MainWindow(EngineController(), PresetManager(user_dir=tmp_path / "u"), settings)
    yield w
    w._quitting = True
    w.close()


def test_overlay_is_click_through_and_on_top(app):
    flags = Overlay().windowFlags()
    for flag in (Qt.WindowType.FramelessWindowHint, Qt.WindowType.WindowStaysOnTopHint,
                 Qt.WindowType.WindowTransparentForInput, Qt.WindowType.WindowDoesNotAcceptFocus):
        assert flags & flag


@pytest.mark.parametrize("action,delta", [("master+", 1), ("master-", -1)])
def test_hotkey_master(window, action, delta):
    before = window.ctrl.mixer.master_db
    window.on_hotkey(action)
    assert window.ctrl.mixer.master_db == before + delta
    assert window.mixer_panel.master.readout.value() == before + delta
    assert window.overlay.isVisible() and "Master" in window.overlay.message


def test_hotkey_sub_and_center_update_dsp(window):
    window.on_hotkey("sub-")
    window.on_hotkey("center+")
    assert window.ctrl.mixer["LFE"].gain_db == -1
    assert window.ctrl.mixer["FC"].gain_db == 3  # Cine 5.1 parte de +2
    assert window.ctrl.processor.gain_matrix[3, 3] == pytest.approx(10 ** (-1 / 20), rel=1e-4)


def test_hotkey_clamps_to_ui_range(window):
    window.ctrl.mixer.set_gain(Channel.LFE, 12)
    window.on_hotkey("sub+")
    assert window.ctrl.mixer["LFE"].gain_db == 12


def test_hotkey_pins_overlay(window):
    window.on_hotkey("overlay")
    assert window.overlay.pinned and window.tray_overlay.isChecked()
    window.overlay.grab()  # pintar no debe lanzar
    window.on_hotkey("overlay")
    assert not window.overlay.pinned


def test_preset_abbreviations(tmp_path):
    manager = PresetManager(user_dir=tmp_path)
    assert manager.get("Musica All-Stereo").name == "Música All-Channel Stereo"
    assert manager.get("modo noche").name == "Modo Noche sin Sub"
    with pytest.raises(KeyError):
        manager.get("no existe")


@pytest.mark.skipif(sys.platform != "win32", reason="Solo Windows")
def test_global_hotkey_dispatch(app):
    hk = GlobalHotkeys((Hotkey("master+", 0x86, "Ctrl+Alt+F23"),))
    got = []
    hk.triggered.connect(got.append)
    hk.start()
    try:
        if not hk.registered:
            pytest.skip("combinación de prueba ocupada")
        ctypes.windll.user32.PostThreadMessageW(hk._thread_id, WM_HOTKEY, 1, 0)
        deadline = time.time() + 2
        while not got and time.time() < deadline:
            app.processEvents()
        assert got == ["master+"]
    finally:
        hk.stop()
    assert not hk.registered


# --- canales dinámicos y modo edición ---------------------------------------------
from PyQt6.QtCore import QEvent, QPoint, QPointF
from PyQt6.QtGui import QMouseEvent, QWheelEvent

from chsr.config import CHANNELS
from chsr.models import RoutingMatrix
from chsr.ui.overlay import BAR_TOP, MAX_SCALE, active_channels, base_width


def test_active_channels():
    assert active_channels(RoutingMatrix(), 2) == (Channel.FL, Channel.FR)
    assert active_channels(RoutingMatrix(), 6) == CHANNELS
    assert active_channels(RoutingMatrix(), 8) == CHANNELS  # el motor es 5.1
    assert active_channels(RoutingMatrix.stereo_to_all(), 2) == CHANNELS
    assert active_channels(RoutingMatrix.all_to("FC"), 6) == (Channel.FC,)


def test_width_follows_channel_count(app):
    o = Overlay()
    six = o.width()
    o.set_data(o.mixer, None, (Channel.FL, Channel.FR))
    assert o.width() == base_width(2) < six


def _mouse(widget, kind, x, y):
    button = Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, QPointF(x, y), QPointF(widget.x() + x, widget.y() + y), button, button,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def _column(window, channel):
    o = window.overlay
    index = o.channels.index(channel)
    return (12 + (index + 0.5) * (base_width(len(o.channels)) - 24) / len(o.channels)) * o.scale


@pytest.fixture
def editing(window, monkeypatch):
    import chsr.ui.main_window as mw

    monkeypatch.setattr(mw, "mix_channel_count", lambda name: 6)
    window.on_hotkey("edit")
    assert window.overlay.interactive and window.tray_edit.isChecked()
    assert not window.overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
    return window


def test_click_mutes_and_drag_changes_gain(editing):
    o, y = editing.overlay, (BAR_TOP + 60) * editing.overlay.scale
    x = _column(editing, Channel.BL)
    _mouse(o, QEvent.Type.MouseButtonPress, x, y)
    _mouse(o, QEvent.Type.MouseButtonRelease, x, y)
    assert editing.ctrl.mixer["BL"].mute
    x = _column(editing, Channel.FL)
    _mouse(o, QEvent.Type.MouseButtonPress, x, y)
    _mouse(o, QEvent.Type.MouseMove, x, y + 18)  # 18 px hacia abajo = -6 dB
    _mouse(o, QEvent.Type.MouseButtonRelease, x, y + 18)
    assert editing.ctrl.mixer["FL"].gain_db == -6 and not editing.ctrl.mixer["FL"].mute
    assert editing.mixer_panel.strips[Channel.FL].readout.value() == -6


def test_wheel_on_bar_and_header(editing):
    o = editing.overlay
    def wheel(x, y):
        QApplication.sendEvent(o, QWheelEvent(
            QPointF(x, y), QPointF(x, y), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    wheel(_column(editing, Channel.LFE), (BAR_TOP + 20) * o.scale)
    wheel(40, 15)
    assert editing.ctrl.mixer["LFE"].gain_db == 1
    assert editing.ctrl.mixer.master_db == 1


def test_scale_and_position_are_saved(editing):
    o = editing.overlay
    o.resize_to_scale(99)
    assert o.scale == MAX_SCALE
    o.resize_to_scale(1.5)
    o.move(0, 0)
    editing.on_hotkey("edit")  # salir guarda
    assert o.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert editing.settings.value("overlay_scale", type=float) == 1.5
    assert editing.settings.value("overlay_x", type=float) == 0.0
    assert not o.isVisible()  # no estaba fijado


def test_osd_stays_ghost(window):
    window.on_hotkey("master-")
    assert window.overlay.isVisible() and not window.overlay.interactive
    assert window.overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert window.overlay._hold.isActive() and window.overlay._hold.interval() == 2500
