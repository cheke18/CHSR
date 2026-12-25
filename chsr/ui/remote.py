"""Control desde otros programas de este equipo (p. ej. el reproductor CHPLAYER).

Servidor local «CHSR-control» (tubería con nombre de Windows), solo para el usuario actual.
Cada línea UTF-8 es una orden:

    get                      nada más; pide el estado
    gain <bocina> <dB>       volumen de una bocina (o de «master»)
    mute <bocina>            silencia o devuelve el sonido
    preset <nombre>          carga un perfil de la lista
    show                     muestra la ventana

A cada línea se contesta con el estado completo, separado por tabuladores y acabado en «end».
Las órdenes desconocidas o mal escritas no cambian nada.
"""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from chsr.config import METER_FLOOR_DB
from chsr.i18n import preset_label
from chsr.ui.hotkeys import TARGETS
from chsr.ui.overlay import active_channels

if TYPE_CHECKING:
    from chsr.ui.main_window import MainWindow

SERVER_NAME = "CHSR-control"
PROTOCOL = 1
SOURCE_CHECK_S = 2.0        # cada cuánto se mira el formato de Windows
MAX_PENDING = 64 * 1024     # si el otro programa deja de leer, no se acumula más


def _clean(text: str) -> str:
    return " ".join(text.split())


class RemoteControl(QObject):
    def __init__(self, window: "MainWindow", name: str = SERVER_NAME) -> None:
        super().__init__(window)
        self.window = window
        self._checked = -SOURCE_CHECK_S
        QLocalServer.removeServer(name)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._accept)
        self.server.listen(name)

    def _accept(self) -> None:
        while (sock := self.server.nextPendingConnection()) is not None:
            sock.setReadBufferSize(4096)
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(sock.deleteLater)

    def _read(self, sock: QLocalSocket) -> None:
        while sock.canReadLine():
            self.execute(bytes(sock.readLine()).decode("utf-8", "replace").strip())
            if sock.bytesToWrite() < MAX_PENDING:
                sock.write(self.state().encode("utf-8"))
        if sock.bytesAvailable() >= 4096:   # una línea que no acaba nunca
            sock.abort()

    # --- órdenes ----------------------------------------------------------------
    def execute(self, line: str) -> None:
        order, _, rest = line.partition(" ")
        if order == "gain":
            target, _, value = rest.partition(" ")
            try:
                db = float(value)
            except ValueError:
                return
            if target in TARGETS and math.isfinite(db):
                self._set_gain(target, db)
        elif order == "mute" and rest in TARGETS:
            self._toggle_mute(rest)
        elif order == "preset" and rest in self._presets():
            self.window.apply_preset(self._presets()[rest])
        elif order == "show":
            self.window.show_normal()

    def _set_gain(self, target: str, db: float) -> None:
        channel = TARGETS[target]
        if channel is None:
            self.window.nudge_master(db - self.window.ctrl.mixer.master_db)
        else:
            self.window.set_channel_gain(channel, db)

    def _toggle_mute(self, target: str) -> None:
        channel = TARGETS[target]
        if channel is None:
            self.window.toggle_master_mute()
        else:
            self.window.toggle_channel_mute(channel)

    def _presets(self) -> dict[str, str]:
        """Nombre visible → nombre interno, los mismos del menú de la bandeja."""
        names = (act.data() for act in self.window.tray_preset_group.actions())
        return {_clean(preset_label(n)): n for n in names}

    # --- estado -------------------------------------------------------------------
    def state(self) -> str:
        w = self.window
        now = time.monotonic()
        if now - self._checked >= SOURCE_CHECK_S:
            self._checked = now
            w.refresh_source_channels()
        mixer = w.ctrl.mixer
        levels = w.ctrl.processor.output_meter.snapshot() if w.ctrl.is_running else None
        active = active_channels(w.ctrl.matrix, w.source_channels)
        rows = [("chsr", PROTOCOL), ("mode", w.ctrl.mode), ("running", int(w.ctrl.is_running)),
                ("preset", _clean(preset_label(w.current_preset or ""))),
                ("presets", *self._presets()),
                ("master", f"{mixer.master_db:.1f}", int(mixer.master_mute))]
        for target, ch in TARGETS.items():
            if ch is None or ch not in active:
                continue
            rms = float(levels.rms_db[ch.index]) if levels else METER_FLOOR_DB
            peak = float(levels.peak_db[ch.index]) if levels else METER_FLOOR_DB
            rows.append(("ch", target, f"{mixer[ch].gain_db:.1f}", int(mixer[ch].mute),
                         int(mixer.is_audible(ch)), f"{rms:.1f}", f"{peak:.1f}"))
        rows.append(("end",))
        return "".join("\t".join(map(str, row)) + "\n" for row in rows)
