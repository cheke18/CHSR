"""Versión, título e inicio con Windows."""

import os
import sys
import tomllib
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from chsr import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_consistent():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    info = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    assert __version__ == project["version"] == "1.1.0"
    assert f"'ProductVersion', '{__version__}'" in info and f"'FileVersion', '{__version__}.0'" in info


def test_window_title_shows_version(tmp_path):
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication

    from chsr.presets import PresetManager
    from chsr.ui.controller import EngineController
    from chsr.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])  # noqa: F841
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    window = MainWindow(EngineController(), PresetManager(user_dir=tmp_path), settings)
    assert window.windowTitle() == "CHSR - Audio Control v1.1.0"


@pytest.mark.skipif(sys.platform != "win32", reason="Solo Windows")
def test_start_with_windows_writes_and_removes_the_entry(monkeypatch):
    import winreg

    from chsr.ui import autostart

    test_key = r"Software\CHSR-pruebas\Run"
    monkeypatch.setattr(autostart, "RUN_KEY", test_key)  # nunca la clave real
    try:
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", r"C:\Apps\CHSR-AudioControl.exe")
        autostart.set_enabled(True)
        assert autostart.is_enabled()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, test_key) as key:
            value = winreg.QueryValueEx(key, autostart.VALUE_NAME)[0]
        assert value == '"C:\\Apps\\CHSR-AudioControl.exe" --minimized --autostart'
        autostart.set_enabled(False)
        autostart.set_enabled(False)
        assert not autostart.is_enabled()
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_key)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\CHSR-pruebas")


def test_installer_matches_the_program():
    from chsr.ui import autostart

    script = (ROOT / "installer" / "CHSR-AudioControl.iss").read_text(encoding="utf-8-sig")
    assert f'#define AppVersion "{__version__}"' in script
    assert f'#define AppName "{autostart.VALUE_NAME}"' in script
    assert f'#define RunArguments "{autostart.ARGUMENTS}"' in script
    assert f'#define RunKey "{autostart.RUN_KEY}"' in script
