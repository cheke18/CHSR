"""Pestaña de atajos: clic en una casilla, pulsa la combinación y queda asignada.

Esc cancela; Supr o Retroceso (sin modificadores) borran el atajo.
Mientras se captura, los atajos globales se pausan para poder reasignarlos.
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from chsr.i18n import retranslate, tr
from chsr.ui.hotkeys import (
    ACTIONS,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    SLOTS,
    Bindings,
    Combo,
    action_label,
    combo_label,
    default_bindings,
    is_valid_combo,
)

_QT_MODS = (
    (Qt.KeyboardModifier.ControlModifier, MOD_CONTROL),
    (Qt.KeyboardModifier.AltModifier, MOD_ALT),
    (Qt.KeyboardModifier.ShiftModifier, MOD_SHIFT),
    (Qt.KeyboardModifier.MetaModifier, MOD_WIN),
)


class KeyCaptureButton(QPushButton):
    captureStarted = pyqtSignal()
    captureEnded = pyqtSignal()
    captured = pyqtSignal(object)   # Combo, o None para borrar
    rejected = pyqtSignal(object)   # mensaje

    def __init__(self) -> None:
        super().__init__()
        self.combo: Combo | None = None
        self.capturing = False
        self.setMinimumWidth(190)
        self.setAutoDefault(False)
        self.clicked.connect(self.start_capture)
        self.set_combo(None)

    def set_combo(self, combo: Combo | None) -> None:
        self.combo = combo
        if not self.capturing:
            self.setText(combo_label(combo))

    def start_capture(self) -> None:
        if self.capturing:
            return
        self.capturing = True
        self.setText(tr("Pulsa la combinación…"))
        self.setFocus()
        self.captureStarted.emit()

    def end_capture(self) -> None:
        if not self.capturing:
            return
        self.capturing = False
        self.setText(combo_label(self.combo))
        self.captureEnded.emit()

    def event(self, event: QEvent) -> bool:
        if self.capturing:
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            if event.type() == QEvent.Type.KeyPress:  # incluye Tab, que Qt usaría para el foco
                self.keyPressEvent(event)
                return True
            if event.type() == QEvent.Type.KeyRelease:
                return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not self.capturing:
            super().keyPressEvent(event)
            return
        mods = 0
        for qt_mod, win_mod in _QT_MODS:
            if event.modifiers() & qt_mod:
                mods |= win_mod
        key = event.key()
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            return  # esperando la tecla principal
        if not mods and key == Qt.Key.Key_Escape:
            self.end_capture()
            return
        if not mods and key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.captured.emit(None)
            self.end_capture()
            return
        vk = int(event.nativeVirtualKey())
        combo = (mods, vk)
        if not is_valid_combo(combo):
            self.rejected.emit(tr("Usa Ctrl, Alt o Win junto con la tecla (F1–F24 pueden ir solas)."))
            return
        self.captured.emit(combo)
        self.end_capture()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self.end_capture()
        super().focusOutEvent(event)


class HotkeyPanel(QWidget):
    bindingsChanged = pyqtSignal()
    captureStarted = pyqtSignal()
    captureEnded = pyqtSignal()

    def __init__(self, bindings: Bindings | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.bindings = bindings or default_bindings()
        self.buttons: dict[tuple[str, int], KeyCaptureButton] = {}
        self.status: dict[str, QLabel] = {}
        self.names: dict[str, QLabel] = {}
        self.headers: list[QLabel] = []

        self.help = QLabel(objectName="Dim", wordWrap=True)

        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        for col in range(4):
            header = QLabel(objectName="SectionTitle")
            self.headers.append(header)
            grid.addWidget(header, 0, col)
        for row, action in enumerate(ACTIONS, start=1):
            self.names[action] = QLabel()
            grid.addWidget(self.names[action], row, 0)
            for slot in range(SLOTS):
                button = KeyCaptureButton()
                button.captureStarted.connect(self.captureStarted)
                button.captureEnded.connect(self.captureEnded)
                button.captured.connect(lambda c, a=action, s=slot: self.assign(a, s, c))
                button.rejected.connect(self._show_message)
                self.buttons[(action, slot)] = button
                grid.addWidget(button, row, 1 + slot)
            self.status[action] = QLabel("", objectName="Dim")
            grid.addWidget(self.status[action], row, 3)
        grid.setColumnStretch(3, 1)
        grid.setRowStretch(len(ACTIONS) + 1, 1)
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setWidget(body)

        self.message = QLabel("", objectName="Dim", wordWrap=True)
        self._message_text = ""
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self.reset_defaults)
        footer = QHBoxLayout()
        footer.addWidget(self.reset_button)
        footer.addWidget(self.message, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self.help)
        layout.addWidget(scroll, 1)
        layout.addLayout(footer)
        self.retranslate()

    def retranslate(self) -> None:
        self.help.setText(tr(
            "Haz clic en una casilla y pulsa la combinación. Esc cancela; Supr borra el atajo. "
            "Funcionan en cualquier programa, aunque CHSR esté en la bandeja."))
        for header, text in zip(self.headers, (tr("Acción"), tr("Atajo principal"),
                                               tr("Alternativo"), tr("Estado"))):
            header.setText(text)
        for action, label in self.names.items():
            label.setText(action_label(action))
        self.reset_button.setText(tr("Restablecer atajos por defecto"))
        self._show_message(retranslate(self._message_text))
        self._refresh()

    def assign(self, action: str, slot: int, combo: Combo | None) -> None:
        """Asigna un atajo; si ya lo usaba otra casilla, se lo quita."""
        message = ""
        if combo is not None:
            for other, slots in self.bindings.items():
                for i, existing in enumerate(slots):
                    if existing == combo and (other, i) != (action, slot):
                        slots[i] = None
                        message = tr("{keys} se quitó de «{action}».", keys=combo_label(combo),
                                     action=action_label(other))
        self.bindings[action][slot] = combo
        self._show_message(message)
        self._refresh()
        self.bindingsChanged.emit()

    def reset_defaults(self) -> None:
        self.bindings = default_bindings()
        self._show_message(tr("Atajos restablecidos."))
        self._refresh()
        self.bindingsChanged.emit()

    def show_problems(self, in_use: list[str], types_symbol: list[str]) -> None:
        """Indica por fila qué combinaciones no se pudieron registrar."""
        for action, label in self.status.items():
            notes = []
            for combo in self.bindings[action]:
                name = combo_label(combo)
                if name in in_use:
                    notes.append(tr("⚠ {keys}: usado por otra app", keys=name))
                elif name in types_symbol:
                    notes.append(tr("⚠ {keys}: escribe un símbolo", keys=name))
            label.setText(" · ".join(notes))

    def _show_message(self, text: str) -> None:
        self._message_text = text
        self.message.setText(text)

    def _refresh(self) -> None:
        for (action, slot), button in self.buttons.items():
            button.set_combo(self.bindings[action][slot])
