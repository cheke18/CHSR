"""Tira de canal: título, VU, fader vertical (pasos de 0.5 dB), lectura en dB, Mute y Solo."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from chsr.i18n import tr
from chsr.ui.theme import repolish
from chsr.ui.widgets.vu_meter import VuMeter

UI_MIN_DB = -40.0
UI_MAX_DB = 12.0
STEPS_PER_DB = 2  # 0.5 dB por paso


class _ResetSlider(QSlider):
    """Doble clic → 0 dB."""

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.setValue(0)


class ChannelStrip(QFrame):
    gainChanged = pyqtSignal(float)
    muteToggled = pyqtSignal(bool)
    soloToggled = pyqtSignal(bool)

    def __init__(self, title: str, subtitle: str = "", master: bool = False,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.is_master = master
        self.setObjectName("MasterStrip" if master else "ChannelStrip")
        self.setProperty("audible", True)

        self.title = QLabel(title, objectName="StripTitle", alignment=Qt.AlignmentFlag.AlignCenter)
        self.subtitle = QLabel(subtitle, objectName="StripSubtitle",
                               alignment=Qt.AlignmentFlag.AlignCenter)

        self.meter = VuMeter()
        self.slider = _ResetSlider(Qt.Orientation.Vertical)
        self.slider.setRange(int(UI_MIN_DB * STEPS_PER_DB), int(UI_MAX_DB * STEPS_PER_DB))
        self.slider.setPageStep(STEPS_PER_DB * 3)
        self.slider.setTickPosition(QSlider.TickPosition.TicksRight)
        self.slider.setTickInterval(STEPS_PER_DB * 6)

        self.readout = QDoubleSpinBox(objectName="DbReadout")
        self.readout.setRange(UI_MIN_DB, UI_MAX_DB)
        self.readout.setSingleStep(0.5)
        self.readout.setDecimals(1)
        self.readout.setSuffix(" dB")
        self.readout.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.readout.setKeyboardTracking(False)

        fader_row = QHBoxLayout()
        fader_row.setSpacing(10)
        fader_row.addStretch()
        fader_row.addWidget(self.meter)
        fader_row.addWidget(self.slider)
        fader_row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addLayout(fader_row, 1)
        layout.addWidget(self.readout)

        self.mute_btn = QPushButton("M", objectName="MuteButton", checkable=True)
        self.solo_btn = QPushButton("S", objectName="SoloButton", checkable=True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.mute_btn)
        buttons.addWidget(self.solo_btn)
        layout.addLayout(buttons)
        if master:
            self.solo_btn.hide()

        self.slider.valueChanged.connect(self._on_slider)
        self.readout.valueChanged.connect(self._on_readout)
        self.mute_btn.toggled.connect(self.muteToggled)
        self.solo_btn.toggled.connect(self.soloToggled)
        self.set_values(0.0, False, False)
        self.retranslate(subtitle)

    # --- sincronización fader ↔ lectura ---------------------------------------
    def _on_slider(self, steps: int) -> None:
        db = steps / STEPS_PER_DB
        self.readout.blockSignals(True)
        self.readout.setValue(db)
        self.readout.blockSignals(False)
        self.gainChanged.emit(db)

    def _on_readout(self, db: float) -> None:
        steps = round(db * STEPS_PER_DB)
        self.slider.blockSignals(True)
        self.slider.setValue(steps)
        self.slider.blockSignals(False)
        self.gainChanged.emit(steps / STEPS_PER_DB)

    # --- API pública ----------------------------------------------------------
    def retranslate(self, subtitle: str) -> None:
        self.subtitle.setText(subtitle)
        self.slider.setToolTip(tr("Arrastra o usa la rueda. Doble clic = 0 dB"))
        self.mute_btn.setToolTip(tr("Silenciar todo") if self.is_master else tr("Silenciar esta bocina"))
        self.solo_btn.setToolTip(tr("Escuchar solo esta bocina (puedes combinar varias)"))

    def set_values(self, gain_db: float, mute: bool, solo: bool) -> None:
        """Actualiza los controles sin emitir señales (p. ej. al cargar un preset)."""
        gain_db = min(max(gain_db, UI_MIN_DB), UI_MAX_DB)
        for w in (self.slider, self.readout, self.mute_btn, self.solo_btn):
            w.blockSignals(True)
        self.slider.setValue(round(gain_db * STEPS_PER_DB))
        self.readout.setValue(gain_db)
        self.mute_btn.setChecked(mute)
        self.solo_btn.setChecked(solo)
        for w in (self.slider, self.readout, self.mute_btn, self.solo_btn):
            w.blockSignals(False)

    def set_audible(self, audible: bool) -> None:
        if self.property("audible") != audible:
            self.setProperty("audible", audible)
            repolish(self)

    def set_levels(self, peak_db: float, rms_db: float, hold_db: float, clipped: bool) -> None:
        self.meter.set_levels(peak_db, rms_db, hold_db, clipped)
