"""Ventana de ayuda: todas las combinaciones de teclado actuales."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from chsr.i18n import tr
from chsr.ui.hotkeys import KINDS, TARGETS, Bindings, action_label, combo_label, target_name


def _keys(bindings: Bindings, action: str) -> str:
    return "\n".join(combo_label(c) for c in bindings[action] if c) or "—"


class HelpDialog(QDialog):
    """No modal: se puede dejar abierta mientras se prueban los atajos."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cells: dict[str, QLabel] = {}
        self._body: QWidget | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(18, 16, 18, 16)

    def refresh(self, bindings: Bindings) -> None:
        """Vuelve a construir el contenido (cambio de idioma o de atajos)."""
        self.setWindowTitle(tr("Atajos de teclado"))
        if self._body is not None:
            self._layout.removeWidget(self._body)
            self._body.setParent(None)  # fuera ya, sin esperar al bucle de eventos
            self._body.deleteLater()
        self._body = QWidget()
        self._layout.addWidget(self._body)
        self.cells = {}
        outer = QVBoxLayout(self._body)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        general = QGridLayout()
        general.setHorizontalSpacing(24)
        for row, action in enumerate(("overlay", "edit", "mark")):
            general.addWidget(QLabel(action_label(action)), row, 0)
            self.cells[action] = QLabel(_keys(bindings, action))
            general.addWidget(self.cells[action], row, 1)
        general.setColumnStretch(2, 1)
        outer.addLayout(general)

        table = QGridLayout()
        table.setHorizontalSpacing(28)
        table.setVerticalSpacing(8)
        for col, title in enumerate((tr("Bocina"), tr("Subir"), tr("Bajar"), tr("Silenciar"))):
            table.addWidget(QLabel(title, objectName="SectionTitle"), 0, col)
        for row, target in enumerate(TARGETS, start=1):
            table.addWidget(QLabel(target_name(target)), row, 0, Qt.AlignmentFlag.AlignTop)
            for col, kind in enumerate(KINDS, start=1):
                action = target + kind
                self.cells[action] = QLabel(_keys(bindings, action))
                table.addWidget(self.cells[action], row, col, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(table)

        for text in (
            tr("Cada pulsación cambia 1 dB y muestra el overlay con la bocina ajustada."),
            tr("En modo edición del overlay: arrastra para moverlo, usa la esquina para escalar; sobre "
               "una barra, la rueda o el arrastre cambian el volumen y un clic la silencia."),
            tr("Puedes cambiar cualquier combinación en la pestaña Atajos."),
        ):
            outer.addWidget(QLabel(text, objectName="Dim", wordWrap=True))
        close = QPushButton(tr("Cerrar"))
        close.clicked.connect(self.close)
        outer.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.setMinimumWidth(640)
        self.adjustSize()
