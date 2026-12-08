"""Medidor VU vertical pintado a mano: barra RMS, línea de pico, retención y LED de saturación."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from chsr.ui.theme import PALETTE

CLIP_LED_H = 6


class VuMeter(QWidget):
    def __init__(self, parent: QWidget | None = None, floor_db: float = -60.0) -> None:
        super().__init__(parent)
        self.floor_db = floor_db
        self._peak = self._rms = self._hold = floor_db
        self._clipped = False
        self.setFixedWidth(16)
        self.setMinimumHeight(180)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setToolTip("RMS (barra) · pico (línea) · retención (línea fina) · LED rojo = saturación")

    def set_levels(self, peak_db: float, rms_db: float, hold_db: float, clipped: bool) -> None:
        values = (float(peak_db), float(rms_db), float(hold_db), bool(clipped))
        if values != (self._peak, self._rms, self._hold, self._clipped):
            self._peak, self._rms, self._hold, self._clipped = values
            self.update()

    def reset(self) -> None:
        self.set_levels(self.floor_db, self.floor_db, self.floor_db, False)

    def _frac(self, db: float) -> float:
        db = min(max(db, self.floor_db), 0.0)
        return (db - self.floor_db) / -self.floor_db

    def paintEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bar = QRectF(0, CLIP_LED_H + 3, w, h - CLIP_LED_H - 3)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTE["surface_alt"]))
        p.drawRoundedRect(bar, 3, 3)

        grad = QLinearGradient(0, bar.bottom(), 0, bar.top())
        grad.setColorAt(0.0, QColor(PALETTE["meter_low"]))
        grad.setColorAt(self._frac(-12.0), QColor(PALETTE["meter_low"]))
        grad.setColorAt(self._frac(-6.0), QColor(PALETTE["meter_mid"]))
        grad.setColorAt(1.0, QColor(PALETTE["meter_high"]))

        rms_h = bar.height() * self._frac(self._rms)
        if rms_h > 0:
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(bar.left(), bar.bottom() - rms_h, w, rms_h), 3, 3)

        for db, width, alpha in ((self._peak, 2, 255), (self._hold, 1, 170)):
            if db > self.floor_db:
                y = bar.bottom() - bar.height() * self._frac(db)
                c = QColor(PALETTE["text"])
                c.setAlpha(alpha)
                p.setPen(QPen(c, width))
                p.drawLine(int(bar.left()), int(y), int(bar.right()), int(y))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTE["error"] if self._clipped else PALETTE["surface_alt"]))
        p.drawRoundedRect(QRectF(0, 0, w, CLIP_LED_H), 2, 2)
        p.end()
