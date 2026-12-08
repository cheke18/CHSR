"""Icono de la aplicación: el oyente rodeado por las cinco bocinas de un 5.1.

Se dibuja en tiempo de ejecución (ventana y bandeja). `assets/chsr.ico`, el icono
del .exe, sale de este mismo dibujo: `python -m chsr.ui.icon`.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPen, QPixmap

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SPEAKER_ANGLES = (0, -52, 52, -128, 128)  # C, L, R, RL, RR respecto al frente


def draw_icon(size: int, status_color: str | None = None) -> QImage:
    """`status_color` tiñe el punto central (estado del audio en la bandeja)."""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 512, size / 512)

    background = QLinearGradient(0, 0, 512, 512)
    background.setColorAt(0, QColor("#233252"))
    background.setColorAt(1, QColor("#0d1019"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(background)
    p.drawRoundedRect(QRectF(8, 8, 496, 496), 112, 112)

    small = size < 48  # en tamaños diminutos: trazos más gruesos, sin anillo ni barras
    center = QPointF(256, 272)
    if not small:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(63, 139, 255, 70), 10))
        p.drawEllipse(center, 168, 168)

    width, height = (124, 66) if small else (104, 52)
    p.setPen(Qt.PenStyle.NoPen)
    for angle in SPEAKER_ANGLES:
        rad = math.radians(angle)
        p.save()
        p.translate(center.x() + 168 * math.sin(rad), center.y() - 168 * math.cos(rad))
        p.rotate(angle)
        p.setBrush(QColor("#ffffff" if angle == 0 else "#d8e4ff"))
        p.drawRoundedRect(QRectF(-width / 2, -height / 2, width, height), 20, 20)
        p.restore()

    dot = QLinearGradient(190, 206, 322, 338)
    dot.setColorAt(0, QColor(status_color).lighter(135) if status_color else QColor("#6fb0ff"))
    dot.setColorAt(1, QColor(status_color) if status_color else QColor("#2f6df0"))
    p.setBrush(dot)
    radius = 108 if small else 78
    p.drawEllipse(center, radius, radius)
    if not small:  # tres barras de nivel en el punto de escucha
        p.setBrush(QColor("#ffffff"))
        for x, bar in ((-34, 44), (0, 84), (34, 60)):
            p.drawRoundedRect(QRectF(center.x() + x - 11, center.y() - bar / 2, 22, bar), 11, 11)
    p.end()
    return img


def make_icon(status_color: str | None = None) -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(draw_icon(size, status_color)))
    return icon


def write_ico(path: Path) -> None:
    """Escribe un .ico con un PNG por tamaño (Qt solo guarda uno)."""
    images = []
    for size in ICON_SIZES:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        draw_icon(size).save(buffer, "PNG")
        images.append(bytes(data))

    offset = 6 + 16 * len(images)
    header = struct.pack("<HHH", 0, 1, len(images))
    for size, image in zip(ICON_SIZES, images):
        byte = size % 256  # 256 se guarda como 0
        header += struct.pack("<BBBBHHII", byte, byte, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    path.write_bytes(header + b"".join(images))


if __name__ == "__main__":
    write_ico(Path(__file__).resolve().parents[2] / "assets" / "chsr.ico")
