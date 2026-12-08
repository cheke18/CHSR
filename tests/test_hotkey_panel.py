"""Configuración y mapeo de atajos."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QEvent, QSettings, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from chsr.presets import PresetManager
from chsr.ui.controller import EngineController
from chsr.ui.hotkeys import (CTRL_ALT, TARGETS, MOD_CONTROL, MOD_SHIFT, bindings_from_json,
                             bindings_to_json, combo_label, default_bindings, is_valid_combo)
from chsr.ui.main_window import MainWindow


class FakeHotkeys:
    def __init__(self):
        self.failed, self.skipped, self.current, self.running = [], [], (), False
        self.triggered = type("S", (), {"connect": lambda *a: None})()

    def set_hotkeys(self, hotkeys):
        self.current, self.running = hotkeys, True

    def stop(self):
        self.running = False


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make_window(tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    w = MainWindow(EngineController(), PresetManager(user_dir=tmp_path / "u"), settings)
    fake = FakeHotkeys()
    w.attach_hotkeys(fake)
    return w, fake


def press(button, key, vk, mods):
    QApplication.sendEvent(button, QKeyEvent(QEvent.Type.KeyPress, key, mods, 0, vk, 0))


CTRL_SHIFT = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier


def test_combo_rules_and_labels():
    assert combo_label((CTRL_ALT, ord("O"))) == "Ctrl+Alt+O"
    assert combo_label((0, 0x7C)) == "F13"
    assert is_valid_combo((0, 0x7C))
    assert not is_valid_combo((0, ord("A")))
    assert not is_valid_combo((MOD_SHIFT, ord("A")))
    assert not is_valid_combo((MOD_CONTROL, 0x11))


def test_json_roundtrip_and_damaged_data():
    b = default_bindings()
    b["overlay"] = [(MOD_CONTROL, 0x70), None]
    assert bindings_from_json(bindings_to_json(b)) == b
    assert bindings_from_json("basura{") == default_bindings()
    assert bindings_from_json("") == default_bindings()


def test_default_hotkeys_cover_every_speaker_without_repeats():
    b = default_bindings()
    for target in TARGETS:
        for kind in ("+", "-", "_mute"):
            assert b[target + kind][0] is not None
    combos = [c for slots in b.values() for c in slots if c]
    assert len(combos) == len(set(combos))
    assert [combo_label(b[a][0]) for a in ("fl+", "fl-", "fl_mute", "br+", "master+", "master_mute")] == [
        "Ctrl+Alt+1", "Ctrl+Alt+Shift+1", "Ctrl+Alt+F1", "Ctrl+Alt+6", "Ctrl+Alt+0", "Ctrl+Alt+F7"]


def test_saved_binding_wins_over_a_new_default():
    saved = bindings_to_json({"overlay": [(CTRL_ALT, ord("1")), None]})
    b = bindings_from_json(saved)
    assert b["overlay"][0] == (CTRL_ALT, ord("1")) and b["fl+"][0] is None


def test_capture_assigns_saves_and_reregisters(app, tmp_path):
    w, fake = make_window(tmp_path)
    button = w.hotkey_panel.buttons[("overlay", 0)]
    button.start_capture()
    assert not fake.running  # atajos en pausa mientras se captura
    press(button, Qt.Key.Key_K, ord("K"), CTRL_SHIFT)
    assert fake.running and button.text() == "Ctrl+Shift+K"
    assert any(h.action == "overlay" and h.vk == ord("K") for h in fake.current)
    assert "Ctrl+Shift+K" in w.tray_overlay.text()
    w2, _ = make_window(tmp_path)
    assert w2.hotkey_panel.bindings["overlay"][0] == (MOD_CONTROL | MOD_SHIFT, ord("K"))


def test_duplicate_moves_escape_cancels_delete_clears(app, tmp_path):
    w, fake = make_window(tmp_path)
    panel = w.hotkey_panel
    panel.assign("sub+", 0, (CTRL_ALT, ord("O")))
    assert panel.bindings["overlay"][0] is None and "se quitó" in panel.message.text()
    button = panel.buttons[("sub+", 0)]
    button.start_capture()
    press(button, Qt.Key.Key_Escape, 0x1B, Qt.KeyboardModifier.NoModifier)
    assert panel.bindings["sub+"][0] == (CTRL_ALT, ord("O")) and fake.running
    button.start_capture()
    press(button, Qt.Key.Key_A, ord("A"), Qt.KeyboardModifier.NoModifier)
    assert button.capturing  # tecla sola: rechazada
    press(button, Qt.Key.Key_Delete, 0x2E, Qt.KeyboardModifier.NoModifier)
    assert panel.bindings["sub+"][0] is None and button.text() == "—"
    panel.reset_defaults()
    assert panel.bindings == default_bindings()


def test_problems_are_shown_per_row(app, tmp_path):
    w, _ = make_window(tmp_path)
    w.hotkey_panel.show_problems(["Ctrl+Alt+O"], ["Ctrl+Alt+E"])
    assert "otra app" in w.hotkey_panel.status["overlay"].text()
    assert "símbolo" in w.hotkey_panel.status["edit"].text()
