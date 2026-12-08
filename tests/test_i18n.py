"""Traducciones ES/EN, ayuda y atajos por bocina."""

import ast
import os
import string
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

from chsr import i18n
from chsr.config import CHANNEL_LABELS, CHANNEL_SHORT, DEFAULT_PRESETS_DIR
from chsr.models.preset import Preset
from chsr.presets import PresetManager
from chsr.ui.controller import MODE_NAMES, EngineController
from chsr.ui.hotkeys import _WORD_KEYS, ACTIONS, TARGETS
from chsr.ui.main_window import MainWindow
from chsr.ui.widgets.top_bar import OUTPUT_MODES

ROOT = Path(__file__).resolve().parents[1]


def tr_keys():
    for path in (ROOT / "chsr").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args
                    and isinstance(node.args[0], ast.Constant)):
                yield node.args[0].value


def test_every_text_has_an_english_translation():
    keys = set(tr_keys()) | set(CHANNEL_LABELS.values()) | set(MODE_NAMES.values())
    keys |= {label for _, label in OUTPUT_MODES} | set(_WORD_KEYS.values())
    assert not sorted(keys - set(i18n.EN))
    factory = {Preset.load(p).name for p in DEFAULT_PRESETS_DIR.glob("*.json")}
    assert factory == set(i18n.PRESET_NAMES_EN)


def test_translations_keep_the_same_placeholders():
    def fields(text):
        return {f for _, f, _, _ in string.Formatter().parse(text) if f}

    for es, en in i18n.EN.items():
        assert fields(es) == fields(en), es


def test_retranslate_nested_messages():
    msg = i18n.tr("Iniciando {mode}…", mode=i18n.tr("Detenido"))
    assert msg == "Iniciando Detenido…"
    i18n.set_language("en")
    assert i18n.retranslate(msg) == "Starting Stopped…"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make_window(tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    return MainWindow(EngineController(), PresetManager(user_dir=tmp_path / "u"), settings)


def visible_texts(window):
    texts = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    texts += [w.text() for kind in (QLabel, QPushButton) for w in window.findChildren(kind)]
    texts += [w.toolTip() for kind in (QLabel, QPushButton) for w in window.findChildren(kind)]
    texts += [a.text() for a in window.tray.contextMenu().actions()]
    texts += [window.top.preset_combo.itemText(i) for i in range(window.top.preset_combo.count())]
    texts += [window.top.mode_combo.itemText(i) for i in range(window.top.mode_combo.count())]
    return "\n".join(texts)


def test_switching_language_updates_everything_and_is_saved(app, tmp_path):
    window = make_window(tmp_path)
    window._on_status("stopped", i18n.tr("Detenido"))
    window.show_help()
    window.top.language_btn.click()
    text = visible_texts(window)
    for word in ("Mixer", "Shortcuts", "Master volume", "Start", "Save", "Help", "Cinema 5.1",
                 "Night Mode", "Quit", "Volume up L · Front Left", "Stopped", "Clear all"):
        assert word in text, word
    for word in ("Mezclador", "Atajos", "Volumen", "Iniciar", "Guardar", "Detenido", "Salir", "Bocina"):
        assert word not in text, word
    assert window.help_dialog.windowTitle() == "Keyboard shortcuts"
    assert window.current_preset == "Cine 5.1"   # el nombre interno no cambia
    again = make_window(tmp_path)
    assert i18n.language() == "en" and again.tabs.tabText(0).endswith("Mixer")
    again.change_language("es")
    assert again.tabs.tabText(0).endswith("Mezclador")


def test_save_over_factory_preset_in_english(app, tmp_path, monkeypatch):
    window = make_window(tmp_path)
    window.change_language("en")
    monkeypatch.setattr(window, "_ask_name", lambda default: (default, True))
    monkeypatch.setattr(window, "_alert", lambda *a, **k: True)
    window.save_preset()
    assert list(window.presets.list()).count("Cine 5.1") == 1
    assert "Cinema 5.1" not in window.presets.list()


@pytest.mark.parametrize("target", list(TARGETS))
def test_each_speaker_hotkey_changes_volume_and_mute(app, tmp_path, target):
    window = make_window(tmp_path)
    channel = TARGETS[target]
    mixer = window.ctrl.mixer
    gain = lambda: mixer.master_db if channel is None else mixer[channel].gain_db
    muted = lambda: mixer.master_mute if channel is None else mixer[channel].mute
    name = "Master" if channel is None else CHANNEL_SHORT[channel]
    start = gain()
    window.on_hotkey(target + "+")
    assert gain() == start + 1 and name in window.overlay.message
    window.on_hotkey(target + "-")
    window.on_hotkey(target + "-")
    assert gain() == start - 1
    window.on_hotkey(target + "_mute")
    assert muted() and window.overlay.highlight == channel and "silenciado" in window.overlay.message
    gains = window.ctrl.processor.gain_matrix
    assert not (gains.any() if channel is None else gains[channel.index].any())
    window.overlay.grab()
    window.on_hotkey(target + "_mute")
    assert not muted()


def test_help_lists_every_action(app, tmp_path):
    window = make_window(tmp_path)
    window.show_help()
    assert set(window.help_dialog.cells) == set(ACTIONS)
    assert window.help_dialog.cells["sub-"].text() == "Ctrl+Alt+Shift+4\nCtrl+Alt+←"
    window.hotkey_panel.assign("sub-", 1, None)
    assert window.help_dialog.cells["sub-"].text() == "Ctrl+Alt+Shift+4"


def test_master_mute_is_saved_in_presets():
    from chsr.models.channel import MixerState

    m = MixerState(master_mute=True)
    assert MixerState.from_dict(m.to_dict()).master_mute
    assert not MixerState.from_dict({}).master_mute
