"""Overlay flotante (HUD/OSD) estilo Game Bar.

Dos modos:
  - Clic-fantasma (por defecto): no recibe foco ni clics; se puede fijar o aparecer
    unos segundos al usar los atajos.
  - Edición: se arrastra, se escala con el tirador de la esquina y cada barra admite
    rueda (±1 dB), arrastre vertical (volumen) y clic (mute).

El overlay no modifica el mezclador: pide los cambios mediante señales.
La pantalla completa *exclusiva* de algunos juegos no permite overlays.
"""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QSizeGrip, QWidget

from chsr.config import CHANNEL_SHORT, CHANNELS, Channel
from chsr.engine.meters import LevelSnapshot
from chsr.i18n import retranslate, tr
from chsr.models.channel import MixerState
from chsr.models.routing_matrix import RoutingMatrix
from chsr.ui.theme import PALETTE
from chsr.ui.widgets.channel_strip import UI_MAX_DB, UI_MIN_DB

# Medidas a escala 1.0
COLUMN_W = 68
SIDE = 12
MIN_W = 280
BASE_H = 230
BAR_TOP = 40.0
BAR_H = 130.0
MIN_SCALE, MAX_SCALE = 0.6, 2.5

OPACITY = 0.92
HOLD_MS = 2500
FADE_MS = 700
FLOOR_DB = -60.0
DRAG_THRESHOLD = 4      # px: por debajo, el gesto cuenta como clic
PX_PER_DB = 3.0         # arrastre vertical sobre una barra, a escala 1.0
DEFAULT_ANCHOR = (0.5, 0.97)

GHOST_FLAGS = Qt.WindowType.WindowTransparentForInput


def active_channels(matrix: RoutingMatrix, source_channels: int = 6) -> tuple[Channel, ...]:
    """Bocinas que pueden sonar con la configuración actual.

    `source_channels` es el formato de Windows en el dispositivo virtual (2, 4, 6 u 8).
    Una bocina está activa si la matriz le envía algún canal que ese formato incluya.
    El motor es 5.1, así que nunca hay más de 6.
    """
    if source_channels == 2:
        inputs = (Channel.FL, Channel.FR)
    elif source_channels == 4:
        inputs = (Channel.FL, Channel.FR, Channel.BL, Channel.BR)
    else:
        inputs = CHANNELS
    active = tuple(o for o in CHANNELS if any(matrix.get(o, i) > 0 for i in inputs))
    return active or CHANNELS


def base_width(channel_count: int) -> int:
    return max(SIDE * 2 + channel_count * COLUMN_W, MIN_W)


class _ScaleGrip(QSizeGrip):
    """QSizeGrip que escala el overlay de forma proporcional."""

    def __init__(self, overlay: "Overlay") -> None:
        super().__init__(overlay)
        self.overlay = overlay
        self._start: tuple[QPointF, float] | None = None
        self.setFixedSize(18, 18)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._start = (event.globalPosition(), self.overlay.scale)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._start is None:
            return
        origin, scale = self._start
        delta = event.globalPosition() - origin
        width = base_width(len(self.overlay.channels))
        change = max(delta.x() / width, delta.y() / BASE_H, key=abs)
        self.overlay.resize_to_scale(scale + change)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._start = None
        self.overlay.remember_position()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setPen(QPen(QColor(PALETTE["accent"]), 2))
        for offset in (5, 10, 15):
            p.drawLine(self.width() - offset, self.height() - 2, self.width() - 2, self.height() - offset)
        p.end()


class Overlay(QWidget):
    gainRequested = pyqtSignal(object, float)   # Channel, dB
    muteRequested = pyqtSignal(object)          # Channel
    masterRequested = pyqtSignal(float)         # incremento en dB
    geometryChanged = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool
                         | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus
                         | GHOST_FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self.pinned = False
        self.interactive = False
        self.message = ""
        self.highlight: Channel | None = None   # bocina que se está ajustando
        self.mixer = MixerState()
        self.levels: LevelSnapshot | None = None
        self.channels: tuple[Channel, ...] = CHANNELS
        self.scale = 1.0
        self.anchor = DEFAULT_ANCHOR            # posición relativa al hueco libre (0..1)
        self.screen_name = ""

        self._press: tuple[QPointF, QPoint, Channel | None, float] | None = None
        self._dragged = False

        self.grip = _ScaleGrip(self)
        self.grip.hide()
        self._hold = QTimer(self, interval=HOLD_MS, singleShot=True, timeout=self._end_notice)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        self._fade.finished.connect(self._on_faded)
        self._apply_geometry()

    # --- datos --------------------------------------------------------------------
    def set_data(self, mixer: MixerState, levels: LevelSnapshot | None,
                 channels: tuple[Channel, ...] | None = None) -> None:
        self.mixer, self.levels = mixer, levels
        if channels is not None and channels != self.channels and self._press is None:
            self.channels = channels
            self._apply_geometry()
        if self.isVisible():
            self.update()

    # --- posición y escala ------------------------------------------------------------
    def _screen_area(self) -> QRect | None:
        screens = QGuiApplication.screens()
        screen = next((s for s in screens if s.name() == self.screen_name),
                      QGuiApplication.primaryScreen())
        return screen.availableGeometry() if screen else None

    def _apply_geometry(self) -> None:
        width = round(base_width(len(self.channels)) * self.scale)
        height = round(BASE_H * self.scale)
        self.setFixedSize(width, height)
        area = self._screen_area()
        if area is not None:
            fx, fy = self.anchor
            self.move(area.x() + round(fx * max(area.width() - width, 0)),
                      area.y() + round(fy * max(area.height() - height, 0)))
        self.grip.move(width - self.grip.width() - 4, height - self.grip.height() - 4)
        self.update()

    def set_placement(self, anchor: tuple[float, float], scale: float, screen_name: str = "") -> None:
        self.anchor = tuple(min(max(float(v), 0.0), 1.0) for v in anchor)
        self.scale = min(max(float(scale), MIN_SCALE), MAX_SCALE)
        self.screen_name = screen_name
        self._apply_geometry()

    def resize_to_scale(self, scale: float) -> None:
        """Cambia la escala manteniendo fija la esquina superior izquierda."""
        top_left = self.pos()
        self.scale = min(max(scale, MIN_SCALE), MAX_SCALE)
        self.setFixedSize(round(base_width(len(self.channels)) * self.scale), round(BASE_H * self.scale))
        self.move(top_left)
        self.grip.move(self.width() - self.grip.width() - 4, self.height() - self.grip.height() - 4)
        self.update()

    def remember_position(self) -> None:
        """Convierte la posición actual en ancla relativa y avisa para guardarla."""
        screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.screen_name = screen.name()
        free_w, free_h = area.width() - self.width(), area.height() - self.height()
        self.anchor = (min(max((self.x() - area.x()) / free_w, 0.0), 1.0) if free_w > 0 else 0.0,
                       min(max((self.y() - area.y()) / free_h, 0.0), 1.0) if free_h > 0 else 0.0)
        self.geometryChanged.emit()

    # --- visibilidad y modos ------------------------------------------------------------
    def set_pinned(self, pinned: bool) -> None:
        self.pinned = pinned
        if pinned:
            self.message, self.highlight = "", None
            self._hold.stop()
            self._present()
        elif self.isVisible() and not self.interactive:
            self._start_fade()

    def set_interactive(self, interactive: bool) -> None:
        if interactive == self.interactive:
            return
        self.interactive = interactive
        self._press = None
        self._hold.stop()
        self._fade.stop()
        self.hide()  # cambiar flags recrea la ventana nativa
        self.setWindowFlag(GHOST_FLAGS, not interactive)
        self.grip.setVisible(interactive)
        self.setCursor(Qt.CursorShape.SizeAllCursor if interactive else Qt.CursorShape.ArrowCursor)
        self.message, self.highlight = "", None
        if interactive or self.pinned:
            self._present()

    def flash(self, message: str, channel: Channel | None = None) -> None:
        """Aparece con un aviso (resaltando la bocina) y, si no está fijado, se desvanece."""
        self.message, self.highlight = message, channel
        self._present()
        self._hold.start()

    def _end_notice(self) -> None:
        if self.pinned or self.interactive:
            self.message, self.highlight = "", None
            self.update()
        else:
            self._start_fade()

    def retranslate(self) -> None:
        self.message = retranslate(self.message)
        self.update()

    def _present(self) -> None:
        self._fade.stop()
        self._apply_geometry()
        self.setWindowOpacity(OPACITY)
        self.show()
        self.raise_()

    def _start_fade(self) -> None:
        self._hold.stop()
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_faded(self) -> None:
        if not (self.pinned or self.interactive):
            self.hide()

    # --- ratón (solo en edición) ----------------------------------------------------------
    def channel_at(self, pos: QPointF) -> Channel | None:
        x, y = pos.x() / self.scale, pos.y() / self.scale
        if not BAR_TOP <= y <= BASE_H - 8 or not self.channels:
            return None
        column = (base_width(len(self.channels)) - SIDE * 2) / len(self.channels)
        index = int((x - SIDE) // column)
        return self.channels[index] if 0 <= index < len(self.channels) else None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.interactive or event.button() != Qt.MouseButton.LeftButton:
            return
        channel = self.channel_at(event.position())
        gain = self.mixer[channel].gain_db if channel else 0.0
        self._press = (event.globalPosition(), self.pos(), channel, gain)
        self._dragged = False

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press is None:
            return
        origin, window_pos, channel, gain = self._press
        delta = event.globalPosition() - origin
        if not self._dragged and delta.manhattanLength() < DRAG_THRESHOLD:
            return
        self._dragged = True
        if channel is None:
            self.move(window_pos + delta.toPoint())
        else:
            db = gain - delta.y() / (PX_PER_DB * self.scale)
            db = round(min(max(db, UI_MIN_DB), UI_MAX_DB) * 2) / 2
            if db != self.mixer[channel].gain_db:
                self.gainRequested.emit(channel, db)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._press is None:
            return
        channel, dragged = self._press[2], self._dragged
        self._press = None
        if channel is not None and not dragged:
            self.muteRequested.emit(channel)
        elif channel is None and dragged:
            self.remember_position()

    def wheelEvent(self, event) -> None:  # noqa: N802
        steps = event.angleDelta().y() / 120.0
        if not self.interactive or not steps:
            return
        channel = self.channel_at(event.position())
        if channel is None:
            self.masterRequested.emit(steps)
        else:
            db = min(max(self.mixer[channel].gain_db + steps, UI_MIN_DB), UI_MAX_DB)
            self.gainRequested.emit(channel, db)

    # --- dibujo ---------------------------------------------------------------------
    @staticmethod
    def _frac(db: float) -> float:
        return (min(max(float(db), FLOOR_DB), 0.0) - FLOOR_DB) / -FLOOR_DB

    def paintEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        width = base_width(len(self.channels))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.scale, self.scale)
        p.setPen(QPen(QColor(PALETTE["accent" if self.interactive else "border"]),
                      1.5 if self.interactive else 1.0))
        bg = QColor(PALETTE["bg"])
        bg.setAlpha(225)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(1, 1, width - 2, BASE_H - 2), 14, 14)

        p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        p.setPen(QColor(PALETTE["text"]))
        header = QRectF(16, 8, width - 32, 24)
        title = self.message if self.message and not self.message.startswith("Master") else "CHSR"
        if self.interactive:
            title = tr("✥ EDITAR")
        p.drawText(header, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        p.setPen(QColor(PALETTE["accent"]))
        p.drawText(header, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   "MASTER MUTE" if self.mixer.master_mute else f"MASTER {self.mixer.master_db:+.1f} dB")

        column = (width - SIDE * 2) / len(self.channels)
        center = Qt.AlignmentFlag.AlignCenter
        for index, ch in enumerate(self.channels):
            state, audible = self.mixer[ch], self.mixer.is_audible(ch)
            x = SIDE + index * column
            bar = QRectF(x + column / 2 - 9, BAR_TOP, 18, BAR_H)
            if ch == self.highlight:
                p.setPen(QPen(QColor(PALETTE["accent"]), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QRectF(x + 3, BAR_TOP - 5, column - 6, BAR_H + 52), 8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(PALETTE["surface_alt"]))
            p.drawRoundedRect(bar, 3, 3)

            if self.levels is not None and audible:
                rms = float(self.levels.rms_db[ch.index])
                peak = float(self.levels.peak_db[ch.index])
                h = BAR_H * self._frac(rms)
                color = "meter_high" if peak > -3 else "meter_mid" if peak > -10 else "meter_low"
                p.setBrush(QColor(PALETTE[color]))
                if h > 0:
                    p.drawRoundedRect(QRectF(bar.left(), bar.bottom() - h, bar.width(), h), 3, 3)
                if peak > FLOOR_DB:
                    y = bar.bottom() - BAR_H * self._frac(peak)
                    p.setBrush(QColor(PALETTE["text"]))
                    p.drawRect(QRectF(bar.left(), y, bar.width(), 2))

            if self.interactive:  # marca de la ganancia que se está ajustando
                frac = (min(max(state.gain_db, UI_MIN_DB), UI_MAX_DB) - UI_MIN_DB) / (UI_MAX_DB - UI_MIN_DB)
                p.setBrush(QColor(PALETTE["accent"]))
                p.drawRoundedRect(QRectF(bar.left() - 6, bar.bottom() - BAR_H * frac - 3,
                                         bar.width() + 12, 6), 3, 3)

            p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            p.setPen(QColor(PALETTE["text"] if audible else PALETTE["text_dim"]))
            p.drawText(QRectF(x, BAR_TOP + BAR_H + 6, column, 20), center, CHANNEL_SHORT[ch])
            p.setFont(QFont("Segoe UI", 9))
            if state.mute:
                p.setPen(QColor(PALETTE["mute"]))
                text = "MUTE"
            else:
                p.setPen(QColor(PALETTE["solo"] if state.solo else PALETTE["text_dim"]))
                text = f"{state.gain_db:+.1f}"
            p.drawText(QRectF(x, BAR_TOP + BAR_H + 26, column, 18), center, text)
        p.end()
