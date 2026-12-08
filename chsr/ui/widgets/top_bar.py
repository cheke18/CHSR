"""Barra superior: modo de salida, iniciar/detener con estado en vivo y perfiles."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from chsr.i18n import preset_label, retranslate, tr
from chsr.ui.theme import STATUS_COLORS, repolish

OUTPUT_MODES = (
    ("hdmi", "Digital HDMI / óptica (AC3)"),
    ("analog", "Analógica directa (3.5 mm)"),
)


class TopBar(QFrame):
    modeChanged = pyqtSignal(str)
    startStopClicked = pyqtSignal()
    presetSelected = pyqtSignal(str)
    savePresetClicked = pyqtSignal()
    helpClicked = pyqtSignal()
    languageClicked = pyqtSignal()
    deviceSelected = pyqtSignal(str)   # vacío = automático

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopBar")

        self.mode_combo = QComboBox()
        for key, label in OUTPUT_MODES:
            self.mode_combo.addItem(label, key)
        self.mode_combo.currentIndexChanged.connect(
            lambda _: self.modeChanged.emit(self.mode_combo.currentData()))

        self.start_btn = QPushButton(objectName="StartButton")
        self.start_btn.setProperty("running", False)
        self.start_btn.clicked.connect(self.startStopClicked)

        self.status_dot = QLabel(objectName="StatusDot")
        self.status_text = QLabel(objectName="Dim")
        self.status_text.setMinimumWidth(215)
        self.status_text.setWordWrap(True)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(200)
        self.preset_combo.activated.connect(
            lambda i: self.presetSelected.emit(self.preset_combo.itemData(i)))
        self.save_btn = QPushButton()
        self.save_btn.clicked.connect(self.savePresetClicked)
        self.help_btn = QPushButton()
        self.help_btn.clicked.connect(self.helpClicked)
        self.language_btn = QPushButton("ES / EN")
        self.language_btn.clicked.connect(self.languageClicked)
        self.output_label = QLabel(objectName="SectionTitle")
        self.profile_label = QLabel(objectName="SectionTitle")

        self.device_label = QLabel(objectName="SectionTitle")
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(420)
        self.device_combo.activated.connect(
            lambda i: self.deviceSelected.emit(self.device_combo.itemData(i)))
        self._resolved = ""

        rows = QVBoxLayout(self)
        rows.setContentsMargins(14, 10, 14, 10)
        rows.setSpacing(8)
        layout = QHBoxLayout()
        layout.setSpacing(10)
        rows.addLayout(layout)
        device_row = QHBoxLayout()
        device_row.setSpacing(10)
        device_row.addWidget(self.device_label)
        device_row.addWidget(self.device_combo)
        device_row.addStretch()
        rows.addLayout(device_row)
        layout.addWidget(self.output_label)
        layout.addWidget(self.mode_combo)
        layout.addSpacing(8)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.status_dot)
        layout.addWidget(self.status_text, 1)
        layout.addWidget(self.profile_label)
        layout.addWidget(self.preset_combo)
        layout.addWidget(self.save_btn)
        layout.addWidget(self.help_btn)
        layout.addWidget(self.language_btn)
        self._status = ("stopped", tr("Detenido"))
        self.retranslate()

    def retranslate(self) -> None:
        self.output_label.setText(tr("Salida:"))
        self.profile_label.setText(tr("Perfil:"))
        self.device_label.setText(tr("Dispositivo:"))
        self._label_automatic()
        for i, (_, label) in enumerate(OUTPUT_MODES):
            self.mode_combo.setItemText(i, tr(label))
        self.mode_combo.setToolTip(tr("Se puede cambiar con el motor en marcha"))
        for i in range(self.preset_combo.count()):
            self.preset_combo.setItemText(i, preset_label(self.preset_combo.itemData(i)))
        self.save_btn.setText(tr("💾  Guardar"))
        self.save_btn.setToolTip(tr("Guardar el perfil actual"))
        self.help_btn.setText(tr("❓  Ayuda"))
        self.help_btn.setToolTip(tr("Atajos de teclado (F1)"))
        self.language_btn.setToolTip(tr("Cambiar idioma / Change language"))
        self.set_status(self._status[0], retranslate(self._status[1]))

    # --- API pública ----------------------------------------------------------
    def set_devices(self, names: list[str], current: str, resolved: str = "") -> None:
        """`current` vacío = automático; `resolved` es el que se está usando."""
        self._resolved = resolved
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self.device_combo.addItem("", "")
        for name in names:
            self.device_combo.addItem(name, name)
        if current and current not in names:   # guardado pero desconectado
            self.device_combo.addItem(current, current)
        self.device_combo.setCurrentIndex(max(self.device_combo.findData(current), 0))
        self.device_combo.blockSignals(False)
        self._label_automatic()

    def _label_automatic(self) -> None:
        if self.device_combo.count():
            self.device_combo.setItemText(
                0, tr("Automático — {device}", device=self._resolved) if self._resolved else tr("Automático"))

    def set_mode(self, key: str) -> None:
        idx = self.mode_combo.findData(key)
        if idx >= 0 and idx != self.mode_combo.currentIndex():
            self.mode_combo.blockSignals(True)
            self.mode_combo.setCurrentIndex(idx)
            self.mode_combo.blockSignals(False)

    def set_presets(self, names: list[str], current: str | None) -> None:
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for name in names:
            self.preset_combo.addItem(preset_label(name), name)
        if current in names:
            self.preset_combo.setCurrentIndex(names.index(current))
        self.preset_combo.blockSignals(False)

    def set_status(self, state: str, text: str) -> None:
        self._status = (state, text)
        color = STATUS_COLORS.get(state, STATUS_COLORS["stopped"])
        self.status_dot.setStyleSheet(f"background-color: {color};")
        self.status_text.setText(text)
        self.status_text.setToolTip(text)
        running = state in ("running", "warning")
        busy = state == "starting"
        self.start_btn.setText(tr("■  Detener") if running else ("…" if busy else tr("▶  Iniciar")))
        self.start_btn.setEnabled(not busy)
        if self.start_btn.property("running") != running:
            self.start_btn.setProperty("running", running)
            repolish(self.start_btn)
