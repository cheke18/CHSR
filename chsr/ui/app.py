"""Arranque de la interfaz gráfica (una sola instancia)."""

from __future__ import annotations

import sys

from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication

from chsr import __version__, diagnostics
from chsr.ui.controller import MODE_NAMES, EngineController
from chsr.ui.hotkeys import GlobalHotkeys
from chsr.ui.main_window import MainWindow
from chsr.ui.remote import RemoteControl
from chsr.ui.theme import apply_theme

INSTANCE_KEY = "CHSR-single-instance"


def _activate_existing() -> bool:
    """Si ya hay una copia abierta, le pide que se muestre y devuelve True."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def run_gui(controller: EngineController | None = None, start_hidden: bool = False,
            autostart: bool = False, preset: str | None = None, mode: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("CHSR")
    app.setOrganizationName("CHSR")

    if _activate_existing():
        print("CHSR ya está abierto: se mostró la ventana existente.")
        return 0

    app.setQuitOnLastWindowClosed(False)  # la bandeja mantiene viva la app
    apply_theme(app)
    diagnostics.start()
    diagnostics.log("programa_abierto", version=__version__)
    app.aboutToQuit.connect(diagnostics.stop)

    window = MainWindow(controller or EngineController())
    if mode in MODE_NAMES:
        window.top.set_mode(mode)
        window._on_mode(mode)
    if preset:
        window.apply_preset(preset)

    QLocalServer.removeServer(INSTANCE_KEY)  # limpia restos de un cierre forzoso
    server = QLocalServer(app)
    server.listen(INSTANCE_KEY)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), window.show_normal()))

    window.remote = RemoteControl(window)  # control desde otros programas (CHPLAYER)

    hotkeys = GlobalHotkeys()
    window.attach_hotkeys(hotkeys)  # registra los atajos guardados
    app.aboutToQuit.connect(hotkeys.stop)
    if window.settings.value("overlay", False, type=bool):
        window.set_overlay_pinned(True)

    if not start_hidden:
        window.show()
    if autostart:
        window.ctrl.start()
    return app.exec()
