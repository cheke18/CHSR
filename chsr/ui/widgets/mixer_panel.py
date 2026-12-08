"""Mezclador: 6 tiras (L R C SUB RL RR) + MASTER, enlazado a un MixerState."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QWidget

from chsr.config import CHANNEL_LABELS, CHANNEL_SHORT, CHANNELS, Channel
from chsr.engine.meters import LevelSnapshot
from chsr.i18n import tr
from chsr.models.channel import MixerState
from chsr.ui.widgets.channel_strip import ChannelStrip


class MixerPanel(QWidget):
    stateChanged = pyqtSignal()

    def __init__(self, mixer: MixerState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.mixer = mixer
        self.strips: dict[Channel, ChannelStrip] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        for ch in CHANNELS:
            strip = ChannelStrip(CHANNEL_SHORT[ch], tr(CHANNEL_LABELS[ch]))
            strip.gainChanged.connect(lambda db, c=ch: self._on_gain(c, db))
            strip.muteToggled.connect(lambda on, c=ch: self._on_flag(c, "mute", on))
            strip.soloToggled.connect(lambda on, c=ch: self._on_flag(c, "solo", on))
            self.strips[ch] = strip
            layout.addWidget(strip)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        layout.addWidget(sep)

        self.master = ChannelStrip("MASTER", tr("Volumen general"), master=True)
        self.master.gainChanged.connect(self._on_master)
        self.master.muteToggled.connect(self._on_master_mute)
        layout.addWidget(self.master)
        self.load(mixer)

    def load(self, mixer: MixerState) -> None:
        self.mixer = mixer
        for ch, strip in self.strips.items():
            st = mixer[ch]
            strip.set_values(st.gain_db, st.mute, st.solo)
        self.master.set_values(mixer.master_db, mixer.master_mute, False)
        self._refresh_audible()

    def _on_gain(self, ch: Channel, db: float) -> None:
        self.mixer.set_gain(ch, db)
        self.stateChanged.emit()

    def _on_flag(self, ch: Channel, flag: str, on: bool) -> None:
        setattr(self.mixer[ch], flag, on)
        self._refresh_audible()
        self.stateChanged.emit()

    def _on_master(self, db: float) -> None:
        self.mixer.set_master(db)
        self.stateChanged.emit()

    def _on_master_mute(self, on: bool) -> None:
        self.mixer.master_mute = on
        self._refresh_audible()
        self.stateChanged.emit()

    def retranslate(self) -> None:
        for ch, strip in self.strips.items():
            strip.retranslate(tr(CHANNEL_LABELS[ch]))
        self.master.retranslate(tr("Volumen general"))

    def _refresh_audible(self) -> None:
        self.master.set_audible(not self.mixer.master_mute)
        for ch, strip in self.strips.items():
            strip.set_audible(self.mixer.is_audible(ch))

    def update_levels(self, snap: LevelSnapshot) -> None:
        for ch, strip in self.strips.items():
            i = ch.index
            strip.set_levels(snap.peak_db[i], snap.rms_db[i], snap.hold_db[i], snap.clipped[i])
        self.master.set_levels(snap.peak_db.max(), snap.rms_db.max(), snap.hold_db.max(),
                               bool(snap.clipped.any()))

    def reset_levels(self) -> None:
        for strip in (*self.strips.values(), self.master):
            strip.meter.reset()
