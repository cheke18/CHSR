"""Datos junto al programa y traslado desde las versiones anteriores."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QSettings

from chsr import config, storage


def ini(path):
    return QSettings(str(path), QSettings.Format.IniFormat)


def old_install(tmp_path):
    source = tmp_path / "appdata"
    (source / "presets").mkdir(parents=True)
    (source / "presets" / "mio.json").write_text("{}", encoding="utf-8")
    (source / "logs" / "grabaciones").mkdir(parents=True)
    (source / "logs" / "diagnostico.log").write_text("antes\n", encoding="utf-8")
    (source / "logs" / "grabaciones" / "a.wav").write_bytes(b"RIFF")
    settings = ini(tmp_path / "registro.ini")
    settings.setValue("mode", "analog")
    settings.setValue("overlay", True)
    settings.setValue("hotkeys", '{"mute": "Ctrl+Alt+S"}')
    return source, settings


def test_migrate_copies_settings_and_files_and_keeps_the_originals(tmp_path):
    source, old = old_install(tmp_path)
    target = tmp_path / "programa" / "datos"
    assert storage.migrate(source, target, old)
    new = ini(target / storage.SETTINGS_NAME)
    assert new.value("mode") == "analog"
    assert new.value("overlay", False, type=bool) is True
    assert new.value("hotkeys", "", type=str) == '{"mute": "Ctrl+Alt+S"}'
    assert (target / "presets" / "mio.json").is_file()
    assert (target / "logs" / "diagnostico.log").read_text(encoding="utf-8") == "antes\n"
    assert (target / "logs" / "grabaciones" / "a.wav").is_file()
    assert (source / "presets" / "mio.json").is_file()


def test_migrate_runs_only_once(tmp_path):
    source, old = old_install(tmp_path)
    target = tmp_path / "datos"
    storage.migrate(source, target, old)
    (target / "presets" / "mio.json").unlink()      # el usuario borra un perfil
    assert not storage.migrate(source, target, old)
    assert not (target / "presets" / "mio.json").exists()


def test_migrate_never_overwrites(tmp_path):
    source, old = old_install(tmp_path)
    target = tmp_path / "datos"
    (target / "presets").mkdir(parents=True)
    (target / "presets" / "mio.json").write_text("nuevo", encoding="utf-8")
    ini(target / storage.SETTINGS_NAME).setValue("mode", "hdmi")
    storage.migrate(source, target, old)
    assert (target / "presets" / "mio.json").read_text(encoding="utf-8") == "nuevo"
    assert ini(target / storage.SETTINGS_NAME).value("mode") == "hdmi"


def test_data_goes_next_to_the_compiled_program(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "CHSR-AudioControl.exe"))
    assert config._data_dir() == tmp_path.resolve() / "datos"


def test_data_falls_back_when_the_program_folder_is_read_only(tmp_path, monkeypatch):
    blocker = tmp_path / "no-es-carpeta"
    blocker.write_text("", encoding="utf-8")         # impide crear «datos» dentro
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(blocker / "CHSR-AudioControl.exe"))
    assert config._data_dir() == config.LEGACY_DATA_DIR


def test_data_stays_in_appdata_when_running_from_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert config._data_dir() == config.LEGACY_DATA_DIR
