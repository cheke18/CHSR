"""Matriz de enrutamiento 6×6 interactiva (porcentaje de cada entrada hacia cada bocina)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from chsr.config import CHANNEL_LABELS, CHANNEL_SHORT, CHANNELS, MAX_MATRIX_COEF, Channel
from chsr.i18n import tr
from chsr.models.routing_matrix import RoutingMatrix
from chsr.ui.theme import repolish


class RoutingGrid(QWidget):
    matrixChanged = pyqtSignal()

    def __init__(self, matrix: RoutingMatrix, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.matrix = matrix
        self.cells: dict[tuple[Channel, Channel], QDoubleSpinBox] = {}

        self.help = QLabel(objectName="Dim", wordWrap=True)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.corner = QLabel(objectName="SectionTitle")
        grid.addWidget(self.corner, 0, 0)
        self.col_labels: dict[Channel, QLabel] = {}
        self.row_labels: dict[Channel, QLabel] = {}
        for col, inp in enumerate(CHANNELS, start=1):
            lbl = QLabel(CHANNEL_SHORT[inp], objectName="SectionTitle",
                         alignment=Qt.AlignmentFlag.AlignCenter)
            self.col_labels[inp] = lbl
            grid.addWidget(lbl, 0, col)
        for row, out in enumerate(CHANNELS, start=1):
            self.row_labels[out] = QLabel(objectName="SectionTitle")
            grid.addWidget(self.row_labels[out], row, 0)
            for col, inp in enumerate(CHANNELS, start=1):
                cell = QDoubleSpinBox(objectName="MatrixCell")
                cell.setRange(0.0, MAX_MATRIX_COEF * 100)
                cell.setDecimals(0)
                cell.setSingleStep(5)
                cell.setSuffix(" %")
                cell.setKeyboardTracking(False)
                cell.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
                cell.valueChanged.connect(lambda v, o=out, i=inp: self._on_cell(o, i, v))
                self.cells[(out, inp)] = cell
                grid.addWidget(cell, row, col)

        buttons = QHBoxLayout()
        self.template_buttons: list[QPushButton] = []
        for factory in (RoutingMatrix.identity, RoutingMatrix.stereo_to_all,
                        lambda: RoutingMatrix.all_to(Channel.FC)):
            b = QPushButton()
            b.clicked.connect(lambda _=False, f=factory: self._apply_template(f()))
            self.template_buttons.append(b)
            buttons.addWidget(b)
        self.clear_button = QPushButton()
        self.clear_button.clicked.connect(self._clear)
        buttons.addWidget(self.clear_button)
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        layout.addWidget(self.help)
        layout.addLayout(grid)
        layout.addLayout(buttons)
        layout.addStretch()
        self.retranslate()
        self.load(matrix)

    def retranslate(self) -> None:
        self.help.setText(tr(
            "Cada fila es una bocina física; cada columna, un canal que envía Windows. "
            "100 % = señal completa, 0 % = nada. Puedes superar 100 % (hasta {max} %), "
            "pero vigila la saturación en los medidores.", max=int(MAX_MATRIX_COEF * 100)))
        self.corner.setText(tr("Bocina ↓  /  Entrada →"))
        for ch in CHANNELS:
            self.col_labels[ch].setToolTip(tr("Entrada de Windows: {name}", name=tr(CHANNEL_LABELS[ch])))
            self.row_labels[ch].setText(f"{CHANNEL_SHORT[ch]}  ·  {tr(CHANNEL_LABELS[ch])}")
        for (out, inp), cell in self.cells.items():
            cell.setToolTip(tr("{input} → bocina {output}\nRueda del ratón: ±5 %. Doble clic para escribir.",
                               input=CHANNEL_SHORT[inp], output=CHANNEL_SHORT[out]))
        for button, text in zip(self.template_buttons, (tr("Identidad (5.1 normal)"),
                                                        tr("Estéreo → 6 bocinas"), tr("Todo al centro"))):
            button.setText(text)
        self.clear_button.setText(tr("Limpiar todo"))

    def load(self, matrix: RoutingMatrix) -> None:
        self.matrix = matrix
        for (out, inp), cell in self.cells.items():
            cell.blockSignals(True)
            cell.setValue(round(matrix.get(out, inp) * 100))
            cell.blockSignals(False)
            self._style_cell(cell)

    def _on_cell(self, out: Channel, inp: Channel, percent: float) -> None:
        self.matrix.set(out, inp, percent / 100.0)
        self._style_cell(self.cells[(out, inp)])
        self.matrixChanged.emit()

    def _apply_template(self, template: RoutingMatrix) -> None:
        for out in CHANNELS:
            for inp in CHANNELS:
                self.matrix.set(out, inp, template.get(out, inp))
        self.load(self.matrix)
        self.matrixChanged.emit()

    def _clear(self) -> None:
        for out in CHANNELS:
            self.matrix.clear_row(out)
        self.load(self.matrix)
        self.matrixChanged.emit()

    @staticmethod
    def _style_cell(cell: QDoubleSpinBox) -> None:
        active = cell.value() > 0
        if cell.property("active") != active:
            cell.setProperty("active", active)
            repolish(cell)
