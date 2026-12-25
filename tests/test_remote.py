"""Control desde otros programas (tubería local), sin pantalla ni audio real."""

import os
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QEventLoop, QSettings, QTimer
from PyQt6.QtNetwork import QLocalSocket
from PyQt6.QtWidgets import QApplication

from chsr.presets import PresetManager
from chsr.ui.controller import EngineController
from chsr.ui.main_window import MainWindow
from chsr.ui.remote import RemoteControl


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def remote(app, tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    w = MainWindow(EngineController(), PresetManager(user_dir=tmp_path / "u"), settings)
    yield RemoteControl(w, f"CHSR-prueba-{uuid.uuid4().hex}")
    w._quitting = True
    w.close()


def rows(state: str) -> dict:
    result = {}
    for line in state.splitlines():
        key, *values = line.split("\t")
        if key == "ch":
            key, values = values[0], values[1:]
        result[key] = values
    return result


def test_state_matches_the_mixer(remote):
    state = rows(remote.state())
    assert state["preset"] == ["Cine 5.1"] and "Modo Noche sin Sub" in state["presets"]
    assert state["center"][:3] == ["2.0", "0", "1"]
    assert remote.state().endswith("end\n")


def test_gain_and_mute(remote):
    mixer = remote.window.ctrl.mixer
    remote.execute("gain fl -7.5")
    remote.execute("gain master -300")
    assert mixer["FL"].gain_db == -7.5 and mixer.master_db == -40.0
    remote.execute("mute sub")
    remote.execute("mute master")
    assert mixer["LFE"].mute and mixer.master_mute
    assert rows(remote.state())["sub"][1:3] == ["1", "0"]


def test_preset(remote):
    remote.execute("preset Modo Noche sin Sub")
    assert remote.window.current_preset == "Modo Noche sin Sub"


@pytest.mark.parametrize("line", ["", "gain", "gain fl", "gain fl nan", "gain fl x", "gain otro 1",
                                  "mute", "mute otro", "preset", "preset No existe", "\ufffd\x00"])
def test_bad_orders_change_nothing(remote, line):
    before = remote.state()
    remote.execute(line)
    assert remote.state() == before


def test_over_the_socket(remote):
    sock, loop, received = QLocalSocket(), QEventLoop(), bytearray()

    def read():
        received.extend(bytes(sock.readAll()))
        if received.count(b"end\n") == 2:
            loop.quit()

    sock.readyRead.connect(read)
    sock.connectToServer(remote.server.serverName())
    assert sock.waitForConnected(1000)
    sock.write(b"gain fr 3\nget\n")
    QTimer.singleShot(3000, loop.quit)
    loop.exec()
    assert received.count(b"end\n") == 2
    assert rows(received.decode())["fr"][0] == "3.0"
